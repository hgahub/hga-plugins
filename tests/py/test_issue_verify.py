"""Claude's existing done-review writer and Codex's read-only verification of the same sample PR."""
import json

import pytest

from conftest import SCRIPTS

HEAD = "a" * 40


@pytest.fixture
def sample(hga, monkeypatch, tmp_path, capsys):
    monkeypatch.syspath_prepend(str(SCRIPTS / "issue/scripts"))
    monkeypatch.setenv("HGA_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setattr(hga, "ISSUE_DIR", tmp_path / "claude")
    view = {"number": 11, "state": "OPEN", "headRefOid": HEAD, "baseRefName": "main",
            "closingIssuesReferences": [{"number": 17}]}
    criteria = {"C1": "Export a report", "C2": "Remove personal data"}
    checks = [hga.fact("ci_finished", True, "12 checks passed")]
    monkeypatch.setattr(hga, "pr_view", lambda *_: dict(view))
    monkeypatch.setattr(hga, "default_branch", lambda _: "main")
    monkeypatch.setattr(hga, "issue_criteria", lambda *_: dict(criteria))
    monkeypatch.setattr(hga, "ci_facts", lambda repo, head: list(checks))

    def cli(*args, code=0):
        capsys.readouterr()
        status = hga.main([args[0], "acme/tool", "17", *args[1:]])
        result = capsys.readouterr()
        assert status == code, result
        return result.err if code == 4 else result.out

    def review(status, *source):
        args = ["done-review", "--pr", "11", "--head", view["headRefOid"], *source]
        header = cli(*args, "--prepare").splitlines()[:2]
        answer = tmp_path / "answer.txt"
        verdict = "DONE" if status == "met" else "NOT DONE"
        answer.write_text("\n".join([*header, "C1 · met · test_export passed",
                                     f"C2 · {status} · private sample.csv:2", "VERDICT: " + verdict]),
                          encoding="utf-8")
        cli(*args, "--file", str(answer), code=int(status != "met"))

    def verify(*args, code=0):
        output = cli("verify", "--pr", "11", *args, code=code)
        return output if code == 4 else json.loads(output)

    return cli, review, verify, view, criteria, checks


def test_claude_to_codex_green_ci_cannot_cover_gap(sample, tmp_path, hga, monkeypatch):
    cli, review, verify, _, _, _ = sample
    review("gap")
    original = hga.evidence_file("acme/tool", 17).read_bytes()
    target = tmp_path / "handover.json"
    report = verify("--claude", "--export", str(target), code=1)
    assert report["criteria"]["C1"] == {"text": "Export a report", "status": "met",
                                       "evidence": "test_export passed"}
    assert report["criteria"]["C2"]["status"] == "gap"
    assert report["unresolved"] == ["C2"] and not report["verified"]
    assert hga.evidence_file("acme/tool", 17).read_bytes() == original
    raw = target.read_text(encoding="utf-8")
    handover = json.loads(raw)
    assert set(handover) == {"schema", "issue", "pr", "head", "scope", "decisions", "unresolved", "next_action"}
    assert handover["decisions"] == {"C1": "met", "C2": "gap"}
    assert handover["unresolved"] == ["C2"] and "C2" in handover["next_action"]
    assert not any(value in raw for value in ("private", "test_export", "personal data", str(tmp_path)))
    monkeypatch.setattr(hga, "ISSUE_DIR", tmp_path / "empty")
    run = json.loads(cli("run-start", "--verb", "verify"))["run"]
    options = ["--run", run, "--rev", "1"]
    resumed = verify("--resume", str(target), *options, code=1)
    assert resumed["previous"]["decisions"]["C2"] == "gap"
    assert resumed["criteria"]["C1"]["status"] == "not checked"
    assert json.loads(cli("run-show", "--run", run))["revision"] == 1
    review("gap", *options)
    report = verify("--resume", str(target), "--run", run, "--rev", "2", code=1)
    assert report["unresolved"] == ["C2"]


def test_portable_verification_is_read_only_and_rechecks_ci(sample, tmp_path):
    cli, review, verify, _, _, checks = sample
    run = json.loads(cli("run-start"))["run"]
    review("met", "--run", run, "--rev", "1")
    opts = ["--run", run, "--rev", "2"]
    before = cli("run-show", "--run", run)
    target = tmp_path / "handover.json"
    result = verify(*opts, "--export", str(target))
    assert result["verified"] and result["head"] == HEAD and not result["unresolved"]
    assert result["criteria"]["C2"]["evidence"] == "private sample.csv:2"
    assert "stale revision" in verify("--run", run, "--rev", "1", code=4)
    assert verify("--resume", str(target), *opts)["verified"]
    checks[0]["ok"] = False
    assert "ci_finished" in verify("--resume", str(target), *opts, code=1)["unresolved"]
    assert cli("run-show", "--run", run) == before


@pytest.mark.parametrize("change", ["head", "criteria"])
def test_resume_discards_stale_evidence(sample, tmp_path, change):
    _, review, verify, view, criteria, _ = sample
    review("met")
    target = tmp_path / "handover.json"
    verify("--claude", "--export", str(target))
    if change == "head":
        view["headRefOid"] = "b" * 40
    else:
        criteria["C2"] = "A replacement requirement"
    current = verify("--claude", "--resume", str(target), code=1)
    assert current["previous"]["stale"] and current["previous"]["decisions"] == {}
    assert current["criteria"]["C2"]["text"] == criteria["C2"]
    assert all(row["evidence"] is None for row in current["criteria"].values())
    assert current["unresolved"] == ["C1", "C2"]


@pytest.mark.parametrize("status", ["not checked", "deferred", "gap"])
def test_unresolved_including_accepted_exception(sample, status):
    cli, review, verify, *_ = sample
    review(status)
    cli("done-review", "--pr", "11", "--head", HEAD, "--accepted-by-maintainer", "--file", "unused")
    result = verify("--claude", code=1)
    assert result["criteria"]["C2"]["status"] == status
    assert result["unresolved"] == ["C2"] and result["review"] == "exception"


def test_no_implicit_pane_and_no_imported_pass(sample, tmp_path):
    _, review, verify, *_ = sample
    review("met")
    file = tmp_path / "handover.json"
    verify("--claude", "--export", str(file))
    assert verify(code=1)["review"] == "missing"
    assert not verify("--resume", str(file), code=1)["verified"]
    before = file.read_bytes()
    verify("--claude", "--export", str(file), code=4)
    assert file.read_bytes() == before
    for invalid in ("{", "[]", '{"schema": 1}', json.dumps(dict(json.loads(before), pr=42))):
        file.write_text(invalid, encoding="utf-8")
        assert "handover" in verify("--resume", str(file), code=4)


def test_partial_reference_is_opt_in_and_keeps_deferred_criteria(sample, tmp_path):
    _, review, verify, view, *_ = sample
    view.update(body="Ref #17", closingIssuesReferences=[])
    review("deferred")
    assert "pr_references_issue" in verify("--claude", code=1)["unresolved"]
    file = tmp_path / "partial.json"
    result = verify("--claude", "--partial", "--export", str(file), code=1)
    assert result["unresolved"] == ["C2"] and not result["verified"]
    assert result["criteria"]["C2"]["status"] == "deferred"
    resumed = verify("--claude", "--partial", "--resume", str(file), code=1)
    assert resumed["unresolved"] == ["C2"]
    assert "pr_references_issue" in verify("--claude", "--resume", str(file), code=1)["unresolved"]


@pytest.mark.parametrize("body, refs", [("Ref #170", []), ("Ref #17", [{"number": 17}])])
def test_partial_requires_correct_reference_without_closing_issue(sample, body, refs):
    _, review, verify, view, *_ = sample
    view.update(body=body, closingIssuesReferences=refs)
    review("met")
    assert verify("--claude", "--partial", code=1)["unresolved"] == ["pr_references_issue"]


def test_wrong_pr_and_invalid_review_cannot_verify(sample, hga):
    _, review, verify, view, *_ = sample
    review("met")
    view["closingIssuesReferences"] = [{"number": 81}]
    assert "pr_references_issue" in verify("--claude", code=1)["unresolved"]
    view["closingIssuesReferences"] = [{"number": 17}]
    data = hga.load_evidence("acme/tool", 17)
    del data["done_review"]["decisions"]["C2"]
    hga.save_evidence("acme/tool", 17, data)
    assert verify("--claude", code=1)["review"] == "invalid"


def test_worktree_and_moving_head(sample, hga, monkeypatch, tmp_path):
    _, review, verify, view, *_ = sample
    review("met")
    monkeypatch.setattr(hga, "git", lambda *_: "b" * 40)
    assert "pr_head_matches" in verify("--claude", "--worktree", str(tmp_path), code=1)["unresolved"]
    views = iter([dict(view), dict(view, headRefOid="b" * 40)])
    monkeypatch.setattr(hga, "pr_view", lambda *_: next(views))
    target = tmp_path / "handover.json"
    assert "changed" in verify("--claude", "--export", str(target), code=4)
    assert not target.exists()


def test_resume_cannot_clear_same_head_gap_with_conflicting_run(sample, tmp_path):
    cli, review, verify, *_ = sample
    review("gap")
    file = tmp_path / "handover.json"
    verify("--claude", "--export", str(file), code=1)
    run = json.loads(cli("run-start"))["run"]
    review("met", "--run", run, "--rev", "1")
    second = tmp_path / "second.json"
    opts = ["--run", run, "--rev", "2"]
    resumed = verify(*opts, "--resume", str(file), "--export", str(second), code=1)
    assert "conflict:C2" in resumed["unresolved"]
    assert "conflict:C2" in verify(*opts, "--resume", str(second), code=1)["unresolved"]


def test_new_revision_during_verify_cannot_export(sample, hga, monkeypatch, tmp_path):
    from issue_state import Run
    cli, review, verify, _, _, checks = sample
    run = json.loads(cli("run-start"))["run"]
    review("met", "--run", run, "--rev", "1")

    def concurrent_write(repo, head):
        other = Run.read(repo, 17, run)
        del other.evidence["done_review"]
        other.commit()
        return checks

    monkeypatch.setattr(hga, "ci_facts", concurrent_write)
    file = tmp_path / "stale.json"
    assert "revision" in verify("--run", run, "--rev", "2", "--export", str(file), code=4)
    assert not file.exists()


@pytest.mark.parametrize("failure", ["closed", "invalid_head", "criteria", "network"])
def test_failed_live_reads_do_not_export(sample, hga, monkeypatch, failure, tmp_path):
    _, review, verify, view, *_ = sample
    review("met")
    if failure == "closed":
        view["state"] = "MERGED"
    elif failure == "invalid_head":
        view["headRefOid"] = HEAD[:7]
    elif failure == "criteria":
        monkeypatch.setattr(hga, "issue_criteria", lambda *_: hga.acceptance_criteria("## Missing"))
    else:
        def offline(*args):
            raise RuntimeError("offline")
        monkeypatch.setattr(hga, "ci_facts", offline)
    file = tmp_path / "unavailable.json"
    verify("--claude", "--export", str(file), code=4)
    assert not file.exists()
