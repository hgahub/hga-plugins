"""Find up to three HTTP workload leads in a local service's committed Git tree."""
import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

import recognize
from recognize_cohort import CHECK, ROOT, freeze

LIMIT = 256 * 1024
MANY = r"(?:[2-9][0-9]*|1[0-9]+)\b"
# Match quoted values first so a MIME wildcard such as "*/*" stays intact.
# Stop incomplete strings at the line boundary and incomplete blocks at EOF.
STRING_OR_BLOCK = re.compile(
    r'(?P<quoted>"(?:[^"\\\r\n]|\\[^\r\n])*"?'
    r"|'(?:[^'\\\r\n]|\\[^\r\n])*'?"
    r"|`(?:[^`\\\r\n]|\\[^\r\n])*`?)"
    r"|/\*.*?(?:\*/|\Z)|<!--.*?(?:-->|\Z)", re.S,
)


def signal(raw):
    """Return a static clue, never an assertion about execution or latency."""
    if len(raw) > LIMIT or b"\0" in raw:
        return None
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None
    # Drop common comments without evaluating source or expanding variables.
    if "/*" in text or "<!--" in text:
        text = STRING_OR_BLOCK.sub(lambda match: match["quoted"] or " ", text)
    text = "\n".join(line for line in text.splitlines()
                     if not line.lstrip().startswith(("#", "//", "*", "<!--")))

    def has(pattern):
        return re.search(pattern, text, re.I) is not None

    if (has(r"\b(?:Fast)?Http(?:User|Locust)\b") and has(r"@task\b|\btasks\s*=|\btask_set\s*=")
            and has(r"\.client\.(?:get|post|put|delete|patch|request)\s*\(")):
        return "locust-http-tasks"
    if (has(r"\bHTTPSamplerProxy\b|\bHTTPSampler\.path\b")
            and has(r'(?:ThreadGroup\.num_threads|LoopController\.loops)"\s*>\s*' + MANY)):
        return "jmeter-http-threads"
    if (has(r"\bHTTPSamplerProxy\b|\bhttpSampler\s*\(")
            and has(r"\b(?:setNumThreads|setLoops|threadGroup)\s*\(\s*" + MANY)):
        return "jmeter-http-threads"
    if has(r"['\"]k6(?:/|['\"])") and has(r"\bhttp\.(?:get|post|put|del|patch|request|batch)\s*\(|\.goto\("):
        if (has(r"\b(?:vus|iterations|target)\s*:\s*" + MANY)
                or has(r"""\bduration\s*:\s*['"][1-9][0-9]*(?:ms|s|m|h)['"]""")):
            return "k6-http-schedule"
        if len(re.findall(r"\bexecutor\s*:", text)) >= 2 and not has(r"\bstartTime\s*:"):
            return "k6-parallel-scenarios"
    if (has(r"\bscenarios\s*:") and has(r"-\s*(?:get|post|put|delete|patch)\s*:")
            and has(r"\burl\s*:") and has(r"\b(?:loop|arrivalRate)\s*:|\barrivalCount\s*:\s*" + MANY)):
        return "http-scenario-flow"
    if (has(r"\blocust\s+[^\n]{0,512}--host[ =]https?://")
            and has(r"(?:--clients|--users|-u)[ =]" + MANY + r"|\bwhile\s+true\b")):
        return "locust-http-invocation"
    if (has(r"\b(?:wrk|hey|ab)\s+[^\n]{0,512}https?://")
            and has(r"\s-(?:c|n)\s*" + MANY)):
        return "http-load-command"
    return None


class Ranking(NamedTuple):
    paths: tuple
    card: str
    reasons: dict


def rank(case, cards, read, *, platform="web-service", latency_target=False):
    """Only call read on a bounded, eligible slice. Never mutate the original."""
    base = tuple(case["baseline"])
    fallback = Ranking(base, "no-match", {})
    original = case["original"]
    if (not latency_target or original["check_id"] != CHECK or original["status"] != "failed"
            or platform != "web-service"):
        return fallback
    eligible = any(c["id"] == "latency-benchmark" and c["version"] == 1
                   and c["applicability"]["platform"] == platform
                   and c["applicability"]["check_id"] == CHECK
                   and c["applicability"]["build_system"] == "independent" for c in cards)
    if not eligible:
        return fallback
    # Direct workload definitions precede wrappers and multi-scenario browser hints.
    hits = {}
    for path in sorted(case["files"])[:12]:
        reason = signal(read(case["files"][path]))
        if reason:
            hits[path] = reason
    secondary = {"locust-http-invocation", "http-load-command", "k6-parallel-scenarios"}
    ordered = sorted(hits, key=lambda p: (hits[p] in secondary, p))
    paths = tuple(dict.fromkeys(ordered + list(base)))[:3]
    if not set(paths).difference(base):
        return fallback
    return Ranking(paths, "latency-benchmark", {p: hits[p] for p in paths if p in hits})


def local(repo, target):
    # Read Git objects by ID, never working-tree paths, checkout filters or remote objects.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_ALLOW_PROTOCOL="", GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1")

    def git(*args):
        return subprocess.check_output(["git", "-C", str(repo), *args], env=env,
                                       stderr=subprocess.DEVNULL, timeout=15)

    sys.path.insert(0, str(ROOT / "plugins/hga/skills/app-review/scripts"))
    try:
        import review
    finally:
        sys.path.pop(0)

    if git("rev-parse", "--show-prefix").strip():
        raise ValueError("Expected repository root")
    head = git("rev-parse", "--verify", "HEAD").decode("ascii").strip()
    entries = []
    for item in git("ls-tree", "-rlz", "--full-tree", head).split(b"\0"):
        if not item:
            continue
        meta, name = item.split(b"\t", 1)
        mode, _, oid, size = meta.decode("ascii").split()
        if mode in ("100644", "100755"):
            # Git stores path bytes. Keep distinct names distinct even outside UTF-8.
            path = name.decode("utf-8", errors="surrogateescape")
            entries.append(dict(mode=mode, path=path, sha=oid, size=int(size)))
    case = freeze("local", head, {"tree": entries, "truncated": False}, review)
    active = recognize.active_library(recognize.LIBRARY.read_text(encoding="utf-8"),
                                      datetime.now(timezone.utc).date())
    result = rank(case, active["patterns"], lambda oid: git("cat-file", "blob", oid), latency_target=target)
    return dict(commit=head, path_check=case["original"]["status"], candidates=len(case["files"]),
                match=result.card, suggestions=[dict(path=p, reason=result.reasons.get(p, "baseline"))
                                                for p in result.paths])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path, help="Local Git repository root, committed HEAD only")
    parser.add_argument("--latency-target", action="store_true", help="Confirm an explicit service latency target")
    args = parser.parse_args()
    try:
        result = local(args.repo.resolve(), args.latency_target)
    except (ValueError, OSError, subprocess.SubprocessError):
        parser.error("Cannot read the committed tree or approved local library.")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
