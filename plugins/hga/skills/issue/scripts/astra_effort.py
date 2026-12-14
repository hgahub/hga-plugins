"""Per-task Astra selection and opt-in Codex execution. Never edit the user's configuration."""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import time
from pathlib import Path
from subprocess import run as execute

MODEL = "gpt-6.3-astra"
LEVELS = ("low", "medium", "high", "xhigh")
MAX_RETRIES = 2


def baseline(board_value: str | None, body: str) -> str:
    if board_value is None:
        # Only the issue's Delivery section, never the planning size or an example in a criterion.
        sections = re.split(r"(?m)^##\s+", body)
        delivery = [s for s in sections[1:] if s.split("\n", 1)[0].strip().lower() == "delivery"]
        values = re.findall(r"(?i)\bastra effort\s*[:=]?\s*[\x60*]*([\w-]+)", "\n".join(delivery))
        if len(values) != 1:
            raise RuntimeError("expected one Astra effort baseline in Delivery or the project's Astra field")
        board_value = values[0]
    value = board_value.strip().lower()
    if value not in LEVELS:
        raise RuntimeError("unsupported Astra baseline: choose low, medium, high or xhigh")
    return value


def supported(home: Path) -> list[str]:
    try:
        catalog = json.loads((home / "models_cache.json").read_text(encoding="utf-8-sig"))
        for model in catalog["models"]:
            if (model["slug"] == MODEL and model.get("visibility", "list") == "list"
                    and model.get("supported_in_api") is not False):
                offered = [entry["effort"] for entry in model["supported_reasoning_levels"]]
                return [level for level in LEVELS if level in offered]
    except (OSError, KeyError, TypeError, ValueError, AttributeError):
        pass
    return []


def select(args, base, ambiguous, home, previous):
    phase = args.phase
    level = {"check": "low", "plan": "medium", "implement": base, "review": "high"}[phase]
    reasons = [f"{phase} starts at {level}"]
    if args.public_data or ambiguous:
        level = "xhigh"
        if args.public_data:
            reasons.append("public data")
        if ambiguous:
            reasons.append("ambiguous acceptance criteria")
    attempts = [row for row in previous if row["phase"] == phase and row["status"] != "could_not_start"]
    if args.validation == "failed":
        last = attempts[-1]["requested_effort"] if attempts else level
        level = LEVELS[min(len(LEVELS) - 1, max(LEVELS.index(level), LEVELS.index(last)) + 1)]
        reasons.append("failed validation")
    offered = supported(home)
    blocked = None
    if any(row["status"] == "pending" for row in previous):
        blocked = "unresolved execution: reconcile before relaunching"
    elif len(attempts) > MAX_RETRIES:
        blocked = "retry limit reached: reassess scope"
    elif args.validation == "environment":
        blocked = "repair the environment before launching"
    elif level not in offered:
        blocked = f"{MODEL} at {level} unavailable in local catalog; supported: {', '.join(offered) or 'unknown'}"
    return dict(phase=phase, baseline=base, reasons=reasons, validation=args.validation, retry=len(attempts),
                requested_model=MODEL, requested_effort=level, observed_model=None, observed_effort=None,
                blocked=blocked)


def observed(home, thread, read_jsonl):
    """Only turn metadata for the thread returned by this invocation. Never guess from the latest session."""
    if not isinstance(thread, str) or not re.fullmatch(r"[a-f0-9-]{36}", thread):
        return None, None
    try:
        contexts = set()
        for path in (home / "sessions").rglob(f"rollout-*-{thread}.jsonl"):
            for event in read_jsonl(path):
                if not isinstance(event, dict) or event.get("type") != "turn_context":
                    continue
                payload = event.get("payload")
                if not isinstance(payload, dict):
                    continue
                model = payload.get("model")
                effort = payload.get("effort") or payload.get("reasoning_effort")
                contexts.add((model if isinstance(model, str) and re.fullmatch(r"[\w.-]{1,80}", model) else None,
                              effort if effort in (*LEVELS, "minimal", "none", "max", "ultra", "persistent") else None))
        if len(contexts) == 1:
            return contexts.pop()
    except OSError:
        pass
    return None, None


def codex_executable() -> str:
    if os.name == "nt":
        # Older shutil.which versions implicitly search the checkout first. npm installs both an
        # extensionless shell script and a .cmd shim. Only use Windows launchers on the user's PATH.
        for directory in os.get_exec_path():
            folder = Path(directory.strip('"'))
            if not folder.is_absolute():
                continue
            for name in ("codex.exe", "codex.cmd", "codex.bat"):
                path = folder / name
                if path.is_file():
                    # Windows may run a batch file through cmd even with shell=False.
                    if path.suffix != ".exe" and re.search(r"[&|<>^%!]", str(path)):
                        raise RuntimeError("use a Codex launcher path without cmd metacharacters")
                    return str(path)
    else:
        path = shutil.which("codex")
        if path:
            return path
    raise RuntimeError("Codex CLI not found: check the installation and PATH")


def failure_hint(message: str) -> str:
    """Return only fixed guidance. Diagnostics can include prompts, local paths and credentials."""
    text = message.lower()
    if any(key in text for key in ("401", "unauthorized", "login", "log in", "authenticat", "expired token", "api key")):
        return "check your Codex login and credentials"
    if any(key in text for key in ("403", "forbidden", "denied", "permission", "access", "not authorized")):
        return "check your account and model access permissions"
    if "config" in text or "settings" in text:
        return "check your Codex configuration and model settings"
    return ""


def record_result(row, output, home, read_jsonl, api_cost, stderr=""):
    threads, usages = [], []
    hint = ""
    messages = []
    unresolved_error = False
    for line in output.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        if event.get("type") == "thread.started":
            threads.append(event.get("thread_id"))
        if event.get("type") == "turn.completed":
            usages.append(event.get("usage"))
            unresolved_error = False
        if event.get("type") in ("error", "turn.failed"):
            unresolved_error = True
            error = event.get("error") or event.get("message")
            if isinstance(error, dict):
                error = error.get("message")
            if isinstance(error, str):
                hint = failure_hint(error) or hint
            if event["type"] == "turn.failed":
                row["status"] = "failed"
        item = event.get("item")
        if event.get("type") == "item.completed" and isinstance(item, dict) and item.get("type") == "agent_message":
            messages.append(item.get("text", ""))
    if unresolved_error:
        row["status"] = "failed"
    if row.get("status") == "failed":
        advice = hint or failure_hint(stderr) or "check the Codex installation and account settings"
        print(f"Codex task failed (exit code {row.get('exit_code')}): {advice}", file=sys.stderr)
    else:
        for message in messages:
            print(message, file=sys.stderr)
    if len(threads) != 1:
        return
    model, effort = observed(home, threads[0], read_jsonl)
    row.update(observed_model=model, observed_effort=effort)
    if model and len(usages) == 1 and isinstance(usages[0], dict):
        total, cached, out = (usages[0].get(k) for k in ("input_tokens", "cached_input_tokens", "output_tokens"))
        if all(type(n) is int and n >= 0 for n in (total, cached, out)) and total >= cached:
            tokens = dict(input_tokens=total - cached, cache_read_input_tokens=cached, output_tokens=out)
            row["estimated_usd"] = api_cost(model, tokens)


def launch(run, row, home, read_jsonl, api_cost):
    if row["blocked"]:
        raise RuntimeError(row["blocked"])
    if sys.stdin.isatty():
        raise RuntimeError("pipe an explicit task prompt on stdin")
    prompt = sys.stdin.read()
    if not prompt.strip():
        raise RuntimeError("pipe an explicit task prompt on stdin")
    argv = [codex_executable(), "exec", "--json", "--model", MODEL, "-c",
            f'model_reasoning_effort="{row["requested_effort"]}"', "-"]
    row.update(status="pending", elapsed_s=None, estimated_usd=None, exit_code=None)
    run.state.setdefault("astra_executions", []).append(row)
    run.commit()  # Reserve this revision before the external effect. A competing writer cannot also launch.
    start = time.monotonic()
    try:
        result = execute(argv, input=prompt, capture_output=True, encoding="utf-8", errors="replace")
    except OSError as exc:
        row["status"] = "could_not_start"
        advice = "check the Codex installation"
        if isinstance(exc, FileNotFoundError):
            advice += " and PATH"
        elif isinstance(exc, PermissionError):
            advice += " and executable permissions"
        print(f"Could not start Codex: {advice}", file=sys.stderr)
    else:
        row.update(exit_code=result.returncode, status="succeeded" if result.returncode == 0 else "failed")
        record_result(row, result.stdout, home, read_jsonl, api_cost, result.stderr)
    row["elapsed_s"] = round(time.monotonic() - start, 3)
    run.commit()
    print(json.dumps(dict(row, revision=run.revision)))
    return 0 if row["status"] == "succeeded" else 1
