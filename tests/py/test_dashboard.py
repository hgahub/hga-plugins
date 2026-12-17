"""Exercise the installed, offline entry point with synthetic schema-1 exports only."""
import codecs
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from datetime import datetime, timezone

import pytest

from conftest import SCRIPTS

DASHBOARD = SCRIPTS / "dashboard/scripts/dashboard.py"
CLI = SCRIPTS / "issue/scripts/hga_issue.py"
TOKENS = dict(calls=1, input_tokens=1000000, output_tokens=0, cache_creation_input_tokens=0,
              cache_read_input_tokens=0)
MODEL = "claude-opus-5-5"
PRIVATE = "private-session-do-not-export"


def write(root, name, data, windows=False):
    root.mkdir(exist_ok=True, parents=True)
    # Keep both export formats independent of the test runner's native newlines.
    with (root / (name + ".json")).open("w", encoding="utf-8-sig" if windows else "utf-8",
                                       newline="\r\n" if windows else "\n") as stream:
        json.dump(data, stream, indent=2)


@pytest.fixture
def exports(tmp_path, monkeypatch):
    kb = tmp_path / "synthetic history"
    root = kb / "metrics"
    monkeypatch.setenv("HGA_PROJECT_CONFIG", "")
    monkeypatch.setenv("HGA_KNOWLEDGE_DIR", str(kb))
    monkeypatch.setenv("HGA_USER_CONFIG", str(tmp_path / "user.json"))
    record = dict(schema=1, repo="Team/Mac", issue=7, stage="recorded", finished=True,
                  started_at="2025-01-31T23:55:00-08:00", ended_at="2025-02-01T00:55:00-08:00",
                  sessions=[PRIVATE], transcripts={"main": 1}, closure="verified_complete", verified=True,
                  first_pass_accepted=True, review_rounds=1, unverified_criteria=0, rework_rounds=0,
                  elapsed={"wall_s": 3600, "pause_s": 600}, effort="high", tokens=TOKENS,
                  models={MODEL: TOKENS}, sections=[{"title": "Build", "models": {MODEL: TOKENS}}],
                  astra_executions=[dict(observed_model="astra", observed_effort="medium", estimated_usd=1,
                                         requested_effort="xhigh", reasons=[PRIVATE])],
                  path="/Users/synthetic/" + PRIVATE)
    write(root / "team/mac", "one", record)
    # Overlapping run of the same issue. The two attempts count, the verified issue counts once.
    write(root / "team/mac", "two", dict(record, repo="team/mac", started_at="2025-02-01T00:00:00-08:00",
                                        sessions=["other"], review_rounds=3, rework_rounds=2,
                                        first_pass_accepted=False, elapsed={"wall_s": 1800}))
    marker = dict(schema=1, repo="team/mac", issue=7, stage="started", finished=False,
                  sessions=["other"], started_at="2025-01-31T23:59:00-08:00")
    write(root, "marker", marker)
    win = dict(record, repo="team/win", started_at="2025-02-08T00:05:00+01:00", path="C:\\Users\\" + PRIVATE,
               models={"no-price": TOKENS}, sections=[], astra_executions=[{"requested_effort": "xhigh"}],
               verified=None, review_rounds=None, rework_rounds=None, first_pass_accepted=None, effort=None,
               elapsed={}, closure=None, finished=False)
    write(root / "team/win", "windows", win, windows=True)
    write(root, "aborted", dict(marker, repo="team/win", sessions=["stale"]), windows=True)
    write(root, "future", dict(record, schema=2))
    write(root, "bool", dict(record, schema=True))
    return root


def test_export_bytes_match_platform_formats(exports):
    mac = (exports / "team/mac/one.json").read_bytes()
    windows = (exports / "team/win/windows.json").read_bytes()
    assert mac.startswith(b"{\n") and b"\r" not in mac
    assert windows.startswith(codecs.BOM_UTF8 + b"{\r\n")
    content = windows.replace(b"\r\n", b"")
    assert b"\r" not in content and b"\n" not in content


def run(*args, ok=True):
    proc = subprocess.run([sys.executable, "-I", str(DASHBOARD), *map(str, args)],
                          capture_output=True, timeout=20)
    assert (proc.returncode == 0) == ok, proc.stderr
    return proc


def snapshot(path):
    html = path.read_text(encoding="utf-8")
    assert PRIVATE not in html and "requested_effort" not in html
    assert "default-src 'none'" in html and "script-src 'sha256-" in html
    assert "https://" not in html and ".innerHTML" not in html
    return json.loads(re.search(r'id="snapshot">(.*)</script>', html)[1])


def reconcile(data, repo=None):
    for period in data["periods"]:
        args = [sys.executable, str(CLI), "metrics", "--cost", "--by", "repo"]
        if repo:
            args.extend(["--repo", repo])
        for arg in ("since", "until"):
            if period[arg]:
                args.extend(["--" + arg, period[arg]])
        expected = json.loads(subprocess.check_output(args, timeout=20))
        lines = {row["repo"]: row for row in period["lines"]}
        assert set(lines) == {row["repo"] for row in expected}
        for row in expected:
            assert {k: lines[row["repo"]][k] for k in row} == row


def test_cross_host_periods_and_portfolio_match_cli(exports, tmp_path):
    out = tmp_path / "My dashboard.html"
    proc = run("--output", out)
    assert b"unknown schema" in proc.stderr
    if os.name == "posix":
        assert out.stat().st_mode & 0o077 == 0
    data = snapshot(out)
    assert data["skipped"] and data["unpriced"]
    reconcile(data)
    total, mac, win = data["periods"][0]["lines"]
    assert (total["runs"], total["recorded"], total["aborted"], total["closed"]) == (4, 3, 1, 4)
    assert total["cost_count"] == 2 and total["cost_per_verified_issue_usd_est"] is None
    assert mac["verified_issues"] == 1 and mac["verification_count"] == 2
    assert mac["cost_per_verified_issue_usd_est"] == 10
    assert mac["median_lead_s"] == 2400 and mac["lead_bins"] == [0, 0, 2, 0, 0, 0]
    assert mac["multiple_reviews"] == 1 and mac["rework_rate"] == 0.5 and mac["rework_rounds"] == 2
    assert mac["planned"] == [["high", 2]] and mac["observed"] == [["medium", 2]]
    assert dict(mac["models"]) == {MODEL: 2, "astra": 2}
    assert win["models"] == [["no-price", 1]] and win["launches"] == 1
    assert win["observed"] == [] and win["planned"] == []
    for key in ("verified_issues", "median_lead_s", "api_cost_usd_est", "rework_rate", "first_pass_rate"):
        assert win[key] is None
    week = data["periods"][1]
    assert week["since"] == "2025-02-02" and week["lines"][0]["runs"] == 1


def test_selection_precedes_marker_matching_and_is_private(exports, tmp_path):
    out = tmp_path / "one.html"
    run("--input", exports, "--repo", "TEAM/Mac", "--since", "2025-01-31", "--until", "2025-01-31",
        "--output", out)
    data = snapshot(out)
    reconcile(data, "team/mac")
    assert len(data["periods"]) == 1
    assert data["periods"][0]["lines"][0]["aborted"] == 1
    assert "team/win" not in out.read_text(encoding="utf-8")
    before = out.read_bytes()
    run("--output", out, ok=False)
    assert out.read_bytes() == before


def test_empty_and_open_runs_and_escaped_labels(tmp_path):
    root = tmp_path / "sources"
    root.mkdir()
    out = tmp_path / "empty.html"
    run("--input", root, "--output", out)
    assert snapshot(out)["periods"][0]["lines"][0]["runs"] == 0
    label = "</script><img src=x onerror=alert(1)>"
    write(root, "open", dict(schema=1, repo=label, stage="started", started_at=datetime.now(timezone.utc).isoformat()))
    out = tmp_path / "open.html"
    run("--input", root, "--output", out)
    assert "<img src=" not in out.read_text(encoding="utf-8")
    row = snapshot(out)["periods"][0]["lines"][1]
    assert row["repo"] == label and row["open"] == 1 and row["abort_rate"] is None
    run("--input", root, "--since", "2025-03-01", "--until", "2025-02-01", "--output", tmp_path/"no.html", ok=False)


def test_offline_mixed_prices_keep_a_subtotal_without_pricing_the_issue(tmp_path):
    root = tmp_path / "import"
    out = tmp_path / "closed.html"
    write(root, "mixed", dict(schema=1, repo="team/web", issue=4, finished=True,
                              started_at="2025-02-01T10:00:00Z", verified=True, closure="verified_complete",
                              unverified_criteria=0, tokens=dict(TOKENS, input_tokens=2000000),
                              models={MODEL: TOKENS, "no-price": TOKENS}, review_rounds=0,
                              elapsed={"wall_s": 0}, rework_rounds=0))
    guard = """
import runpy, sys
def deny(event, args):
    if event.startswith("socket.") or event == "subprocess.Popen":
        raise RuntimeError("unexpected network or process in offline import")
sys.addaudithook(deny)
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""
    subprocess.run([sys.executable, "-I", "-c", guard, str(DASHBOARD), "--input", str(root),
                    "--output", str(out)], check=True, timeout=20,
                   env={**os.environ, "HGA_USER_CONFIG": str(tmp_path / "user.json")})
    data = snapshot(out)
    total = data["periods"][0]["lines"][0]
    assert total["api_cost_usd_est"] == 4 and total["priced_count"] == 1
    assert total["cost_per_verified_issue_usd_est"] is None and total["cost_count"] == 0
    assert total["verified_issues"] == 1 and total["median_lead_s"] == 0
    assert total["rework_rounds"] == 0 and total["rework_count"] == 1
