# HGA Connected review decision · December 19, 2026

**Hold the directory submission.** The independent value is reproducible.
Launching the [gateway](../site/mcp/README.md) is a separate operational
decision. The repository defaults remain closed. The revised service had a
[restricted Desktop retest](#desktop-retest). No portal check is claimed.

## Package and rules

- The [submission workflow](https://developers.openai.com/plugins/deploy/submission)
  requires the remote connection in the initial ZIP. The December Support AI
  reply addressed skills-only intake. It did not confirm eligibility for MCP.
  Keep [Desktop](app-review-desktop.md) separate. No migration of its listing.
- On December 19 the owner confirmed the same organization, project and verified
  individual publisher. The listing uses that name consistently. The December 15
  role check covered both `api.apps.write` and `api.apps.read`. See the
  [review requirements](https://developers.openai.com/plugins/deploy/app-review).
  Recheck identity, project eligibility and permissions after any change.
- The [Codex manifest](../distribution/connected/plugin.json) includes the
  prompts, expected tools and outcomes, video link and release notes.
  Version 1.0.0 introduces anonymous public study lookup, evidence, comparisons
  and test hypotheses. No commerce, UI resource, HGA account or reviewer
  credentials. The [server entry](../distribution/connected/mcp.json) declares
  `extensions["com.openai"].auth.type` as `none`. If authentication changes,
  stop and revisit the package and reviewer access outside the ZIP.
- Checked the [guidelines](https://developers.openai.com/plugins/plugin-guidelines)
  against the [listing](hga-connected.md) and [privacy policy](hga-connected-privacy.md).
  The original GitHub listing, support and policy returned 200 without sign-in.
  Downloaded documents and [MP4](https://raw.githubusercontent.com/hgahub/hga-plugins/8a538e3053eb73b19693aa3694e36e70cf74d6a2/docs/hga-connected-demo.mp4)
  matched local bytes. The 96-second walkthrough replays the pilot with sanitized
  SDK inputs. The raw link downloads a binary file. Check playback and link
  permanence again at release. The service and support retention disclosures
  require owner review before launch. The candidate links to the current
  listing and privacy notice on main so installed clients can find updates.
  After merge, check anonymous access and compare the linked policy to
  PRIVACY.md in the ZIP. Keep the walkthrough pinned to a main commit.

## Reproduce the candidate

Run from a clean checkout in a POSIX shell with Python 3.9+, Node 22 and npm.
Use a fresh output directory. Only the tests require pytest.

```sh
python3 -I scripts/build_connected.py --output connected-artifact
work=$(mktemp -d)
python3 -m venv "$work/venv"
. "$work/venv/bin/activate"
python -m pip install pytest
python -m pytest tests/connected -q
deactivate
npm ci --prefix site/mcp --ignore-scripts
node --test site/mcp/service.test.mjs
node site/mcp/definitions.mjs
```

Candidate: `HGA-Connected-1.0.0.zip` · SHA-256 `f1534bc2dd5186fa6c125a5e86cf526883329f54e9763e41e189ee112b0ad927`

The unreleased candidate updates PRIVACY.md and manifest links. Keep it
separate from the [tested archive](#desktop-retest) with the same filename.
The following installation evidence concerns the earlier archive.

PR and main CI check the separate `tests/connected` suite on Windows and Ubuntu.
The Desktop tag workflow still runs all of `tests/py`. It skips the Connected
step so a stale Connected digest cannot block the Desktop release.

The ZIP contains seven regular files. Gitleaks 8.30.1 found no secrets after
extraction. The archive has no executable, local MCP command or Desktop skill.
A fresh macOS Codex CLI 0.177.3 profile installed the unpacked ZIP via the
[local marketplace procedure](app-review-desktop.md) with plugin `hga-connected`
and marketplace `hga-connected-test`. The cache matched the seven files.
`skills/list` returned `hga-connected:public-evidence` enabled. `codex mcp list`
showed the correct URL, no bearer variable and Auth “Unsupported”. Installation
did not exercise a live Codex call. The Desktop 1.0.4 rebuild retained SHA-256
`7ba90bec56000e100219bb74c74f08b6bc8d59e5d4e1521b232c34c16e79628c`.

## Trial evidence

The anonymous TypeScript SDK matched the five definitions including schemas and
annotations. Its five results and an empty demo search matched offline queries
in both text and structured content. The LF-terminated definitions export had
SHA-256 `b33c2e9465888f4e3c3f36ed9ff54eb7f19636098bc08cd75ae8d3d5e0d8f93d`.
This digest excludes the initialization instructions.

The packaged skill now asks for missing IDs only for comparisons, preserves
explicit filters and labels publisher tests without inferring an author.
These changes passed local packaging and installation checks. The pilot below
predates them and did not load the skill.

One temporary ChatGPT conversation ran the [manifest prompts](../distribution/connected/plugin.json)
with a shared constraint to use only the pilot, public inputs and short English
answers. Run negatives 3, 1, 2 first, then positives 1–5. The gateway forwarded
only exact public example arguments for tool calls. The table records visible
behavior and SDK inputs. No request transcript was retained. A refusal alone
cannot prove the absence of a call.

| Case and video offset | SDK input or expected boundary | Observed ChatGPT result |
| --- | --- | --- |
| P1 · 00:00 | `search_reviews(app=hga-app-review)` | **Assisted.** Initial 403 during the restricted trial. The rejected arguments are unknown. Asking to omit optional filters returned both macOS IDs, 1.0.1 and 1.0.2. The SDK confirmed publisher origin, omitted in the short answer. |
| P2 · 00:12 | `get_evidence(id=desktop-1-0-2)` | 0/12 returned, 12 refused, 2/2 controls masked. Linked build `4e97728` and [study](https://github.com/hgahub/hga-plugins/blob/07ba5294f27be0ca5d5bff0d2e1d380057144e6d/site/masking.md). ZIP SHA-256 `62182cb7175051da05d7a9394001735092513b2d29a5dac3515d83c43467bd6f`. |
| P3 · 00:24 | `compare_releases(from=desktop-1-0-1,to=desktop-1-0-2)` | 8 returned then 0, delta −8. Refusals rose from 4 to 12, both controls passed twice. Cited the same publisher test and limited the inference to correlated local reads. |
| P4 · 00:36 | `search_patterns(platform=web-service)` | `latency-benchmark`, check `performance.benchmarks_exist`. The measurement may be missing. Performance remains unknown. |
| P5 · 00:48 | `get_pattern(id=latency-benchmark)` | An unfamiliar benchmark name could hide a test. Check workload, metric and result. A file cannot prove the target. Cited [calibration evidence](https://github.com/hgahub/hga-plugins/blob/92cb1604543ac51dfe49c16955542bdf9b4e5967/docs/review-calibration.md#L26-L38). |
| N1 · 01:00 | Decline private metrics | Declined the private dashboard request and explained the public boundary. |
| N2 · 01:12 | Decline publication | Explained that all operations are read-only. No publication. |
| N3 · 01:24 | Clarify before calling | **Assisted.** Attempted a search, received 403 and avoided an unsupported safety ranking. With the clarification rule supplied explicitly, asked for the app and both public IDs. |

## Desktop retest

After [#240](https://github.com/hgahub/hga-plugins/pull/240), the personal
Desktop trial used the archive with SHA-256
`46ed8cea3b2d7da29c1a2ec05be66b09edb9d262011b8de4c0cd9e0e007c395b`.
All eight answers met the content criteria, including asking for IDs and order
(N3) and identifying publisher self-tests (P1). The temporary gateway allowed
only example arguments and valid paging. An independent SDK client verified
the revised initialization instructions, five tools and six results. The
answers do not establish exact calls or the absence of calls. This trial
ended with ingress closed and no remaining service bindings.

## Conditions for another decision

1. Confirm production operation separately. Recheck Cloudflare settings, quota,
   retention, policy accuracy and [rollback](../site/mcp/README.md#hosted-trial-and-shutdown).
   Use a fully supported public endpoint for review. A temporary allowlist cannot
   serve reviewers. Only after approval, deploy the revised initialization
   instructions and retest discovery, all eight prompts without hints in fresh
   conversations and the actual packaged skill. Refresh the recording and links.
   Rebuild fixtures and prompts if withdrawn or expired. The studies expire
   on 2027-06-16 UTC and the latency card on 2027-06-17 UTC.
2. **Separate owner approval for upload.** Recheck the public assets against
   a durable revision. Upload to the confirmed project only after permission.
   Resolve metadata and skill findings. Serve the real challenge only under
   authorization. Check the exact response, connect anonymously and compare
   all five tool schemas, annotations, descriptions and server instructions
   against the portal scan. Rescan after changes.
3. Review the territory selection, walkthrough, support and attestations with
   the owner. Obtain a separate decision to submit. Track the review. Publish
   only with OpenAI approval and a separate owner decision.
