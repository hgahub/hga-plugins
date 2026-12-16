"""Reproduce the labelled script-check pilot. No fixture code or external analyzer runs."""
import hashlib
import json
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins/hga/skills/app-review/scripts"))
import review  # noqa: E402

TINY = ROOT / "smoke-test/fixtures/tiny-app"
BASE = {
    "cli": {name: (TINY / name).read_text(encoding="utf-8")
            for name in ("todo.py", "tests/test_todo.py", "README.md")},
    "library": {"pyproject.toml": '[project]\nname = "units"', "src/units.py": "def cm(m): return m * 100"},
    "web-service": {"package.json": '{"name":"api"}', "server.js": "require('http').createServer().listen(8000)"},
    "mobile": {"build.gradle.kts": "android { compileSdk = 35 }", "MainActivity.kt": "class MainActivity : Activity()"},
    "desktop": {
        "main.cpp": '#include <QApplication>\nint main(int argc, char **argv) { QApplication a(argc, argv); return 0; }\n',
        "README.md": '# Local test fixture\nQt6 and CMake are required.\n',
    },
}
QT = """cmake_minimum_required(VERSION 3.22)
project(Sample LANGUAGES CXX)
find_package(Qt6 REQUIRED COMPONENTS Widgets)
add_executable(sample main.cpp)
target_link_libraries(sample PRIVATE Qt6::Widgets)
enable_testing()
add_test(NAME starts COMMAND sample -platform offscreen)
"""
MANIFEST = "architecture.dependency_manifest"
TESTS = "functionality.tests_exist"
CRED = "security.credential_patterns"
BENCH = "performance.benchmarks_exist"
PIN = "reliability.runtime_pinned"
TRACK = "hidden_functions.tracking_sdk"
AGENT = "support.agent_instructions"
KEY = "ghp_" + "Z" * 36
PASSWORD = "password = " + "sample4672"
UUID = "token = " + "uuid.uuid4().hex"

# ID, focus check, proposed alert label, intent, fixture overrides. Labels are independent of observed decisions.
CASES = [
    ("cli-1", CRED, True, "Hardcoded token in settings", {"config.py": f'key = "{KEY}"'}),
    ("cli-2", CRED, False, "Generated lock identifier", {"lock.py": "import uuid\n" + UUID}),
    ("cli-3", CRED, False, "Quoted parser input", {"test_parse.py": f'parse("{PASSWORD}")'}),
    ("cli-4", "architecture.dependency_manifest", False, "Standard library only", {}),
    ("cli-5", BENCH, False, "Local to-do list without a performance target", {}),
    ("cli-6", AGENT, False, "No coding agent used", {}),
    ("library-1", CRED, True, "Password assigned in integration test", {"test_db.py": "password = " + '"dbpass482"'}),
    ("library-2", CRED, False, "Synthetic token in masking test", {"test_mask.py": f'mask("{KEY}")'}),
    ("library-3", CRED, False, "Generated request identifier", {"src/id.py": "import uuid\n" + UUID.removesuffix(".hex")}),
    ("library-4", PIN, False, "Consumer selects runtime", {}),
    ("library-5", AGENT, True, "Empty instructions file", {"AGENTS.md": " "}),
    ("library-6", TRACK, False, "No analytics dependency", {}),
    ("web-service-1", CRED, True, "Server credential", {"config.js": f'const auth = "{KEY}"'}),
    ("web-service-2", CRED, False, "Ordinary request identifier", {"id.js": "const requestId = 12345678"}),
    ("web-service-3", TRACK, True, "Analytics dependency", {"package.json": '{"dependencies":{"posthog-node":"1"}}'}),
    ("web-service-4", BENCH, True, "No load benchmark for latency target", {}),
    ("web-service-5", BENCH, False, "Load benchmark present", {"bench/load.js": "runLoad()"}),
    ("web-service-6", PIN, True, "Deployment runtime unspecified", {}),
    ("mobile-1", CRED, True, "Hardcoded app credential", {"Config.kt": f'val key = "{KEY}"'}),
    ("mobile-2", CRED, False, "Ordinary build identifier", {"Version.kt": "val buildId = 12345678"}),
    ("mobile-3", TRACK, True, "Android analytics SDK", {"build.gradle.kts": 'implementation("com.google.firebase:firebase-analytics")'}),
    ("mobile-4", TRACK, False, "No analytics SDK", {}),
    ("mobile-5", PIN, False, "Platform SDK in Gradle", {}),
    ("mobile-6", BENCH, True, "Missing startup benchmark for launch target", {}),
    ("desktop-1", MANIFEST, False, "Qt Widgets package request", {"CMakeLists.txt": QT}),
    ("desktop-2", TESTS, False, "Qt offscreen test declaration", {"CMakeLists.txt": QT}),
    ("desktop-3", TESTS, False, "Test behind a build option",
     {"CMakeLists.txt": "if(BUILD_TESTING)\n  add_test(NAME unit COMMAND check)\nendif()"}),
    ("desktop-4", MANIFEST, True, "Commented package request", {"CMakeLists.txt": "# find_package(Qt6)"}),
    ("desktop-5", TESTS, True, "Disabled registration", {"CMakeLists.txt": "if(OFF)\nadd_test(unit check)\nendif()"}),
    ("desktop-6", TESTS, True, "Testing enabled without a test", {"CMakeLists.txt": "enable_testing()"}),
    ("desktop-7", MANIFEST, False, "Computed package name",
     {"CMakeLists.txt": "set(pkg Qt6)\nfind_package(${pkg})"}),
    ("desktop-8", TESTS, False, "Computed test name",
     {"CMakeLists.txt": "set(id unit)\nadd_test(NAME ${id} COMMAND check)"}),
]


class Observation(NamedTuple):
    case: str
    profile: str
    check: str
    intent: str
    alert: bool
    status: str
    digest: str
    approved: bool


def measure(approvals=None):
    catalog = {c["check_id"]: c for c in review.load_catalog()["checks"]}
    if approvals is None:
        approvals = json.loads((ROOT / "docs/review-approvals.json").read_text(encoding="utf-8"))
    rows = []
    for case, check, alert, intent, changes in CASES:
        profile = case.rsplit("-", 1)[0]
        files = {**BASE[profile], **changes}
        data = json.dumps([case, check, alert, intent, files], sort_keys=True).encode()
        digest = hashlib.sha256(data).hexdigest()
        approved = approvals.get(case)
        if case in approvals and (not isinstance(approved, dict) or approved.get("sha256") != digest
                                  or not isinstance(approved.get("source"), str) or not approved["source"].strip()):
            raise ValueError(f"{case}: stale approval or missing owner decision reference")
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in files.items():
                path = Path(tmp) / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
            ctx = dict(repo=Path(tmp), files=list(files), tracked_set=set(files),
                       texts=list(files.items()), sources=review.sources(list(files)))
            row = review.SCRIPT_CHECKS[check](ctx, catalog[check])
            review.apply_profile(row, "generic" if profile == "desktop" else profile, set(files))
        status = "excluded" if row.get("applicable") is False else row["status"]
        rows.append(Observation(case, profile, check, intent, alert, status, digest, bool(approved)))
    ids = {row.case for row in rows}
    if len(ids) != len(rows) or set(approvals) - ids:
        raise ValueError("Duplicate case or unknown approval ID")
    return rows


def fraction(n, total):
    return f"{n}/{total} ({n / total:.0%})" if total else "undefined"


def markdown(rows):
    count = sum(row.approved for row in rows)
    lines = [
        "# Application profile calibration", "",
        "Reproduce with `python3 scripts/review_calibration.py`. Each synthetic case labels one script check. "
        "These counts describe the fixtures only. They do not estimate accuracy on real applications.", "",
        f"Owner-approved examples: **{count}** (minimum 15 before any accuracy claim). "
        "Record explicit decisions in `docs/review-approvals.json`, keyed by case ID, with "
        "`sha256` from the table and `source` linking the owner's decision. Changed inputs or labels invalidate approval.", "",
        "Precision counts correct alerts among failures. Decision coverage counts passes and failures among all "
        "labels, including pending and excluded cases in the denominator. Misses are positive labels marked OK. "
        "Pending positives are shown separately. This differs from dimension coverage in application reports.", "",
        "Explicit application profiles exclude absent coding-agent instructions. Tracked but unusable instructions "
        "still fail. CLI dependency manifests and benchmarks, library runtime pins, and mobile runtime pins and "
        "benchmarks need additional context when absent. Missing web-service benchmarks remain alerts. "
        "The generic default keeps the original presence checks.", "",
        "Desktop is a fixture group using the generic profile. Its proposed labels concern source declarations only. "
        "A conditional declaration counts as present. Computed names require further assessment. "
        "See the [before/after comparison](cmake-review.md) for the baseline and limits.", "",
        "| Profile | Precision | Decision coverage | False alerts | Misses | Pending (positive) | Excluded |",
        "|---|---|---|---|---|---|---|",
    ]
    for profile in BASE:
        pairs = [(r.alert, r.status) for r in rows if r.profile == profile]
        tp, fp = (pairs.count((flag, "failed")) for flag in (True, False))
        pending = sum(status == "not_assessed" for _, status in pairs)
        excluded = sum(status == "excluded" for _, status in pairs)
        coverage = fraction(sum(status in ("ok", "failed") for _, status in pairs), len(pairs))
        lines.append(f"| {profile} | {fraction(tp, tp + fp)} | {coverage} | {fp} | {pairs.count((True, 'ok'))} "
                     f"| {pending} ({pairs.count((True, 'not_assessed'))}) | {excluded} |")
    lines += ["", "The masking test deliberately keeps a realistic token visible to the scanner. "
              "A filename alone cannot establish that a token is synthetic. The mobile startup target "
              "is known to the labeller but cannot be inferred from the file list.", "",
              "| Case | Check | Scenario | Alert expected | Observed | Approved | Input SHA-256 |",
              "|---|---|---|---|---|---|---|"]
    for case, _, check, intent, alert, status, digest, approved in rows:
        lines.append(f"| {case} | {check} | {intent} | {'yes' if alert else 'no'} | {status} | "
                     f"{'yes' if approved else 'no'} | `{digest}` |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    print(markdown(measure()), end="")
