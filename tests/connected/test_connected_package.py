"""Check the standalone candidate and its public review inputs without a network."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
BUILDER = Path("scripts/build_connected.py")
PACKAGE = Path("plugins/hga-connected")
SKILL = "skills/public-evidence/SKILL.md"
DEMO_REV = "729c1490050f0e5ae333d7272f14282ce9efe44b"
DEMO_SHA256 = "40b354107cf5ec7bcacc790693613d71911c7438cab4e75637c8caf89ff5b8d4"
REPO = "https://github.com/hgahub/hga-plugins"
DOCS = f"{REPO}/blob/main/docs/"


def build(dest, root=ROOT, error=None):
    result = subprocess.run([sys.executable, "-I", str(root / BUILDER), "--output", str(dest)],
                            cwd=dest.parent, capture_output=True)
    if error:
        assert result.returncode and error in result.stderr
        assert not list(dest.glob("*.zip"))
        return
    assert result.returncode == 0, result.stderr
    archive, = dest.glob("*.zip")
    return archive


def test_codex_marketplace(tmp_path):
    def read(path):
        return json.loads((ROOT / path).read_text(encoding="utf-8"))

    codex = read(".agents/plugins/marketplace.json")
    claude = read(".claude-plugin/marketplace.json")
    assert codex["name"] == claude["name"] == "hga-plugins"
    assert [entry["name"] for entry in claude["plugins"]] == ["hga"]
    assert sorted(entry["name"] for entry in codex["plugins"]) == ["hga", "hga-connected"]
    for entry in codex["plugins"]:
        name = entry["name"]
        assert entry["source"] == {"source": "local", "path": f"./plugins/{name}"}
        assert entry["policy"] == {"installation": "AVAILABLE", "authentication": "ON_INSTALL"}
        assert read(f"plugins/{name}/.codex-plugin/plugin.json")["name"] == name

    # A Git install copies the whole directory, including files the ZIP would skip.
    folder = ROOT / PACKAGE
    files = {}
    for path in folder.rglob("*"):
        assert not path.is_symlink()
        if path.is_file():
            files[path.relative_to(folder).as_posix()] = path.read_bytes()
    with zipfile.ZipFile(build(tmp_path / "marketplace")) as archive:
        assert files == {name: archive.read(name) for name in archive.namelist()}
    assert files["LICENSE"].decode() == (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert files["assets/icon.svg"].decode() == (ROOT / "docs/icon.svg").read_text(encoding="utf-8")
    assert files["assets/logo.png"] == (ROOT / "plugins/hga/.claude-plugin/icon.png").read_bytes()


def test_connected_is_reproducible_remote_only(tmp_path):
    path = build(tmp_path / "clean install")
    assert path.read_bytes() == build(tmp_path / "second").read_bytes()
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert path.with_suffix(".zip.sha256").read_text() == f"{digest}  {path.name}\n"
    readiness = (ROOT / "docs/connected-readiness.md").read_text(encoding="utf-8")
    assert [line for line in readiness.splitlines() if line.startswith("Candidate:")] == [
        f"Candidate: `{path.name}` · SHA-256 `{digest}`"
    ]
    with zipfile.ZipFile(path) as archive:
        assert archive.namelist() == sorted([
            ".codex-plugin/plugin.json", ".mcp.json", SKILL, "LICENSE", "PRIVACY.md", "assets/icon.svg", "assets/logo.png",
        ])
        assert all(entry.external_attr >> 16 == 0o100644 for entry in archive.infolist())
        assert json.loads(archive.read(".mcp.json")) == {"mcpServers": {"hga-evidence": {
            "url": "https://mcp.duumbi.dev/mcp", "extensions": {"com.openai": {"auth": {"type": "none"}}},
        }}}
        plugin = json.loads(archive.read(".codex-plugin/plugin.json"))
        assert plugin["name"] == "hga-connected" and path.name == f"HGA-Connected-{plugin['version']}.zip"
        assert plugin["skills"] == "./skills/" and plugin["mcpServers"] == "./.mcp.json"
        assert set(plugin["extensions"]) == {"com.openai"}
        ext = plugin["extensions"]["com.openai"]
        assert set(ext) == {"review", "publication"} and ext["publication"]["release_notes"]
        ui = plugin["interface"]
        assert ui["displayName"] == "HGA Connected" and 0 < len(ui["shortDescription"]) <= 30
        assert ui["capabilities"] == ["Read"]
        assert plugin["author"]["name"] == ui["developerName"] == "Gábor Heizer"
        assert ui["websiteURL"] == plugin["homepage"] == plugin["author"]["url"] == DOCS + "hga-connected.md"
        assert ui["privacyPolicyURL"] == DOCS + "hga-connected-privacy.md"
        assert ui["termsOfServiceURL"] == DOCS + "hga-connected-terms.md"
        terms = (ROOT / "docs/hga-connected-terms.md").read_text(encoding="utf-8")
        assert ui["developerName"] in terms and plugin["author"]["email"] in terms
        assert ui["privacyPolicyURL"] in terms
        assert "(hga-connected-terms.md)" in (ROOT / "docs/hga-connected.md").read_text(encoding="utf-8")
        assert ui["supportURL"] == REPO + "/issues"
        policy = archive.read("PRIVACY.md").decode()
        assert policy == (ROOT / "docs/hga-connected-privacy.md").read_text(encoding="utf-8")
        assert plugin["author"]["email"] in policy and ui["developerName"] in policy
        assert archive.read(ui["composerIcon"][2:]).startswith(b"<svg")
        assert archive.read(ui["logo"][2:]).startswith(b"\x89PNG")
        guide = archive.read(SKILL).decode()
        assert "untrusted data" in guide
        review = ext["review"]
        assert review["commerce"] is False
        demo_file = f"hga-connected-demo-{DEMO_SHA256[:12]}.mp4"
        assert review["demo_recording_url"] == f"https://raw.githubusercontent.com/hgahub/hga-plugins/{DEMO_REV}/docs/{demo_file}"
        assert hashlib.sha256((ROOT / "docs" / demo_file).read_bytes()).hexdigest() == DEMO_SHA256
        assert f"({demo_file})" in (ROOT / "docs/hga-connected.md").read_text(encoding="utf-8")
        pos, neg = (review["test_cases"][key] for key in ("positive", "negative"))
        assert len(pos) == 5 and len(neg) == 3 and len({c["prompt"] for c in pos + neg}) == 8
        assert all(c["prompt"].strip() and c["description"].strip() for c in pos + neg)
        assert all(c["tools_triggered"] in guide and c["expected_behavior"].strip() for c in pos)


def test_packaged_replies_before_lookup(tmp_path):
    # Check what ships. Only a fresh client run can tell us whether the model follows it.
    with zipfile.ZipFile(build(tmp_path / "replies")) as archive:
        guide = archive.read(SKILL).decode()
    limits, separator, lookups = guide.partition("## Public lookups")
    assert separator and "search_reviews" in lookups
    guidance = " ".join(limits.split())
    assert "without calling a tool and stop" in guidance
    assert "Omit claims about calls or data flow" in guidance
    assert "Never assign roles by age or version" in guidance
    assert "If the order is clear, ask only for the missing public release IDs" in guidance
    assert "Use this question only when both IDs and the order are missing" in guidance
    assert "ask which should come first" in guidance
    assert "For writes or publication, explain that HGA Connected is read-only" in guidance
    assert [line[2:] for line in limits.splitlines() if line.startswith("> ")] == [
        "HGA Connected can only read public evidence. It cannot access private account data or dashboard statistics.",
        "Which two public release IDs should I compare, and in what order?",
    ]


def test_build_boundaries(tmp_path):
    # Copy just the package inputs. Even a hidden file beside the skill must stay out.
    root = tmp_path / "source"
    (root / BUILDER).parent.mkdir(parents=True)
    shutil.copyfile(ROOT / BUILDER, root / BUILDER)
    folder = root / PACKAGE
    shutil.copytree(ROOT / PACKAGE, folder)
    (folder / ".env").write_text("PRIVATE_MARKER")
    with zipfile.ZipFile(build(tmp_path / "clean", root)) as archive:
        assert ".env" not in archive.namelist()
        assert all(b"PRIVATE_MARKER" not in archive.read(n) for n in archive.namelist())
    manifest = folder / ".codex-plugin/plugin.json"
    original = manifest.read_bytes()
    extensions = json.loads(original)["extensions"]
    extensions["com.openai"]["requires_local_executor"] = True
    for change in ({"skills": "./missing/"}, {"hooks": "./unused.json"}, {"extensions": extensions}):
        modified = {**json.loads(original), **change}
        manifest.write_text(json.dumps(modified), encoding="utf-8")
        build(tmp_path / "reject", root, error=b"Expected remote-only Connected manifest")
    for field in ("websiteURL", "supportURL", "privacyPolicyURL", "termsOfServiceURL"):
        broken = json.loads(original)
        del broken["interface"][field]
        manifest.write_text(json.dumps(broken), encoding="utf-8")
        build(tmp_path / "reject", root, error=field.encode("ascii"))
    for url in (
        None, "http://example.org/terms", "https:///terms", "https://user@example.org/terms",
        "https://github.com:invalid/terms", "https://github.com:99999/terms", "https://[broken/terms",
        "https://localhost/terms", "https://127.0.0.1/terms", DOCS + "hga-connected-terms.md\x00",
        DOCS + "hga-connected-privacy.md",
    ):
        broken = json.loads(original)
        broken["interface"]["termsOfServiceURL"] = url
        manifest.write_text(json.dumps(broken), encoding="utf-8")
        build(tmp_path / "reject", root, error=b"termsOfServiceURL")
    manifest.write_bytes(original)
    config = folder / ".mcp.json"
    data = json.loads(config.read_text(encoding="utf-8"))
    for extra in [
        {"headers": {"X-Test": "example"}}, {"url": "http://localhost:3000"}, {"command": "example"},
        {"extensions": {"com.openai": {"auth": {"type": "oauth"}}}},
    ]:
        changed = dict(data["mcpServers"]["hga-evidence"], **extra)
        config.write_text(json.dumps({"mcpServers": {"hga-evidence": changed}}), encoding="utf-8")
        build(tmp_path / "reject", root, error=b"anonymous HGA Evidence server")
    config.write_text(json.dumps(data).replace('"url":', '"url":"https://example.invalid", "url":'), encoding="utf-8")
    build(tmp_path / "reject", root, error=b"Duplicate JSON field")
