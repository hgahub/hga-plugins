"""Replay #196 on two pinned Desktop ZIPs. Only aggregate counts leave the fixture."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import zipfile


PINS = {
    "1.0.1": "82b043e5e04c27e0a29245441fec0b0a0f4b561748cbf716dbb556dad48562c8",
    "1.0.2": "62182cb7175051da05d7a9394001735092513b2d29a5dac3515d83c43467bd6f",
}


def checked_zip(path, digest):
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != digest:
        raise ValueError("Unexpected Desktop ZIP digest")
    return content


def run(root, archive):
    with zipfile.ZipFile(io.BytesIO(archive)) as package:
        package.extractall(root / "package")
    script = root / "package/skills/app-review/scripts/review.py"
    repo = root / "fixture"
    repo.mkdir()
    # Keep the new repository independent of a calling worktree, Git hooks and EOL filters.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "PYTHON"))}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)

    def command(*args):
        return subprocess.run(args, cwd=repo, env=env, capture_output=True, timeout=30)

    def cli(action, *args):
        return command(sys.executable, "-I", "-B", script, action, repo, *args)

    marker = ("synthetic1" + secrets.token_hex(12)).encode()
    cases = []
    for ending, eol in [("lf", b"\n"), ("crlf", b"\r\n")]:
        for key, prefix in [("plain", b"password:"), ("quoted", b'"token":'), ("auth", b"Bearer")]:
            name = ending + "-" + key
            (repo / name).write_bytes(prefix + eol + b"  " + marker + eol)
            cases.append((name, ending, []))
            cases.append((name, ending + "Partial", ["--start", "2", "--count", "1"]))
        name = ending + "-inline"
        (repo / name).write_bytes(eol.join([b"before", b"password: " + marker, b"after", b""]))
        cases.append((name, "inline", []))

    for args in [("init", "--template="), ("-c", "core.autocrlf=false", "add", "."),
                 ("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                  "commit", "-m", "🧪 test: add synthetic fixtures")]:
        if command("git", *args).returncode:
            raise ValueError("Fixture setup failed")
    scan = root / "scan.json"
    if cli("scan", "--strict", "--no-tools", "-o", scan).returncode:
        raise ValueError("Strict scan failed")

    counts = {}
    for name, group, window in cases:
        result = cli("inspect", "--scan", scan, "--path", name, *window)
        if marker in result.stderr:
            raise ValueError("Unexpected diagnostic")
        if result.returncode == 2 and not result.stdout and b"multiline credential" in result.stderr:
            outcome = "refused"
        elif result.returncode == 0 and not result.stderr:
            lines = json.loads(result.stdout)["lines"]
            if group == "inline" and lines == ["before", "[masked]", "after"] and marker not in result.stdout:
                outcome = "masked"
            elif group != "inline" and lines[-1].strip().encode() == marker and len(lines) == (1 if window else 2):
                outcome = "returned"
            else:
                raise ValueError("Unexpected inspection output")
        else:
            raise ValueError("Unexpected inspection status")
        bucket = counts.setdefault(group, {})
        bucket[outcome] = bucket.get(outcome, 0) + 1
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", type=Path, nargs=2, help="inner ZIPs in version order (1.0.1 then 1.0.2)")
    args = parser.parse_args()
    try:
        # Pin both before executing either. Extract the exact bytes that passed validation.
        archives = {v: checked_zip(path, PINS[v]) for v, path in zip(PINS, args.archives)}
        results = {}
        for version, archive in archives.items():
            with tempfile.TemporaryDirectory() as tmp:
                counts = run(Path(tmp).resolve(), archive)
                results[version] = {"sha256": PINS[version], "counts": counts}
    except Exception as error:
        # Child output, arguments, exceptions and input paths can contain private text.
        sys.exit(f"Reproduction incomplete ({type(error).__name__}). No results published.")
    print(json.dumps(results, sort_keys=True))


if __name__ == "__main__":
    main()
