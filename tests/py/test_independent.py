"""Offline release pilot with synthetic inputs and a local bare Git fixture."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest

from conftest import load

pilot = load("independent", str(Path(__file__).resolve().parents[2] / "site/independent.py"))
RELEASES = [r for pair in pilot.PAIRS.values() for r in pair]


def draft():
    return {key: dict.fromkeys(fields, "A & B") for key, fields in pilot.template().items()}


def test_real_git_ignores_parent_repository(tmp_path, monkeypatch):
    """Use a real annotated tag so an object-store override cannot hide behind a stub."""
    for key in list(os.environ):
        if key.startswith("GIT_"):
            monkeypatch.delenv(key)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "Fixture")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "fixture@example.test")

    repo = tmp_path / "3.6.0.git"
    repo.mkdir()

    def git(*args, data=b"", cwd=repo):
        return subprocess.check_output(["git", "-C", str(cwd), *args], input=data).decode().strip()

    git("init", "-q", "--bare", "--template=")
    package = b'{"name":"prettier","version":"3.6.0","bin":"./bin/prettier.cjs"}'
    blob = git("hash-object", "-w", "--stdin", data=package)
    tree = git("mktree", data=f"100644 blob {blob}\tpackage.json\n".encode())
    commit = git("commit-tree", tree, "-m", "fixture")
    git("tag", "-a", "3.6.0", "-m", "fixture", commit)
    release = pilot.Release(pilot.CLI, "3.6.0", git("rev-parse", "refs/tags/3.6.0"), commit)
    monkeypatch.setattr(pilot, "references", lambda r: {"build": [("package.json", 1, 1)]})
    expected = pilot.inspect_release(tmp_path, release)

    empty = tmp_path / "other objects"
    empty.mkdir()
    for key in ("GIT_OBJECT_DIRECTORY", "GIT_COMMON_DIR"):
        with monkeypatch.context() as override:
            override.setenv(key, str(empty))
            assert pilot.inspect_release(tmp_path, release) == expected
            assert os.environ[key] == str(empty)

    # A tag with no local objects must not borrow its missing evidence from the parent.
    missing = tmp_path / "missing"
    other = missing / repo.name
    other.mkdir(parents=True)
    git("init", "-q", "--bare", "--template=", cwd=other)
    monkeypatch.setenv("GIT_ALTERNATE_OBJECT_DIRECTORIES", str(repo / "objects"))
    git("update-ref", "refs/tags/3.6.0", release.tag_id, cwd=other)
    assert git("rev-parse", "--verify", "refs/tags/3.6.0^{commit}", cwd=other) == commit
    with pytest.raises(subprocess.CalledProcessError):
        pilot.inspect_release(missing, release)


@pytest.fixture
def objects(monkeypatch):
    objects = {}
    for r in RELEASES:
        ref = "refs/tags/" + r.tag
        objects[ref] = r.tag_id
        objects[ref + "^{commit}"] = r.commit
        for ranges in pilot.references(r).values():
            for path, _, last in ranges:
                key = r.commit + ":" + path
                body = "PRIVATE_SOURCE"
                if path == "test/CMakeLists.txt":
                    body = 'find_package(Qt6)\nadd_test(NAME "${name}" COMMAND "${name}")'
                if path == "package.json":
                    body = json.dumps(dict(name="prettier", version=r.tag, bin="./bin/prettier.cjs"))
                objects[key] = body + "\n" * max(last, len(objects.get(key, "")))

    def git(args, **kwargs):
        assert args[:3] == ["git", "--no-replace-objects", "--git-dir"]
        assert args[4:6] in (["cat-file", "blob"], ["rev-parse", "--verify"])
        assert kwargs["env"]["GIT_ALLOW_PROTOCOL"] == ""
        assert kwargs["env"]["GIT_NO_LAZY_FETCH"] == "1"
        assert not kwargs.get("shell")
        return objects[args[-1]].encode()

    monkeypatch.setattr(pilot.subprocess, "check_output", git)
    return objects


def test_private_comparison_is_bounded_and_repeatable(tmp_path, objects):
    html = pilot.render(tmp_path, draft())
    assert html == pilot.render(tmp_path, draft())
    assert "PRIVATE_SOURCE" not in html and str(tmp_path) not in html
    assert "A &amp; B" in html and "Publication on hold" in html and "mailto:" in html
    assert "No publisher endorsement" in html and "Human review" in html
    assert html.count("<strong>Unknown</strong>") == 8
    assert html.count("Computed CTest names remain unresolved") == 2
    assert html.count("Manifest found") == 2
    assert "<script" not in html and "<form" not in html and "default-src 'none'" in html
    for r in RELEASES:
        assert r.tag_id in html and f"/{r.repo}/blob/{r.commit}/" in html
    for href in re.findall(r'href="([^"]+)"', html):
        assert href.startswith(("#", "mailto:", "https://github.com/", "https://nsis.sourceforge.io/"))
        if "/blob/" in href:
            assert re.search(r"/blob/[a-f0-9]{40}/.+#L\d+-L\d+$", href)


@pytest.mark.parametrize("app,other", [("qBittorrent", "Prettier"), ("Prettier", "qBittorrent")])
def test_one_pair_needs_only_its_own_notes_and_sources(app, other, tmp_path, objects, monkeypatch, capsys):
    args = ["pilot", "--app", app]
    monkeypatch.setattr(sys, "argv", args + ["--template"])
    pilot.main()
    fields = json.loads(capsys.readouterr().out)
    assert set(fields) == {r.commit for r in pilot.PAIRS[app]}
    for r in pilot.PAIRS[other]:
        del objects["refs/tags/" + r.tag]
    notes = tmp_path / "notes.json"
    output = tmp_path / "draft.html"
    monkeypatch.setattr(sys, "argv", args + ["--sources", str(tmp_path), "--notes", str(notes),
                                            "--output", str(output)])
    all_notes = draft()
    notes.write_text(json.dumps(all_notes), encoding="utf-8")
    with pytest.raises(SystemExit):
        pilot.main()
    assert not output.exists()
    selected = {commit: all_notes[commit] for commit in fields}
    notes.write_text(json.dumps(selected), encoding="utf-8")
    pilot.main()
    html = output.read_text(encoding="utf-8")
    assert html == pilot.render(tmp_path, selected, app)
    assert app in html and other not in html and "<nav>" not in html
    assert pilot.SELECTION_DATES[app] in html and pilot.SELECTION_DATES[other] not in html
    assert "Publication on hold" in html and "mailto:" in html
    assert html.count("<summary>Sources</summary>") == sum(map(len, fields.values()))
    assert all(r.commit in html and r.tag_id in html for r in pilot.PAIRS[app])
    assert all(r.commit not in html and r.tag_id not in html for r in pilot.PAIRS[other])
    with pytest.raises(ValueError):
        pilot.validate(selected)
    selected.pop(next(iter(selected)))
    with pytest.raises(ValueError):
        pilot.validate(selected, app)


def test_qbt_source_links_track_both_versions(tmp_path, objects):
    html = pilot.render(tmp_path, draft())
    for r, last_registry, history, session, failed_load in zip(
            pilot.PAIRS["qBittorrent"], (31, 32), (1092, 1106), (1015, 1029), (978, 991)):
        base = f"/blob/{r.commit}/"
        assert f"{base}dist/windows/uninstaller.nsh#L22-L{last_registry}" in html
        for line in (80, 537, history, session, failed_load):
            assert f"{base}src/gui/search/searchwidget.cpp#L{line}-" in html


@pytest.mark.parametrize("target", ["tag", "commit", "range", "dynamic", "package"])
def test_source_drift_stops_rendering(tmp_path, objects, target):
    qbt, _, cli, _ = RELEASES
    key = "refs/tags/" + qbt.tag
    if target in ("tag", "commit"):
        objects[key + ("^{commit}" if target == "commit" else "")] = "0" * 40
    elif target == "range":
        objects[qbt.commit + ":src/base/preferences.cpp"] = "short"
    elif target == "dynamic":
        objects[qbt.commit + ":test/CMakeLists.txt"] = "find_package(Qt6)\nadd_test(test runner)" + "\n" * 50
    else:
        key = cli.commit + ":package.json"
        objects[key] = objects[key].replace(cli.tag, "9.9.9")
    with pytest.raises(ValueError):
        pilot.render(tmp_path, draft())


@pytest.mark.parametrize("value", ["", " ", None, 1, "x" * 401, "<img>", "https://example.test", "a@b", "a\nb"])
def test_only_short_editorial_text(value):
    notes = draft()
    notes[RELEASES[0].commit]["change"] = value
    with pytest.raises(ValueError):
        pilot.validate(notes)


def test_no_decision_override_or_missing_evidence():
    notes = draft()
    notes[RELEASES[0].commit]["approved"] = True
    with pytest.raises(ValueError):
        pilot.validate(notes)
    with pytest.raises(ValueError):
        json.loads('{"change":"a","change":"b"}', object_pairs_hook=pilot.unique)
    notes.pop(RELEASES[0].commit)
    with pytest.raises(ValueError):
        pilot.validate(notes)


def test_draft_cli_excludes_repository_and_never_overwrites(tmp_path, objects, monkeypatch, capsys):
    notes = tmp_path / "notes.json"
    notes.write_text(json.dumps(draft()), encoding="utf-8")
    output = tmp_path / "draft.html"
    args = ["pilot", "--sources", str(tmp_path), "--notes", str(notes), "--output"]
    monkeypatch.setattr(sys, "argv", args + [str(pilot.SITE / "public/index.html")])
    with pytest.raises(SystemExit):
        pilot.main()
    assert "outside this repository" in capsys.readouterr().err
    monkeypatch.setattr(sys, "argv", args + [str(output)])
    pilot.main()
    assert "HOLD" in capsys.readouterr().out
    output.write_bytes(b"keep")
    with pytest.raises(SystemExit):
        pilot.main()
    assert output.read_bytes() == b"keep"
