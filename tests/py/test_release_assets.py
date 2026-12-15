"""Run the actual release shell against a local gh double. No tokens or GitHub writes."""
import hashlib
import os
from pathlib import Path
import subprocess
import textwrap

import pytest

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(os.name == "nt", reason="Linux release job uses sha256sum")
ASSET = "HGA-App-Review-1.0.2.zip"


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
