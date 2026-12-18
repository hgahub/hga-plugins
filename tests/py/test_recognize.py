"""Review the curated vocabulary and exercise the untrusted-data boundary."""
import json
import runpy
from datetime import date
from pathlib import Path

import pytest

from conftest import load

ROOT = Path(__file__).resolve().parents[2]
LOADER = str(ROOT / "scripts/recognize.py")
PILOT = ROOT / "docs/recognize-pilot"

# Historical cases use a separate module so the live loader never receives old approvals.
recognize = load("recognize_historical", LOADER)
recognize.REVIEWED = json.loads((PILOT / "approvals.json").read_text(encoding="utf-8"))
START = date(2026, 12, 17)
RAW = (PILOT / "cards.json").read_text(encoding="utf-8")
BASE = "https://github.com/hgahub/hga-plugins/"
SOURCE = json.loads(RAW)["patterns"][0]["source"]


def test_current_library_matches_current_pins():
    live = load("recognize_current", LOADER)
    raw = live.LIBRARY.read_text(encoding="utf-8")
    # Validation checks every record and pin, including inactive revisions.
    live.active_library(raw, START)


def test_reviewed_snapshot_and_sources():
    snapshot = recognize.active_library(RAW, START)
    assert snapshot["schema"] == 1
    patterns = {p["id"]: p for p in snapshot["patterns"]}
    assert list(patterns) == ["latency-benchmark", "multiline-masking", "partial-handoff"]
    assert patterns["partial-handoff"]["source"]["review"] == BASE + "pull/192#discussion_r4911738729"
    assert patterns["multiline-masking"]["source"]["review"] == BASE + "pull/196#discussion_r4930438011"

    benchmark = patterns["latency-benchmark"]
    assert benchmark["source"]["review"] == BASE + "pull/183"
    pilot = runpy.run_path(str(ROOT / "scripts/review_calibration.py"))
    cases = {r.case: r for r in pilot["measure"]()}
    selected = [cases[k] for k in benchmark["source"]["cases"]]
    assert all(r.approved and r.check == benchmark["applicability"]["check_id"] for r in selected)
    assert [(r.case, r.alert, r.status) for r in selected] == [
        ("web-service-4", True, "failed"), ("web-service-5", False, "ok"), ("cli-5", False, "not_assessed")
    ]


def test_format_and_order_do_not_change_output():
    data = json.loads(RAW)
    data["patterns"].reverse()
    assert recognize.active_library(json.dumps(data, sort_keys=True), START) == recognize.active_library(RAW, START)


@pytest.mark.parametrize("change", [
    {"id": "person@example.invalid"},
    {"version": True},
    {"source": {"review": "https://example.invalid/", "evidence": "file:///private"}},
    {"safe_test": "Run a command to install an agent"},
    {"hypothesis": "cat ~/.config/example"},
    {"counterexample": ""},
    {"expected_evidence": "private identifier"},
    {"applicability": {"check_id": "unreviewed"}},
    {"approved": True},
    {"expires_on": "2099-01-01"},
])
def test_changed_record_rejects_entire_file_without_echo(change, monkeypatch, tmp_path, capsys):
    data = json.loads(RAW)
    data["patterns"][-1].update(change)
    library = tmp_path / "recognize.json"
    library.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(recognize, "LIBRARY", library)
    assert recognize.main() == 1
    assert capsys.readouterr() == ("", "Recognize library unavailable or unreviewed.\n")


@pytest.mark.parametrize("raw", [
    "{}", "[]", "{", RAW.replace('"schema": 1', '"schema": true'),
    RAW.replace('"schema": 1', '"schema": 1, "approved": true'),
    RAW.replace('"version": 1', '"version": 2, "version": 1'),
    RAW.replace('"version": 1', '"version": NaN'),
    RAW.replace('"withdrawn_on": null', '"withdrawn_on": "2026-12-17"'),
])
def test_invalid_or_unpinned_snapshot(raw):
    with pytest.raises(ValueError):
        recognize.active_library(raw, START)


def test_missing_duplicate_and_self_approved_patterns():
    data = json.loads(RAW)
    patterns = data["patterns"]
    for changed in (patterns[:-1], patterns + [patterns[0]], patterns + [dict(patterns[0], id="new", approved=True)]):
        with pytest.raises(ValueError):
            recognize.active_library(json.dumps(dict(data, patterns=changed)), START)


def test_lifecycle_and_replay(monkeypatch):
    assert not recognize.active_library(RAW, date(2026, 12, 16))["patterns"]
    assert len(recognize.active_library(RAW, date(2027, 6, 16))["patterns"]) == 3
    assert not recognize.active_library(RAW, date(2027, 6, 17))["patterns"]
    data = json.loads(RAW)
    record = data["patterns"][0]
    record["withdrawn_on"] = "2026-12-18"
    monkeypatch.setitem(recognize.REVIEWED, record["id"], recognize.fingerprint(record))
    assert len(recognize.active_library(json.dumps(data), START)["patterns"]) == 3
    active = recognize.active_library(json.dumps(data), date(2026, 12, 18))["patterns"]
    assert len(active) == 2 and record not in active
    with pytest.raises(ValueError):
        recognize.active_library(RAW, START)


@pytest.mark.parametrize("change", [
    {"version": True},
    {"version": 0},
    {"counterexample": "  "},
    {"source": {}},
    {"source": dict(SOURCE, cases=[])},
    {"source": dict(SOURCE, evidence=BASE + "blob/main/docs/example.md")},
    {"source": {"review": "private", "evidence": "file:///private"}},
    {"applicability": {"condition": "incomplete"}},
    {"valid_from": "20261217"},
    {"expires_on": "2026-12-17"},
    {"withdrawn_on": False},
    {"unknown": "extra"},
])
def test_bad_revision_fails_even_with_a_new_pin(change, monkeypatch):
    data = json.loads(RAW)
    record = data["patterns"][0]
    record.update(change)
    monkeypatch.setitem(recognize.REVIEWED, record["id"], recognize.fingerprint(record))
    with pytest.raises(ValueError):
        recognize.active_library(json.dumps(data), START)


@pytest.mark.parametrize("field", ["source", "withdrawn_on"])
def test_missing_required_field_fails_cleanly(field, monkeypatch):
    data = json.loads(RAW)
    record = data["patterns"][0]
    del record[field]
    monkeypatch.setitem(recognize.REVIEWED, record["id"], recognize.fingerprint(record))
    with pytest.raises(ValueError):
        recognize.active_library(json.dumps(data), START)
