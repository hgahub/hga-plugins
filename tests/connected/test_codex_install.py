"""Exercise the actual Codex catalogue reader in a disposable, signed-out profile."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
CODEX = shutil.which("codex")


@pytest.mark.skipif(not CODEX, reason="Codex CLI required (installed on Linux CI)")
def test_install_and_remove_connected(tmp_path):
    profile = tmp_path / "profile"
    profile.mkdir()

    def cli(*args):
        result = subprocess.run(
            [CODEX, *args, "--json"], cwd=tmp_path, check=True, stdout=subprocess.PIPE,
            env=dict(os.environ, CODEX_HOME=str(profile)), timeout=60,
        )
        return json.loads(result.stdout)

    def installed():
        plugins = cli("plugin", "list", "--marketplace", "hga-plugins")["installed"]
        return {p["pluginId"] for p in plugins if p["enabled"]}

    hga = "hga@hga-plugins"
    connected = "hga-connected@hga-plugins"
    cli("plugin", "marketplace", "add", str(ROOT))
    cache = Path(cli("plugin", "add", connected)["installedPath"])
    assert installed() == {connected}
    skill = Path("skills/public-evidence/SKILL.md")
    assert (cache / skill).read_bytes() == (ROOT / "plugins/hga-connected" / skill).read_bytes()
    server, = cli("mcp", "list")
    assert server["enabled"] and server["name"] == "hga-evidence"
    assert server["transport"]["url"] == "https://mcp.duumbi.dev/mcp"
    assert server["transport"]["bearer_token_env_var"] is None

    cli("plugin", "add", hga)
    assert installed() == {hga, connected}
    cli("plugin", "remove", connected)
    assert installed() == {hga}
    assert cli("mcp", "list") == []
