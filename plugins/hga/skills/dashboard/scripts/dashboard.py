"""Render schema-1 HGA metrics as a self-contained, private HTML snapshot."""
from __future__ import annotations

import argparse
import base64
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import sys

SKILLS = Path(__file__).resolve().parents[2]
ASSETS = SKILLS / "dashboard" / "assets"
sys.path.insert(0, str(SKILLS / "issue" / "scripts"))
import hga_issue as metrics


def breakdown(values):
    counts = Counter(v for v in values if isinstance(v, str) and v.strip())
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


def summarize(repo, runs):
    """The CLI owns the statistics. Only aggregate values leave this function."""
    line = metrics.portfolio_line(repo, runs, True)
    recorded = [r for r in runs if r["outcome"] not in ("aborted", "open")]
    outcomes = Counter(r["outcome"] for r in runs)
    leads = [r["lead_s"] for r in recorded if r["lead_s"] is not None]
    bounds = (0, 900, 1800, 3600, 7200, 14400, float("inf"))
    verified = [r for r in recorded if r["verified"] is not None and r["repo"] and r["issue"]]
    return {
        **line,
        "open": outcomes["open"],
        "closed": sum(outcomes[key] for key in ("finished", "unfinished", "aborted")),
        "lead_bins": [sum(low <= x < high for x in leads) for low, high in zip(bounds, bounds[1:])],
        "lead_count": len(leads),
        "multiple_reviews": sum(r["review_rounds"] >= 2 for r in recorded if r["review_rounds"] is not None),
        "token_count": sum(r["total_tokens"] is not None for r in recorded),
        "review_count": sum(r["review_rounds"] is not None for r in recorded),
        "rework_count": sum(r["rework_rounds"] is not None for r in recorded),
        "verification_count": len(verified),
        "observed_issues": len({(r["repo"].lower(), r["issue"]) for r in verified}),
        "cost_count": sum(r[metrics.OBSERVED_COST] is not None for r in recorded),
        "priced_count": sum(r[metrics.COST_COLUMN] is not None for r in recorded),
        "model_count": sum(bool(r["models"]) for r in recorded),
        "models": breakdown(m for r in recorded for m in r["models"]),
        "planned": breakdown(r["effort"] for r in recorded),
        "observed": breakdown(e for r in recorded for e in r["efforts"]),
        "launches": sum(len(r["efforts"]) for r in recorded),
    }


def snapshot(root, repo, since, until, now):
    found, warnings = metrics.read_metrics(root, repo, since, until)
    unpriced = set()
    rows = {}
    for path, rec in found:
        outcome = metrics.run_outcome(rec, now, metrics.STALE_HOURS)
        row = metrics.metrics_rows(rec, "", True, unpriced, outcome)[0]
        launches = rec.get("astra_executions") or []
        models = set(rec.get("models") or {})
        models.update(x.get("observed_model") for x in launches if isinstance(x, dict))
        row["models"] = {m for m in models if isinstance(m, str) and m.strip()}
        row["efforts"] = [x.get("observed_effort") if isinstance(x, dict) else None for x in launches]
        rows[path] = row

    # End presets on the last exported day, so a historical export remains useful.
    end = until or max((r["date"] for r in rows.values() if r["date"]), default=None)
    periods = []
    for days in (None, 7, 30, 90):
        start = since
        if days:
            if not end:
                break
            start = max(since or "", (date.fromisoformat(end) - timedelta(days=days - 1)).isoformat())
            if start == since:
                break
        selected = [(p, r) for p, r in found if not start or (rows[p]["date"] or "") >= start]
        # Match the CLI's date-before-marker filtering and summation order.
        runs = [rows[p] for p, _ in metrics.distinct_runs(selected)]
        runs.sort(key=lambda r: r["started_at"] or "")
        by_repo = defaultdict(list)
        for r in runs:
            by_repo[(r["repo"] or "").lower()].append(r)
        lines = [summarize(metrics.PORTFOLIO_ALL, runs)]
        lines.extend(summarize(name, group) for name, group in sorted(by_repo.items()))
        periods.append({"days": days, "since": start, "until": end, "lines": lines})
    return {"schema": 1, "periods": periods, "skipped": bool(warnings), "unpriced": bool(unpriced),
            "created": now.strftime("%Y-%m-%d %H:%M UTC")}, warnings


def render(data):
    template = (ASSETS / "dashboard.html").read_text(encoding="utf-8")
    script = (ASSETS / "dashboard.js").read_text(encoding="utf-8")
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    payload = json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
    return template.replace("@HASH@", digest).replace("@SCRIPT@", script).replace("@DATA@", payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="directory of schema-1 JSON records (default: configured metrics/)")
    parser.add_argument("--output", required=True, type=Path, help="new .html file outside shared directories")
    parser.add_argument("--repo", help="owner/repo")
    parser.add_argument("--since", type=metrics._day, help="inclusive start day (YYYY-MM-DD)")
    parser.add_argument("--until", type=metrics._day, help="inclusive end day (YYYY-MM-DD)")
    args = parser.parse_args()
    root = args.input.expanduser() if args.input else Path(metrics.cfg()["knowledge_dir"]) / "metrics"
    if not root.is_dir():
        parser.error("metrics directory not found")
    if args.since and args.until and args.since > args.until:
        parser.error("--since must not follow --until")
    target = args.output.expanduser()
    if target.suffix.lower() != ".html":
        parser.error("use an .html output file")
    try:
        data, warnings = snapshot(root, args.repo, args.since, args.until, datetime.now(timezone.utc))
        for warning in warnings:
            print(f"warning: {warning}", file=sys.stderr)
        html = render(data)
        with open(target, "x", encoding="utf-8", newline="\n",
                  opener=lambda path, flags: os.open(path, flags, 0o600)) as stream:
            stream.write(html)
    except FileExistsError:
        parser.error("output already exists, choose a new file")
    except (OSError, ValueError, TypeError, AttributeError, OverflowError) as error:
        parser.error(f"cannot build dashboard ({type(error).__name__}), check input and destination")
    print(f"Offline dashboard written to {target}")


if __name__ == "__main__":
    main()
