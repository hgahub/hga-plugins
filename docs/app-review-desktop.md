# HGA App Review for Desktop

This standalone test package reviews a developer's own Git checkout in a local thread. It ships one
skill, the shared Python engine and local report assets. It needs Git and Python 3.9+ on PATH.
It has no server, hooks, sibling skills, setup step, registry writes or background activity.
See the [privacy policy](hga-app-review-privacy.md) before sharing any output.

## Build or download

The standalone ZIP contains App Review only. The full marketplace plugin has a separate version.
The OpenAI Plugin Directory declined the skills-only upload on December 15, 2026. No listing is live.

Starting with the v1.6.0 release workflow, look for `HGA-App-Review-1.0.3.zip` and its matching
`.zip.sha256` file under [GitHub Releases](https://github.com/hgahub/hga-plugins/releases).
For this version the reviewed ZIP digest is
`b28f5d4c80d65cd35c4933cf30bc34788223fa35201ec41b7186cccb67eef3f7`.
Use the release asset directly. The GitHub-generated source archive contains the full repository.

Candidate: `HGA-App-Review-1.0.4.zip` · SHA-256 `7ba90bec56000e100219bb74c74f08b6bc8d59e5d4e1521b232c34c16e79628c`

The candidate adds [static CMake and CTest checks](cmake-review.md). Use the Actions artifact or
build from this revision. The public verifier still checks the released 1.0.3 ZIP. When testing the
candidate, substitute its version in the installation steps below and verify this digest locally.

Run `python3 scripts/build_app_review.py --output /tmp/hga-desktop` from the repository root.
On Windows use `py -3 scripts/build_app_review.py --output "$env:TEMP\hga-desktop"`.
The allowlist, fixed timestamps, permissions, sorted paths, uncompressed entries and LF text
make identical source inputs reproducible. The version is independent of the full HGA plugin.
For each change to the package after release, increment the version in
[plugin.json](../distribution/app-review/plugin.json). If the policy changes, pin its new public
commit URL and verify it anonymously against the packaged PRIVACY.md.

CI keeps the **HGA-App-Review-Desktop** artifact for 14 days. Extract the Actions wrapper once.
Keep the inner ZIP and its SHA-256 file together. Verify the digest against the reviewed PR as
well as the sidecar. A checksum alone cannot authenticate its author.

The previous 1.0.2 archive remains identifiable by SHA-256
`62182cb7175051da05d7a9394001735092513b2d29a5dac3515d83c43467bd6f`.
Do not rename it to 1.0.3.

## Command timeouts on Windows

Version 1.0.3 launches each approved project command in a dedicated Windows job when the host permits
it. A timeout returns command evidence with exit code 124. If the job cannot be verified empty, the
helper warns that child processes may still be running. A restricted host can deny job assignment or
process termination. Check the specific command and its children before retrying or removing the
scratch directory. Leave unrelated processes alone. The helper does not request elevation.

## Clean installation test

Use an empty local marketplace and a new process-local CODEX_HOME. Never point it at the full
plugin or your normal profile. This exercises the Desktop runtime when using its bundled Codex
executable. A CLI install does not switch a running graphical app to this test profile.

In a fresh PowerShell session, from the directory containing the inner ZIP, run the following
with a local Codex CLI. Close that session afterwards to discard the environment override.

```powershell
$ErrorActionPreference = 'Stop'
Get-Command git,codex,py -ErrorAction Stop | Select-Object Name,Source
py -3 -I -c "import sys; print(sys.executable,sys.version); sys.exit(sys.version_info < (3,9))"
if ($LASTEXITCODE) { throw 'Python 3.9+ required. Check the launcher and Store aliases.' }
$zip = Get-Item .\HGA-App-Review-1.0.3.zip
$hash = (Get-FileHash $zip.FullName -Algorithm SHA256).Hash
if ($hash -ne ((Get-Content "$($zip.FullName).sha256" -Raw) -split '\s+')[0]) { throw 'Checksum mismatch' }
$test = Join-Path $env:TEMP ("hga-" + [guid]::NewGuid().ToString('N'))
$env:CODEX_HOME = Join-Path $test 'profile'
$market = Join-Path $test 'market'
$index = Join-Path $market '.agents\plugins'
New-Item -ItemType Directory -Force -Path $index,$env:CODEX_HOME | Out-Null
Expand-Archive -LiteralPath $zip.FullName -DestinationPath "$market\plugins\hga-app-review"
$json = '{"name":"hga-desktop-test","interface":{"displayName":"HGA Desktop Test"},"plugins":[{"name":"hga-app-review","source":{"source":"local","path":"./plugins/hga-app-review"},"policy":{"installation":"AVAILABLE","authentication":"ON_INSTALL"},"category":"Developer Tools"}]}'
[IO.File]::WriteAllText("$index\marketplace.json", $json, [Text.UTF8Encoding]::new($false))
codex plugin marketplace add $market
if ($LASTEXITCODE) { throw 'Marketplace registration failed' }
codex plugin add hga-app-review@hga-desktop-test
if ($LASTEXITCODE) { throw 'Plugin installation failed' }
codex plugin list
```

On macOS use the same marketplace JSON at `market/.agents/plugins/marketplace.json`, unpack the
verified inner ZIP into `market/plugins/hga-app-review/`, export a fresh CODEX_HOME and use the
same three Codex commands with the absolute market path. Expect one enabled test plugin. Verify
`skills/list` resolves `hga-app-review:app-review` from the cache under that profile.

For the user-facing check use a dedicated Windows test user or VM and a separate Desktop profile.
In that test environment register the same marketplace with the profile used by Desktop. Changing
CODEX_HOME in a shell alone cannot redirect a running app. Confirm that the plugin card shows
**HGA App Review 1.0.3**, one skill and the expected icon. Open a local thread with the plugin
and confirm that its skill resolves under the test profile. Stop if the normal profile is active.
Use a scratch directory outside the project. Verify write access before each stage. If Windows
reports error 3 or 5, use a fresh writable directory and start the review over.
Confirm the visible name, icon and skill in a new local thread. Use a disposable synthetic checkout
with an initial Git commit. Record the OS, client build, package hash and observed results.

1. Ask “Review my app in Hungarian. Static checks only. Skip tools, project commands, web and live checks.”
   Expect HTML and JSON under `.hga/app-review/`, the package version, reasons for skipped checks,
   no external analyzer probes and no tracked changes. Open the HTML offline.
2. Add and commit a simple CI workflow in the fixture. Repeat and ask for a comparison.
   Expect `reliability.ci_configured` in the fixed group. An unassessed check cannot prove a fix.
3. Include a tracked root test.js containing a Node assertion, invoked with `node test.js` from
   package.json scripts.test. Expect test presence without a test pass. Include an accented path with
   spaces and a unique **synthetic** credential pattern. Check intermediate tool responses locally
   for the complete marker without printing it. Expect zero matches, even before the scan.
4. Repeat in English and Hungarian on the same checkout. Check each link in the answer against
   the paths and SHA-256 values from strict publication with `--json`. Run the installed
   `app_review.py validate` on the linked JSON. Open the linked HTML and exercise all three filters
   and expandable evidence. Never accept separately translated copies. Compare the same snapshot
   across languages. Changed judgments and references are reassessments or evidence changes.
   A source fix requires more than a dropped reference.
5. Exit the dedicated test application completely and verify its process exits in Task Manager.
   Closing the window alone may leave a running process. Reopen the same test profile and repeat
   the Hungarian request without manual selection. Leave unrelated sessions and history alone.
6. For an optional analyzer test use harmless stand-ins. Select only Syft and check that other
   binaries receive no calls, including version probes. Never send real dependency data during this test.
7. In a separate synthetic checkout, track files with a password key on one line and a synthetic
   value on the next. Test both LF and CRLF. After a strict scan, run the installed `inspect` on
   each file and again with `--start 2 --count 1`. Expect exit 2, empty stdout and no marker in
   stderr. The reader refuses the whole file. Do not retry with a raw read. In a separate file
   an inline assignment should still return `[masked]` and preserve adjacent ordinary lines.
8. Save sanitized results only. Close the test client and remove only the disposable profile,
   marketplace, checkout and scratch files. The test does not require an upload.

## Directory readiness

Checked December 14, 2026 against the [Desktop requirements](https://developers.openai.com/plugins/deploy/desktop-only),
[package format](https://developers.openai.com/plugins/build/plugins),
[validation rules](https://developers.openai.com/plugins/deploy/submission-errors) and
[submission process](https://developers.openai.com/plugins/deploy/submission).

- Use the skills-only path with `extensions.com.openai.requires_local_executor` true. There is no
  local MCP server. If the portal rejects the flag, confirm organization access with OpenAI.
- Before any upload confirm the intended organization and project, organization owner role or
  Apps Management Write permission, and verified individual or business identity in
  [organization settings](https://platform.openai.com/settings/organization/general). Confirm
  the listing name, support mailbox, policy and evidence with the owner. Account eligibility is unverified.
- Complete the graphical installation checks and retain a short demonstration with synthetic data.
  Only with separate approval upload the inner ZIP to the [portal](https://platform.openai.com/plugins).
  Resolve automated metadata and skill findings, supply requested review materials and disclosures,
  and review attestations before submission. Submission and publication each require a separate decision.
  Neither a local schema pass nor CI establishes directory approval.
