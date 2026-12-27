"""The same CLI works with an empty state directory and no pane or session."""
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest

from conftest import SCRIPTS

SCRIPT = SCRIPTS / "issue/scripts/hga_issue.py"
ISSUE = ["acme/tool.box", "17"]


@pytest.fixture
def portable(hga, monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("HGA_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    monkeypatch.setattr(hga, "ISSUE_DIR", tmp_path / "legacy")
    (tmp_path / "kb").mkdir()

    def call(command, *args, run=None, rev=None, code=0):
        options = ["--run", run] if run else []
        if rev is not None:
            options.extend(["--rev", str(rev)])
        capsys.readouterr()
        result = hga.main([command, *ISSUE, *options, *args])
        output = capsys.readouterr()
        assert result == code, output
        return output.out.strip() if not code else output.err + output.out

    return call


def test_restart_isolation_and_history(portable, tmp_path):
    def cli(*args):
        return json.loads(subprocess.check_output([sys.executable, str(SCRIPT), *args], cwd=tmp_path))

    run = cli("run-start", *ISSUE)["run"]
    second = cli("run-start", *ISSUE)["run"]
    cli("step", *ISSUE, "--run", run, "--rev", "1", "--step", "0", "--state", "done", "--evidence", "read")
    current = cli("run-show", "Acme/Tool.Box", "17", "--run", run)
    assert current["state"]["steps"][0]["state"] == "done"
    assert current["revision"] == 2
    assert "evidence" not in cli("run-show", *ISSUE, "--run", run, "--projection")
    assert cli("run-show", *ISSUE, "--run", run, "--rev", "1")["state"]["steps"][0]["state"] == "in_progress"
    assert cli("run-show", *ISSUE, "--run", second)["revision"] == 1
    assert {r["run"] for r in cli("run-list", *ISSUE)} == {run, second}
    assert cli("run-list", "acme/tool-box", "17") == []
    assert cli("run-list", ISSUE[0], "18") == []
    assert "stale revision" in portable("step", "--step", "0", "--state", "in_progress", run=run, rev=1, code=4)
    assert not (tmp_path / "legacy").exists()


def test_late_agent_choice_replaces_inapplicable_decisions(portable):
    run = json.loads(portable("run-start"))["run"]
    portable("step", "--step", "4", "--state", "not_applicable", "--evidence", "Risk: low", run=run, rev=1)
    choice = "Agent chose a collapsed source list"
    portable("step", "--step", "4", "--state", "done", "--evidence", choice, run=run, rev=2)
    step = json.loads(portable("run-show", run=run))["state"]["steps"][4]
    assert step["state"] == "done" and step["evidence"] == choice


def test_concurrent_writers_commit_exactly_one_successor(portable):
    from issue_state import Run
    run = json.loads(portable("run-start"))["run"]
    copies = [Run.read(ISSUE[0], 17, run) for _ in range(2)]

    def write(i):
        record = copies[i]
        record.state["verb"] = str(i)
        record.evidence["gates"].append({"writer": i})
        try:
            record.commit()
            return i
        except RuntimeError as err:
            assert "concurrent update" in str(err)
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        winners = [i for i in pool.map(write, [0, 1]) if i is not None]
    assert len(winners) == 1
    saved = json.loads(portable("run-show", run=run))
    assert saved["revision"] == 2
    assert saved["state"]["verb"] == str(winners[0])
    assert saved["evidence"]["gates"] == [{"writer": winners[0]}]


def test_gate_rejects_stale_steps_and_changed_checkout(portable, tmp_path, hga):
    wt = tmp_path / "repo"
    wt.mkdir()
    def git(*args):
        subprocess.run(["git", "-C", str(wt), *args], check=True, capture_output=True)
    git("init")
    git("-c", "user.name=Test", "-c", "user.email=t@example.org", "commit", "-m", "root", "--allow-empty")
    run = json.loads(portable("run-start"))["run"]
    other = json.loads(portable("run-start"))["run"]
    gate = ["--worktree", str(wt), "--", sys.executable, "-c", "pass"]
    step = ["--step", "5", "--state", "done", "--evidence", "tested"]
    verify = ["--step", "5", "--worktree", str(wt)]
    portable("gate", *gate, run=run, rev=1)
    portable("evidence", *verify, run=other, rev=1, code=1)
    portable("step", *step, run=other, rev=2, code=4)
    portable("evidence", *verify, run=run, rev=2)
    (wt / "changed").write_text("new")
    assert "checkout changed" in portable("step", *step, run=run, rev=3, code=4)
    (wt / "changed").unlink()
    portable("step", *step, run=run, rev=3)
    portable("step", "--step", "5", "--state", "in_progress", run=run, rev=4)
    portable("step", *step, run=run, rev=5, code=4)
    portable("evidence", *verify, run=run, rev=5, code=1)
    portable("gate", *gate, run=run, rev=6)
    portable("evidence", *verify, run=run, rev=7)
    portable("gate", *gate[:-1], "raise SystemExit(1)", run=run, rev=8, code=1)
    portable("step", *step, run=run, rev=9, code=4)
    assert not hga.evidence_file(ISSUE[0], 17).exists()


def test_no_fallback_to_pane_and_no_early_completion(portable, hga, tmp_path):
    run = json.loads(portable("run-start"))["run"]
    hga.save_evidence(ISSUE[0], 17, {"schema": 1, "steps": {"7": {"ok": True}}})
    for n, state, evidence in [(0, "done", ""), (7, "done", "passed"), (8, "not_applicable", "low"),
                               (11, "skipped", ""), (12, "done", "early")]:
        portable("step", "--step", str(n), "--state", state, "--evidence", evidence, run=run, rev=1, code=4)
    portable("gate", "--worktree", str(tmp_path), "--", "unused", run=run, code=4)
    portable("evidence", "--step", "9", rev=1, code=4)
    portable("run-show", run="0"*32, code=4)
    for n in range(12):
        portable("step", "--step", str(n), "--state", "skipped", "--evidence", "excluded for test",
                 run=run, rev=n+1)
    result = portable("step", "--step", "12", "--state", "done", "--evidence", "sent", run=run, rev=13)
    assert json.loads(result)["closure"] == "completed_with_exceptions"
    portable("step", "--step", "3", "--state", "in_progress", run=run, rev=14)
    assert json.loads(portable("run-show", run=run))["closure"] is None


def test_run_specific_metrics_even_when_start_times_collide(portable, monkeypatch, tmp_path):
    monkeypatch.setattr("time.time_ns", lambda: 1700000000000000000)
    for verb in ["fix", "verify"]:
        run = json.loads(portable("run-start", "--verb", verb))["run"]
        path = portable("metrics-start", run=run, rev=1)
        assert portable("metrics-record", run=run, rev=1) == path
        assert run in path
    rows = [json.loads(p.read_text()) for p in (tmp_path / "kb/metrics").rglob("*.json")]
    assert {r["verb"] for r in rows} == {"fix", "verify"}
    assert all(r["tokens"] is None and not r["finished"] for r in rows)


def test_portable_review_uses_only_this_run(portable, monkeypatch, hga, tmp_path):
    head = "b" * 40
    monkeypatch.setattr(hga, "pr_view", lambda *_: {"state": "OPEN", "headRefOid": head})
    monkeypatch.setattr(hga, "issue_criteria", lambda *_: {"C1": "works"})
    run = json.loads(portable("run-start"))["run"]
    header = hga.review_header("acme/tool.box#17", 11, head, {"C1": "works"})
    answer = tmp_path / "answer"
    answer.write_text(header + "\nC1 · met · test passed\nVERDICT: DONE", encoding="utf-8")
    portable("done-review", "--pr", "11", "--head", head, "--file", str(answer), run=run, rev=1)
    assert json.loads(portable("run-show", run=run))["evidence"]["done_review"]["verdict"] == "DONE"
    from pathlib import Path
    rec = json.loads(Path(portable("metrics-record", run=run, rev=2)).read_text())
    assert rec["first_pass_accepted"] is True and rec["verified"] is None
    assert "test passed" not in json.dumps(rec)
    assert not hga.evidence_file(ISSUE[0], 17).exists()


@pytest.mark.parametrize("draft", [False, None, "true", True])
def test_portable_pr_requires_confirmed_draft(portable, hga, monkeypatch, tmp_path, draft):
    from issue_state import Run
    run = json.loads(portable("run-start"))["run"]
    head = "b" * 40
    view = {"state": "OPEN", "headRefOid": head, "baseRefName": "main",
            "closingIssuesReferences": [{"number": 17}]}
    if draft is not None:
        view["isDraft"] = draft

    def gh(*args):
        return json.dumps({key: view[key] for key in args[-1].split(",") if key in view})

    monkeypatch.setattr(hga, "gh", gh)
    monkeypatch.setattr(hga, "git", lambda *_: head)
    monkeypatch.setattr(hga, "default_branch", lambda *_: "main")
    step = ["--step", "7", "--state", "done", "--evidence", "PR #11"]
    result = portable("evidence", "--step", "7", "--pr", "11", "--worktree", str(tmp_path),
                      run=run, rev=1, code=0 if draft is True else 1)
    if draft is not True:
        assert "pr_draft" in result
        portable("step", *step, run=run, rev=2, code=4)
        return

    # A passing record from before the draft check cannot complete a pending handoff.
    old = Run.read(ISSUE[0], 17, run)
    entry = old.evidence["steps"]["7"]
    entry["facts"] = [f for f in entry["facts"] if f["name"] != "pr_draft"]
    entry["digest"] = hga.evidence_digest(old.evidence["issue"], 7, entry)
    with pytest.raises(RuntimeError, match="draft"):
        hga.verify_step(old, 7)
    portable("step", *step, run=run, rev=2)


@pytest.fixture
def astra(portable, hga, tmp_path, monkeypatch):
    home = tmp_path / "codex"
    home.mkdir()
    monkeypatch.setenv("CODEX_HOME", str(home))
    (home / "models_cache.json").write_text(json.dumps({"models": [{
        "slug": "gpt-6.3-astra", "supported_reasoning_levels": [
            {"effort": level} for level in ("low", "medium", "high", "xhigh", "max", "ultra")]}]}))
    issue = {"body": "## Acceptance criteria\n1. Test it\n## Delivery\nsize L · suggested GPT-6.3 Astra effort high."}
    monkeypatch.setattr(hga, "rest_issue_row", lambda *_: issue)
    return issue, home


def test_astra_board_baseline_and_dry_run(astra, portable, hga, monkeypatch):
    def board(query, **params):
        assert params["field"] == "Astra" and params["num"] == 17
        return {"repository": {"issue": {"projectItems": {"nodes": [
            {"project": {"title": name}, "fieldValueByName": {"name": value}}
            for name, value in (("other", "xhigh"), ("pilot", "medium"))]}}}}
    monkeypatch.setattr(hga, "gql", board)
    plan = json.loads(portable("astra", "--project", "pilot", "--dry-run"))
    assert plan["baseline"] == plan["requested_effort"] == "medium"
    assert plan["dry_run"] and plan["observed_model"] is None and plan["observed_effort"] is None
    assert json.loads(portable("run-list")) == []


@pytest.mark.parametrize("args,expected", [
    ([], "high"), (["--phase", "check"], "low"), (["--phase", "plan"], "medium"),
    (["--public-data"], "xhigh"), (["--ambiguous"], "xhigh"), (["--validation", "failed"], "xhigh"),
])
def test_astra_phase_and_risk(astra, portable, args, expected):
    plan = json.loads(portable("astra", *args))
    assert plan["requested_effort"] == expected
    assert plan["requested_model"] == "gpt-6.3-astra" and plan["reasons"]


def test_astra_missing_criteria_and_invalid_baseline(astra, portable):
    issue, _ = astra
    issue["body"] = "## Delivery\nAstra effort low"
    assert json.loads(portable("astra"))["requested_effort"] == "xhigh"
    issue["body"] = "## Delivery\nAstra effort ultra"
    assert "baseline" in portable("astra", code=4)
    issue["body"] = "## Delivery\nsize M"
    assert "baseline" in portable("astra", code=4)


@pytest.mark.parametrize("models", [[], [{"slug": "gpt-6.3-astra", "supported_reasoning_levels": [{"effort": "low"}]}]])
def test_astra_unsupported_never_launches(astra, portable, models):
    _, home = astra
    (home / "models_cache.json").write_text(json.dumps({"models": models}))
    run = json.loads(portable("run-start"))["run"]
    assert "unavailable" in portable("astra", "--launch", "--host-opt-in", run=run, rev=1, code=4)
    assert json.loads(portable("run-show", run=run))["revision"] == 1


def test_astra_explicit_consent(astra, portable):
    run = json.loads(portable("run-start"))["run"]
    assert "host-opt-in" in portable("astra", "--launch", run=run, rev=1, code=4)
    assert "--run" in portable("astra", "--launch", "--host-opt-in", code=4)
    assert json.loads(portable("astra", "--host-opt-in", run=run, rev=1))["dry_run"]
    assert json.loads(portable("run-show", run=run))["revision"] == 1


def test_astra_launch_retry_limit_and_legacy_metrics(astra, portable, hga, monkeypatch):
    import io
    from pathlib import Path
    import astra_effort
    _, home = astra
    run = json.loads(portable("run-start"))["run"]
    launches = []
    thread = "12345678-1234-1234-1234-123456789abc"
    events = [{"type": "thread.started", "thread_id": thread}]
    def execute(argv, **kwargs):
        launches.append(argv)
        assert kwargs["input"] == "private prompt"
        return subprocess.CompletedProcess(argv, 0, json.dumps(events[0]) + "\n", "")

    monkeypatch.setattr(astra_effort, "codex_executable", lambda: sys.executable)
    monkeypatch.setattr(astra_effort, "execute", execute)
    args = ["astra", "--launch", "--host-opt-in"]
    for attempt in range(3):
        monkeypatch.setattr(sys, "stdin", io.StringIO("private prompt"))
        if attempt == 1:
            (home / "sessions").mkdir()
            context = {"type": "turn_context", "payload": {"model": "actual-model", "effort": "medium"}}
            (home / "sessions" / f"rollout-date-{thread}.jsonl").write_text(json.dumps(context))
            args.extend(["--validation", "failed"])
        result = json.loads(portable(*args, run=run, rev=1 + 2 * attempt))
        assert result["revision"] == 3 + 2 * attempt
        assert result["retry"] == attempt
    assert "retry limit" in portable(*args, run=run, rev=7, code=4)
    assert "stale revision" in portable(*args, run=run, rev=1, code=4)
    assert len(launches) == 3 and 'model_reasoning_effort="xhigh"' in launches[1]
    assert "gpt-6.3-astra" in launches[0] and not (home / "config.toml").exists()
    path = portable("metrics-record", "--effort", "low", "--size", "large", run=run, rev=7)
    rec = json.loads(Path(path).read_text())
    assert rec["schema"] == 1 and rec["effort"] == "low" and rec["size"] == "large"
    first, second, _ = rec["astra_executions"]
    assert first["observed_effort"] is None and first["observed_model"] is None
    assert second["requested_effort"] == "xhigh" and second["observed_effort"] == "medium"
    assert second["observed_model"] == "actual-model" and second["exit_code"] == 0
    assert "private prompt" not in portable("run-show", run=run)
    assert "private prompt" not in json.dumps(rec)
    legacy = {key: value for key, value in rec.items() if key != "astra_executions"}
    assert hga.metrics_rows(rec, "test", False, set()) == hga.metrics_rows(legacy, "test", False, set())


def test_astra_environment_and_explicit_gate_failure(astra, portable):
    run = json.loads(portable("run-start"))["run"]
    assert "environment" in portable("astra", "--validation", "environment", "--launch",
                                     "--host-opt-in", run=run, rev=1, code=4)
    assert json.loads(portable("astra", "--phase", "check", "--validation", "failed"))["requested_effort"] == "medium"


@pytest.mark.parametrize("exit_code", [None, 1])
def test_astra_failed_launch_keeps_unknowns(astra, portable, monkeypatch, exit_code):
    import io
    import astra_effort
    run = json.loads(portable("run-start"))["run"]

    def fail(argv, **kwargs):
        if exit_code is None:
            raise FileNotFoundError("missing executable")
        return subprocess.CompletedProcess(argv, exit_code, "invalid telemetry\n", "sensitive error")

    monkeypatch.setattr(astra_effort, "codex_executable", lambda: sys.executable)
    monkeypatch.setattr(astra_effort, "execute", fail)
    monkeypatch.setattr(sys, "stdin", io.StringIO("private instruction"))
    portable("astra", "--launch", "--host-opt-in", run=run, rev=1, code=1)
    raw = portable("run-show", run=run)
    assert "private instruction" not in raw and "sensitive error" not in raw
    row, = json.loads(raw)["state"]["astra_executions"]
    assert row["exit_code"] == exit_code and row["estimated_usd"] is None
    assert row["observed_model"] is None and row["observed_effort"] is None
    assert row["status"] == ("failed" if exit_code else "could_not_start")
    assert json.loads(portable("astra", run=run, rev=3))["retry"] == (0 if exit_code is None else 1)


def test_astra_pending_reservation_and_missing_catalog(astra, portable):
    from issue_state import Run
    _, home = astra
    run = json.loads(portable("run-start"))["run"]
    (home / "models_cache.json").unlink()
    plan = json.loads(portable("astra", run=run, rev=1))
    assert "unavailable" in plan["blocked"]
    pending = Run.read(ISSUE[0], 17, run)
    pending.state["astra_executions"] = [{"phase": "implement", "status": "pending"}]
    pending.commit()
    assert "unresolved" in portable("astra", "--launch", "--host-opt-in", run=run, rev=2, code=4)


def test_astra_cost_uses_observed_model_and_matching_thread_only(astra, portable, hga):
    import astra_effort
    _, home = astra
    sessions = home / "sessions"
    sessions.mkdir()
    thread = "12345678-1234-1234-1234-123456789abc"
    event = {"type": "turn_context", "payload": {"model": "reported", "effort": "high"}}
    (sessions / f"rollout-date-{thread}.jsonl").write_text(json.dumps(event))
    (sessions / "rollout-unrelated.jsonl").write_text(json.dumps(dict(event, payload={"model": "other"})))
    output = "\n".join(map(json.dumps, [
        {"type": "thread.started", "thread_id": thread},
        {"type": "turn.completed", "usage": {"input_tokens": 12, "cached_input_tokens": 3, "output_tokens": 4}},
    ]))

    def cost(model, tok):
        assert model == "reported"
        assert tok == {"input_tokens": 9, "cache_read_input_tokens": 3, "output_tokens": 4}
        return 0.0001

    row = {}
    astra_effort.record_result(row, output, home, hga.read_jsonl, cost)
    assert row == {"observed_model": "reported", "observed_effort": "high", "estimated_usd": 0.0001}


@pytest.mark.skipif(sys.platform != "win32", reason="real Windows npm-style launcher")
def test_astra_windows_cmd_only(astra, portable, tmp_path, monkeypatch):
    import io

    folder = tmp_path / "npm bin"
    folder.mkdir()
    # Mimic npm's forwarding of all arguments. No installed Codex or inference needed.
    (folder / "codex.cmd").write_text('@echo off\n@"%HGA_TEST_PYTHON%" "%~dp0check.py" %*\n')
    (folder / "check.py").write_text(
        "import sys\n"
        "assert sys.argv[1:] == ['exec', '--json', '--model', 'gpt-6.3-astra', '-c', "
        "'model_reasoning_effort=\"high\"', '-']\n"
        "assert sys.stdin.read() == 'private & <input> %PATH% | (test)'\n")
    monkeypatch.setenv("HGA_TEST_PYTHON", sys.executable)
    monkeypatch.setenv("PATH", str(folder))
    monkeypatch.setattr(sys, "stdin", io.StringIO("private & <input> %PATH% | (test)"))
    run = json.loads(portable("run-start"))["run"]
    result = json.loads(portable("astra", "--launch", "--host-opt-in", run=run, rev=1))
    assert result["status"] == "succeeded" and result["exit_code"] == 0


def test_astra_missing_cli_does_not_spend_attempt(astra, portable, tmp_path, monkeypatch):
    import io
    import astra_effort

    run = json.loads(portable("run-start"))["run"]
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setattr(sys, "stdin", io.StringIO("private"))
    monkeypatch.setattr(astra_effort, "execute", lambda *a, **k: pytest.fail("launched without Codex"))
    assert "PATH" in portable("astra", "--launch", "--host-opt-in", run=run, rev=1, code=4)
    assert json.loads(portable("run-show", run=run))["revision"] == 1


@pytest.mark.parametrize("failure,expected", [
    (PermissionError("private path"), "permission"),
    (FileNotFoundError("private path"), "PATH"),
    (OSError("private path"), "installation"),
    (("", "401 Unauthorized: private token"), "login"),
    (("", "error loading config.toml: private path"), "configuration"),
    (('{"type":"error","message":"403 forbidden private value"}', ""), "access"),
    (('{"type":"turn.failed","error":{"message":"login expired private"}}', "generic"), "login"),
    (("unparsed private output", "private diagnostic"), "exit code 1"),
])
def test_astra_safe_failure_hint(astra, portable, monkeypatch, failure, expected):
    import io
    from pathlib import Path
    import astra_effort

    def fail(argv, **kwargs):
        if isinstance(failure, OSError):
            raise failure
        output, error = failure
        return subprocess.CompletedProcess(argv, 1, output, error)

    monkeypatch.setattr(astra_effort, "codex_executable", lambda: sys.executable)
    monkeypatch.setattr(astra_effort, "execute", fail)
    monkeypatch.setattr(sys, "stdin", io.StringIO("private prompt"))
    run = json.loads(portable("run-start"))["run"]
    output = portable("astra", "--launch", "--host-opt-in", run=run, rev=1, code=1)
    assert expected in output
    assert "private" not in output
    assert "private" not in portable("run-show", run=run)
    assert "private" not in Path(portable("metrics-record", run=run, rev=3)).read_text()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows launcher selection")
def test_astra_windows_launcher_safety(astra, tmp_path, monkeypatch):
    import astra_effort

    folder = tmp_path / "unsafe&path"
    folder.mkdir()
    monkeypatch.setenv("PATH", str(folder))
    (folder / "codex.cmd").touch()
    with pytest.raises(RuntimeError, match="metacharacters"):
        astra_effort.codex_executable()
    (folder / "codex.exe").touch()
    assert astra_effort.codex_executable() == str(folder / "codex.exe")


def test_astra_terminal_error_overrides_zero_exit(astra, portable, monkeypatch):
    import io
    import astra_effort

    events = [
        {"type": "item.completed", "item": {"type": "agent_message", "text": "private partial output"}},
        {"type": "turn.failed", "error": {"message": "invalid configuration: private data"}},
    ]
    result = subprocess.CompletedProcess([], 0, "\n".join(map(json.dumps, events)), "")
    monkeypatch.setattr(astra_effort, "codex_executable", lambda: sys.executable)
    monkeypatch.setattr(astra_effort, "execute", lambda *a, **k: result)
    monkeypatch.setattr(sys, "stdin", io.StringIO("private prompt"))
    run = json.loads(portable("run-start"))["run"]
    output = portable("astra", "--launch", "--host-opt-in", run=run, rev=1, code=1)
    assert "configuration" in output and "private" not in output
    row, = json.loads(portable("run-show", run=run))["state"]["astra_executions"]
    assert row["exit_code"] == 0 and row["status"] == "failed"
