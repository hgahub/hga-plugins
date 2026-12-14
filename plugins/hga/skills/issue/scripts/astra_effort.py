"""Per-task Astra selection and opt-in Codex execution. Never edit the user's configuration."""

from __future__ import annotations

import json
import re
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
    attempts = [row for row in previous if row["phase"] == phase]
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


def record_result(row, output, home, read_jsonl, api_cost):
    threads, usages = [], []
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
        item = event.get("item")
        if event.get("type") == "item.completed" and isinstance(item, dict) and item.get("type") == "agent_message":
            print(item.get("text", ""), file=sys.stderr)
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
    argv = ["codex", "exec", "--json", "--model", MODEL, "-c",
            f'model_reasoning_effort="{row["requested_effort"]}"', "-"]
    row.update(status="pending", elapsed_s=None, estimated_usd=None, exit_code=None)
    run.state.setdefault("astra_executions", []).append(row)
    run.commit()  # Reserve this revision before the external effect. A competing writer cannot also launch.
    start = time.monotonic()
    try:
        result = execute(argv, input=prompt, capture_output=True, encoding="utf-8", errors="replace")
    except OSError:
        row["status"] = "could_not_start"
    else:
        row.update(exit_code=result.returncode, status="succeeded" if result.returncode == 0 else "failed")
        record_result(row, result.stdout, home, read_jsonl, api_cost)
    row["elapsed_s"] = round(time.monotonic() - start, 3)
    run.commit()
    print(json.dumps(dict(row, revision=run.revision)))
    return 0 if row["exit_code"] == 0 else 1
