"""Exercise the Desktop artifact without importing the development plugin."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
BUILDER = ROOT / "scripts/build_app_review.py"


def run(*args, expected=0, cwd=None):
    proc = subprocess.run(list(map(str, args)), cwd=cwd, capture_output=True, encoding="utf-8")
    assert proc.returncode == expected, proc.stdout + proc.stderr
    return proc.stdout


def build(dest):
    run(sys.executable, "-I", BUILDER, "--output", dest)
    archive, = dest.glob("*.zip")
    return archive


def test_reproducible_desktop_package(tmp_path):
    archive = build(tmp_path / "first")
    assert archive.read_bytes() == build(tmp_path / "second").read_bytes()
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    assert archive.with_suffix(".zip.sha256").read_text() == f"{digest}  {archive.name}\n"
    install = (ROOT / "site/public/index.html").read_text(encoding="utf-8")
    if archive.name in install:
        assert f'id="zip-sha">{digest}</code>' in install
    else:
        # A development build must have a separate reviewed pin. The tag workflow requires the public pin.
        guide = (ROOT / "docs/app-review-desktop.md").read_text(encoding="utf-8")
        assert f"Candidate: `{archive.name}` · SHA-256 `{digest}`" in guide
    skill = "skills/app-review/"
    with zipfile.ZipFile(archive) as z:
        assert z.namelist() == sorted([
            "plugin.json", "LICENSE", "PRIVACY.md", "assets/logo.png", "assets/icon.svg", skill + "SKILL.md",
            *(skill + "scripts/" + name for name in ("app_review.py", "cmake_checks.py", "live_check.py", "review.py", "windows_job.py")),
            *(skill + "assets/" + name for name in ("checks.json", "hu.json", "report.css", "report.js", "report.schema.json")),
        ])
        manifest = json.loads(z.read("plugin.json"))
        assert archive.name == f"HGA-App-Review-{manifest['version']}.zip"
        ext = manifest["extensions"]["com.openai"]
        assert set(ext) == {"requires_local_executor", "interface"} and ext["requires_local_executor"] is True
        ui = ext["interface"]
        assert ui["displayName"] == "HGA App Review" and 0 < len(ui["shortDescription"]) <= 30
        assert ui["privacyPolicyURL"] in install
        assert ui["privacyPolicyURL"].startswith("https://github.com/hgahub/hga-plugins/blob/")
        assert struct.unpack(">II", z.read(ui["logo"][2:])[16:24]) == (1024, 1024)
        assert b'viewBox="0 0 1024 1024"' in z.read(ui["composerIcon"][2:])
        guide = z.read(skill + "SKILL.md").lower()
        assert all(term not in guide for term in (b"claude", b"/hga:", b"askuserquestion"))


@pytest.fixture
def desktop(tmp_path):
    root = tmp_path / "clean install"
    with zipfile.ZipFile(build(tmp_path)) as z:
        z.extractall(root)

    def invoke(*args, script="review.py", expected=0):
        return run(sys.executable, "-I", "-B", root / "skills/app-review/scripts" / script, *args,
                   cwd=tmp_path, expected=expected)

    return invoke


def test_desktop_requires_explicit_tool_selection(desktop, tmp_path, monkeypatch):
    # An empty PATH distinguishes skipped analyzers from requested but missing binaries.
    monkeypatch.setenv("PATH", str(tmp_path))
    tools = json.loads(desktop("tools", "--json"))
    assert all(t["installed"] is None for t in tools.values())
    chosen = json.loads(desktop("tools", "--tool", "syft", "--tool", "gitleaks", "--json"))
    assert {k for k, v in chosen.items() if v["installed"] is False} == {"gitleaks", "syft"}
    assert chosen["osv-scanner"]["installed"] is None
    desktop("tools", "--tool", "syft", "--no-tools", expected=2)
    desktop("tools", "--tool", "unknown", expected=2)


def test_installed_strict_workflow(desktop, tmp_path, monkeypatch):
    repo = tmp_path / "example app"
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    run("git", "init", "-q", repo)
    (repo / "README.md").write_text("# Example\n", encoding="utf-8")
    (repo / "CMakeLists.txt").write_text("find_package(Qt6)\nenable_testing()\nadd_test(unit runner)\n", encoding="utf-8")
    run("git", "-C", repo, "add", "README.md", "CMakeLists.txt")
    run("git", "-C", repo, "-c", "user.name=Test", "-c", "user.email=t@example.org", "commit", "-qm", "example")
    result = json.loads(desktop("run", repo, "--timeout", "15", "--other", "--",
                                sys.executable, "-c", "print(7 * 6)"))
    assert result["exit_code"] == 0 and result["output"] == "42"
    scan, report = tmp_path / "scan.json", tmp_path / "report.json"
    desktop("scan", repo, "--strict", "--language", "hu", "-o", scan)
    assert all(t["installed"] is None for t in json.loads(scan.read_bytes())["tools"].values())
    desktop("assemble", scan, "-o", report)
    desktop("validate", report, script="app_review.py")
    data = json.loads(report.read_bytes())
    checks = {r["check_id"]: r for r in data["checks"]}
    assert checks["architecture.dependency_manifest"]["status"] == checks["functionality.tests_exist"]["status"] == "ok"
    assert checks["functionality.tests_pass"]["status"] == "not_assessed"
    assert data["skill_version"] == json.loads((ROOT / "distribution/app-review/plugin.json").read_bytes())["version"]
    assert data["language"] == "hu" and len(data["checks"]) == len(json.loads(desktop("catalog", "--json"))["checks"])
    desktop("publish", report, "--repo", repo, "--json", expected=2)
    result = json.loads(desktop("publish", report, "--repo", repo, "--strict", "--scan", scan, "--json"))
    published, = (repo / ".hga/app-review").glob("*.json")
    for ext in ("json", "html"):
        path = published.with_suffix("." + ext)
        assert Path(result[ext]) == path.resolve()
        assert result["sha256"][ext] == hashlib.sha256(path.read_bytes()).hexdigest()
    desktop("validate", result["json"], script="app_review.py")
    html = published.with_suffix(".html").read_text(encoding="utf-8")
    assert html.count("<select ") == 3 and html.count("<details ") == len(data["checks"])
    comparison = json.loads(desktop("compare", report, published, "--json", script="app_review.py"))
    assert not comparison["new"] and not comparison["fixed"]
    assert not run("git", "-C", repo, "status", "--porcelain", "--untracked-files=no")
