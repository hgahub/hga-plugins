"""Offline, source-only editorial pilot. No catalogue writer or publication mode."""
import argparse
import hashlib
from html import escape
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import NamedTuple

SITE = Path(__file__).resolve().parent
ROOT = SITE.parent
sys.path.insert(0, str(ROOT / "plugins/hga/skills/app-review/scripts"))
import review  # noqa: E402


class Release(NamedTuple):
    repo: str
    tag: str
    tag_id: str
    commit: str


QBT = "qbittorrent/qBittorrent"
CLI = "prettier/prettier"
PAIRS = {
    "qBittorrent": (
        Release(QBT, "release-5.3.0", "05fcaa8f505f0657d5cd7b7c377282b63855e8ae", "9213075dd5f7b352208361c6a84c1c115efc898e"),
        Release(QBT, "release-5.3.1", "a9c7d3a041c82b86d54e11a80f9ad481a1d8756d", "f3cfbccd42dc07e7aa174b525f6d6dfd2d0595a0"),
    ),
    "Prettier": (
        Release(CLI, "3.5.3", "f721a39f6b27e001d5f4e6c9eeaab05cbb9a6fd1", "4ff5dc540fa09b25fb0c02709d227af5ca53cfbf"),
        Release(CLI, "3.6.0", "3fcdaf6e7ef8f8f2d0a3ffc8bdc9fa640cf7b276", "e1c8095fd070ba621b89a63f938f783e131eb845"),
    ),
}
SELECTION_DATES = {"qBittorrent": "22 December 2026", "Prettier": "16 December 2026"}
TOPICS = {
    "change": "What changed?",
    "build": "What can this version include?",
    "defaults": "Which settings does the source select?",
    "network": "Where can an update check go?",
    "storage": "What can be saved locally?",
    "uninstall": "What does the Windows uninstaller offer?",
}
UNKNOWN = ("Installed build and first-run settings", "Observed transfers and marketing use",
           "Actual retention period", "Uninstall and leftover data")


def references(release):
    """Only these public source ranges can become links. Keep each claim beside its evidence."""
    if release.repo == QBT:
        widget = "src/gui/search/searchwidget.cpp"
        prefs = "src/base/preferences.cpp"
        window = "src/gui/mainwindow.cpp"
        newer = release.tag == "release-5.3.1"
        return {
            "change": [("src/gui/search/searchwidget.h", 109, 112 if newer else 110),
                       (widget, 385, 386), (widget, 697, 719 if newer else 713),
                       (widget, 735, 760) if newer else (widget, 729, 747),
                       (widget, 991, 1001) if newer else (widget, 978, 987)],
            "build": [("CMakeLists.txt", 24, 28), ("CMakeLists.txt", 66, 68),
                      ("src/CMakeLists.txt", 6, 12), ("test/CMakeLists.txt", 1, 42 if newer else 41)],
            "defaults": [("src/base/CMakeLists.txt", 280, 286), (prefs, 769, 776),
                         (prefs, 730, 733), (widget, 442, 453)],
            "network": [(prefs, 1523, 1526), (window, 346, 354), (window, 1935, 1951),
                        ("src/gui/programupdater.cpp", 70, 91)],
            "storage": [(prefs, 715, 719), (widget, 80, 87), (widget, 537, 550), (widget, 649, 667),
                        (widget, 1106, 1120) if newer else (widget, 1092, 1106),
                        (widget, 697, 719 if newer else 713),
                        (widget, 1029, 1047) if newer else (widget, 1015, 1033)],
            "uninstall": [("dist/windows/uninstaller.nsh", 1, 12),
                          ("dist/windows/uninstaller.nsh", 22, 32 if newer else 31),
                          ("dist/windows/uninstaller.nsh", 41, 67) if newer
                          else ("dist/windows/uninstaller.nsh", 40, 66)],
        }
    newer = release.tag == "3.6.0"
    entry = "bin/prettier.cjs"
    return {
        "change": ([(entry, 16, 33), ("src/experimental-cli/index.js", 1, 1)]
                   if newer else [(entry, 16, 24)]),
        "build": [("package.json", 1, 5), ("package.json", 25, 27) if newer else ("package.json", 23, 25),
                  ("package.json", 190, 190) if newer else ("package.json", 181, 181)],
        "defaults": [(entry, 5, 33 if newer else 24), ("src/cli/cli-options.evaluate.js", 63, 72)],
        "storage": [("src/cli/find-cache-file.js", 8, 15), ("src/cli/find-cache-file.js", 41, 47),
                    ("src/cli/format-results-cache.js", 90, 96) if newer
                    else ("src/cli/format-results-cache.js", 87, 93),
                    ("src/cli/format.js", 287, 298) if newer else ("src/cli/format.js", 306, 317)],
    }


def inspect_release(folder, release):
    """Read pinned Git objects only. Never check out a file, run a filter or import a target."""
    repo = folder / (release.tag + ".git")
    # --git-dir alone does not isolate a bare clone from the caller's object store.
    env = os.environ.copy()
    for key in ("GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_QUARANTINE_PATH", "GIT_GRAFT_FILE", "GIT_SHALLOW_FILE"):
        env.pop(key, None)
    env.update(GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="")

    def git(*args):
        return subprocess.check_output(
            ["git", "--no-replace-objects", "--git-dir", str(repo), *args],
            stderr=subprocess.DEVNULL, timeout=20, env=env,
        ).decode("utf-8")

    ref = "refs/tags/" + release.tag
    if (git("rev-parse", "--verify", ref).strip() != release.tag_id or
            git("rev-parse", "--verify", ref + "^{commit}").strip() != release.commit):
        raise ValueError("Unexpected tag or commit")
    texts = {}
    for ranges in references(release).values():
        for path, first, last in ranges:
            if path not in texts:
                texts[path] = git("cat-file", "blob", release.commit + ":" + path)
            if not 1 <= first <= last <= len(texts[path].splitlines()):
                raise ValueError("Missing source range")

    # Run presence checks only on the cited files. Never export raw HGA records.
    ctx = dict(files=list(texts), texts=list(texts.items()), sources=review.sources(list(texts)))
    manifest = review.check_manifest(ctx, {"check_id": "architecture.dependency_manifest"})
    if manifest["status"] != "ok":
        raise ValueError("Recheck dependency declaration")
    if release.repo == QBT:
        tests = review.cmake_check(ctx, {"check_id": "functionality.tests_exist"}, "add_test")
        unresolved = any(path == "test/CMakeLists.txt" and decl.command == "add_test" and decl.state == "unknown"
                         for path, decl in review.cmake_signals(ctx))
        if not unresolved or not tests or tests["status"] != "not_assessed":
            raise ValueError("Recheck dynamic test registration")
        return "Package request found. Computed CTest names remain unresolved."
    package = json.loads(texts["package.json"])
    if (package["name"], package["version"], package["bin"]) != ("prettier", release.tag, "./bin/prettier.cjs"):
        raise ValueError("Recheck CLI package identity")
    return "Manifest found. Package name, version and CLI entry match the source selection."


def selected_pairs(app):
    return PAIRS if app is None else {app: PAIRS[app]}


def template(app=None):
    return {r.commit: dict.fromkeys(references(r), "") for pair in selected_pairs(app).values() for r in pair}


def unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Duplicate editorial key")
    return data


def validate(notes, app=None):
    expected = template(app)
    if not isinstance(notes, dict) or notes.keys() != expected.keys():
        raise ValueError("Expected exactly the selected commits")
    for commit, fields in notes.items():
        if not isinstance(fields, dict) or fields.keys() != expected[commit].keys():
            raise ValueError("Unexpected or missing topic")
        for value in fields.values():
            if (not isinstance(value, str) or not value.strip() or len(value) > 400
                    or not value.isprintable() or any(x in value for x in ("<", ">", "://", "@", "\\"))):
                raise ValueError("Use short, plain editorial text only")


def links(release, topic):
    result = []
    for path, start, end in references(release)[topic]:
        url = f"https://github.com/{release.repo}/blob/{release.commit}/{path}#L{start}-L{end}"
        filename = path if path.endswith("CMakeLists.txt") else Path(path).name
        label = f"{filename} {start}" + (f"–{end}" if start != end else "")
        result.append(f'<a href="{url}">{label}</a>')
    if topic == "uninstall":
        result.append('<a href="https://nsis.sourceforge.io/Docs/Chapter4.html#sections">NSIS sections</a>')
    return ('<details><summary>Sources</summary><div class="refs">'
            + "".join(result) + "</div></details>")


def comparison(name, pair, notes, checks):
    parts = [f'<article id="{name}"><h2>{name}</h2><p>Source selection · {SELECTION_DATES[name]}</p>']
    for topic in references(pair[0]):
        parts.append(f'<section><h3>{TOPICS[topic]}</h3><div class="pair">')
        for r in pair:
            version = r.tag.removeprefix("release-")
            parts.append(f'<div><b>{version}</b><p>{escape(notes[r.commit][topic])}</p>{links(r, topic)}</div>')
        parts.append("</div></section>")
    parts.append('<section><h3>What still needs measurement?</h3><p>Both versions · no runtime sample</p><ul>')
    parts.extend(f"<li>{label} <strong>Unknown</strong></li>" for label in UNKNOWN)
    parts.append('</ul></section><details><summary>Source identity &amp; HGA checks</summary>')
    for r in pair:
        parts.append(f'<p><a href="https://github.com/{r.repo}/tree/{r.commit}">{r.repo} · {r.tag}</a>'
                     f'<code>Commit {r.commit}</code><code>Tag object {r.tag_id}</code>{checks[r.commit]}</p>')
    parts.append('</details></article>')
    return "".join(parts)


def render(folder, notes, app=None):
    validate(notes, app)
    pairs = selected_pairs(app)
    checks = {r.commit: inspect_release(folder, r) for pair in pairs.values() for r in pair}
    comparisons = "".join(comparison(name, pair, notes, checks) for name, pair in pairs.items())
    nav = "" if app else '<nav><a href="#qBittorrent">qBittorrent</a><a href="#Prettier">Prettier CLI</a></nav>'
    title = app or "Independent source comparisons"
    css = (SITE / "independent.css").read_text(encoding="utf-8")
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer"><meta name="robots" content="noindex">
<title>HGA · {title} · Draft</title><style>{css}</style>
<header><b>HGA / App Reviews</b><span>Private draft · Publication on hold</span></header>
<main><h1>What changed between releases?</h1>
<p>Independent HGA editorial draft. No publisher endorsement is implied.
We read selected tagged files without building, installing or running the software.
Evidence links open external sources.</p>
{nav}
{comparisons}
<footer><h2>Review and corrections</h2>
<p>Human review and an explicit publication decision are pending. HGA checked declarations
in selected files only. The observations are editorial interpretations, not publisher claims.
No installer, binary or npm package was examined.</p>
<p><a href="mailto:hga.posta@gmail.com?subject=Source%20comparison%20correction">Suggest a correction</a>
with the public version, claim and source link. Email reveals your address. Omit private logs and identifiers.</p>
</footer></main></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", choices=PAIRS, help="Prepare one independent pair (default: both)")
    parser.add_argument("--template", action="store_true")
    parser.add_argument("--sources", type=Path)
    parser.add_argument("--notes", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.template:
        print(json.dumps(template(args.app), indent=2))
        return
    if not all((args.sources, args.notes, args.output)):
        parser.error("Provide --sources, --notes and --output outside the repository")
    try:
        if any(p.resolve().is_relative_to(ROOT) for p in (args.output, args.notes, args.sources)):
            parser.error("Keep pilot material outside this repository")
        notes = json.loads(args.notes.read_text(encoding="utf-8"), object_pairs_hook=unique)
        data = render(args.sources.resolve(), notes, args.app).encode("utf-8")
        with args.output.open("xb") as file:
            file.write(data)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        parser.error("Check pinned sources, editorial text and unused output path")
    print("HOLD · draft SHA-256", hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    main()
