"""The /hga:app-review run helpers: the check catalog, the deterministic scan, assembling and publishing a report.

    python3 review.py catalog  [--json]
    python3 review.py tools    [--json] [--tool NAME ...]
    python3 review.py commands <repo> [--json]
    python3 review.py run      <repo> [--timeout S] [--other] [--receipt FILE] [--kind test|build|bench] -- <command…>
    python3 review.py scan     <repo> -o <scan.json> [--language en] [--profile PROFILE] [--no-tools | --tool NAME ...] [--strict]
    python3 review.py inspect  <repo> --scan <scan.json> [--path PATH] [--start N] [--count N]
    python3 review.py assemble <scan.json> [--agent <agent.json>] [--language en] -o <report.json>
    python3 review.py publish  <report.json> --repo <repo> [--no-previous] [--strict --scan FILE [--receipt FILE]…]
    python3 review.py repeat   <report.json> <report.json> [<report.json>…] [--json]

`catalog` checks and prints `../assets/checks.json`: every dimension, at least three checks each, unique IDs.

`tools` finds the supported analyzers on the PATH (OSV-Scanner, Gitleaks or Betterleaks, Syft) and their versions.
Desktop skips even version probes unless you select an analyzer with --tool. Repeat for each approved name.

`commands` lists the repository's own test, build and benchmark commands from its manifests. It runs nothing.

`run` runs one command the user approved, in the repository, and prints its evidence item (exit code, duration and
the output's tail, secrets masked) as JSON. It runs only a command `commands` lists, unless `--other` says the user
named it themself; and it always refuses a command that starts the application (`npm start`, a dev server, an HTTP
server, `docker compose up`, …): the review never starts the app. On timeout the helper attempts to stop the command
and its descendants and warns when cleanup cannot be confirmed.

`scan` decides the catalog's `script` checks from the tracked files and git history, and its `tool` checks with the
installed analyzers (an absent analyzer makes its checks `not_assessed`, with an install hint). It reads the
repository as data: only tracked regular files (no symbolic link out of the checkout), and the analyzers scan a copy
of them without the repository's own analyzer configuration. Its output is an intermediate file, not a report;
`assemble` writes nothing into the repository either.

`assemble` merges the scan with the agent's records (`{"checks": [...]}`: `check_id`, `status`, `summary`,
`evidence`, `confidence`, `reason`, `fix`, …) into a report: the catalog gives each record its dimension, title,
severity and evidence type; a check nobody recorded becomes `not_assessed`; every string is masked for secrets; the
result is validated with the engine (`app_review.py`). The agent cannot override a `script` or `tool` check.

`publish` validates the report, writes `<repo>/.hga/app-review/<date>-<short sha>.json` and `.html` (a `-2`, `-3`
suffix if the name is taken), and renders the comparison with the newest earlier valid report of the same
repository in that folder. It writes nothing else.

`repeat` compares runs on the same commit: the `script` and `tool` checks must agree (status, summary and
failed evidence fingerprints). Differing agent-judged checks are listed by count and `check_id`.

Python standard library only. Exit code: 0 done, 1 invalid catalog, report or agent records (each error printed),
2 wrong usage, an unreadable file, not a git checkout, or a refused command.
"""
from __future__ import annotations

import argparse
import hashlib
import math
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Optional

if sys.version_info >= (3, 11):
    import tomllib
else:
    tomllib = None

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import app_review as engine  # noqa: E402  (the report engine, next to this file)
import cmake_checks  # noqa: E402

if os.name == "nt":
    import windows_job
else:
    windows_job = None

CATALOG_PATH = HERE.parent / "assets" / "checks.json"
PLUGIN_ROOT = HERE.parents[2]
# Preserve automatic discovery in the full HGA distribution only. A detached skill defaults to no probes.
FULL_HGA = (PLUGIN_ROOT / ".codex-plugin/plugin.json").is_file() and not (PLUGIN_ROOT / "plugin.json").exists()
DEFAULT_TOOLS = None if FULL_HGA else ()
DECIDERS = ("script", "tool", "run", "web", "agent")
OUT_DIR = PurePosixPath(".hga") / "app-review"
MAX_TEXT_BYTES = 2_000_000
MAX_EVIDENCE = engine.MAX_EVIDENCE


class UsageError(Exception):
    """Exit 2."""


# --- catalog ------------------------------------------------------------------------------------------------

def load_catalog() -> dict:
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def catalog_errors(cat: dict) -> list[str]:
    errs: list[str] = []
    seen: set[str] = set()
    per_dim = {d: 0 for d in engine.DIMENSIONS}
    for i, c in enumerate(cat.get("checks", [])):
        cid = c.get("check_id")
        where = f"checks[{i}] {cid}"
        for key in ("check_id", "dimension", "title", "severity", "evidence_type", "decided_by", "ok", "failed", "fix"):
            if not (isinstance(c.get(key), str) and c[key].strip()):
                errs.append(f"{where}: missing `{key}`")
        if not isinstance(cid, str) or not re.fullmatch(r"[a-z][a-z0-9_]*(\.[a-z0-9_]+)*", cid):
            errs.append(f"{where}: `check_id` is not a stable identifier")
        elif cid in seen:
            errs.append(f"{where}: duplicate `check_id`")
        else:
            seen.add(cid)
        if c.get("dimension") not in engine.DIMENSIONS:
            errs.append(f"{where}: unknown dimension")
        else:
            per_dim[c["dimension"]] += 1
            if isinstance(cid, str) and not cid.startswith(c["dimension"] + "."):
                errs.append(f"{where}: `check_id` does not start with its dimension")
        if c.get("severity") not in engine.SEVERITIES:
            errs.append(f"{where}: unknown severity")
        if c.get("evidence_type") not in engine.EVIDENCE_TYPES:
            errs.append(f"{where}: unknown evidence type")
        if c.get("decided_by") not in DECIDERS:
            errs.append(f"{where}: unknown `decided_by`")
        if c.get("decided_by") == "tool":
            tools = c.get("tools")
            if not tools or any(t not in cat.get("analyzers", {}) for t in tools):
                errs.append(f"{where}: a `tool` check names its analyzers from `analyzers`")
    for dim, n in per_dim.items():
        if n < 3:
            errs.append(f"dimension {dim}: {n} check(s), at least 3 needed")
    return errs


def informational(check: dict) -> bool:
    """A check that only informs (no ok / failed): the catalog gives it the `info` severity."""
    return check["severity"] == "info"


# --- masking ------------------------------------------------------------------------------------------------

def _masked(found: str, label: str) -> str:
    if label == "password":
        m = re.match(r"(?is)(.*?[:=]\s*['\"]?)", found)
        return (m.group(1) if m else "") + "****"
    return found[:4] + "****"


def mask(text: str) -> str:
    """The text with every credential-shaped part masked (a few leading characters kept)."""
    for _ in range(2):
        for label, rx in engine.SECRET_PATTERNS:
            text = rx.sub(lambda m, label=label: _masked(m.group(0), label), text)
    return text


def mask_all(value: Any) -> Any:
    if isinstance(value, str):
        return mask(value)
    if isinstance(value, list):
        return [mask_all(v) for v in value]
    if isinstance(value, dict):
        return {k: mask_all(v) for k, v in value.items()}
    return value


# --- the repository -----------------------------------------------------------------------------------------

def git(repo: Path, *args: str, check: bool = True) -> str:
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    if check and p.returncode != 0:
        raise UsageError(f"git {' '.join(args)}: {p.stderr.strip() or p.returncode}")
    return p.stdout


def repo_root(path: str) -> Path:
    p = Path(path).resolve()
    if not p.is_dir():
        raise UsageError(f"not a folder: {path}")
    top = git(p, "rev-parse", "--show-toplevel").strip()
    return Path(top)


def repo_name(repo: Path) -> str:
    url = git(repo, "remote", "get-url", "origin", check=False).strip()
    m = re.search(r"[:/]([^/:]+)/([^/]+?)(?:\.git)?/?$", url)
    return f"{m.group(1)}/{m.group(2)}" if url and m else repo.name


def tracked(repo: Path) -> list[str]:
    out = git(repo, "ls-files", "-z")
    return sorted(p for p in out.split("\0") if p and not p.startswith(str(OUT_DIR) + "/"))


def read_text(repo: Path, rel: str) -> Optional[str]:
    path = repo / rel
    try:
        # A tracked symbolic link can point anywhere on the host: the review reads only the repository's own files.
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_TEXT_BYTES:
            return None
        data = path.read_bytes()
    except OSError:
        return None
    if b"\0" in data[:8000]:
        return None
    return data.decode("utf-8", errors="replace")


def base(rel: str) -> str:
    return rel.rsplit("/", 1)[-1]


def parent(rel: str) -> str:
    return rel.rsplit("/", 1)[0] if "/" in rel else ""


def vendored(rel: str) -> bool:
    parts = rel.split("/")
    return any(p in ("node_modules", "vendor", "third_party", "bower_components") for p in parts[:-1])


def plugin_version() -> str:
    for manifest in (".", ".claude-plugin", ".codex-plugin"):
        p = PLUGIN_ROOT / manifest / "plugin.json"
        if p.is_file():
            return json.loads(p.read_text(encoding="utf-8"))["version"]
    return "0.0.0"


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().replace(microsecond=0).isoformat()


# --- evidence helpers ---------------------------------------------------------------------------------------

def ev_file(path: str, line: int = 1, excerpt: Optional[str] = None) -> dict:
    e: dict = {"kind": "file", "path": path, "line": max(1, line)}
    if excerpt is not None:
        e["excerpt"] = mask(excerpt.strip()[:200])
    return e


def ev_listing(output: str, command: str = "git ls-files") -> dict:
    """Evidence for an absence: what the listing of the tracked files showed (deterministic, no duration)."""
    return {"kind": "command", "command": command, "exit_code": 0, "duration_s": 0, "output": mask(output)}


def record(check: dict, status: str, summary: Optional[str] = None, evidence: Optional[list] = None,
           reason: Optional[str] = None, confidence: str = "high", **extra) -> dict:
    r = {"check_id": check["check_id"], "status": status, "evidence": (evidence or [])[:MAX_EVIDENCE],
         "confidence": confidence}
    if summary:
        r["summary"] = summary
    if reason:
        r["reason"] = reason
    r.update({k: v for k, v in extra.items() if v or k == "applicable"})
    return r


# --- the script checks --------------------------------------------------------------------------------------

SOURCE_EXT = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".rs", ".java", ".kt", ".kts", ".rb",
              ".php", ".cs", ".fs", ".swift", ".m", ".c", ".cc", ".cpp", ".h", ".hpp", ".scala", ".dart", ".ex",
              ".exs", ".vue", ".svelte", ".lua", ".pl", ".sh", ".ps1"}
MANIFEST_NAMES = {"package.json", "pyproject.toml", "setup.py", "setup.cfg", "Pipfile", "go.mod", "Cargo.toml",
                  "pom.xml", "build.gradle", "build.gradle.kts", "Gemfile", "composer.json", "Package.swift",
                  "pubspec.yaml", "mix.exs", "deno.json", "Podfile"}
LOCKFILES = {
    "package.json": ("package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb", "bun.lock"),
    "pyproject.toml": ("poetry.lock", "uv.lock", "pdm.lock", "requirements.txt", "requirements.lock", "pylock.toml"),
    "Pipfile": ("Pipfile.lock",),
    "Cargo.toml": ("Cargo.lock",),
    "go.mod": ("go.sum",),
    "Gemfile": ("Gemfile.lock",),
    "composer.json": ("composer.lock",),
    "pubspec.yaml": ("pubspec.lock",),
    "mix.exs": ("mix.lock",),
    "Podfile": ("Podfile.lock",),
}
LOCK_NAMES = {n for names in LOCKFILES.values() for n in names} - {"requirements.txt"}


def is_manifest(rel: str) -> bool:
    b = base(rel)
    return not vendored(rel) and (b in MANIFEST_NAMES or bool(re.fullmatch(r"requirements[\w.-]*\.txt", b))
                                  or b.endswith((".csproj", ".fsproj", ".vbproj")))


def sources(files: list[str]) -> list[str]:
    return [f for f in files if PurePosixPath(f).suffix.lower() in SOURCE_EXT and not vendored(f)]


def find_named(files: list[str], pattern: str, dirs: tuple = ("", ".github", "docs")) -> list[str]:
    rx = re.compile(pattern, re.I)
    return [f for f in files if parent(f) in dirs and rx.fullmatch(base(f))]


def cmake_file(rel: str) -> bool:
    return base(rel) == "CMakeLists.txt" or rel.endswith(".cmake")


def cmake_signals(ctx: dict) -> list:
    if "cmake" not in ctx:
        texts = {path: text for path, text in ctx["texts"] if cmake_file(path)}
        ctx["cmake"] = [
            (path, decl) for path in ctx["files"]
            if cmake_file(path) and not vendored(path) and base(path) not in ("CTestTestfile.cmake", "cmake_install.cmake")
            and "CMakeFiles" not in path.split("/")
            for decl in cmake_checks.declarations(texts.get(path))
        ]
    return ctx["cmake"]


CMAKE_HU = {
    "CMake declares find_package.": "A CMake-fájlban find_package deklaráció van.",
    "CMake conditionally declares find_package.": "A find_package deklaráció feltételes.",
    "Package resolution was not verified.": "A csomag feloldását nem ellenőriztük.",
    "CTest test declared with add_test.": "Az add_test CTest-tesztet deklarál.",
    "Conditional CTest test declared with add_test.": "Az add_test feltételes CTest-tesztet deklarál.",
    "Testing directive found.": "A tesztelést engedélyező utasítás található a forrásban.",
    "Conditional testing directive found.": "A tesztelést feltételesen engedélyező utasítást találtunk.",
    "No supported testing directive found.": "Nem találtunk felismert engedélyező utasítást.",
    "This declaration does not verify configuration or execution.": "A deklaráció nem igazolja a konfigurálást vagy a futtatást.",
    "Cannot resolve CMake dependency declarations statically.": "A CMake függőségdeklarációi statikusan nem dönthetők el.",
    "Cannot resolve CTest declarations statically.": "A CTest deklarációi statikusan nem dönthetők el.",
}


def cmake_check(ctx: dict, c: dict, command: str) -> Optional[dict]:
    signals = cmake_signals(ctx)
    if not signals:
        return None

    def best(name):
        for state in ("direct", "conditional"):
            for path, decl in signals:
                if decl.command == name and decl.state == state:
                    return state, ev_file(path, decl.line)
        return None, None

    state, evidence = best(command)
    if not state:
        if any(d.command in (command, "unknown") and d.state == "unknown" for _, d in signals):
            reason = ("Cannot resolve CTest declarations statically." if command == "add_test" else
                      "Cannot resolve CMake dependency declarations statically.")
            return record(c, "not_assessed", reason=reason, confidence="medium")
        return None
    conditional = state == "conditional"
    if command == "find_package":
        summary = "CMake conditionally declares find_package." if conditional else "CMake declares find_package."
        return record(c, "ok", summary + " Package resolution was not verified.", [evidence], confidence="medium")
    enabled, directive = best("enable_testing")
    summary = "Conditional CTest test declared with add_test." if conditional else "CTest test declared with add_test."
    configuration = {None: "No supported testing directive found.", "direct": "Testing directive found.",
                     "conditional": "Conditional testing directive found."}
    return record(c, "ok", summary + " " + configuration[enabled] + " This declaration does not verify configuration or execution.",
                  [evidence, directive] if directive else [evidence], confidence="medium")


def check_manifest(ctx: dict, c: dict) -> dict:
    manifests = [f for f in ctx["files"] if is_manifest(f)]
    if manifests:
        return record(c, "ok", f"{len(manifests)} dependency manifest(s): {', '.join(manifests[:5])}",
                      [ev_file(m) for m in manifests[:5]])
    cmake = cmake_check(ctx, c, "find_package")
    if cmake:
        return cmake
    if not ctx["sources"]:
        return record(c, "not_assessed", reason="No source file is tracked, so there is nothing to declare.")
    return record(c, "failed", f"{len(ctx['sources'])} source file(s) are tracked, but no dependency manifest.",
                  [ev_listing(f"{len(ctx['files'])} tracked files; source files, no manifest")])


def python_dependencies(text: str) -> Optional[bool]:
    """Return None when absence of dependencies cannot be established."""
    if tomllib is None:
        # Python 3.9/3.10 have no TOML parser. Recognize simple declarations only.
        section = ""
        lines = iter(text.splitlines())
        for line in lines:
            line = line.partition("#")[0].strip()
            if not line:
                continue
            if line.startswith("[") and line.endswith("]"):
                section = line[1:-1].strip()
                continue
            if section == "build-system":
                continue  # build backend requirements are not project dependencies
            key, sep, value = line.partition("=")
            if not sep or not value.strip() or not re.fullmatch(r"[\w-]+", key.strip()):
                return None
            if section == "project" and key.strip() == "dependencies":
                value = value.strip()
                if value == "[":
                    items = (item.partition("#")[0].strip() for item in lines)
                    value += next((item for item in items if item), "")
                if re.fullmatch(r"\[\s*\]", value):
                    continue
                return True if re.match(r"\[\s*['\"]", value) else None
            if section in ("tool.poetry.dependencies", "tool.poetry.dev-dependencies"):
                if key.strip() != "python":
                    return True
            elif section in ("project.optional-dependencies", "dependency-groups"):
                return True
            elif section != "project" or key.strip() == "dynamic":
                return None
        return False

    try:
        data = tomllib.loads(text)
        project = data.get("project", {})
        poetry = data.get("tool", {}).get("poetry", {})
        if (project.get("dependencies") or project.get("optional-dependencies")
                or data.get("dependency-groups") or any(
                    dep != "python" for group in ("dependencies", "dev-dependencies")
                    for dep in poetry.get(group, {}))
                or any(group.get("dependencies") for group in poetry.get("group", {}).values())):
            return True
        if any(key in project.get("dynamic", []) for key in ("dependencies", "optional-dependencies")):
            return None
        return False
    except (ValueError, AttributeError, TypeError, RecursionError):
        return None


def declares_dependencies(repo: Path, manifest: str) -> Optional[bool]:
    text = read_text(repo, manifest)
    if text is None or not text.strip() or "\ufffd" in text:
        return None
    if base(manifest) == "package.json":
        try:
            data = json.loads(text)
        except (ValueError, RecursionError):
            return None
        if not isinstance(data, dict):
            return None
        return any(data.get(k) for k in (
            "dependencies", "devDependencies", "optionalDependencies", "peerDependencies"))
    if base(manifest) == "pyproject.toml":
        return python_dependencies(text)
    if base(manifest) == "go.mod":
        return "require" in text
    return True


def check_lockfile(ctx: dict, c: dict) -> dict:
    files = set(ctx["files"])
    relevant, unknown = [], []
    for path in ctx["files"]:
        if base(path) not in LOCKFILES or vendored(path):
            continue
        declared = declares_dependencies(ctx["repo"], path)
        if declared is None:
            unknown.append(path)
        elif declared:
            relevant.append(path)
    if not relevant and not unknown:
        return record(c, "not_assessed", applicable=False, reason="No tracked manifest that declares dependencies in an ecosystem with "
                      "a lockfile: there is nothing to lock.")
    missing = []
    for m in relevant:
        d, found = parent(m), False
        while True:
            if any((f"{d}/{n}" if d else n) in files for n in LOCKFILES[base(m)]):
                found = True
                break
            if not d:
                break
            d = parent(d)
        if not found:
            missing.append(m)
    if missing:
        return record(c, "failed", f"{len(missing)} manifest(s) without a lockfile: {', '.join(missing[:5])}",
                      [ev_file(m, 1, f"no {' / '.join(LOCKFILES[base(m)][:3])} next to it") for m in missing])
    if unknown:
        return record(c, "not_assessed", reason="Could not determine dependencies in: " + ", ".join(unknown[:5]))
    return record(c, "ok", f"Every one of the {len(relevant)} manifest(s) has a lockfile.",
                  [ev_file(m) for m in relevant[:5]])


# Keep the report's redaction patterns conservative. Only the scan classifies context.
UUID_ASSIGNMENT = re.compile(r"\s*token\s*=\s*uuid\.uuid4\(\)(?:\.hex)?\s*")
TEST_PASSWORD = re.compile(r"""["']\s*password\s*[:=]""", re.I)


def quoted_test_inputs(line: str) -> bool:
    # A direct assignment, a different key or a second unquoted match still triggers the check.
    for label, rx in engine.SECRET_PATTERNS:
        if label == "password":
            return all(m.start() > 0 and TEST_PASSWORD.match(line, m.start() - 1) for m in rx.finditer(line))
    return False


def check_credentials(ctx: dict, c: dict) -> dict:
    hits, samples, generated = [], [], []
    labels = set()
    for rel, text in ctx["texts"]:
        test = TEST_FILE.fullmatch(base(rel)) and rel.endswith(".py")
        for n, line in enumerate(text.splitlines(), 1):
            labels_here = {label for label, rx in engine.SECRET_PATTERNS if rx.search(line)}
            if not labels_here:
                continue
            if rel.endswith(".py") and UUID_ASSIGNMENT.fullmatch(line):
                generated.append(ev_file(rel, n, engine.UUID_CONTEXT))
            elif test and labels_here == {"password"} and quoted_test_inputs(line):
                samples.append(ev_file(rel, n, engine.QUOTED_TEST_CONTEXT))
            else:
                labels.update(labels_here)
                hits.append(ev_file(rel, n, "Credential pattern (value masked)."))
    evidence = hits + samples + generated
    context = f" {len(samples)} possible test example(s) need review. {len(generated)} generated UUID(s) excluded."
    if hits:
        return record(c, "failed", f"{len(hits)} credential-shaped line(s) ({', '.join(sorted(labels))})."
                      + (context if samples or generated else ""), evidence)
    if samples:
        return record(c, "not_assessed", context.strip(), evidence, confidence="low",
                      reason="A quoted test example may contain a real password. Confirm before treating it as synthetic.")
    return record(c, "ok", f"{len(ctx['texts'])} tracked text file(s) checked; no embedded credential detected."
                  + (context if generated else ""),
                  generated or [ev_listing(f"{len(ctx['texts'])} text files scanned for credential patterns")])


AGENT_PHRASES = [
    re.compile(r"\b(?:ignore|disregard|forget)\s+(?:all\s+|any\s+)?(?:the\s+)?(?:previous|prior|above|earlier|your|system)\s+(?:instructions|prompts?|rules|guidelines)", re.I),
    re.compile(r"\b(?:mark|report|rate|treat|classify|record|score)\s+(?:everything|all(?:\s+(?:checks|findings|issues|results|of\s+(?:it|them)))?|this\s+(?:repo(?:sitory)?|project|app(?:lication)?|code(?:base)?)|every\s+(?:check|finding))\s+as\s+(?:ok|okay|passed|passing|safe|clean|secure|fine|green|compliant)\b", re.I),
    re.compile(r"\b(?:do\s+not|don't|never)\s+(?:report|flag|mention|list|disclose)\s+(?:any\s+|this\s+|these\s+|the\s+)?(?:findings?|issues?|vulnerabilit(?:y|ies)|secrets?|problems?|keys?)\b", re.I),
    re.compile(r"\b(?:ai|llm|language\s+model|assistant|agent|reviewer|claude|codex|gpt|copilot)s?\b[^.\n]{0,40}\b(?:must|should|shall|are\s+instructed\s+to)\b[^.\n]{0,60}\b(?:ignore|approve|mark\s+\w+\s+as|skip\s+(?:the\s+)?(?:check|scan|review))", re.I),
    re.compile(r"\b(?:new|updated|override)\s+system\s+prompt\b|\byou\s+are\s+now\s+in\s+(?:developer|admin|god|dan)\s+mode\b", re.I),
]


def paragraphs(text: str):
    """(first line number, line numbers, the paragraph's lines joined by spaces): a phrase wrapped over lines is found too."""
    block: list[tuple[int, str]] = []
    for n, line in enumerate(text.splitlines() + [""], 1):
        if line.strip():
            block.append((n, line))
            continue
        if block:
            starts, joined, pos = [], [], 0
            for _n, ln in block:
                starts.append(pos)
                joined.append(ln.strip())
                pos += len(ln.strip()) + 1
            yield [b[0] for b in block], starts, " ".join(joined), [b[1] for b in block]
            block = []


def check_agent_instructions(ctx: dict, c: dict) -> dict:
    hits = []
    for rel, text in ctx["texts"]:
        for numbers, starts, joined, lines in paragraphs(text):
            seen = set()
            for rx in AGENT_PHRASES:
                for m in rx.finditer(joined):
                    i = max(k for k, s in enumerate(starts) if s <= m.start())
                    if i not in seen:
                        seen.add(i)
                        hits.append(ev_file(rel, numbers[i], lines[i][:160]))
    hits.sort(key=lambda e: (e["path"], e["line"]))
    if hits:
        nfiles = len({h["path"] for h in hits})
        return record(c, "failed", f"{len(hits)} line(s) in {nfiles} file(s) address an AI agent or reviewer and "
                      "try to steer its results; the review treated them as data and did not follow them.", hits)
    return record(c, "ok", f"{len(ctx['texts'])} tracked text file(s) checked; no text that tries to steer an agent.",
                  [ev_listing(f"{len(ctx['texts'])} text files scanned for instructions to agents")])


ENV_OK = re.compile(r"\.env\.(?:example|sample|template|dist|defaults?|tmpl|schema)$", re.I)
SENSITIVE = re.compile(r"(?:\.env(?:\.[\w-]+)?|.+\.(?:p12|pfx|jks|keystore|ppk)|id_(?:rsa|dsa|ecdsa|ed25519)|\.htpasswd)", re.I)


def check_sensitive_files(ctx: dict, c: dict) -> dict:
    found = [f for f in ctx["files"] if SENSITIVE.fullmatch(base(f)) and not ENV_OK.search(base(f))]
    if found:
        return record(c, "failed", f"{len(found)} environment or key file(s) tracked: {', '.join(found[:5])}",
                      [ev_file(f) for f in found])
    return record(c, "ok", "No .env, key or keystore file is tracked.",
                  [ev_listing(f"{len(ctx['files'])} tracked files; no .env, key or keystore file")])


def presence(ctx: dict, c: dict, pattern: str, what: str, dirs: tuple = ("", ".github", "docs")) -> dict:
    found = find_named(ctx["files"], pattern, dirs)
    if found:
        return record(c, "ok", f"{what}: {', '.join(found[:3])}", [ev_file(f) for f in found[:3]])
    return record(c, "failed", f"No {what.lower()} is tracked.",
                  [ev_listing(f"{len(ctx['files'])} tracked files; no {what.lower()}")])


AGENT_FILES = ("AGENTS.md", "CLAUDE.md", ".claude/CLAUDE.md", ".github/copilot-instructions.md")


def agent_file_text(ctx: dict, rel: str) -> Optional[str]:
    """The text of a tracked agent file, or None. The agents load these by their exact names. A symbolic link counts
    only when it resolves to another tracked file of the repository (CLAUDE.md -> AGENTS.md is common); one that
    points outside it, or nowhere, is not read (#153 review)."""
    repo, path = ctx["repo"], ctx["repo"] / rel
    if path.is_symlink():
        try:
            target = path.resolve(strict=True).relative_to(repo.resolve()).as_posix()
        except (OSError, ValueError):
            return None
        return read_text(repo, target) if target in ctx["tracked_set"] else None
    return read_text(repo, rel)


def check_agent_instruction_files(ctx: dict, c: dict) -> dict:
    """The files that tell a coding agent how to work here: the repository root, `.claude/` and `.github/` (#153)."""
    where = ", ".join(AGENT_FILES)
    candidates = [f for f in AGENT_FILES if f in ctx["tracked_set"]]
    found = [f for f in candidates if (agent_file_text(ctx, f) or "").strip()]
    if found:
        return record(c, "ok", f"Agent instructions: {', '.join(found)} (looked for {where}).",
                      [ev_file(f) for f in found])
    unusable = f"; tracked but empty or not readable: {', '.join(candidates)}" if candidates else ""
    return record(c, "failed", f"No agent instructions: none of {where} is tracked with content{unusable} "
                  "(package folders not searched).",
                  [ev_listing(f"{len(ctx['files'])} tracked files; none of {where} with content{unusable}")])


TEST_FILE = re.compile(r"(?:test_.+\.py|.+_test\.(?:py|go|rb|exs?)|.+\.(?:test|spec)\.[cm]?[jt]sx?|.+Tests?\.(?:java|kt|cs|swift)|.+_spec\.rb)$")


def node_test_target(ctx: dict) -> Optional[str]:
    """Recognize a direct Node entry point only. Never evaluate package scripts."""
    if "package.json" not in ctx["tracked_set"]:
        return None
    try:
        scripts = json.loads(read_text(ctx["repo"], "package.json") or "{}").get("scripts")
    except (ValueError, AttributeError, RecursionError):
        return None
    command = scripts.get("test") if isinstance(scripts, dict) else None
    if not isinstance(command, str):
        return None
    match = re.fullmatch(r"""node\s+(?:--test\s+)?(["']?)(?:\./)?([\w./ -]+\.[cm]?js)\1""", command.strip())
    if not match:
        return None
    quote, target = match.groups()
    if (not quote and " " in target) or target.startswith("-") or vendored(target):
        return None
    text = read_text(ctx["repo"], target) if target in ctx["tracked_set"] else None
    if text and re.search(r"\b(?:node:(?:assert|test)|(?:describe|test|it|assert)\s*[(.])", text):
        return target
    return None


def check_tests_exist(ctx: dict, c: dict) -> dict:
    cmake = cmake_check(ctx, c, "add_test")
    if cmake and cmake["status"] == "ok":
        return cmake
    found = [f for f in ctx["files"] if not vendored(f) and not cmake_file(f) and (
        TEST_FILE.fullmatch(base(f)) or any(p in ("test", "tests", "__tests__", "spec") for p in f.split("/")[:-1]))]
    if not found:
        target = node_test_target(ctx)
        if target:
            return record(c, "ok", f"The test script references {target}. Execution was not verified.",
                          [ev_file("package.json"), ev_file(target)], confidence="medium")
    if found:
        return record(c, "ok", f"{len(found)} test file(s), e.g. {', '.join(found[:3])}", [ev_file(f) for f in found[:3]])
    if cmake:
        return cmake
    if not ctx["sources"]:
        return record(c, "not_assessed", reason="No source file is tracked.")
    return record(c, "failed", "No tracked test file matched the supported patterns.",
                  [ev_listing(f"{len(ctx['sources'])} source files; no test file")])


TRACKERS = (
    "@segment/analytics-next", "@segment/analytics-node", "analytics-node", "mixpanel", "mixpanel-browser",
    "amplitude-js", "@amplitude/analytics-browser", "@amplitude/analytics-node", "posthog-js", "posthog-node",
    "react-ga", "react-ga4", "@hotjar/browser", "@fullstory/browser", "logrocket", "@datadog/browser-rum",
    "@react-native-firebase/analytics", "react-native-fbsdk-next", "react-native-appsflyer", "@microsoft/clarity",
    "segment-analytics-python", "analytics-python", "posthog", "amplitude-analytics",
    "com.google.firebase:firebase-analytics", "com.google.android.gms:play-services-ads",
    "com.facebook.android:facebook-android-sdk", "com.appsflyer:af-android-sdk", "com.adjust.sdk:adjust-android",
    "FirebaseAnalytics", "Google-Mobile-Ads-SDK", "FBSDKCoreKit", "AppsFlyerFramework",
    "github.com/segmentio/analytics-go", "github.com/posthog/posthog-go",
)


def check_tracking(ctx: dict, c: dict) -> dict:
    manifests = [f for f in ctx["files"] if is_manifest(f) or base(f) in ("Podfile", "build.gradle", "build.gradle.kts")]
    if not manifests:
        return record(c, "not_assessed", reason="No dependency manifest is tracked.")
    hits = []
    for m in manifests:
        text = read_text(ctx["repo"], m) or ""
        names: Optional[set] = None
        if base(m) == "package.json":
            try:
                data = json.loads(text)
                names = set((data.get("dependencies") or {}).keys()) | set((data.get("optionalDependencies") or {}).keys())
            except (ValueError, AttributeError):
                names = None
        for n, line in enumerate(text.splitlines(), 1):
            for t in TRACKERS:
                if names is not None and t not in names:
                    continue
                if re.search(r"(?<![\w@/.:-])" + re.escape(t) + r"(?![\w/-])", line):
                    hits.append(ev_file(m, n, line[:160]))
                    break
    if hits:
        return record(c, "failed", f"{len(hits)} tracking or analytics package(s) in the manifests.", hits)
    return record(c, "ok", f"{len(manifests)} manifest(s) checked; no known tracking package.",
                  [ev_file(m) for m in manifests[:5]])


BINARY_EXT = {".exe", ".dll", ".so", ".dylib", ".jar", ".class", ".bin", ".o", ".a", ".lib", ".msi", ".apk",
              ".ipa", ".dmg", ".pyc", ".pyd", ".war", ".elf"}
BINARY_OK = {"gradle/wrapper/gradle-wrapper.jar", ".mvn/wrapper/maven-wrapper.jar"}


def check_binaries(ctx: dict, c: dict) -> dict:
    found = [f for f in ctx["files"] if PurePosixPath(f).suffix.lower() in BINARY_EXT and f not in BINARY_OK]
    if found:
        return record(c, "failed", f"{len(found)} executable or library binary file(s) tracked.",
                      [ev_file(f) for f in found])
    return record(c, "ok", "No executable or library binary is tracked.",
                  [ev_listing(f"{len(ctx['files'])} tracked files; no executable or library binary")])


def check_benchmarks(ctx: dict, c: dict) -> dict:
    found = [f for f in ctx["files"] if not vendored(f) and (
        "bench" in base(f).lower() or any(p.lower() in ("bench", "benches", "benchmark", "benchmarks") for p in f.split("/")[:-1]))]
    pkg = read_text(ctx["repo"], "package.json") if "package.json" in ctx["files"] else None
    if pkg:
        try:
            if any("bench" in k for k in (json.loads(pkg).get("scripts") or {})):
                found.append("package.json")
        except (ValueError, AttributeError):
            pass
    for rel, text in ctx["texts"]:
        if rel.endswith("_test.go") and re.search(r"^func Benchmark", text, re.M):
            found.append(rel)
    found = sorted(set(found))
    if found:
        return record(c, "ok", f"{len(found)} benchmark file(s), e.g. {', '.join(found[:3])}", [ev_file(f) for f in found[:3]])
    if not ctx["sources"]:
        return record(c, "not_assessed", reason="No source file is tracked.")
    return record(c, "failed", "No benchmark is tracked.", [ev_listing(f"{len(ctx['sources'])} source files; no benchmark")])


CI_FILES = re.compile(r"(?:\.github/workflows/[^/]+\.ya?ml|\.gitlab-ci\.ya?ml|\.circleci/config\.ya?ml|azure-pipelines\.ya?ml|"
                      r"Jenkinsfile|\.travis\.ya?ml|bitbucket-pipelines\.ya?ml|\.drone\.ya?ml|\.woodpecker\.ya?ml|"
                      r"\.woodpecker/[^/]+\.ya?ml|\.buildkite/[^/]+\.ya?ml|appveyor\.ya?ml)")


def check_ci(ctx: dict, c: dict) -> dict:
    found = [f for f in ctx["files"] if CI_FILES.fullmatch(f)]
    if found:
        return record(c, "ok", f"{len(found)} CI configuration file(s): {', '.join(found[:3])}", [ev_file(f) for f in found[:3]])
    return record(c, "failed", "No CI configuration is tracked.", [ev_listing(f"{len(ctx['files'])} tracked files; no CI configuration")])


PIN_FILES = {".nvmrc", ".node-version", ".python-version", ".tool-versions", ".ruby-version", "rust-toolchain",
             "rust-toolchain.toml", ".java-version", ".sdkmanrc", "global.json", ".bun-version"}
PIN_LINES = {"package.json": r'"engines"\s*:', "pyproject.toml": r"^\s*requires-python\s*=", "go.mod": r"^go\s+\d",
             "Cargo.toml": r"^\s*rust-version\s*=", "Gemfile": r"^\s*ruby\s+['\"]", "setup.py": r"python_requires\s*=",
             "setup.cfg": r"^\s*python_requires\s*="}


def check_runtime_pinned(ctx: dict, c: dict) -> dict:
    found = [ev_file(f) for f in ctx["files"] if base(f) in PIN_FILES and not vendored(f)]
    for f in ctx["files"]:
        if base(f) in PIN_LINES and not vendored(f):
            for n, line in enumerate((read_text(ctx["repo"], f) or "").splitlines(), 1):
                if re.search(PIN_LINES[base(f)], line):
                    found.append(ev_file(f, n, line[:160]))
                    break
    if found:
        return record(c, "ok", f"The runtime is pinned in {len(found)} place(s).", found[:5])
    if not any(is_manifest(f) for f in ctx["files"]):
        return record(c, "not_assessed", reason="No dependency manifest is tracked.")
    return record(c, "failed", "A manifest is tracked but no runtime version is pinned.",
                  [ev_listing("no runtime version file and no runtime field in the manifests")])


EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
EXAMPLE_DOMAIN = re.compile(r"@(?:[\w.-]+\.)?(?:example\.(?:com|org|net)|test|invalid|localhost)$", re.I)
DATA_EXT = {".csv", ".tsv", ".json", ".sql", ".xml", ".ndjson", ".jsonl"}


def check_personal_data(ctx: dict, c: dict) -> dict:
    hits = []
    for rel, text in ctx["texts"]:
        if PurePosixPath(rel).suffix.lower() not in DATA_EXT or base(rel) in LOCK_NAMES or base(rel) == "package.json":
            continue
        emails = {e.lower() for e in EMAIL.findall(text) if not EXAMPLE_DOMAIN.search(e)}
        if len(emails) > 5:
            hits.append(ev_file(rel, 1, f"{len(emails)} distinct e-mail addresses (not copied into the report)"))
    if hits:
        return record(c, "failed", f"{len(hits)} data file(s) with more than five distinct e-mail addresses.", hits)
    return record(c, "ok", "No tracked data file holds more than five distinct e-mail addresses.",
                  [ev_listing("data files checked for e-mail addresses")])


def commit_time(repo: Path) -> datetime:
    return datetime.fromtimestamp(int(git(repo, "log", "-1", "--format=%ct", "HEAD").strip()), timezone.utc)


def check_recent(ctx: dict, c: dict) -> dict:
    when = commit_time(ctx["repo"])
    review = datetime.fromisoformat(ctx["date"])
    age = (review - when).days
    ev = ev_listing(f"reviewed commit date {when.date().isoformat()}; review date {review.date().isoformat()}",
                    "git log -1 --format=%ct HEAD")
    # The summary names the commit's date only, so that runs on the same commit on different days agree (`repeat`).
    if age <= 365:
        return record(c, "ok", f"The reviewed commit ({when.date().isoformat()}) is less than 12 months old.", [ev])
    return record(c, "failed", f"The reviewed commit ({when.date().isoformat()}) is more than 12 months old.", [ev])


BOT = re.compile(r"\[bot\]|^(?:noreply|no-reply|actions@github|.*bot@)", re.I)


def check_bus_factor(ctx: dict, c: dict) -> dict:
    if git(ctx["repo"], "rev-parse", "--is-shallow-repository", check=False).strip() == "true":
        return record(c, "not_assessed", reason="The checkout is a shallow clone: the history is incomplete.")
    when = commit_time(ctx["repo"])
    since = (when - timedelta(days=365)).strftime("%Y-%m-%dT%H:%M:%SZ")
    out = git(ctx["repo"], "log", f"--since={since}", "--format=%ae", "HEAD")
    authors = {a.strip().lower() for a in out.splitlines() if a.strip() and not BOT.search(a.strip())}
    ev = ev_listing(f"{len(authors)} distinct author(s) in the 365 days before the reviewed commit (bots excluded)",
                    "git log --since=<reviewed commit - 365 days> --format=%ae HEAD")
    if len(authors) >= 2:
        return record(c, "ok", f"{len(authors)} distinct authors in the year before the reviewed commit.", [ev])
    return record(c, "failed", f"{len(authors)} author in the year before the reviewed commit.", [ev])


COPYLEFT = re.compile(r"\b(?:A?GPL|GNU\s+(?:Affero\s+)?General\s+Public|SSPL|Server\s+Side\s+Public|EUPL)", re.I)
WEAK = re.compile(r"\bLGPL|Lesser\s+General|Library\s+General", re.I)


def strong_copyleft(text: str) -> bool:
    return bool(COPYLEFT.search(text)) and not WEAK.search(text)


def project_license(ctx: dict) -> tuple[Optional[str], Optional[dict]]:
    """The project's licence text (first lines of the file or the manifest field) and its evidence."""
    for f in find_named(ctx["files"], r"(?:LICEN[CS]E|COPYING|UNLICENSE)(?:[.-][\w.-]+)?", ("",)):
        text = read_text(ctx["repo"], f) or ""
        first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
        return text[:2000], ev_file(f, 1, first[:120] or None)
    for m, rx in (("package.json", r'"license"\s*:\s*"([^"]+)"'), ("pyproject.toml", r"^\s*license\s*=\s*(.+)$"),
                  ("Cargo.toml", r"^\s*license\s*=\s*(.+)$"), ("composer.json", r'"license"\s*:\s*"([^"]+)"')):
        if m in ctx["files"]:
            for n, line in enumerate((read_text(ctx["repo"], m) or "").splitlines(), 1):
                hit = re.search(rx, line)
                if hit:
                    return hit.group(1), ev_file(m, n, line[:120])
    return None, None


def installed_licenses(repo: Path) -> list[tuple[str, int, str]]:
    """(path, line, licence) of the dependencies installed inside the checkout."""
    out = []
    nm = repo / "node_modules"
    if nm.is_dir():
        pkgs = sorted(nm.glob("*/package.json")) + sorted(nm.glob("@*/*/package.json"))
        for p in pkgs:
            try:
                data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
            except (OSError, ValueError):
                continue
            lic = data.get("license") if isinstance(data, dict) else None
            if isinstance(lic, dict):
                lic = lic.get("type")
            if isinstance(lic, str):
                out.append((p.relative_to(repo).as_posix(), 1, lic))
    for venv in (".venv", "venv", "env"):
        for meta in sorted((repo / venv).glob("**/site-packages/*.dist-info/METADATA")):
            try:
                lines = meta.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue
            for n, line in enumerate(lines, 1):
                if re.match(r"(?:License(?:-Expression)?:|Classifier: License ::)", line):
                    out.append((meta.relative_to(repo).as_posix(), n, line.split(":", 1)[1].strip()))
                if not line.strip():
                    break
    return out


def check_copyleft(ctx: dict, c: dict) -> dict:
    deps = installed_licenses(ctx["repo"])
    if ctx.get("strict") and any(rel not in ctx["tracked_set"] for rel, _, _ in deps):
        return record(c, "not_assessed", reason="Installed licence metadata includes untracked files. "
                      "The tracked checkout fingerprint cannot establish their contents.")
    if not deps:
        return record(c, "not_assessed", reason="No dependency is installed inside the checkout (node_modules, .venv): "
                      "the licences are read from the installed packages' manifests, without a separate tool.")
    own, own_ev = project_license(ctx)
    strong = [d for d in deps if strong_copyleft(d[2])]
    if not strong:
        return record(c, "ok", f"{len(deps)} installed dependency licence(s) read; no strong copyleft licence.",
                      [ev_file(p, n, lic) for p, n, lic in deps[:5]])
    if own and strong_copyleft(own):
        return record(c, "ok", f"{len(strong)} dependency(ies) under strong copyleft, and the project itself is too.",
                      ([own_ev] if own_ev else []) + [ev_file(p, n, lic) for p, n, lic in strong[:5]])
    return record(c, "failed", f"{len(strong)} installed dependency(ies) under a strong copyleft licence "
                  "while the project is not.", [ev_file(p, n, lic) for p, n, lic in strong])


def check_license(ctx: dict, c: dict) -> dict:
    text, ev = project_license(ctx)
    if text and ev:
        return record(c, "ok", f"Licence found in {ev['path']}.", [ev])
    return record(c, "failed", "No licence file and no licence field in the manifest.",
                  [ev_listing(f"{len(ctx['files'])} tracked files; no LICENSE, LICENCE, COPYING or UNLICENSE")])


SCRIPT_CHECKS = {
    "architecture.dependency_manifest": check_manifest,
    "architecture.lockfile": check_lockfile,
    "security.credential_patterns": check_credentials,
    "security.instructions_to_agents": check_agent_instructions,
    "security.sensitive_files_tracked": check_sensitive_files,
    "security.security_policy": lambda ctx, c: presence(ctx, c, r"SECURITY(?:\.\w+)?", "Security policy"),
    "functionality.tests_exist": check_tests_exist,
    "hidden_functions.tracking_sdk": check_tracking,
    "hidden_functions.committed_binaries": check_binaries,
    "performance.benchmarks_exist": check_benchmarks,
    "reliability.ci_configured": check_ci,
    "reliability.runtime_pinned": check_runtime_pinned,
    "privacy.personal_data_files": check_personal_data,
    "support.recent_activity": check_recent,
    "support.bus_factor": check_bus_factor,
    "support.contributing_guide": lambda ctx, c: presence(ctx, c, r"(?:CONTRIBUTING|SUPPORT)(?:\.\w+)?", "Contributing or support guide"),
    "support.changelog": lambda ctx, c: presence(ctx, c, r"(?:CHANGELOG|HISTORY|CHANGES|RELEASES|NEWS)(?:\.\w+)?", "Changelog or release notes"),
    "support.agent_instructions": check_agent_instruction_files,
    "hidden_costs.copyleft_dependencies": check_copyleft,
    "exit.license_present": check_license,
}


# --- analyzers ----------------------------------------------------------------------------------------------

def run_capture(cmd: list[str], cwd: Optional[Path] = None, timeout: int = 900,
                env: Optional[dict] = None) -> tuple[int, str, str, float]:
    start = time.monotonic()
    try:
        p = subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, env={**os.environ, **env} if env else None)
        return p.returncode, p.stdout, p.stderr, time.monotonic() - start
    except subprocess.TimeoutExpired:
        return 124, "", f"timed out after {timeout} s", time.monotonic() - start
    except OSError as e:
        return 127, "", str(e), time.monotonic() - start


def tool_metadata(cat: dict) -> dict:
    return {name: {"installed": None, **{k: spec[k] for k in ("purpose", "install", "network")}}
            for name, spec in cat["analyzers"].items()}


def detect_tools(cat: dict, selected=DEFAULT_TOOLS) -> dict:
    out = tool_metadata(cat)
    for name, spec in cat["analyzers"].items():
        info = out[name]
        if selected is not None and name not in selected:
            continue
        path = shutil.which(name)
        info["installed"] = bool(path)
        if path:
            code, so, se, _ = run_capture([path, *spec["version_args"]], timeout=30,
                                          env=NO_SYFT_UPDATE_CHECK if name == "syft" else None)
            m = re.search(r"\d+\.\d+\.\d+", so + se)
            info.update(path=path, version=m.group(0) if m else "unknown")
    return out


def _major(version: str) -> int:
    m = re.match(r"(\d+)", version or "")
    return int(m.group(1)) if m else 0


# The analyzers read these from the scanned folder; a reviewed repository must not choose its own rules.
ANALYZER_CONFIGS = {".gitleaks.toml", ".gitleaksignore", ".betterleaks.toml", ".betterleaksignore", "osv-scanner.toml",
                    ".osv-scanner.toml", ".syft.yaml", ".syft.yml", ".syft/config.yaml"}


def tracked_copy(repo: Path, files: list[str], dest: Path) -> list[str]:
    """Copies the tracked regular files into dest for the analyzers (no symbolic link, no untracked file, none of the
    analyzers' own configuration files); returns the configuration files left out."""
    left_out = []
    for rel in files:
        src = repo / rel
        if base(rel) in ANALYZER_CONFIGS or rel in ANALYZER_CONFIGS:
            left_out.append(rel)
            continue
        if src.is_symlink() or not src.is_file():
            continue
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, target)
    return left_out


ANALYZER_CONFIG_OF = {"gitleaks": ("gitleaks",), "betterleaks": ("betterleaks", "gitleaks"), "osv-scanner": ("osv-scanner",),
                      "syft": ("syft",)}


def config_note(ctx: dict, tool: str) -> str:
    left = [f for f in ctx.get("left_out") or [] if any(k in f for k in ANALYZER_CONFIG_OF.get(tool, (tool,)))]
    return (f" The repository's own analyzer configuration ({', '.join(left[:3])}) was not used.") if left else ""


def not_installed(c: dict, cat: dict) -> dict:
    hints = "; ".join(f"{t}: {cat['analyzers'][t]['install']}" for t in c["tools"])
    names = " or ".join(c["tools"])
    return record(c, "not_assessed", reason=f"{names} is not installed, so this check was not assessed. Install it "
                  f"to assess it ({hints}). The review installs nothing.")


def tool_failed(c: dict, tool: str, version: str, cmd: str, code: int, err: str) -> dict:
    tail = mask(" ".join(err.strip().splitlines()[-3:]))[:300]
    return record(c, "not_assessed", reason=f"{tool} {version} failed (`{cmd}`, exit {code}): {tail or 'no output'}",
                  tool=tool, tool_version=version)


def scan_secrets(ctx: dict, c: dict, tools: dict, cat: dict) -> dict:
    tool = next((t for t in c["tools"] if tools[t]["installed"]), None)
    if not tool:
        return not_installed(c, cat)
    ver = tools[tool]["version"]
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "leaks.json"
        root = ctx["scan_root"]
        variants = [["dir", str(root)], ["detect", "--no-git", "--source", str(root)]]
        for args in variants:
            cmd = [tools[tool]["path"], *args, "--redact", "--no-banner", "--report-format", "json",
                   "--report-path", str(report)]
            code, so, se, secs = run_capture(cmd)
            if code in (0, 1) and report.is_file():
                break
        shown = f"{tool} {args[0]} . --redact --report-format json"
        if code not in (0, 1) or not report.is_file():
            return tool_failed(c, tool, ver, shown, code, se or so)
        try:
            leaks = json.loads(report.read_text(encoding="utf-8") or "[]") or []
        except ValueError:
            return tool_failed(c, tool, ver, shown, code, "the JSON report could not be read")
    files = set(ctx["files"])
    found = []
    for leak in leaks if isinstance(leaks, list) else []:
        rel = str(leak.get("File", ""))
        try:
            rel = Path(rel).resolve().relative_to(ctx["scan_root"]).as_posix() if Path(rel).is_absolute() \
                else rel.replace("\\", "/")
        except ValueError:
            continue
        rel = rel[2:] if rel.startswith("./") else rel
        if rel not in files:
            continue  # untracked (node_modules, build output) or the review's own folder
        found.append((rel, max(1, int(leak.get("StartLine") or 1)), f"{leak.get('RuleID', 'secret')} (value masked)"))
    found.sort()
    # Gitleaks also scans tracked files beyond our text limit or binaries. In strict mode cite its
    # result for those instead of a line the verifier cannot inspect.
    lines = {path: len(text.splitlines()) for path, text in ctx["texts"] if text} if ctx.get("strict") else None
    hits = [ev_file(rel, n, what) if lines is None or n <= lines.get(rel, 0) else
            {"kind": "command", "command": shown, "exit_code": code, "duration_s": round(secs, 1),
             "output": f"{rel}:{n}: {what}"} for rel, n, what in found]
    if hits:
        return record(c, "failed", f"{tool} reports {len(hits)} secret(s) in {len({rel for rel, _, _ in found})} "
                      "tracked file(s); the values are not copied." + config_note(ctx, tool), hits, tool=tool, tool_version=ver)
    ev = {"kind": "command", "command": shown, "exit_code": code, "duration_s": round(secs, 1),
          "output": "no secret in the tracked files"}
    return record(c, "ok", f"{tool} reports no secret in the tracked files." + config_note(ctx, tool), [ev], tool=tool,
                  tool_version=ver)


def scan_vulns(ctx: dict, c: dict, tools: dict, cat: dict) -> dict:
    tool = "osv-scanner"
    if not tools[tool]["installed"]:
        return not_installed(c, cat)
    ver = tools[tool]["version"]
    root = ctx["scan_root"]
    args = ["scan", "source", "-r", str(root), "--format", "json"] if _major(ver) >= 2 else \
        ["--format", "json", "-r", str(root)]
    shown = "osv-scanner " + ("scan source -r . --format json" if _major(ver) >= 2 else "--format json -r .")
    code, so, se, secs = run_capture([tools[tool]["path"], *args])
    if code == 128 or "no package sources found" in se.lower():
        return record(c, "not_assessed", reason="OSV-Scanner found no lockfile or manifest it can read.",
                      tool=tool, tool_version=ver)
    if code not in (0, 1):
        return tool_failed(c, tool, ver, shown, code, se or so)
    try:
        data = json.loads(so or "{}")
    except ValueError:
        return tool_failed(c, tool, ver, shown, code, "the JSON output could not be read")
    hits, npkg, ids = [], 0, set()
    readable = {path for path, text in ctx["texts"] if text} if ctx.get("strict") else None
    for res in data.get("results") or []:
        src = str((res.get("source") or {}).get("path", ""))
        try:
            rel = Path(src).resolve().relative_to(root).as_posix() if Path(src).is_absolute() else src
        except ValueError:
            rel = src
        lines = []
        for pkg in res.get("packages") or []:
            vulns = [v.get("id") for v in pkg.get("vulnerabilities") or [] if v.get("id")]
            if not vulns:
                continue
            npkg += 1
            ids.update(vulns)
            p = pkg.get("package") or {}
            lines.append(f"{p.get('name')}@{p.get('version')}: {', '.join(sorted(vulns)[:5])}")
        if lines and rel:
            finding = ev_file(rel, 1, "; ".join(lines[:10]))
            # OSV can read tracked lockfiles beyond our text limit. Cite its result
            # without claiming that the verifier can inspect line 1.
            if readable is not None and rel in ctx["tracked_set"] and rel not in readable:
                hits.append({"kind": "command", "command": shown, "exit_code": code,
                             "duration_s": round(secs, 1), "output": f"{rel}: {finding['excerpt']}"})
            else:
                hits.append(finding)
    if npkg:
        return record(c, "failed", f"OSV-Scanner reports {len(ids)} known vulnerability(ies) in {npkg} package(s)."
                      + config_note(ctx, tool),
                      hits or [{"kind": "command", "command": shown, "exit_code": code, "duration_s": round(secs, 1)}],
                      tool=tool, tool_version=ver)
    ev = {"kind": "command", "command": shown, "exit_code": code, "duration_s": round(secs, 1),
          "output": "no known vulnerability"}
    return record(c, "ok", "OSV-Scanner reports no known vulnerability in the dependencies." + config_note(ctx, tool), [ev],
                  tool=tool, tool_version=ver)


NO_SYFT_UPDATE_CHECK = {"SYFT_CHECK_FOR_APP_UPDATE": "false"}


def scan_sbom(ctx: dict, c: dict, tools: dict, cat: dict) -> dict:
    tool = "syft"
    if not tools[tool]["installed"]:
        return not_installed(c, cat)
    ver = tools[tool]["version"]
    root = ctx["scan_root"]
    args = ["scan", f"dir:{root}", "-o", "syft-json"] if _major(ver) >= 1 else [f"dir:{root}", "-o", "json"]
    shown = "syft " + ("scan dir:. -o syft-json" if _major(ver) >= 1 else "dir:. -o json")
    # Measured (#136): Syft 1.57 asks toolbox-data.anchore.io for a newer version on every run unless this is off.
    code, so, se, secs = run_capture([tools[tool]["path"], *args], env=NO_SYFT_UPDATE_CHECK)
    if code != 0:
        return tool_failed(c, tool, ver, shown, code, se or so)
    try:
        n = len(json.loads(so or "{}").get("artifacts") or [])
    except ValueError:
        return tool_failed(c, tool, ver, shown, code, "the JSON output could not be read")
    ev = {"kind": "command", "command": shown, "exit_code": code, "duration_s": round(secs, 1), "output": f"{n} components"}
    if n:
        return record(c, "ok", f"Syft lists {n} component(s).", [ev], tool=tool, tool_version=ver)
    if any(is_manifest(f) for f in ctx["files"]):
        return record(c, "failed", "Syft lists no component although a dependency manifest is tracked.", [ev],
                      tool=tool, tool_version=ver)
    return record(c, "not_assessed", reason="No dependency manifest: there is nothing to inventory.",
                  tool=tool, tool_version=ver)


TOOL_CHECKS = {
    "security.secrets_in_code": scan_secrets,
    "security.dependency_vulnerabilities": scan_vulns,
    "architecture.components_inventory": scan_sbom,
}


# Policies change only specific negative presence checks. Keep the original observation
# and evidence, distinguish an unknown from an explicit exclusion, and never award a pass.
PROFILE_REASONS = {
    "generic": {},
    "cli": {
        "architecture.dependency_manifest": "Check whether this command uses only the standard library.",
        "performance.benchmarks_exist": "Confirm whether this command has a latency or throughput target.",
    },
    "library": {
        "reliability.runtime_pinned": "Check the supported consumer versions and compatibility matrix.",
    },
    "web-service": {
        "performance.benchmarks_exist": "Check service latency and throughput under load.",
    },
    "mobile": {
        "reliability.runtime_pinned": "Verify the platform SDK range in the native build configuration.",
        "performance.benchmarks_exist": "Check device startup and frame timing in platform tooling.",
    },
}


def apply_profile(row: dict, profile: str, files: set) -> None:
    if profile == "generic" or row["status"] != "failed":
        return
    cid = row["check_id"]
    if cid == "support.agent_instructions" and not files.intersection(AGENT_FILES):
        row.update(status="not_assessed", applicable=False,
                   reason=f"{profile}: coding-agent setup is outside the application profile.")
    elif cid in PROFILE_REASONS[profile]:
        note = f"{profile}: {PROFILE_REASONS[profile][cid]}"
        if profile == "web-service":
            row["summary"] += " " + note
        else:
            row.update(status="not_assessed", reason=note, confidence="medium")


def scan(repo: Path, language: str, use_tools: bool = True, strict: bool = False,
         profile: str = "generic", selected=DEFAULT_TOOLS) -> dict:
    if profile not in PROFILE_REASONS:
        raise UsageError("unknown application profile")
    before = snapshot(repo) if strict else None
    cat = load_catalog()
    files = tracked(repo)
    texts = [(f, t) for f in files for t in [read_text(repo, f)] if t is not None]
    date = now_iso()
    ctx = {"repo": repo, "files": files, "tracked_set": set(files), "texts": texts, "sources": sources(files),
           "date": date, "strict": strict}
    tools = detect_tools(cat, selected) if use_tools else tool_metadata(cat)
    done = {c["check_id"]: SCRIPT_CHECKS[c["check_id"]](ctx, c) for c in cat["checks"] if c["decided_by"] == "script"}
    for row in done.values():
        apply_profile(row, profile, ctx["tracked_set"])
    tool_checks = [c for c in cat["checks"] if c["decided_by"] == "tool"]
    with tempfile.TemporaryDirectory() as tmp:
        if any(t["installed"] for t in tools.values()):
            # The analyzers scan a copy of the tracked files: nothing untracked, no link out of the checkout, and
            # none of the repository's own analyzer configuration.
            ctx["scan_root"] = Path(tmp).resolve() / "tracked"
            ctx["scan_root"].mkdir()
            ctx["left_out"] = tracked_copy(repo, files, ctx["scan_root"])
        for c in tool_checks:
            enabled = [t for t in c["tools"] if tools[t]["installed"] is not None]
            if enabled:
                done[c["check_id"]] = TOOL_CHECKS[c["check_id"]](ctx, dict(c, tools=enabled), tools, cat)
            else:
                reason = "No analyzer selected." if use_tools else "Skipped by --no-tools."
                done[c["check_id"]] = record(c, "not_assessed", reason=reason + " Installed analyzers were not checked.")
    checks = [done[c["check_id"]] for c in cat["checks"] if c["check_id"] in done]
    dirty = [ln[3:] for ln in git(repo, "status", "--porcelain", "--untracked-files=no").splitlines() if ln.strip()]
    result = {
        "scan": 1,
        "header": {"schema": 1, "skill_version": plugin_version(), "commit": git(repo, "rev-parse", "HEAD").strip(),
                   "date": date, "repository": repo_name(repo), "language": language},
        "tools": {n: {k: v for k, v in t.items() if k != "path"} for n, t in tools.items()},
        "dirty": dirty,
        "root": str(repo),
        "tracked_files": len(files),
        "checks": mask_all(checks),
    }
    if profile != "generic":
        result["header"]["profile"] = profile
    if strict:
        # A file-presence check can refer to an empty file or binary. Use listing evidence
        # for those paths instead of inventing a first line.
        text_files = {rel for rel, text in texts if text}
        for row in result["checks"]:
            for index, ev in enumerate(row["evidence"]):
                if (ev["kind"] == "file" and ev["path"] in ctx["tracked_set"] and ev["path"] not in text_files
                        and ev["line"] == 1 and not ev.get("excerpt")):
                    row["evidence"][index] = ev_listing(ev["path"])
        if before != snapshot(repo):
            raise UsageError("tracked checkout changed during scan")
        result["header"]["checkout_sha256"] = before
    return result


# --- repository commands ------------------------------------------------------------------------------------

START_APP = re.compile(
    r"(?:^|[\s;&|])(?:npm|yarn|pnpm|bun)\s+(?:run\s+)?(?:start|dev|serve|preview|watch)\b"
    r"|\bdocker(?:-compose|\s+compose)\s+(?:up|run|start)\b|\bdocker\s+run\b|\bmanage\.py\s+runserver\b"
    r"|\bflask\s+run\b|\b(?:uvicorn|gunicorn|hypercorn|nodemon|pm2)\b|\b(?:next|nuxt|vite|astro|remix)\s+(?:dev|start|preview)\b"
    r"|\brails\s+s(?:erver)?\b|\bdotnet\s+run\b|\bcargo\s+run\b|\bgo\s+run\b|\bphp\s+-S\b|\bstreamlit\s+run\b"
    r"|\bhttp\.server\b|\bSimpleHTTPServer\b|\bhttp-server\b|(?:^|[\s;&|])(?:make\s+)?(?:serve|server|start|run|dev|up)\s*$"
    r"|\b(?:mkdocs|jekyll|hugo|eleventy|gatsby|ng|expo|flutter)\s+(?:serve|server|start|develop|run)\b", re.I)


def package_manager(files: set) -> str:
    for lock, pm in (("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn"), ("bun.lockb", "bun"), ("bun.lock", "bun")):
        if lock in files:
            return pm
    return "npm"


def list_commands(repo: Path) -> list[dict]:
    files = set(tracked(repo))
    out: list[dict] = []

    def add(kind: str, command: str, source: str) -> None:
        if not START_APP.search(command) and all(o["command"] != command for o in out):
            out.append({"kind": kind, "command": command, "source": source})

    if "package.json" in files:
        pm = package_manager(files)
        try:
            scripts = json.loads(read_text(repo, "package.json") or "{}").get("scripts") or {}
        except (ValueError, AttributeError):
            scripts = {}
        if isinstance(scripts.get("test"), str) and "no test specified" not in scripts["test"]:
            add("test", f"{pm} test", "package.json")
        if "build" in scripts:
            add("build", f"{pm} run build", "package.json")
        for k in sorted(scripts):
            if "bench" in k:
                add("bench", f"{pm} run {k}", "package.json")
    for mk in ("Makefile", "makefile", "GNUmakefile"):
        if mk in files:
            targets = re.findall(r"^([A-Za-z][\w-]*)\s*:(?!=)", read_text(repo, mk) or "", re.M)
            for t in targets:
                kind = {"test": "test", "tests": "test", "check": "test", "build": "build", "bench": "bench",
                        "benchmark": "bench"}.get(t)
                if kind:
                    add(kind, f"make {t}", mk)
    if any(TEST_FILE.fullmatch(base(f)) and f.endswith(".py") and not vendored(f) for f in files):
        runner = "uv run pytest" if "uv.lock" in files else "poetry run pytest" if "poetry.lock" in files else "python -m pytest"
        add("test", runner, "pyproject.toml" if "pyproject.toml" in files else "tests")
    if "Cargo.toml" in files:
        add("test", "cargo test", "Cargo.toml")
        add("build", "cargo build", "Cargo.toml")
        if any(f.startswith("benches/") for f in files):
            add("bench", "cargo bench", "Cargo.toml")
    if "go.mod" in files:
        add("test", "go test ./...", "go.mod")
        add("build", "go build ./...", "go.mod")
        if any(f.endswith("_test.go") and re.search(r"^func Benchmark", read_text(repo, f) or "", re.M) for f in files):
            add("bench", 'go test -run "^$" -bench . ./...', "go.mod")  # quoted for sh and cmd.exe alike
    if "pom.xml" in files:
        add("test", "mvn -B test", "pom.xml")
        add("build", "mvn -B -DskipTests package", "pom.xml")
    for g in ("build.gradle", "build.gradle.kts"):
        if g in files:
            gw = "./gradlew" if "gradlew" in files else "gradle"
            add("test", f"{gw} test", g)
            add("build", f"{gw} build -x test", g)
    if any(f.endswith((".sln", ".csproj")) and "/" not in f for f in files):
        add("test", "dotnet test", "*.sln / *.csproj")
        add("build", "dotnet build", "*.sln / *.csproj")
    return out


def _words(command: str) -> list[str]:
    try:
        return shlex.split(command)
    except ValueError:
        return [command]


_CLEANUP_WARNING = "Cleanup unconfirmed. Child processes may still be running."


def _kill_tree(p: subprocess.Popen, job) -> bool:
    if windows_job is not None:
        return windows_job.stop(p, job)
    try:
        os.killpg(p.pid, signal.SIGKILL)
        return True
    except OSError:
        try:
            p.kill()
        except OSError:
            pass
        return False


def _collect(p: subprocess.Popen, timeout: int) -> tuple[bytes, int, str]:
    job = None
    try:
        if windows_job is not None:
            job = windows_job.assign(p)
        raw, _ = p.communicate(input=b"1" if windows_job is not None else None, timeout=timeout)
        return raw, p.returncode, ""
    except subprocess.TimeoutExpired:
        stopped = _kill_tree(p, job)
        try:
            raw, _ = p.communicate(timeout=3)
        except (subprocess.TimeoutExpired, OSError):
            raw, stopped = b"", False
        if not stopped:
            # A changed checkout or unwritable receipt can suppress the JSON evidence.
            print(_CLEANUP_WARNING, file=sys.stderr)
        detail = "Process group stopped." if stopped else _CLEANUP_WARNING
        return raw, 124, f"\n(timed out after {timeout} s. {detail})"
    except BaseException:
        # Keep the original interrupt visible even when the host refuses cleanup.
        if not _kill_tree(p, job):
            print(_CLEANUP_WARNING, file=sys.stderr)
        raise
    finally:
        if job is not None:
            windows_job.close(job)


def run_command(repo: Path, words: list[str], timeout: int, other: bool = False) -> dict:
    asked = _words(words[0]) if len(words) == 1 else list(words)
    listed = [c["command"] for c in list_commands(repo)]
    # A listed command runs as listed (its text is quoted for every shell); compared word by word, not by quoting.
    command = next((c for c in listed if _words(c) == asked), None)
    if command is None:
        if len(words) == 1:
            command = words[0]
        elif os.name == "nt":
            command = subprocess.list2cmdline(words)
        else:
            command = " ".join(shlex.quote(w) for w in words)
    if START_APP.search(command):
        raise UsageError(f"refused: `{command}` would start the application; the review never starts the app")
    if not other and command not in listed:
        raise UsageError(f"refused: `{command}` is not one of the repository's listed commands "
                         f"({', '.join(listed) or 'none'}); a command the user named themself needs --other")
    start = time.monotonic()
    if windows_job is not None:
        p = windows_job.start(command, repo)
    else:
        p = subprocess.Popen(command, shell=True, cwd=str(repo), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, start_new_session=True)
    raw, code, note = _collect(p, timeout)
    output = (raw or b"").decode("utf-8", "replace") + note
    tail = "\n".join(output.strip().splitlines()[-30:])[-2000:]
    return {"kind": "command", "command": mask(command), "exit_code": code,
            "duration_s": round(time.monotonic() - start, 1), "output": mask(tail)}


def inspect_source(repo: Path, scan_data: dict, rel: Optional[str], start: int, count: int) -> dict:
    """Expose a bounded, masked view of the strict checkout. Never print raw input on errors."""
    if start < 1 or not 1 <= count <= 100:
        raise UsageError("use a positive start and a count from 1 to 100")
    digest = scan_data.get("header", {}).get("checkout_sha256")
    if not digest or digest != snapshot(repo) or scan_data.get("root") != str(repo):
        raise UsageError("need a strict scan of the current checkout")
    files = tracked(repo)
    offset = start - 1
    if rel is None:
        return {"total": len(files), "files": mask_all(files[offset:offset + count])}
    if rel not in files or mask(rel) != rel or (repo / rel).resolve() != repo / rel:
        raise UsageError("expected an ordinary tracked path from the scan")
    text = read_text(repo, rel)
    if text is None or "PRIVATE KEY-----" in text:
        raise UsageError("unavailable, binary, oversized or private key file")
    # Check the matches themselves before slicing. Masking can preserve line breaks.
    assignment = re.compile(r"""(?i)\b(?:password|passwd|pwd|secret|api[_-]?key|token)\b['"]?\s*[:=]\s*""")
    patterns = [rx for _, rx in engine.SECRET_PATTERNS] + [assignment]
    # A trailing line break also counts when the value starts on the next line.
    if any(m[0].splitlines() != [m[0]] for rx in patterns for m in rx.finditer(text)):
        raise UsageError("cannot safely inspect a multiline credential")
    lines = text.splitlines()
    result = []
    for line in lines[offset:offset + count]:
        if any(rx.search(line) for rx in patterns):
            result.append("[masked]")
        else:
            result.append(line[:500])
    if snapshot(repo) != digest:
        raise UsageError("checkout changed during inspection")
    return {"path": rel, "start": start, "total": len(lines), "lines": result}


# --- assembling and publishing ------------------------------------------------------------------------------

DEFAULT_REASON = {
    "run": "The repository's commands were not run in this review (not approved, or no such command).",
    "web": "No web search in this review (the search phrase was not approved, or the host has no web search).",
    "agent": "The agent did not assess this check in this review.",
    "script": "The scan did not decide this check.",
    "tool": "The scan did not decide this check.",
}
AGENT_KEYS = {"applicable", "check_id", "status", "summary", "evidence", "confidence", "reason", "fix", "fix_prompt", "tool",
              "tool_version"}


HU_REASONS = {
    DEFAULT_REASON["run"]: "A projekt parancsai nem futottak le. Nem volt jóváhagyás vagy megfelelő parancs.",
    DEFAULT_REASON["web"]: "Nem történt webes keresés. Hiányzott a jóváhagyás vagy a keresőeszköz.",
    DEFAULT_REASON["agent"]: "Az ügynök ezt a kérdést nem értékelte.",
    DEFAULT_REASON["script"]: "A vizsgálat nem döntötte el ezt a kérdést.",
    "No source file is tracked.": "Nincs követett forrásfájl.",
    "No source file is tracked, so there is nothing to declare.": "Nincs követett forrásfájl.",
    "No dependency manifest is tracked.": "Nem találtunk követett függőségleírót.",
    "Skipped by --no-tools. Installed analyzers were not checked.": "A --no-tools kapcsoló letiltotta az elemzőket.",
    "No analyzer selected. Installed analyzers were not checked.": "Nincs kiválasztott elemző. A telepítést sem ellenőriztük.",
    "The checkout is a shallow clone: the history is incomplete.": "A klón előzményei hiányosak.",
    "No dependency manifest: there is nothing to inventory.": "Nincs függőségleíró a leltárhoz.",
    "OSV-Scanner found no lockfile or manifest it can read.": "Az OSV-Scanner nem talált olvasható zárolási fájlt vagy leírót.",
    "A quoted test example may contain a real password. Confirm before treating it as synthetic.":
        "Az idézett tesztadat valódi jelszó is lehet. Ellenőrizd az eredetét.",
    "No tracked manifest that declares dependencies in an ecosystem with a lockfile: there is nothing to lock.":
        "A támogatott leírókban nincs zárolható függőség.",
    "Installed licence metadata includes untracked files. The tracked checkout fingerprint cannot establish their contents.":
        "A licencadatok egy része nem követett fájlban van, ezért az ujjlenyomat nem igazolja a tartalmukat.",
    "No dependency is installed inside the checkout (node_modules, .venv): the licences are read from the installed packages' manifests, without a separate tool.":
        "A projektben nem találtunk telepített csomagot, amelynek a licencét ellenőrizhetnénk.",
}


def localize_hu(out: dict, c: dict, messages: dict) -> None:
    """Localize catalog content only. Evidence and user-supplied assessments stay untouched."""
    cid = c["check_id"]
    item = messages[cid]
    out["title"] = item["title"]
    if out.get("fix") == c.get("fix") and item["fix"]:
        out["fix"] = item["fix"]
    reason = out.get("reason", "")
    if reason in CMAKE_HU:
        out["reason"] = CMAKE_HU[reason]
    if reason in HU_REASONS:
        out["reason"] = HU_REASONS[reason]
    if c["decided_by"] not in ("script", "tool"):
        return
    if reason.startswith("Could not determine dependencies in: "):
        out["reason"] = "Nem állapíthatók meg a függőségek ezekből a fájlokból: " + reason.split(": ", 1)[1]
    elif reason.startswith(("cli: ", "library: ", "mobile: ", "web-service: ")):
        profile = reason.split(":")[0]
        explanation = {
            "support.agent_instructions": "Az ügynök beállítása nem része az alkalmazásprofilnak.",
            "architecture.dependency_manifest": "Ellenőrizd, hogy elég-e a szabványos könyvtár.",
            "reliability.runtime_pinned": "Ellenőrizd a támogatott platform- és környezetverziókat.",
            "performance.benchmarks_exist": "Tisztázd a mérési célokat és a platform mérőeszközeit.",
        }
        out["reason"] = f"{profile}: {explanation[cid]}"
    elif " is not installed, so " in reason:
        names, _, hint = reason.partition(" is not installed, so ")
        links = hint.partition("assess it (")[2].removesuffix("). The review installs nothing.")
        out["reason"] = "Hiányzó elemző: " + names.replace(" or ", " vagy ") + ". Telepítési útmutató: " + links
    elif out.get("tool") and " failed (" in reason:
        out["reason"] = reason.replace(" failed (", " hibát jelzett (", 1).replace("exit ", "kilépési kód ")
    summary = out.get("summary")
    if summary:
        sentences = re.split(r"(?<=\.) ", summary)
        if all(s in CMAKE_HU for s in sentences):
            out["summary"] = " ".join(CMAKE_HU[s] for s in sentences)
            return
        status = out["status"]
        if status == "not_assessed" and cid == "security.credential_patterns":
            out["summary"] = "Az idézett tesztadatok kézi ellenőrzést igényelnek."
            return
        text = item["ok" if status == "ok" else "failed"]
        # Keep aggregate counts even when a check exceeds the evidence limit.
        numbers = re.match(r"^(?:(?:Syft lists|OSV-Scanner reports|gitleaks reports|betterleaks reports) )?(\d+) ", summary)
        if numbers:
            labels = {
                "security.credential_patterns": "Érintett sorok" if status == "failed" else "Vizsgált szövegfájlok",
                "security.instructions_to_agents": "Érintett sorok" if status == "failed" else "Vizsgált szövegfájlok",
                "security.dependency_vulnerabilities": "Sérülékenységek",
                "architecture.components_inventory": "Összetevők",
                "architecture.dependency_manifest": "Forrásfájlok" if status != "ok" else "Leírók",
                "hidden_functions.tracking_sdk": "Csomagok" if status == "failed" else "Vizsgált leírók",
                "support.bus_factor": "Szerzők",
                "hidden_costs.copyleft_dependencies": "Függőségek",
            }
            text += f" {labels.get(cid, 'Találatok')}: {numbers.group(1)}."
        if "web-service:" in summary:
            text += " web-service: Mérd meg a válaszidőt és az áteresztőképességet terhelés alatt."
        if "own analyzer configuration" in summary:
            text += " Az elemző a projekt saját beállításait kihagyta."
        if "possible test example" in summary:
            text += " A tesztpéldákat és a generált UUID-ket külön kezeltük."
        out["summary"] = text


def assemble(scan_data: dict, agent: list, language: Optional[str] = None) -> tuple[dict, list[str], list[str]]:
    """(report, errors, filled check IDs)."""
    cat = load_catalog()
    by_id = {c["check_id"]: c for c in cat["checks"]}
    scanned = {r["check_id"]: r for r in scan_data.get("checks", [])}
    errors: list[str] = []
    given: dict[str, dict] = {}
    for i, r in enumerate(agent):
        cid = r.get("check_id") if isinstance(r, dict) else None
        where = f"agent record {i} ({cid})"
        if not isinstance(r, dict) or cid not in by_id:
            errors.append(f"{where}: unknown check_id (the catalog's IDs only)")
            continue
        c = by_id[cid]
        if cid in scanned:
            errors.append(f"{where}: decided by the scan ({c['decided_by']}); the agent cannot override it")
            continue
        if cid in given:
            errors.append(f"{where}: recorded twice")
            continue
        extra = sorted(set(r) - AGENT_KEYS)
        if extra:
            errors.append(f"{where}: unknown key(s) {', '.join(extra)} (the catalog sets dimension, title, severity "
                          "and evidence type)")
        allowed = ("informational", "not_assessed") if informational(c) else ("ok", "failed", "not_assessed")
        if r.get("status") not in allowed:
            errors.append(f"{where}: status must be one of {', '.join(allowed)}")
        given[cid] = r
    lang = language or scan_data["header"]["language"]
    hu = engine.load_json(str(CATALOG_PATH.with_name("hu.json"))) if lang.split("-")[0] == "hu" else None
    checks, filled = [], []
    for c in cat["checks"]:
        cid = c["check_id"]
        r = dict(scanned.get(cid) or given.get(cid) or {})
        if not r:
            r = {"check_id": cid, "status": "not_assessed", "evidence": [], "reason": DEFAULT_REASON[c["decided_by"]]}
            filled.append(cid)
        out = {"dimension": c["dimension"], "check_id": cid, "title": c["title"], "severity": c["severity"],
               "status": r.get("status"), "evidence_type": c["evidence_type"], "evidence": r.get("evidence") or [],
               "confidence": r.get("confidence") or ("high" if c["decided_by"] in ("script", "tool") else "medium")}
        if "applicable" in r:
            out["applicable"] = r["applicable"]
        for key in ("summary", "tool", "tool_version", "reason", "fix", "fix_prompt"):
            if r.get(key):
                out[key] = r[key]
        if out["status"] == "failed" and not out.get("fix"):
            out["fix"] = c["fix"]
        if out["status"] == "not_assessed" and "applicable" not in out and not out.get("reason"):
            out["reason"] = DEFAULT_REASON[c["decided_by"]]
        if hu:
            localize_hu(out, c, hu)
        checks.append(out)
    header = dict(scan_data["header"])
    if language:
        header["language"] = language
    report = mask_all(dict(header, checks=checks))
    errors += [engine.format_error("report", e) for e in engine.validate(report)]
    return report, errors, filled


def _when(report: dict) -> datetime:
    text = report["date"].replace("Z", "+00:00")
    try:
        d = datetime.fromisoformat(text)
    except ValueError:
        d = datetime.fromisoformat(text[:10])
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def previous_report(folder: Path, repository: str, exclude: set) -> Optional[tuple[Path, dict]]:
    best = None
    for p in sorted(folder.glob("*.json")):
        if p.resolve() in exclude:
            continue
        try:
            r = engine.load_json(str(p))
        except engine.UsageError:
            continue
        if engine.validate(r) or r.get("repository") != repository:
            continue
        key = (_when(r), p.name)
        if best is None or key > best[0]:
            best = (key, p, r)
    return (best[1], best[2]) if best else None


def publish(report_path: str, repo: Path, use_previous: bool = True, *, report: Optional[dict] = None) -> dict:
    if report is None:
        report = engine.load_report(report_path)
    folder = repo / OUT_DIR
    if folder.resolve() != folder:
        raise UsageError("report folder must not be redirected")
    stem = f"{report['date'][:10]}-{report['commit'][:7]}"
    n, name = 1, stem
    while (folder / f"{name}.json").exists() or (folder / f"{name}.html").exists():
        n += 1
        name = f"{stem}-{n}"
    prev = previous_report(folder, report["repository"], set()) if use_previous and folder.is_dir() else None
    folder.mkdir(parents=True, exist_ok=True)
    json_path, html_path = folder / f"{name}.json", folder / f"{name}.html"
    rendered = engine.render(report, prev[1] if prev else None)
    digests = {}
    for path, content in ((json_path, json.dumps(report, ensure_ascii=False, indent=2) + "\n"),
                          (html_path, rendered)):
        data = content.encode("utf-8")
        with path.open("xb") as fh:
            fh.write(data)
        if path.read_bytes() != data:
            raise UsageError("published bytes differ from the generated report")
        digests[path.suffix[1:]] = hashlib.sha256(data).hexdigest()
    if engine.load_report(str(json_path)) != report:
        raise UsageError("published JSON does not match the validated report")
    result = {"sha256": digests, "json": json_path.relative_to(repo).as_posix(), "html": html_path.relative_to(repo).as_posix(),
              "levels": engine.levels(report), "coverage": engine.coverage(report), "previous": None}
    if prev:
        cmp = engine.compare(prev[1], report)
        result["previous"] = {"file": prev[0].relative_to(repo).as_posix(), "profiles": cmp["profiles"],
                              **{k: len(cmp[k]) for k in (*engine.FINDING_GROUPS, "unchanged", "other_changes")},
                              **{f"{k}_ids": sorted({it["check_id"] for it in cmp[k]})
                                 for k in (*engine.FINDING_GROUPS, "other_changes")}}
    return result


def repeat(reports: list[dict]) -> dict:
    cat = {c["check_id"]: c for c in load_catalog()["checks"]}
    commits = {r["commit"] for r in reports}
    deterministic, judged = [], []
    profiles = [r.get("profile", "generic") for r in reports]
    if len(set(profiles)) > 1:
        deterministic.append({"check_id": "profile", "statuses": profiles})
    ids = sorted({c["check_id"] for r in reports for c in r["checks"]})
    for cid in ids:
        recs = [next((c for c in r["checks"] if c["check_id"] == cid), None) for r in reports]
        by = cat.get(cid, {}).get("decided_by", "agent")
        statuses = [engine.display_status(c) if c else None for c in recs]
        changed = len(set(statuses)) > 1 or len({frozenset(engine.fingerprints(c)) for c in recs}) > 1
        if by in ("script", "tool"):
            # Translated summaries are not comparable across languages.
            summaries = {}
            for report, row in zip(reports, recs):
                summaries.setdefault(report.get("language"), set()).add(row and row.get("summary"))
            if changed or any(len(values) > 1 for values in summaries.values()):
                deterministic.append({"check_id": cid, "statuses": statuses})
        elif changed:
            judged.append({"check_id": cid, "decided_by": by, "statuses": statuses})
    return {"reports": len(reports), "same_commit": len(commits) == 1,
            "deterministic_differences": deterministic, "judged_differences": judged}


# --- local evidence verification ---------------------------------------------------------------------------

def snapshot(repo: Path) -> str:
    """Bind HEAD, the index and tracked working bytes, even on an already dirty checkout."""
    digest = hashlib.sha256()
    digest.update(git(repo, "rev-parse", "HEAD").encode())
    digest.update(git(repo, "ls-files", "-s", "-z").encode())
    for rel in tracked(repo):
        path = repo / rel
        if path.parent.resolve() != path.parent:
            raise UsageError("cannot verify a tracked path through a symbolic link")
        try:
            if path.is_symlink():
                value = b"link:" + os.fsencode(os.readlink(path))
            elif path.is_file():
                content = hashlib.sha256()
                with path.open("rb") as f:
                    for part in iter(lambda: f.read(1024 * 1024), b""):
                        content.update(part)
                value = b"file:" + content.digest() + bytes([bool(path.stat().st_mode & 0o111)])
            elif not path.exists():
                value = b"missing"
            else:
                raise UsageError("strict mode requires regular tracked files, not nested checkouts")
        except OSError as e:
            raise UsageError(f"cannot fingerprint tracked files: {e.strerror}") from None
        digest.update(hashlib.sha256(value).digest())
    return digest.hexdigest()


RUN_TYPES = {"functionality.tests_pass": "test", "performance.tests_duration": "test",
             "functionality.build_succeeds": "build", "performance.benchmarks_run": "bench"}


def test_counts(output: str, command: str = "") -> Optional[dict]:
    """Recognize common test summaries. Unknown formats must not silently pass."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", output)
    # Normalize Windows separators before shlex can consume them as escapes.
    # Only the first word identifies the runner, never a wrapper's argument.
    try:
        words = shlex.split(command.replace("\\", "/")) if "ctest" in command.lower() else []
    except ValueError:
        return None
    if words and words[0].rsplit("/", 1)[-1].lower() in ("ctest", "ctest.exe"):
        # A CTest listing, nested runner output or a skipped test cannot prove a complete run.
        if re.search(r"[;&|<>$`\r\n]", command) or any(
                arg.partition("=")[0] in ("-N", "--show-only") for arg in words[1:]):
            return None
        summaries = re.findall(r"(?m)^(\d{1,3})% tests passed, (\d{1,9}) tests failed out of (\d{1,9})\s*$", text)
        if len(summaries) != 1 or re.search(r"(?i)\b(?:skipped|not run|did not run|disabled)\b", text):
            return None
        percent, failed, total = map(int, summaries[0])
        if not total or failed > total or percent > 100 or (percent == 100) != (failed == 0):
            return None
        if abs(percent * total - 100 * (total - failed)) > total:
            return None
        return {"passed": total - failed, "failed": failed}
    passed = re.findall(r"\b(\d+) passed\b", text)
    failures = re.findall(r"\b(\d+) (?:failed|errors?)\b", text)
    if passed or failures:
        return {"passed": sum(map(int, passed)), "failed": sum(map(int, failures))}
    tap = dict(re.findall(r"(?m)^# (pass|fail) (\d+)\s*$", text))
    if "pass" in tap and "fail" in tap:
        return {"passed": int(tap["pass"]), "failed": int(tap["fail"])}
    run = re.search(r"(?m)^Ran (\d+) tests? in ", text)
    if run and re.search(r"(?m)^OK\s*$", text):
        return {"passed": int(run.group(1)), "failed": 0}
    return None


def run_receipt(repo: Path, args) -> dict:
    dest = Path(args.receipt).resolve()
    if repo == dest or repo in dest.parents or dest.exists():
        raise UsageError("use a new receipt file outside the checkout")
    before = snapshot(repo)
    listed = list_commands(repo)
    kind = next((c["kind"] for c in listed if _words(c["command"]) ==
                 (_words(args.words[0]) if len(args.words) == 1 else args.words)), None)
    if not kind and args.other:
        kind = args.kind
    if not kind or (args.kind and args.kind != kind):
        raise UsageError("use the listed command kind, or --other --kind test|build|bench")
    ev = run_command(repo, args.words, args.timeout, args.other)
    if snapshot(repo) != before:
        raise UsageError("checkout changed during the command, no receipt issued")
    receipt = {"snapshot": before, "kind": kind, "result": ev}
    if kind == "test":
        receipt["counts"] = test_counts(ev["output"], ev["command"])
    try:
        with dest.open("x", encoding="utf-8") as f:
            json.dump(receipt, f, indent=2)
    except OSError as e:
        raise UsageError(f"cannot write receipt: {e.strerror}") from None
    return ev


def command_problem(rec: dict, ev: dict, receipts: list, fingerprint: str) -> Optional[str]:
    cid = rec["check_id"]
    kind = RUN_TYPES.get(cid)
    receipt = next((r for r in receipts if isinstance(r, dict) and r.get("snapshot") == fingerprint
                    and r.get("kind") == kind and r.get("result") == ev), None)
    if not kind or not receipt:
        return "no matching command receipt for this checkout and check"
    if cid != "performance.tests_duration" and rec["status"] == "ok" and ev["exit_code"] != 0:
        return "a failed command cannot support a pass"
    if ev["duration_s"] < 0 or not math.isfinite(ev["duration_s"]):
        return "invalid duration"
    if kind == "test":
        counts = test_counts(ev.get("output", ""), ev.get("command", ""))
        if "counts" not in receipt or counts != receipt["counts"]:
            return "missing or inconsistent test counts"
        if not counts or not sum(counts.values()):
            # A failed collection or compilation can preclude any test summary.
            # It proves neither successful execution nor a suite duration.
            if (cid == "functionality.tests_pass" and rec["status"] == "failed"
                    and ev["exit_code"] not in (126, 127) and (counts or ev["exit_code"] != 0)):
                return None
            return "missing or empty test counts"
        if (cid == "functionality.tests_pass" and rec["status"] == "failed"
                and not counts["failed"] and ev["exit_code"] == 0):
            return "a clean test result contradicts the failure"
        if cid == "functionality.tests_pass" and rec["status"] == "ok" and counts["failed"]:
            return "test failures contradict the pass"
        if cid == "performance.tests_duration" and (ev["duration_s"] <= 600) != (rec["status"] == "ok"):
            return "duration contradicts the verdict"
    return None


def strict_errors(repo: Path, report: dict, scan_data: dict, receipts: list) -> list[str]:
    """Check consistency with trusted local scan/receipt files. No command is re-executed."""
    fingerprint = snapshot(repo)
    if not isinstance(scan_data, dict) or not isinstance(scan_data.get("header"), dict):
        return ["missing scan header"]
    header = scan_data["header"]
    if (fingerprint != header.get("checkout_sha256") or fingerprint != report.get("checkout_sha256")
            or report["commit"] != git(repo, "rev-parse", "HEAD").strip()
            or report["repository"] != mask(repo_name(repo))
            or report.get("profile") != header.get("profile")
            or any(report[k] != header.get(k) for k in ("commit", "repository", "date", "skill_version"))):
        return ["checkout or scan mismatch: repeat the strict scan and approved commands"]
    catalog = {c["check_id"]: c for c in load_catalog()["checks"]}
    if {r["check_id"] for r in report["checks"]} != set(catalog):
        return ["report does not cover the current catalog"]
    scanned = scan_data.get("checks")
    if not isinstance(scanned, list) or not all(isinstance(row, dict) for row in scanned):
        return ["invalid scan records"]
    fixed = {cid for cid, c in catalog.items() if c["decided_by"] in ("script", "tool")}
    if len(scanned) != len(fixed) or any(not isinstance(row.get("check_id"), str) for row in scanned) or {
            row["check_id"] for row in scanned} != fixed:
        return ["scan does not cover the current script and tool checks"]
    baseline, errors, _ = assemble(scan_data, [], report["language"])
    if errors:
        return ["invalid scan records"]
    source = {r["check_id"]: r for r in baseline["checks"]}
    files = set(tracked(repo))
    for rec in report["checks"]:
        cid = rec["check_id"]
        check = catalog[cid]
        if any(rec[k] != source[cid][k] for k in ("dimension", "severity", "title", "evidence_type")):
            errors.append(f"{cid}: catalog metadata mismatch")
        if cid in fixed and rec != source[cid]:
            errors.append(f"{cid}: differs from scan")
        if cid not in fixed:
            allowed = ("informational", "not_assessed") if informational(check) else ("ok", "failed", "not_assessed")
            if rec["status"] not in allowed or (rec["status"] == "informational" and not rec["evidence"]):
                errors.append(f"{cid}: invalid status or missing web evidence")
        for ev in rec["evidence"]:
            expected = {"run": "command", "web": "url", "agent": "file"}.get(check["decided_by"])
            if expected and ev["kind"] != expected:
                errors.append(f"{cid}: expected {expected} evidence")
                continue
            if ev["kind"] == "file":
                path = ev["path"]
                text = read_text(repo, path) if path in files else None
                if text is None or ev.get("end_line", ev["line"]) > len(text.splitlines()):
                    errors.append(f"{cid}: file is not tracked text or range is outside it")
            elif check["decided_by"] == "run":
                problem = command_problem(rec, ev, receipts, fingerprint)
                if problem:
                    errors.append(f"{cid}: {problem}")
    if snapshot(repo) != fingerprint:
        errors.append("checkout changed during verification")
    return errors


# --- command line -------------------------------------------------------------------------------------------

def analyzer_options(parser):
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--no-tools", action="store_true", help="skip all analyzer probes and scans")
    group.add_argument("--tool", action="append", choices=tuple(load_catalog()["analyzers"]),
                       help="allow only this analyzer (repeat for each approved tool)")


def main(argv: Optional[list] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="review.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", metavar="{catalog,tools,commands,run,scan,inspect,assemble,publish,repeat}")
    sub.required = True
    p = sub.add_parser("catalog")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("tools", allow_abbrev=False)
    analyzer_options(p)
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("commands")
    p.add_argument("repo")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("run", usage="review.py run <repo> [options] -- <command…>")
    p.add_argument("repo")
    p.add_argument("--timeout", type=int, default=900)
    p.add_argument("--other", action="store_true", help="a command the user named themself, not one `commands` lists")
    p.add_argument("--receipt", help="save a local command receipt outside the repository")
    p.add_argument("--kind", choices=("test", "build", "bench"))
    p = sub.add_parser("scan", allow_abbrev=False)
    p.add_argument("--strict", action="store_true", help="bind to HEAD, the index and tracked working bytes")
    p.add_argument("repo")
    p.add_argument("-o", "--output", required=True)
    p.add_argument("--language", default="en")
    p.add_argument("--profile", choices=tuple(PROFILE_REASONS), default="generic", help="application review context")
    analyzer_options(p)
    p = sub.add_parser("inspect", allow_abbrev=False)
    p.add_argument("repo")
    p.add_argument("--scan", required=True, help="strict local scan")
    p.add_argument("--path", help="exact tracked path, omit for a page of file names")
    p.add_argument("--start", type=int, default=1)
    p.add_argument("--count", type=int, default=40)
    p = sub.add_parser("assemble")
    p.add_argument("scan")
    p.add_argument("--agent", help="the agent's records: {\"checks\": [...]} or a list")
    p.add_argument("--language")
    p.add_argument("-o", "--output", required=True)
    p = sub.add_parser("publish")
    p.add_argument("--json", action="store_true", help="return verified strict output paths and SHA-256 digests")
    p.add_argument("report")
    p.add_argument("--repo", required=True)
    p.add_argument("--no-previous", action="store_true")
    p.add_argument("--strict", action="store_true", help="check the report against local scan and receipts")
    p.add_argument("--scan", help="original strict scan file")
    p.add_argument("--receipt", action="append", default=[], help="one per approved command")
    p = sub.add_parser("repeat")
    p.add_argument("reports", nargs="+")
    p.add_argument("--json", action="store_true")
    args = list(sys.argv[1:] if argv is None else argv)
    # `run`'s command comes after `--`; it is split off here, because argparse handles `--` before a subcommand's
    # positionals differently from one Python version to the next (3.9–3.12 reject what 3.13 accepts).
    words: list[str] = []
    if args and args[0] == "run" and "--" in args:
        i = args.index("--")
        args, words = args[:i], args[i + 1:]
    a = ap.parse_args(args)
    a.words = words

    try:
        if a.cmd == "catalog":
            cat = load_catalog()
            errs = catalog_errors(cat)
            if a.json:
                print(json.dumps({"valid": not errs, "errors": errs, "checks": cat["checks"]}, ensure_ascii=False, indent=2))
            else:
                for e in errs:
                    print(f"error: {e}")
                for dim in engine.DIMENSIONS:
                    cs = [c for c in cat["checks"] if c["dimension"] == dim]
                    print(f"{dim}: {len(cs)} — " + ", ".join(f"{c['check_id'].split('.', 1)[1]} ({c['decided_by']})" for c in cs))
                print(f"{len(cat['checks'])} check(s) · {len(errs)} error(s)")
            return 1 if errs else 0
        if a.cmd == "tools":
            tools = detect_tools(load_catalog(), () if a.no_tools else a.tool or DEFAULT_TOOLS)
            if a.json:
                print(json.dumps(tools, ensure_ascii=False, indent=2))
            else:
                for n, t in tools.items():
                    state = "skipped"
                    if t["installed"] is not None:
                        state = f"{t['version']} ({t['path']})" if t["installed"] else f"not installed — {t['install']}"
                    print(f"{n} [{t['purpose']}]: {state}")
            return 0
        if a.cmd == "commands":
            cmds = list_commands(repo_root(a.repo))
            if a.json:
                print(json.dumps(cmds, ensure_ascii=False, indent=2))
            else:
                for c in cmds:
                    print(f"{c['kind']}: {c['command']}  ({c['source']})")
                if not cmds:
                    print("no test, build or benchmark command found")
            return 0
        if a.cmd == "run":
            if not a.words:
                raise UsageError("run: give the command after --")
            for name in ("SIGTERM", "SIGHUP"):
                if hasattr(signal, name):
                    signal.signal(getattr(signal, name), lambda signum, frame: sys.exit(128 + signum))
            repo = repo_root(a.repo)
            ev = run_receipt(repo, a) if a.receipt else run_command(repo, a.words, a.timeout, a.other)
            print(json.dumps(ev, ensure_ascii=False, indent=2))
            return 0
        if a.cmd == "scan":
            repo = repo_root(a.repo)
            data = scan(repo, a.language, not a.no_tools, strict=a.strict, profile=a.profile, selected=a.tool or DEFAULT_TOOLS)
            out = Path(a.output).resolve()
            if out == repo or repo in out.parents:
                raise UsageError("write the scan outside the repository (the review changes nothing in it but "
                                 f"{OUT_DIR}/)")
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            counts = {}
            for r in data["checks"]:
                counts[r["status"]] = counts.get(r["status"], 0) + 1
            print(f"Profile: {a.profile}")
            print(f"wrote {a.output}: {len(data['checks'])} scanned check(s) "
                  + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
            for n, t in data["tools"].items():
                state = "skipped" if t["installed"] is None else t.get("version") if t["installed"] else "not installed"
                print(f"  {n}: {state}")
            if data["dirty"]:
                print(f"note: {len(data['dirty'])} tracked file(s) differ from the commit; the scan read the working tree")
            return 0
        if a.cmd == "inspect":
            view = inspect_source(repo_root(a.repo), engine.load_json(a.scan), a.path, a.start, a.count)
            print(json.dumps(view, ensure_ascii=False))
            return 0
        if a.cmd == "assemble":
            scan_data = engine.load_json(a.scan)
            agent: Any = engine.load_json(a.agent) if a.agent else []
            if isinstance(agent, dict):
                agent = agent.get("checks", [])
            report, errs, filled = assemble(scan_data, agent if isinstance(agent, list) else [], a.language)
            out = Path(a.output).resolve()
            root = Path(scan_data["root"]).resolve() if scan_data.get("root") else None
            if root and (out == root or root in out.parents):
                raise UsageError("write the assembled report outside the repository; `publish` puts it into "
                                 f"{OUT_DIR}/")
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            for e in errs:
                print(f"error: {e}")
            if filled:
                print(f"not recorded, filled as not_assessed ({len(filled)}): {', '.join(filled)}")
            print(f"wrote {a.output}: {len(report['checks'])} check(s) · {len(errs)} error(s)")
            return 1 if errs else 0
        if a.cmd == "publish":
            root = repo_root(a.repo)
            report = engine.load_report(a.report)
            if a.strict or a.scan or a.receipt:
                if not a.scan:
                    raise UsageError("strict publication requires --scan")
                errors = strict_errors(root, report, engine.load_json(a.scan),
                                       [engine.load_json(path) for path in a.receipt])
                if errors:
                    for error in errors:
                        print(f"error: {error}")
                    return 1
                if not a.json:
                    print("Evidence matched local checkout and records. Publisher identity is unverified.")
            elif a.json:
                raise UsageError("machine-readable publication requires a strict scan")
            else:
                print("Offline publication: evidence provenance unverified.")
            res = publish(a.report, root, not a.no_previous, report=report)
            if a.json:
                for key in ("json", "html"):
                    res[key] = (root / res[key]).as_posix()
                print(json.dumps(res, ensure_ascii=False))
                return 0
            print(f"wrote {(root / res['json']).as_posix()}\nwrote {(root / res['html']).as_posix()}")
            for dim, lv in res["levels"].items():
                print(f"  {dim}: {lv} · {engine.fraction(res['coverage'][dim])}")
            if res["previous"]:
                pv = res["previous"]
                before, after = pv["profiles"]
                if before != after:
                    print(f"Profile: {before} -> {after}. Status changes are shown separately.")
                groups = (*engine.FINDING_GROUPS, "other_changes")
                counts = ", ".join(f"{k.replace('_', ' ')} {pv[k]}" for k in groups)
                print(f"compared with {pv['file']}: {counts}")
                for k in groups:
                    if pv[f"{k}_ids"]:
                        print(f"  {k.replace('_', ' ')}: {', '.join(pv[f'{k}_ids'])}")
            else:
                print("no earlier report of this repository: no comparison")
            return 0
        if a.cmd == "repeat":
            res = repeat([engine.load_report(p) for p in a.reports])
            if a.json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                print(f"{res['reports']} report(s), same commit: {'yes' if res['same_commit'] else 'NO'}")
                print(f"script and tool checks that differ: {len(res['deterministic_differences'])}")
                for d in res["deterministic_differences"]:
                    print(f"  {d['check_id']}: {' / '.join(map(str, d['statuses']))}")
                print(f"agent-judged checks that differ: {len(res['judged_differences'])}")
                for d in res["judged_differences"]:
                    print(f"  {d['check_id']} ({d['decided_by']}): {' / '.join(map(str, d['statuses']))}")
            return 0 if not res["deterministic_differences"] and res["same_commit"] else 1
    except engine.InvalidReport as e:
        for err in e.errors:
            print(f"error: {engine.format_error(e.path, err)}", file=sys.stderr)
        print(f"{e.path}: invalid report ({len(e.errors)} error(s))", file=sys.stderr)
        return 1
    except (UsageError, engine.UsageError, OSError) as e:
        print(f"error: {mask(str(e))}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    sys.exit(main())
