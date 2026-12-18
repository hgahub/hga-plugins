"""Find up to three HTTP workload leads in a local service's committed Git tree."""
import argparse
import io
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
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


def _possible_workload(lower):
    """Cheap necessary clues for each signal family, before decoding and regex scans."""
    return (b".client." in lower and b"task" in lower
            or b"httpsampler" in lower
            or b"k6" in lower and (b"http." in lower or b".goto(" in lower)
            or b"scenarios" in lower and b"url" in lower
            or b"locust" in lower and b"--host" in lower
            or b"://" in lower and (b"-c" in lower or b"-n" in lower)
            and any(cmd in lower for cmd in (b"wrk", b"hey", b"ab")))


def _inspection_pool(files, base, failed):
    if failed:
        return files
    names = set(base)
    for path in base:
        if path.endswith((".yaml", ".yml")):
            names.add(str(PurePosixPath(path).with_name("main.go")))
    return {p: oid for p, oid in files.items() if p in names}


def _filtered_hits(files, candidates, read):
    """Avoid full text scans without a workload marker. Only inspect the bounded pool."""
    cache = {}

    def content(path):
        oid = files[path]
        if oid not in cache:
            data = read(oid)
            cache[oid] = data if len(data) <= LIMIT and b"\0" not in data else b""
        return cache[oid]

    hits = {}
    drivers = {}
    for path in candidates:
        raw = content(path)
        lower = raw.lower()
        if _possible_workload(lower):
            reason = signal(raw)
            if reason:
                hits[path] = reason
        if path.endswith(".go") and b"vegeta." in lower:
            if path not in drivers:
                drivers[path] = _go_driver(raw)
            if drivers[path] is not None:
                hits[path] = "vegeta-http-rate"
        if b"ko://" in lower and path.endswith((".yaml", ".yml")):
            # A Go image reference can point to an HTTP driver in the same pool.
            # Never resolve an import outside the supplied tree.
            folder = PurePosixPath(path).parent
            driver = str(folder / "main.go")
            if driver in files and folder != PurePosixPath("."):
                if driver not in drivers:
                    drivers[driver] = _go_driver(content(driver))
                if drivers[driver] and _launches_driver(raw, folder, drivers[driver]):
                    hits[path] = "go-http-load-invocation"
    return hits


# Skip Go literals and comments in a single pass so URLs do not start a
# comment. Preserve simple quoted map keys for matching a launch target.
GO_NONCODE = re.compile(
    r'//[^\n]*|/\*.*?(?:\*/|\Z)|`[^`]*`?'
    r'|"(?P<key>[\w.-]+)"\s*:'
    r'|"(?:[^"\\\r\n]|\\[^\r\n])*"?'
    r"|'(?:[^'\\\r\n]|\\[^\r\n])*'?", re.S,
)


def _go_driver(raw):
    """Return possible launch targets, or None when no HTTP driver is present."""
    try:
        source = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None
    targets = set()

    def mask(match):
        if match["key"] is not None:
            targets.add(match["key"])
        return " "

    code = GO_NONCODE.sub(mask, source)
    if "http.Method" in code and "vegeta.Rate{" in code and ".Attack(" in code:
        return targets
    return None


def _launches_driver(raw, folder, targets):
    try:
        manifest = raw.decode("utf-8")
    except UnicodeDecodeError:
        return False
    image = re.escape(str(folder))
    command = re.search(r"(?m)^[ \t]*image:\s*ko://[^\s]+/" + image +
                        r"[ \t]*\r?\n[ \t]*args:\s*\[([^\]\n]+)\]", manifest)
    if not command:
        return False
    args = command.group(1)
    target = re.search(r'["\']--?target=([\w.-]+)["\']', args)
    if not target or not re.search(r'["\']--?duration=[1-9]\d*(?:ms|s|m|h)["\']', args):
        return False
    return target[1] in targets


def rank(case, cards, read, *, platform="web-service", latency_target=False, filtered=False):
    """Only call read on a bounded, eligible slice. Never mutate the original."""
    base = tuple(case["baseline"])
    fallback = Ranking(() if filtered else base, "no-match", {})
    original = case["original"]
    failed = original["status"] == "failed"
    if (not latency_target or original["check_id"] != CHECK
            or not (failed or (filtered and original["status"] == "ok"))
            or platform != "web-service"):
        return fallback
    eligible = any(c["id"] == "latency-benchmark" and c["version"] == 1
                   and c["applicability"]["platform"] == platform
                   and c["applicability"]["check_id"] == CHECK
                   and c["applicability"]["build_system"] == "independent" for c in cards)
    if not eligible:
        return fallback
    # Direct workload definitions precede wrappers and multi-scenario browser hints.
    pool = sorted(case["files"])[:12]
    if filtered:
        files = {path: case["files"][path] for path in pool}
        # A passing path check allows pruning only, never adding new leads.
        candidates = pool if failed else [p for p in base if p in files]
        hits = _filtered_hits(files, candidates, read)
    else:
        hits = {}
        for path in pool:
            reason = signal(read(case["files"][path]))
            if reason:
                hits[path] = reason
    secondary = {"locust-http-invocation", "http-load-command", "k6-parallel-scenarios", "go-http-load-invocation"}
    ordered = sorted(hits, key=lambda p: (hits[p] in secondary, p))
    if filtered:
        paths = tuple(ordered[:3])
        card = "latency-benchmark" if set(paths).difference(base) else "no-match"
        return Ranking(paths, card, {p: hits[p] for p in paths})
    paths = tuple(dict.fromkeys(ordered + list(base)))[:3]
    if not set(paths).difference(base):
        return fallback
    return Ranking(paths, "latency-benchmark", {p: hits[p] for p in paths if p in hits})


def _batch_reader(git, files):
    """Fetch unique blobs once, lazily after the scope check, using binary framing."""
    ids = list(dict.fromkeys(files.values()))
    cache = {}

    def read(oid):
        if not cache:
            request = "".join(key + "\n" for key in ids).encode("ascii")
            stream = io.BytesIO(git("cat-file", "--batch", data=request))
            for key in ids:
                actual, kind, size = stream.readline().split()
                length = int(size)
                if actual != key.encode("ascii") or kind != b"blob" or not 0 <= length <= LIMIT:
                    raise ValueError("Invalid Git object")
                cache[key] = stream.read(length)
                if len(cache[key]) != length or stream.read(1) != b"\n":
                    raise ValueError("Incomplete Git object")
        return cache[oid]

    return read


def local(repo, target, *, filtered=False):
    # Read Git objects by ID, never working-tree paths, checkout filters or remote objects.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_ALLOW_PROTOCOL="", GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1")

    def git(*args, data=None):
        return subprocess.check_output(["git", "-C", str(repo), *args], env=env, input=data,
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
    files = case["files"]
    if filtered:
        files = _inspection_pool(files, case["baseline"], case["original"]["status"] == "failed")
    result = rank(case, active["patterns"], _batch_reader(git, files),
                  latency_target=target, filtered=filtered)
    return dict(commit=head, path_check=case["original"]["status"], candidates=len(case["files"]),
                match=result.card, suggestions=[dict(path=p, reason=result.reasons.get(p, "baseline"))
                                                for p in result.paths])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path, help="Local Git repository root, committed HEAD only")
    parser.add_argument("--latency-target", action="store_true", help="Confirm an explicit service latency target")
    parser.add_argument("--filtered", action="store_true", help="Show only leads supported by local workload signals")
    args = parser.parse_args()
    try:
        result = local(args.repo.resolve(), args.latency_target, filtered=args.filtered)
    except (ValueError, OSError, subprocess.SubprocessError):
        parser.error("Cannot read the committed tree or approved local library.")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
