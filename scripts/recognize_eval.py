"""Offline, fixed-cohort evaluation of Recognize pilot 1."""
import argparse
import hashlib
import json
from datetime import date
from fractions import Fraction
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from typing import NamedTuple

import recognize
from recognize_cohort import BASELINE, CHECK, PILOT, WORKLOAD, PilotError, pinned

REFERENCE = "058c553b31c5d13db8dce5325c9bb92294691582935ce241e0beaa0e48378153"
PAIRS = 31
DAY = date(2026, 12, 17)
APPROVALS = "2a8a035d502f1c6920caeff1e555360460f5634b77b3acb4554f885d8294aef2"
CARDS = "f0f8f060502cb243c2c9ea07ca9d22b706c153db0518d999736658b7f929edfd"


def library():
    # Freeze both sides of the original trust decision, independent of later curation.
    raw = pinned(PILOT / "cards.json", CARDS)
    approved = json.loads(pinned(PILOT / "approvals.json", APPROVALS))
    return recognize._validated_library(raw, DAY, approved)["patterns"]


class Leads(NamedTuple):
    paths: tuple
    card: str = "no-match"


def suggest(case, cards, *, platform="web-service", latency_target=True):
    """Rank paths only. No labels or project contents are available to the matcher."""
    baseline = Leads(tuple(case["baseline"]))
    original = case["original"]
    if not latency_target or original["check_id"] != CHECK or original["status"] != "failed":
        return baseline
    for card in cards:
        scope = card["applicability"]
        if (card["id"] != "latency-benchmark" or scope["platform"] != platform
                or scope["check_id"] != CHECK or scope["build_system"] != "independent"):
            continue
        extra = [path for path in sorted(case["files"]) if WORKLOAD.search(path)]
        paths = tuple(dict.fromkeys(extra + list(baseline.paths)))[:3]
        if any(path not in baseline.paths for path in paths):
            return Leads(paths, card["id"])
    return baseline


class Score(NamedTuple):
    returned: int
    useful: int
    misses: int
    families: frozenset

    @property
    def false_leads(self):
        return self.returned - self.useful


def proceed(total, positives, unmatched, a, b, delta_ms):
    return (total == 12 and 4 <= positives <= total - 3 and unmatched > 0
            and a.returned > 0 and b.returned > 0
            and Fraction(b.useful, b.returned) - Fraction(a.useful, a.returned) >= Fraction(1, 10)
            and a.families <= b.families and len(b.families - a.families) >= 2
            and b.misses <= a.misses and b.false_leads <= a.false_leads and delta_ms <= 1)


def inputs():
    cases = json.loads(pinned(PILOT / "baseline.json", BASELINE))
    labels = json.loads(pinned(PILOT / "reference.json", REFERENCE))
    blobs = [sha for case in cases for sha in case["files"].values()]
    if (len({case["repo"].casefold() for case in cases}) != len(cases)
            or len(set(blobs)) != len(blobs) or set(blobs) != set(labels)):
        raise PilotError("Family overlap or incomplete reference")
    return cases, labels


def read_blob(directory, sha):
    # Only IDs from the pinned manifest are used as filenames.
    source = directory / sha
    if source.is_symlink() or not source.is_file() or source.stat().st_size > 256 * 1024:
        raise PilotError(f"Missing or invalid local blob {sha}")
    raw = source.read_bytes()
    actual = hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()
    if actual != sha:
        raise PilotError(f"Evidence digest mismatch for {sha}")
    return raw


def verify(directory, sha, lines):
    verify_lines(read_blob(directory, sha), sha, lines)


def verify_lines(raw, sha, lines):
    if not raw and lines == []:
        return
    if len(lines) != 2 or not 1 <= lines[0] <= lines[1] <= len(raw.splitlines()):
        raise PilotError(f"Invalid evidence line range for {sha}")


def batch(cases, labels, directory, assisted):
    cards = library() if assisted else ()
    results = {}
    for case in cases:
        leads = suggest(case, cards)
        for path in leads.paths:
            sha = case["files"][path]
            verify(directory, sha, labels[sha]["lines"])
        results[case["repo"]] = leads
    return results


def measure(cases, labels, directory):
    # Even missed files must exist locally for a complete reference denominator.
    for sha, label in labels.items():
        verify(directory, sha, label["lines"])
    expected = [batch(cases, labels, directory, arm) for arm in (False, True)]
    times = [[], []]
    for pair in range(PAIRS):
        for arm in (pair % 2, 1 - pair % 2):
            start = perf_counter_ns()
            current = batch(cases, labels, directory, arm)
            times[arm].append(perf_counter_ns() - start)
            if current != expected[arm]:
                raise PilotError("Unstable suggestions")
    return expected, [median(samples) / len(cases) / 1_000_000 for samples in times]


def score(cases, labels, results):
    selected = {(case["repo"], case["files"][path])
                for case in cases for path in results[case["repo"]].paths}
    useful = {(repo, sha) for repo, sha in selected if labels[sha]["useful"]}
    positives = sum(label["useful"] for label in labels.values())
    return Score(len(selected), len(useful), positives - len(useful), frozenset(repo for repo, _ in useful))


def metrics(result, total, positive_families):
    return {
        "useful_per_returned": [result.useful, result.returned],
        "useful_per_slot": [result.useful, total * 3],
        "verified_families": [len(result.families), total],
        "missed_families": [positive_families - len(result.families), positive_families],
        "missed_files": [result.misses, result.misses + result.useful],
        "false_leads": [result.false_leads, result.returned],
    }


def report(cases, labels, results, times):
    a, b = [score(cases, labels, arm) for arm in results]
    total = len(cases)
    positives = sum(any(labels[sha]["useful"] for sha in case["files"].values()) for case in cases)
    unmatched = sum(item.card == "no-match" for item in results[1].values())
    go = proceed(total, positives, unmatched, a, b, times[1] - times[0])
    # Store only additional evidence references, never write back a check status.
    trace = {}
    for case in cases:
        repo = case["repo"]
        original, assisted = (arm[repo] for arm in results)
        trace[repo] = dict(baseline=original.paths, assisted=assisted.paths, match=assisted.card,
                           new_evidence=[case["files"][p] for p in assisted.paths
                                         if p not in original.paths and labels[case["files"][p]]["useful"]])
    return dict(decision="GO" if go else "NO-GO", as_of=DAY.isoformat(), baseline_sha256=BASELINE,
                reference_sha256=REFERENCE, library_sha256=CARDS, no_match=[unmatched, total],
                baseline=metrics(a, total, positives), assisted=metrics(b, total, positives),
                gained=sorted(b.families - a.families), lost=sorted(a.families - b.families),
                timing=dict(pairs=PAIRS, families_per_batch=total, baseline_ms_per_family=times[0],
                            assisted_ms_per_family=times[1]), trace=trace)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blobs", type=Path, required=True, help="Local directory of pinned Git blobs by ID")
    args = parser.parse_args()
    try:
        cases, labels = inputs()
        result = report(cases, labels, *measure(cases, labels, args.blobs))
    except PilotError as exc:
        parser.error(f"Incomplete pilot. {exc}")
    except (OSError, ValueError):
        parser.error("Incomplete pilot. Verify frozen inputs and local evidence.")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
