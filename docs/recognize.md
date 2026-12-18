# D.A.R.T. Recognize · local evidence library

A pattern suggests a question to test. Only fresh local evidence can change a finding.
From a trusted checkout, list the current hypotheses offline with Python 3.9 or later.

```sh
python3 scripts/recognize.py
```

The command reads [one curated file](recognize.json) and prints JSON. It takes no project
input, follows no links and runs no suggested test. The list is unranked. An empty list
means no records are current. A nonzero exit means the library cannot be trusted or read.
Use the loader for current records. The source file may include retired records.

## Evidence review

| Pattern | Reviewed observation | Counterexample and boundary |
| --- | --- | --- |
| [Partial handoff](../site/follow-up.md) | [#192](https://github.com/hgahub/hga-plugins/pull/192#discussion_r4911738729) found disagreement between handoff and verification. The fixed partial flow accepts the reference and retains a deferred criterion on resume. | A different issue number and a closing reference both fail the initial check. Testing both again on resume is a suggested extension. |
| [Multiline masking](../site/masking.md) | [#196](https://github.com/hgahub/hga-plugins/pull/196#discussion_r4930438011) led to a replay with synthetic values. Version 1.0.1 returned the marker in 8 of 12 split reads. Version 1.0.2 refused all 12. | Both builds masked both single-line controls. A blanket refusal would fail that control. The reads are correlated and only measure local output. |
| [Latency benchmark](review-calibration.md) | The [approved fixtures](review-approvals.json) for the benchmark check flag a service missing a benchmark (web-service-4) and pass a recognized benchmark (web-service-5). | With no target, cli-5 stays unassessed. The labels cover presence and applicability. Testing actual latency or looking for an unfamiliar benchmark goes beyond these fixtures. |

The source reviews and fixture approvals cover their original cases. The new generalizations
are subject to repository review here. Only the latency mapping has been evaluated on other projects.
The [held-out pilot](recognize-pilot/README.md) excluded these families. Its latency
lookup found more workloads but produced too many false leads to justify a public API.
The [second trial and local CLI](recognize-ranking/README.md) rank HTTP workloads
by request and repetition signals. The second trial exceeded the original time budget.
The [third trial](recognize-filter/README.md) passed both local and #213
evaluation criteria on a new sample. Use `--latency-target --filtered` to
suppress unsupported fallback paths. The [read-only API](../site/api/README.md)
uses the local loader during packaging and does no remote project matching.

## Schema 1 and moderation

The envelope contains integer `schema` and an array of `patterns`. Each record has these fields.

| Fields | Meaning |
| --- | --- |
| `id`, `version` | Stable public slug and positive integer revision. Only one revision per slug in the current snapshot. |
| `applicability` | `check_id`, `platform`, `build_system` and a required `condition`. The build value `independent` means the build tool is irrelevant. The first two records refer to workflow and reader behavior. Only the benchmark key is an app-review catalogue check. |
| `source` | Public `review` link and commit-pinned `evidence` link. Calibration records also list approved `cases`. |
| `hypothesis`, `counterexample`, `safe_test`, `expected_evidence`, `limit` | A falsifiable question, a misleading lookalike or control, an inert test description, observable result and inference boundary. |
| `valid_from`, `expires_on`, `withdrawn_on` | UTC calendar dates in YYYY-MM-DD. Start inclusive, expiry and withdrawal exclusive. A null withdrawal means no withdrawal is scheduled. These seeds have a six-month review window. |

1. Use only material authorized for public review. Never copy a private report, account,
   repository name, path, prompt, credential, executable instruction or raw output into a PR.
   A private dashboard opt-in grants no permission to contribute. There is no import endpoint.
2. Check the public review and immutable evidence against the claim and its control.
   Reproduce the relevant tests. For calibration, verify the label, approval and fixture digest.
   Require a maintainer to review both content and pins before merge. Reject changes with
   private identifiers, commands, embedded markup, unreviewed sources or unsupported claims.
3. For an accepted revision, increment the version and replace its entry in `REVIEWED` in
   [the loader](../scripts/recognize.py). Use `fingerprint(record)` on the parsed object
   (SHA-256 of compact key-sorted ASCII-escaped JSON). No field in a contribution can approve it.
   The loader rejects the entire file on any altered record, unknown or missing ID, duplicate
   field or mismatched schema. Even after a pin update, required fields, revision types,
   public source link formats and dates are checked for every record, including inactive ones.
   These checks cannot verify the linked claims or judge the safety of newly written prose.
4. To withdraw, set `withdrawn_on`, increment the version and replace the old pin together.
   A former snapshot then fails against the updated loader. For sensitive content remove
   the record and pin instead, and follow incident handling. Offline copies of the old
   code and data cannot be recalled. Recheck sources before any extension of expiry.

The pins protect data under a trusted loader. Anyone able to change both can replace the
policy, so review the diff before running code. The loader does no remote freshness check.
The [disclosure contract](../site/README.md) and private reports are unchanged.
Rebuild the API after withdrawals. Local reviews remain independent of it.

## Recheck locally

```sh
python3 -m pytest -q tests/py/test_recognize.py tests/py/test_review_calibration.py
python3 -m pytest -q tests/py/test_issue_verify.py -k partial
python3 -m pytest -q tests/py/test_app_review_skill.py -k inspect
node --test site/disclosure.test.mjs
```
