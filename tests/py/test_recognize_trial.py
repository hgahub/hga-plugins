"""Recompute the trial arithmetic offline. Full source replay requires pinned blobs."""
import json
from pathlib import Path

import pytest

from conftest import load

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def trial(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    return load("recognize_trial", str(ROOT / "scripts/recognize_trial.py"))


def test_recorded_trial(trial):
    from recognize_rank import Ranking
    cases, labels = trial.inputs()
    assert len(cases) == len({case["commit"] for case in cases}) == 12
    assert len(labels) == 83
    assert not labels[trial.EMBEDDED]["useful"]
    saved = json.loads((trial.TRIAL / "result.json").read_text(encoding="utf-8"))
    arms = {arm: {} for arm in trial.ARMS}
    cards = trial.pilot.library()
    for case in cases:
        repo = case["repo"]
        row = saved["trace"][repo]
        arms["A"][repo] = trial.pilot.suggest(case, [])
        arms["B"][repo] = trial.pilot.suggest(case, cards)
        paths = tuple(row["paths"]["C"])
        assert len(paths) == len(set(paths)) <= 3
        assert set(paths) <= case["files"].keys()
        assert set(row["reasons"]) == set(paths).difference(case["baseline"])
        card = "latency-benchmark" if row["reasons"] else "no-match"
        if card == "no-match":
            assert paths == tuple(case["baseline"])
        arms["C"][repo] = Ranking(paths, card, row["reasons"])
    result = trial.report(cases, labels, arms, saved["timing"]["ms_per_family"])
    assert json.loads(json.dumps(result)) == saved
    assert not labels[trial.EMBEDDED]["useful"]
    for key, useful in (("frozen", 9), ("corrected", 10)):
        assert result[key]["local_progress"] and result[key]["api_decision"] == "NO-GO"
        assert result[key]["metrics"]["C"]["useful_per_returned"] == [useful, 24]
        assert result[key]["no_match"]["C"] == [8, 12]
        assert result[key]["lost_vs"] == {"A": [], "B": []}


def test_local_gate(trial):
    score = trial.pilot.Score
    families = frozenset("abcd")
    b = score(10, 4, 2, families)
    c = score(10, 5, 1, families)
    assert trial.improves(12, 4, 1, b, c, 5)
    for count, positives, unmatched, delta in [(11, 4, 1, 0), (12, 3, 1, 0), (12, 10, 1, 0),
                                                (12, 4, 0, 0), (12, 4, 1, 5.01)]:
        assert not trial.improves(count, positives, unmatched, b, c, delta)
    for worse in (score(0, 0, 6, frozenset()), score(9, 4, 2, families),
                  score(12, 6, 0, families), score(5, 3, 3, families - {"a"}),
                  score(10, 5, 1, frozenset("abce"))):
        assert not trial.improves(12, 5, 1, b, worse, 0)


def test_missing_or_changed_even_if_never_returned(trial, tmp_path):
    cases, labels = trial.inputs()
    sha = next(iter(labels))
    with pytest.raises(trial.PilotError, match="Missing"):
        trial.measure(cases, labels, tmp_path)
    (tmp_path / sha).write_bytes(b"wrong")
    with pytest.raises(trial.PilotError, match="digest"):
        trial.measure(cases, labels, tmp_path)


def test_c_batch_uses_local_content(trial, tmp_path):
    import hashlib
    raw = b"class A(HttpUser):\n @task\n def run(self): self.client.post('/')"
    sha = hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()
    (tmp_path / sha).write_bytes(raw)
    case = dict(repo="fixture", files={"locust.py": sha}, baseline=[],
                original=dict(check_id=trial.pilot.CHECK, status="failed"))
    labels = {sha: dict(lines=[1, 3], useful=False)}
    result, _ = trial.measure([case], labels, tmp_path)
    assert result["C"]["fixture"].reasons == {"locust.py": "locust-http-tasks"}
