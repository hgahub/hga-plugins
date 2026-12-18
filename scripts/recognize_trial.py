"""Reproduce the second Recognize trial using local, content-addressed evidence."""
import argparse
import json
import sys
from fractions import Fraction
from pathlib import Path
from statistics import median
from time import perf_counter_ns

import recognize_eval as pilot
from recognize_cohort import ROOT, PilotError, freeze, pinned
from recognize_rank import rank

TRIAL = ROOT / "docs/recognize-ranking"
BASELINE = "81c5ae96b5fb2e6d9caf82dbceac3b7b1257fdc5d0293d7f3c22b1cfa93391f2"
REFERENCE = "03804bbfbb848b1c44b07278a75603cdc44253ae94c30a9fce667c87f9a0b989"
ARMS = ("A", "B", "C")
# A post-score audit found a complete embedded task set on line 16.
EMBEDDED = "d01faf89f1b2bc7cf322dfb63349777b2157d528"


def inputs():
    cases = json.loads(pinned(TRIAL / "baseline.json", BASELINE))
    labels = json.loads(pinned(TRIAL / "reference.json", REFERENCE))
    prior, used = pilot.inputs()
    names = {case["repo"].casefold() for case in cases}
    blobs = [sha for case in cases for sha in case["files"].values()]
    if (len(names) != len(cases) or names.intersection(c["repo"].casefold() for c in prior)
            or len(set(blobs)) != len(blobs) or set(blobs) != set(labels) or set(blobs).intersection(used)
            or any(not 1 <= len(c["files"]) <= 12 for c in cases)):
        raise PilotError("Overlapping families, invalid pool or incomplete reference")
    return cases, labels


def verify_trees(cases, directory):
    sys.path.insert(0, str(ROOT / "plugins/hga/skills/app-review/scripts"))
    try:
        import review
    finally:
        sys.path.pop(0)
    for case in cases:
        tree = json.loads((directory / (case["commit"] + ".json")).read_text(encoding="utf-8"))
        if freeze(case["repo"], case["commit"], tree, review) != case:
            raise PilotError("Baseline drift")


def batch(cases, labels, directory, arm):
    if arm != "C":
        return pilot.batch(cases, labels, directory, arm == "B")
    cards = pilot.library()
    results = {}
    for case in cases:
        leads = rank(case, cards, lambda sha: pilot.read_blob(directory, sha), latency_target=True)
        for path in leads.paths:
            sha = case["files"][path]
            pilot.verify(directory, sha, labels[sha]["lines"])
        results[case["repo"]] = leads
    return results


def measure(cases, labels, directory):
    for sha, label in labels.items():
        pilot.verify(directory, sha, label["lines"])
    expected = {arm: batch(cases, labels, directory, arm) for arm in ARMS}
    times = {arm: [] for arm in ARMS}
    for i in range(pilot.PAIRS):
        start = i % len(ARMS)
        for arm in ARMS[start:] + ARMS[:start]:
            then = perf_counter_ns()
            current = batch(cases, labels, directory, arm)
            times[arm].append(perf_counter_ns() - then)
            if current != expected[arm]:
                raise PilotError("Unstable suggestions")
    return expected, {arm: median(samples) / len(cases) / 1_000_000 for arm, samples in times.items()}


def improves(total, positives, unmatched, b, c, delta_ms):
    return (total == 12 and 4 <= positives <= total - 3 and unmatched > 0
            and b.returned > 0 and c.returned > 0
            and Fraction(c.useful, c.returned) - Fraction(b.useful, b.returned) >= Fraction(1, 10)
            and b.families <= c.families and c.misses <= b.misses
            and c.false_leads < b.false_leads and delta_ms <= 5)


def comparison(cases, labels, results, times):
    total = len(cases)
    positives = sum(any(labels[sha]["useful"] for sha in case["files"].values()) for case in cases)
    scores = {arm: pilot.score(cases, labels, results[arm]) for arm in ARMS}
    unmatched = {arm: [sum(r.card == "no-match" for r in results[arm].values()), total]
                 for arm in ("B", "C")}
    c = scores["C"]
    local = improves(total, positives, unmatched["C"][0], scores["B"], c, times["C"] - times["B"])
    api = local and pilot.proceed(total, positives, unmatched["C"][0], scores["A"], c, times["C"] - times["A"])
    return dict(local_progress=local, api_decision="GO" if api else "NO-GO", no_match=unmatched,
                metrics={arm: pilot.metrics(score, total, positives) for arm, score in scores.items()},
                gained_vs={arm: sorted(c.families - scores[arm].families) for arm in ("A", "B")},
                lost_vs={arm: sorted(scores[arm].families - c.families) for arm in ("A", "B")})


def report(cases, labels, results, times):
    # Keep the predeclared analysis intact. Reuse identical rankings and timings.
    corrected = dict(labels)
    corrected[EMBEDDED] = dict(useful=True, lines=[16, 16], reason="Embedded Locust HTTP task set.")
    trace = {}
    for case in cases:
        repo = case["repo"]
        paths = {arm: results[arm][repo].paths for arm in ARMS}
        trace[repo] = dict(paths=paths, reasons=results["C"][repo].reasons,
                           new_vs_A=[case["files"][p] for p in paths["C"]
                                     if p not in paths["A"] and labels[case["files"][p]]["useful"]])
    return dict(as_of=pilot.DAY.isoformat(), baseline_sha256=BASELINE, reference_sha256=REFERENCE,
                library_sha256=pilot.CARDS, frozen=comparison(cases, labels, results, times),
                corrected=dict(blob=EMBEDDED, label=corrected[EMBEDDED],
                               **comparison(cases, corrected, results, times)),
                timing=dict(batches_per_arm=pilot.PAIRS, families_per_batch=len(cases), ms_per_family=times),
                trace=trace)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blobs", type=Path, required=True, help="Local Git blobs by ID")
    parser.add_argument("--trees", type=Path, help="Also reconstruct the frozen observations from tree JSON")
    args = parser.parse_args()
    try:
        cases, labels = inputs()
        if args.trees:
            verify_trees(cases, args.trees)
        result = report(cases, labels, *measure(cases, labels, args.blobs))
    except PilotError as exc:
        parser.error(f"Incomplete trial. {exc}")
    except (OSError, ValueError, KeyError, TypeError):
        parser.error("Incomplete trial. Check local files and frozen inputs.")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
