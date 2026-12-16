"""Reproduce the published pilot against the current script checks."""
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
pilot = runpy.run_path(str(ROOT / "scripts/review_calibration.py"))


def test_published_results_match_current_checks():
    rows = pilot["measure"]()
    assert len(rows) >= 15
    for profile in ("cli", "library", "web-service", "mobile"):
        assert {r.alert for r in rows if r.profile == profile} == {True, False}
    assert pilot["markdown"](rows) == (ROOT / "docs/review-calibration.md").read_text(encoding="utf-8")
    assert pilot["fraction"](0, 0) == "undefined"


def test_approval_is_bound_to_the_label_and_fixture():
    measure = pilot["measure"]
    row = measure({})[0]
    for key, digest, source in ((row.case, row.digest, ""), (row.case, "invalid", "ref"), ("other", row.digest, "ref")):
        with pytest.raises(ValueError):
            measure({key: {"sha256": digest, "source": source}})
    assert measure({row.case: {"sha256": row.digest, "source": "test reference"}})[0].approved


def test_desktop_calibration_distinguishes_false_alerts_from_abstentions():
    rows = [r for r in pilot["measure"]({}) if r.profile == "desktop"]
    assert [(r.alert, r.status) for r in rows] == (
        [(False, "ok")] * 3 + [(True, "failed")] * 3 + [(False, "not_assessed")] * 2)
