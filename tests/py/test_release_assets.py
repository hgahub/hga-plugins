"""Run the actual release shell against a local gh double. No tokens or GitHub writes."""
import hashlib
import os
from pathlib import Path
import subprocess
import textwrap

import pytest

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(os.name == "nt", reason="Linux release job uses sha256sum")
ASSET = "HGA-App-Review-1.0.3.zip"


def release(tmp_path, mode):
    workflow = (ROOT / ".github/workflows/release.yml").read_text()
    step = workflow.split("- name: Publish verified Desktop assets", 1)[1].split("- name: Move stable", 1)[0]
    body = textwrap.dedent(step.split("run: |", 1)[1])
    data = b"synthetic archive"
    checksum = hashlib.sha256(data).hexdigest() + "  " + ASSET
    (tmp_path / ASSET).write_bytes(data)
    (tmp_path / (ASSET + ".sha256")).write_text(checksum + "\n")
    env = dict(os.environ, MODE=mode, DESKTOP_SUM=checksum, RELEASE_TAG="v1.6.0",
               RUNNER_TEMP=str(tmp_path), GITHUB_SHA="abc", GITHUB_RUN_ID="777")
    stub = r"""
git() { echo abc; }
gh() {
  echo "$*" >> calls
  case "$1 $2" in
    "run download")
      test "$3" = 777 || return 1
      mkdir -p "${!#}"
      cp HGA-* "${!#}/"
      if [[ $MODE = corrupt ]]; then echo changed >> "${!#}/$asset"; fi
      if [[ $MODE = sidecar ]]; then echo changed >> "${!#}/$asset.sha256"; fi
      ;;
    "release view")
      [[ $MODE != new ]] || return 1
      if [[ $MODE = draft ]]; then echo false; else echo true; fi ;;
    "release create")
      [[ $MODE = new && -f $4 && -f $5 ]] || return 1 ;;
    "release download")
      mkdir -p "${!#}"
      cp HGA-* "${!#}/"
      if [[ $MODE = drift ]]; then echo changed >> "${!#}/$asset"; fi ;;
    *) return 1 ;;
  esac
}
"""
    result = subprocess.run(["bash", "-eo", "pipefail", "-c", stub + body], env=env, cwd=tmp_path,
                            capture_output=True, text=True)
    return result.returncode, (tmp_path / "calls").read_text()


@pytest.mark.parametrize("mode", ["new", "existing", "corrupt", "sidecar", "drift", "draft"])
def test_publish_verified_assets(tmp_path, mode):
    code, calls = release(tmp_path, mode)
    assert (code == 0) == (mode in ("new", "existing"))
    assert ("release create" in calls) == (mode == "new")
    if mode in ("existing", "new", "drift"):
        assert "release download" in calls


@pytest.mark.parametrize("mode", ["matches", "wrong-version", "wrong-digest"])
def test_tag_requires_published_desktop_pin(tmp_path, mode):
    workflow = (ROOT / ".github/workflows/release.yml").read_text()
    step = workflow.split("      - name: Compute expected Desktop checksum from the tag", 1)[1]
    guard = step[step.index("read -r digest archive"):step.index('echo "checksum=')]
    (tmp_path / "expected").mkdir()
    (tmp_path / "expected/app.zip.sha256").write_text(f"{'a' * 64}  {ASSET}\n")
    site = tmp_path / "site/public"
    site.mkdir(parents=True)
    name = ASSET if mode != "wrong-version" else "other.zip"
    digest = ("b" if mode == "wrong-digest" else "a") * 64
    (site / "index.html").write_text(f'<code>{name}</code><code id="zip-sha">{digest}</code>')
    result = subprocess.run(["bash", "-ec", guard], cwd=tmp_path, env=dict(os.environ, RUNNER_TEMP=str(tmp_path)))
    assert (result.returncode == 0) == (mode == "matches")
