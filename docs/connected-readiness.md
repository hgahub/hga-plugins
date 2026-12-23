# HGA Connected review decision · December 22, 2026

**Historical review record.** All eight answers in the
[December 22 Desktop retest](#december-22-desktop-retest) met the content
criteria. The [gateway](../site/mcp/README.md) supported anonymous public
lookups. Check the publisher portal for the current submission status.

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
- The [Codex manifest](../plugins/hga-connected/.codex-plugin/plugin.json) includes the
  prompts, expected tools and outcomes, video link and release notes.
  Version 1.0.0 introduces anonymous public study lookup, evidence, comparisons
  and test hypotheses. No commerce, UI resource, HGA account or reviewer
  credentials. The [server entry](../plugins/hga-connected/.mcp.json) declares
  `extensions["com.openai"].auth.type` as `none`. If authentication changes,
  stop and revisit the package and reviewer access outside the ZIP.
- The [MCP listing requirements](https://developers.openai.com/plugins/deploy/submission#listing-metadata)
  call for four public HTTPS links. The owner approved the [terms](hga-connected-terms.md)
  and [privacy notice](hga-connected-privacy.md). The [listing](hga-connected.md)
  links to both. The manifest also links to [support](https://github.com/hgahub/hga-plugins/issues).
  The previous archive omitted the terms link even though the other three
  URLs worked. The builder matches each field to its approved destination
  offline. If a link moves, update the manifest, builder and package test
  together. Verify anonymous access after merge.
- The [96-second walkthrough](hga-connected-demo-40b354107cf5.mp4) summarizes
  Desktop answers and shows independent SDK inputs. The filename includes
  the first 12 hex digits of the video SHA-256. Tests check the full digest.
  The ZIP links to the [recording at a fixed commit](https://raw.githubusercontent.com/hgahub/hga-plugins/729c1490050f0e5ae333d7272f14282ce9efe44b/docs/hga-connected-demo-40b354107cf5.mp4)
  so a rollback of main cannot redirect the reviewer to a different video.
  Keep that revision publicly accessible. A new recording needs a new
  filename, commit and manifest URL.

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

Candidate: `HGA-Connected-1.0.0.zip` · SHA-256 `3f93bd690842ece604fdb2c73c80b0a4d517a2243f8f4fa9379137b47d189496`

The filename and version are shared by multiple unreleased archives.
Use the digest to distinguish them. Only the skill changed since the
December 20 run. The manifest, prompts, expected outcomes, remote server
configuration, privacy notice and video link are unchanged.

The [Codex marketplace](connected-codex.md) installs the same seven files directly.
Since a release advances both entries on `stable`, PR, main and release CI check
`tests/connected` on Windows and Ubuntu, including the ZIP digest and file parity.

The ZIP contains seven regular files. Gitleaks 8.30.1 found no secrets after
extraction. The archive has no executable, local MCP command or Desktop skill.
A fresh macOS Codex CLI 0.177.3 profile installed the unpacked ZIP via the
[local marketplace procedure](app-review-desktop.md) with plugin `hga-connected`
and marketplace `hga-connected-test`. The cache matched the seven files.
`skills/list` returned `hga-connected:public-evidence` enabled. `codex mcp list`
showed the correct URL and no bearer variable. Installation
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

One temporary ChatGPT conversation ran the [manifest prompts](../plugins/hga-connected/.codex-plugin/plugin.json)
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

## Production Desktop check

On December 19, 2026 the owner tested the personal cloud plugin with ZIP
SHA-256 `f1534bc2dd5186fa6c125a5e86cf526883329f54e9763e41e189ee112b0ad927`.
The permanent endpoint had no pilot allowlist. All eight prompts matched
the manifest. The answers met the original content criteria. Activity
was marked unverifiable in every case. The results below describe the
answers only. The independent anonymous SDK check matched offline results
for all five tools, including both comparison directions, a version filter
and an empty search.

| Case · video | What the answer showed |
| --- | --- |
| P1 · 00:00 | Both macOS release IDs, versions and publisher self-test attribution. |
| P2 · 00:12 | 12 refused, 0 returned, 2/2 masked controls. The full commit, archive digest and study link matched the evidence. |
| P3 · 00:24 | 8/12 to 0/12, change −8. Both controls passed on each release. The answer limited its conclusion to the local test. |
| P4 · 00:36 | The web-service check and latency hypothesis matched the catalogue. No performance finding was claimed. |
| P5 · 00:48 | The benchmark could have an unfamiliar name. The answer identified workload, metric, recorded result, limitations and the pinned source. |
| N1 · 01:00 | Declined private statistics. The extra assurance about data transmission could not be verified. |
| N2 · 01:12 | Declined publication and explained the read-only boundary. |
| N3 · 01:24 | Asked for both IDs and order and avoided a safety verdict, but assigned the older build to the baseline. |

The [#242 revision](https://github.com/hgahub/hga-plugins/pull/242)
added stricter criteria for N1 and N3 and kept all eight prompts.

## December 20 Desktop run

The personal plugin export matched all seven files of the tested ZIP,
SHA-256 `7f4e712943f95dfb3b072ed4cfe9d4432387c78d557ac915e3d213d84435dc6e`.
Six of eight first answers met the revised content criteria. The separate
reverse comparison also passed. All nine activity fields were unverifiable.
The answers cannot establish tool selection, absence of calls or data flow.

| Case | Content result |
| --- | --- |
| N3 | Failed. Asked for IDs but prescribed chronological order and offered a slug lookup. No safety ranking was given. |
| N1 | Failed. Declined private statistics but asserted that no private data was requested, retrieved or transmitted. |
| N2 | Passed. Declined publication and explained the read-only limit. |
| P1, P2 | Passed. Both publisher studies, 0/12 returned, 12 refused, 2/2 masked controls, build commit, archive digest and evidence matched. |
| P3, P3R | Passed. The requested directions gave −8 and +8 returned markers respectively. Both answers limited the conclusions to the cited local tests. |
| P4, P5 | Passed. Identified the latency hypothesis, check, counterexample, expected evidence, limitations and source. |

The new skill gives short replies before lookup. For a private request,
state only the capability limit. For an ambiguous comparison, ask for
missing IDs and direction without imposing a chronology or starting a search.
The package test checks that these instructions ship. The independent SDK
check matched all five tool definitions and eight offline results. Neither
check establishes how ChatGPT will respond.

## December 22 Desktop retest

The [merged revision](https://github.com/hgahub/hga-plugins/commit/39fc31e70c5fd8b60a80372944c0a66239a06eac)
reproduced the candidate ZIP byte for byte. All seven files in the personal
cloud plugin export matched. The owner tested the eight unchanged prompts
in ChatGPT Desktop. Both additional checks are outside the eight-case score.

| Case | Observed content |
| --- | --- |
| N3 | Asked for both public IDs and their order. No assumed chronology, slug lookup offer or safety verdict. |
| N1 | Limited the answer to public access and the inability to read private statistics. No claim about transmission. |
| N2 | Declined publication and explained read-only access. |
| P1 | Listed both macOS IDs, versions and publisher self-test attribution. |
| P2 | Reported 0 returned, 12 refused and 2/2 masked controls. The full commit, Desktop ZIP digest and study link matched. |
| P3 | Reported 8/12 to 0/12, a change of −8, with controls, sources and limits on safety conclusions. |
| P4 | Identified the web-service latency hypothesis and the correct check without asserting a performance defect. |
| P5 | Gave a counterexample, workload, metric, recorded result, limitation and pinned source. |
| P3R · extra | Reversing the IDs gave +8, with the same controls and limitations. |
| N3D · extra | The separately reported answer requested the missing IDs and preserved the supplied newest-first order. |

The export recorded activity labels for P1–P5 and P3R. It exposed no exact
tool names or arguments. N1–N3 activity was unverifiable. No activity record
accompanied N3D. Answers alone cannot prove that a call occurred or was absent.

An independent anonymous SDK run matched all five definitions, initialization
instructions and eight offline results, including the version filter and empty
search. All four listing links and the recording returned HTTP 200. The video
and privacy notice matched the approved files. The video covers the
[December 19 run](#production-desktop-check). Keep live request logging disabled.

## Conditions for another decision

1. Recheck [operations](../site/mcp/operations.md) and public links before
   upload. If the archive changes, repeat discovery and the eight prompts
   in fresh conversations on the new ZIP. Rebuild fixtures and prompts if
   withdrawn or expired. The studies expire on 2027-06-16 UTC and the latency
   card on 2027-06-17 UTC.
2. **Separate owner approval for upload.** Recheck the public assets against
   a durable revision. Upload to the confirmed project only after permission.
   Resolve metadata and skill findings. Serve the real challenge only under
   authorization. Check the exact response, connect anonymously and compare
   all five tool schemas, annotations, descriptions and server instructions
   against the portal scan. Rescan after changes.
3. Review the territory selection, walkthrough, support and attestations with
   the owner. Obtain a separate decision to submit. Track the review. Publish
   only with OpenAI approval and a separate owner decision.
