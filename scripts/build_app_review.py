"""Build the standalone Desktop ZIP and its SHA-256 sidecar with the Python standard library."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "distribution/app-review"
SKILL = Path("skills/app-review")
SHARED = ROOT / "plugins/hga" / SKILL
FILES = {
    "plugin.json": PACKAGE / "plugin.json",
    "LICENSE": ROOT / "LICENSE",
    "PRIVACY.md": ROOT / "docs/hga-app-review-privacy.md",
    "assets/icon.svg": ROOT / "docs/icon.svg",
    "assets/logo.png": ROOT / "plugins/hga/.claude-plugin/icon.png",
    "skills/app-review/SKILL.md": PACKAGE / "SKILL.md",
}
for relative in ("scripts/review.py", "scripts/cmake_checks.py", "scripts/windows_job.py", "scripts/app_review.py", "scripts/live_check.py",
                 "assets/checks.json", "assets/hu.json", "assets/report.schema.json", "assets/report.css", "assets/report.js"):
    FILES[(SKILL / relative).as_posix()] = SHARED / relative


def build(dest):
    version = json.loads(FILES["plugin.json"].read_text(encoding="utf-8"))["version"]
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / f"HGA-App-Review-{version}.zip"
    with ZipFile(target, "w") as archive:
        for name, path in sorted(FILES.items()):
            if path.resolve() != path or not path.is_file():
                raise ValueError(f"Expected a regular package source: {name}")
            data = path.read_bytes()
            if path.suffix != ".png":
                data = data.replace(b"\r\n", b"\n")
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
