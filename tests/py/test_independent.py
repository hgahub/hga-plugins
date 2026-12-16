"""Offline release pilot. Synthetic Git responses only, including hostile source text."""
import json
from pathlib import Path
import re
import sys

import pytest

from conftest import load

pilot = load("independent", str(Path(__file__).resolve().parents[2] / "site/independent.py"))
RELEASES = [r for pair in pilot.PAIRS.values() for r in pair]


def draft():
    return {key: dict.fromkeys(fields, "A & B") for key, fields in pilot.template().items()}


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
