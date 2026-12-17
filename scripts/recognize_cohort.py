"""Reconstruct the frozen path-only pilot from local GitHub tree JSON. No downloads."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "docs/recognize-pilot"
CHECK = "performance.benchmarks_exist"
EXT = re.compile(r"\.(py|m?js|ts|go|sh|java|scala|kt|rs|cs|rb|php|lua|jmx|ya?ml)$", re.I)
FALLBACK = re.compile(r"performance|stress|load[-_]?test|\bperf\b", re.I)
WORKLOAD = re.compile(r"load[-_]?gen|locust|jmeter|gatling|vegeta|artillery|\b(k6|wrk)\b|\.jmx$", re.I)


def sample(item, review):
    path = item["path"]
    return (item["mode"] in ("100644", "100755") and item["size"] <= 256 * 1024
            and EXT.search(path) and not review.vendored(path)
            and (re.search(r"bench|\bload\b", path, re.I) or FALLBACK.search(path) or WORKLOAD.search(path)))


def freeze(repo, commit, tree, review):
    if tree["truncated"]:
        raise ValueError("Incomplete tree")
    entries = tree["tree"]
    paths = [item["path"] for item in entries if item["mode"] in ("100644", "100755")]
    blobs = {item["path"]: item["sha"] for item in entries if sample(item, review)}
    files = sorted(blobs)[:12]
    context = dict(files=files, texts=[], sources=review.sources(paths))
    row = review.check_benchmarks(context, {"check_id": CHECK})
    found = [item["path"] for item in row["evidence"] if item["kind"] == "file"]
    fallback = [path for path in files if FALLBACK.search(path)]
    return dict(repo=repo, commit=commit, files={path: blobs[path] for path in files},
                original=row, baseline=list(dict.fromkeys(found + fallback))[:3])


def main(directory):
    sys.path.insert(0, str(ROOT / "plugins/hga/skills/app-review/scripts"))
    import review

    for case in json.loads((PILOT / "baseline.json").read_text(encoding="utf-8")):
        tree = json.loads((directory / (case["commit"] + ".json")).read_text(encoding="utf-8"))
        if freeze(case["repo"], case["commit"], tree, review) != case:
            raise ValueError("Baseline drift")
    print("All frozen observations and baseline paths reproduced.")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
