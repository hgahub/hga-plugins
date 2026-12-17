"""Offline regression checks. CI never fetches or executes upstream content."""
import copy
import hashlib
import json
from datetime import date
from pathlib import Path

import pytest

from conftest import load

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def pilot(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    return load("recognize_eval", str(ROOT / "scripts/recognize_eval.py"))


def test_frozen_predictions_and_published_scores(pilot):
    cases, labels = pilot.inputs()
    before = copy.deepcopy(cases)
    assert len(cases) == len({c["commit"] for c in cases}) == 12
    assert len(labels) == 33
    assert all(not c["repo"].lower().startswith("hgahub/") for c in cases)
    assert all(len(c["files"]) <= 12 for c in cases)
    # Recompute the trace and arithmetic only. Full evidence replay needs the local blobs.
    arms = [{c["repo"]: pilot.suggest(c, cards) for c in cases} for cards in ([], pilot.library())]
    for arm in arms:
        for case in cases:
            paths = arm[case["repo"]].paths
            assert len(paths) == len(set(paths)) <= 3
            assert set(paths) <= case["files"].keys()
    recorded = json.loads((pilot.PILOT / "result.json").read_text(encoding="utf-8"))
    times = [recorded["timing"][arm + "_ms_per_family"] for arm in ("baseline", "assisted")]
    result = pilot.report(cases, labels, arms, times)
    assert cases == before
    assert json.loads(json.dumps(result)) == recorded
    assert result["decision"] == "NO-GO"
    assert result["no_match"] == [8, 12]
    assert result["baseline"]["useful_per_returned"] == [2, 6]
    assert result["assisted"]["useful_per_returned"] == [5, 16]
    assert result["assisted"]["missed_files"] == [7, 12]
    assert result["lost"] == [] and len(result["gained"]) == 2


def test_no_match_preserves_original_even_when_baseline_is_nonempty(pilot):
    case = dict(original=dict(check_id="performance.benchmarks_exist", status="failed"),
                baseline=["perf.py"], files={"perf.py": "a", "locustfile.py": "b"})
    cards = pilot.library()
    expected = pilot.Leads(("perf.py",))
    assert pilot.suggest(case, cards).paths == ("locustfile.py", "perf.py")
    assert pilot.suggest(case, cards, platform="desktop") == expected
    assert pilot.suggest(case, cards, latency_target=False) == expected
    assert pilot.suggest(case, [c for c in cards if c["id"] != "latency-benchmark"]) == expected
    expired = pilot.recognize.active_library(pilot.recognize.LIBRARY.read_text(encoding="utf-8"),
                                              date(2027, 6, 17))
    assert pilot.suggest(case, expired["patterns"]) == expected
    for status in ("ok", "not_assessed"):
        case["original"]["status"] = status
        assert pilot.suggest(case, cards) == expected


def test_three_slots_and_deduplication(pilot):
    case = dict(original=dict(check_id="performance.benchmarks_exist", status="failed"),
                baseline=["loadgen/stress.py", "perf.py"],
                files=dict.fromkeys(["z.jmx", "loadgen/stress.py", "k6/a.js", "a.jmx", "perf.py"]))
    assert pilot.suggest(case, pilot.library()).paths == ("a.jmx", "k6/a.js", "loadgen/stress.py")


def test_pins_reject_drift_and_normalize_checkout_line_endings(pilot, tmp_path):
    path = tmp_path / "input"
    path.write_bytes(b"fixture\r\n")
    digest = hashlib.sha256(b"fixture\n").hexdigest()
    assert pilot.pinned(path, digest) == "fixture\n"
    path.write_bytes(b"edited\n")
    with pytest.raises(ValueError):
        pilot.pinned(path, digest)


def test_local_bytes_required_even_for_misses(pilot, tmp_path):
    def store(data):
        sha = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
        (tmp_path / sha).write_bytes(data)
        return sha

    hit, miss = store(b"test\n"), store(b"another\n")
    case = dict(repo="fixture", files={"a.jmx": hit, "other.py": miss}, baseline=[],
                original=dict(check_id="performance.benchmarks_exist", status="failed"))
    labels = {sha: dict(useful=True, lines=[1, 1]) for sha in (hit, miss)}
    before = copy.deepcopy(case)
    arms, times = pilot.measure([case], labels, tmp_path)
    assert case == before
    assert pilot.report([case], labels, arms, times)["trace"]["fixture"]["new_evidence"] == [hit]
    with pytest.raises(ValueError):
        pilot.verify(tmp_path, hit, [1, 2])
    (tmp_path / hit).write_bytes(b"fake\n")
    with pytest.raises(ValueError):
        pilot.batch([case], labels, tmp_path, True)
    store(b"test\n")
    (tmp_path / miss).unlink()
    with pytest.raises(ValueError):
        pilot.measure([case], labels, tmp_path)


def test_gate_requires_every_threshold_and_handles_abstention(pilot):
    a = pilot.Score(10, 4, 6, frozenset("ab"))
    b = pilot.Score(10, 5, 5, frozenset("abcd"))
    assert pilot.proceed(12, 4, 1, a, b, 1)
    for total, positives, unmatched, ms in [(11, 4, 1, 1), (12, 3, 1, 1), (12, 10, 1, 1),
                                             (12, 4, 0, 1), (12, 4, 1, 1.01)]:
        assert not pilot.proceed(total, positives, unmatched, a, b, ms)
    for failed in [b._replace(families=frozenset("abc")), b._replace(families=frozenset("bcde")),
                   b._replace(misses=7), b._replace(returned=11), b._replace(returned=14, useful=7),
                   pilot.Score(0, 0, 10, frozenset())]:
        assert not pilot.proceed(12, 4, 1, a, failed, 0)
    assert not pilot.proceed(12, 4, 1, pilot.Score(0, 0, 10, frozenset()), b, 0)


def test_cohort_rejects_truncation_and_keeps_original_check(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "plugins/hga/skills/app-review/scripts"))
    import review

    cohort = load("recognize_cohort", str(ROOT / "scripts/recognize_cohort.py"))
    tree = {"truncated": True, "tree": []}
    with pytest.raises(ValueError):
        cohort.freeze("fixture", "revision", tree, review)
    tree["truncated"] = False
    for name in ("stress.py", "vendor/locustfile.py", "bench.go", "k6/a.js", "load.md"):
        tree["tree"].append(dict(mode="100644", path=name, size=1, sha=name))
    tree["tree"].extend([dict(mode="120000", path="k6/link.js"), dict(mode="100644", path="k6/big.js",
                                                                     size=256 * 1024 + 1)])
    case = cohort.freeze("fixture", "revision", tree, review)
    assert list(case["files"]) == ["bench.go", "k6/a.js", "stress.py"]
    assert case["original"]["status"] == "ok"
    assert case["baseline"] == ["bench.go", "stress.py"]
