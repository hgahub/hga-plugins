# HGA Connected in Codex

Connected installs a skill and the anonymous, read-only HGA evidence server.
It can query published studies, compare releases and look up testing hypotheses.
It has no local analysis engine. Install `hga` separately for project work.
Both can share a profile. Claude Code's marketplace still offers `hga` only.

## Install

Check `codex plugin list` and `codex mcp list` first. If a personal Connected
plugin already supplies the skill and server, keep it or disable it before
switching. If you manually added `hga-evidence`, check its URL and settings
before removing that manual entry with `codex mcp remove hga-evidence`.
Try a separate profile if you need to keep an existing setup intact.

Register the marketplace once. On a profile already tracking this repository's
`stable` branch, use `codex plugin marketplace upgrade hga-plugins` instead.

```sh
codex plugin marketplace add hgahub/hga-plugins --ref stable
codex plugin list --marketplace hga-plugins --available --json
```

Look for `hga-connected@hga-plugins`. If it is absent, check the selected
branch and release. The original HGA 1.6.0 tag contains only `hga`.
Once the entry appears, install it directly.

```sh
codex plugin add hga-connected@hga-plugins
codex plugin list --marketplace hga-plugins
codex mcp list
```

Expect an enabled plugin and one `hga-evidence` server at
`https://mcp.duumbi.dev/mcp` without a bearer token. Start a new conversation
and find `$hga-connected:public-evidence` in the skill picker. Installation
checks local registration. A lookup needs network access. To try it, ask
“Which public studies are available for hga-app-review?” Check the arguments
before approving. Send only public IDs and documented filters. Keep source,
paths, credentials, reports and private metrics out of requests.
See the [privacy notice](hga-connected-privacy.md).

## Update or remove

Refresh the configured Git source, then reinstall the desired entry.

```sh
codex plugin marketplace upgrade hga-plugins
codex plugin add hga-connected@hga-plugins
```

To remove only Connected, run `codex plugin remove hga-connected@hga-plugins`.
Leave the shared marketplace registered if you use HGA.

## Release checks

Use temporary, empty `CODEX_HOME` directories and run outside the checkout.
For a candidate, replace `stable` in the registration command with the branch
under test. For a local checkout, use `codex plugin marketplace add /absolute/path/to/checkout`.

1. Install Connected alone and verify the skill and server above. Compare
   its cached files with `plugins/hga-connected/`. Install `hga@hga-plugins`
   and check that `$hga:app-review` and Connected are both available.
2. In another profile, install HGA alone. Expect no HGA evidence server.
   Refresh the marketplace and install Connected. Remove only Connected and
   confirm HGA still works and the server registration disappears.
3. Run `python3 -m pytest tests/connected -q` in the checkout to compare the
   marketplace files with the [pinned candidate](connected-readiness.md#reproduce-the-candidate).
   The ZIP uses an explicit allowlist. Git distributes the whole plugin directory.
