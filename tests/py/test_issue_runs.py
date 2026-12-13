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
