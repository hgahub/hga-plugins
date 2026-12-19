"""Package the remote-only HGA Connected candidate without installing the plugin."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "distribution/connected"
MANIFEST = ".codex-plugin/plugin.json"
FILES = {
    MANIFEST: PACKAGE / "plugin.json",
    ".mcp.json": PACKAGE / "mcp.json",
    "skills/public-evidence/SKILL.md": PACKAGE / "SKILL.md",
    "assets/icon.svg": ROOT / "docs/icon.svg",
    "assets/logo.png": ROOT / "plugins/hga/.claude-plugin/icon.png",
    "LICENSE": ROOT / "LICENSE",
    "PRIVACY.md": ROOT / "docs/hga-connected-privacy.md",
}


def unique_fields(pairs):
    # Reject ambiguous configuration before packaging the original bytes.
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return fields


def build(dest):
    entries = {}
    for name, path in sorted(FILES.items()):
        if path.resolve() != path or not path.is_file():
            raise ValueError(f"Expected a regular package source: {name}")
        data = path.read_bytes()
        entries[name] = data if name.endswith(".png") else data.replace(b"\r\n", b"\n")

    manifest = json.loads(entries[MANIFEST], object_pairs_hook=unique_fields)
    version = manifest["version"]
    if manifest["name"] != "hga-connected" or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Invalid Connected package name or version")
    # Reject new entry points such as hooks in this remote-only package.
    allowed = {"name", "version", "description", "author", "homepage", "repository", "license",
               "keywords", "skills", "mcpServers", "interface", "extensions"}
    extensions = manifest.get("extensions", {})
    if (manifest.keys() - allowed or manifest.get("skills") != "./skills/"
            or not isinstance(extensions, dict) or extensions.keys() != {"com.openai"}
            or not isinstance(extensions["com.openai"], dict)
            or extensions["com.openai"].keys() != {"review", "publication"}):
        raise ValueError("Expected remote-only Connected manifest")
    # The remote listing needs four explicit links even when homepage is present.
    listing = manifest.get("interface")
    required_urls = ("websiteURL", "supportURL", "privacyPolicyURL", "termsOfServiceURL")
    for field in required_urls:
        url = listing.get(field) if isinstance(listing, dict) else None
        parts = urlsplit(url) if isinstance(url, str) else None
        if (not parts or parts.scheme != "https" or not parts.hostname or parts.username is not None
                or len(url) > 1024 or any(c.isspace() for c in url)):
            raise ValueError(f"Expected public HTTPS listing URL: {field}")
    server = {
        "url": "https://mcp.duumbi.dev/mcp",
        "extensions": {"com.openai": {"auth": {"type": "none"}}},
    }
    config = json.loads(entries[".mcp.json"], object_pairs_hook=unique_fields)
    if manifest["mcpServers"] != "./.mcp.json" or config != {"mcpServers": {"hga-evidence": server}}:
        raise ValueError("Expected only the anonymous HGA Evidence server")

    dest.mkdir(parents=True, exist_ok=True)
    target = dest / f"HGA-Connected-{version}.zip"
    with ZipFile(target, "w") as archive:
        for name, data in entries.items():
            entry = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    target.with_suffix(".zip.sha256").write_bytes(f"{digest}  {target.name}\n".encode("ascii"))
    print(f"{digest}  {target}")
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="directory for the ZIP and checksum")
    build(parser.parse_args().output)
