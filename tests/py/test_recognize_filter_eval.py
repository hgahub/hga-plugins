"""Offline checks for trial 3, with synthetic bytes and recorded path arithmetic."""
import hashlib
import json
from pathlib import Path

import pytest

from conftest import load

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def evaluation(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    return load("recognize_filter_eval", str(ROOT / "scripts/recognize_filter_eval.py"))


def test_trial_three_arithmetic_and_time_gates(evaluation):
    from recognize_rank import Ranking
    cases, labels = evaluation.inputs()
    assert len(cases) == len({case["commit"] for case in cases}) == 12
    assert len(labels) == 42 and sum(label["useful"] for label in labels.values()) == 10
    saved = json.loads((evaluation.TRIAL / "result.json").read_text(encoding="utf-8"))
    results = {arm: {} for arm in evaluation.ARMS}
    for case in cases:
        repo = case["repo"]
        row = saved["trace"][repo]
        results["A"][repo] = evaluation.pilot.suggest(case, [])
        for arm in ("C", "D"):
            paths = tuple(row["paths"][arm])
            assert len(paths) == len(set(paths)) <= 3
            assert set(paths) <= case["files"].keys()
            new = set(paths).difference(case["baseline"])
            reasons = row["reasons"] if arm == "D" else {}
            if arm == "D":
                assert set(reasons) == set(paths) and "baseline" not in reasons.values()
            results[arm][repo] = Ranking(paths, "latency-benchmark" if new else "no-match", reasons)
    times = saved["timing"]["ms_per_family"]
    result = evaluation.report(cases, labels, results, times)
    assert json.loads(json.dumps(result)) == saved
    assert result["metrics"]["D"]["useful_per_returned"] == [5, 5]
    assert result["metrics"]["C"]["false_leads"] == [12, 17]
    assert result["local_progress"] and result["api_decision"] == "GO"
    tie = evaluation.report(cases, labels, results, dict(times, D=times["C"]))
    assert not tie["local_progress"] and tie["api_decision"] == "NO-GO"
    slow = evaluation.report(cases, labels, results, dict(A=0.1, C=2.1, D=1.2))
    assert slow["local_progress"] and slow["api_decision"] == "NO-GO"


def test_reuse_verified_bytes_only_within_one_batch(evaluation, monkeypatch, tmp_path):
    raw = b"class Reader(HttpUser):\n @task\n def run(self): self.client.get('/')"
    sha = hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()
    (tmp_path / sha).write_bytes(raw)
    case = dict(repo="fixture", files={"locust.py": sha}, baseline=[],
                original=dict(check_id=evaluation.pilot.CHECK, status="failed"))
    labels = {sha: dict(lines=[1, 3], useful=True)}
    calls = []
    read = evaluation.pilot.read_blob

    def counted(directory, oid):
        calls.append(oid)
        return read(directory, oid)

    monkeypatch.setattr(evaluation.pilot, "read_blob", counted)
    run = evaluation.trial.batch
    assert run([case], labels, tmp_path, "D")["fixture"].paths == ("locust.py",)
    assert calls == [sha]
    labels[sha]["lines"] = [1, 4]
    with pytest.raises(evaluation.PilotError, match="line range"):
        run([case], labels, tmp_path, "D")
    (tmp_path / sha).write_bytes(b"changed")
    with pytest.raises(evaluation.PilotError, match="digest"):
        run([case], labels, tmp_path, "D")


def test_empty_negative_requires_real_empty_blob(evaluation, tmp_path):
    empty = hashlib.sha1(b"blob 0\0").hexdigest()
    (tmp_path / empty).write_bytes(b"")
    evaluation.pilot.verify(tmp_path, empty, [])
    with pytest.raises(evaluation.PilotError, match="line range"):
        evaluation.pilot.verify_lines(b"nonempty", empty, [])
    with pytest.raises(evaluation.PilotError, match="positive"):
        evaluation.trial.measure([], {empty: dict(useful=True, lines=[])}, tmp_path, evaluation.ARMS)
