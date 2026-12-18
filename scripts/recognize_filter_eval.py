"""Offline trial 3. Compare the path baseline, trial 2 and filtered ranking."""
import argparse
import json
from pathlib import Path

import recognize_eval as pilot
import recognize_trial as trial
from recognize_cohort import ROOT, PilotError, pinned

TRIAL = ROOT / "docs/recognize-filter"
BASELINE = "539ef39d10e930f727a4c2a67ecc4107c789cc9a1fdee4ebc8e685a3a0a91fdc"
REFERENCE = "8d37982efed3f98cca8e938af4fa62682c82cff50aa90bfcd19a343db908a5fa"
ARMS = ("A", "C", "D")


def inputs():
    cases = json.loads(pinned(TRIAL / "baseline.json", BASELINE))
    labels = json.loads(pinned(TRIAL / "reference.json", REFERENCE))
    prior = [pilot.inputs(), trial.inputs()]
    families = {case["repo"].casefold() for cohort, _ in prior for case in cohort}
    used = {sha for _, reference in prior for sha in reference}
    names = {case["repo"].casefold() for case in cases}
    blobs = [sha for case in cases for sha in case["files"].values()]
    if (len(names) != len(cases) or names & families or set(blobs) & used
            or len(set(blobs)) != len(blobs) or set(blobs) != set(labels)
            or any(not 1 <= len(case["files"]) <= 12 for case in cases)):
        raise PilotError("Overlapping families, invalid pool or incomplete reference")
    return cases, labels


def report(cases, labels, results, times):
    comparison = trial.comparison(cases, labels, results, times, arms=ARMS, require_faster=True)
    trace = {}
    for case in cases:
        repo = case["repo"]
        paths = {arm: results[arm][repo].paths for arm in ARMS}
        trace[repo] = dict(paths=paths, reasons=results["D"][repo].reasons,
                           removed_vs_C=[p for p in paths["C"] if p not in paths["D"]])
    return dict(library_as_of=pilot.DAY.isoformat(), library_sha256=pilot.CARDS,
                baseline_sha256=BASELINE, reference_sha256=REFERENCE, **comparison,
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
            trial.verify_trees(cases, args.trees)
        result = report(cases, labels, *trial.measure(cases, labels, args.blobs, ARMS))
    except PilotError as exc:
        parser.error(f"Incomplete trial. {exc}")
    except (OSError, ValueError, KeyError, TypeError):
        parser.error("Incomplete trial. Check local files and frozen inputs.")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
