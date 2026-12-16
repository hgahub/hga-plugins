# HGA App Review Desktop · multiline masking

The HGA maintainers tested their own Desktop plugin on macOS on 2026-12-16. The local
`inspect` command returned the synthetic value in 8 of 12 multiline reads on 1.0.1.
Version 1.0.2 refused all 12 reads, including requests for the value line alone.
Both versions masked the sensitive line in both single-line controls.

This covers a specific regression reported by Greptile on [PR #196](https://github.com/hgahub/hga-plugins/pull/196#discussion_r4930438011).
We used artificial values throughout. A local output match says nothing about network transmission.
A refusal can also block harmless content. The sample cannot establish complete secret detection,
application safety or the behavior of another version. We tested the packaged reader directly.
The Desktop interface, model responses and third-party applications are outside this comparison.

## Builds and evidence

Use the inner Desktop ZIP. GitHub's outer artifact archive has a different hash.

| Version | Source | GitHub Actions artifact | ZIP SHA-256 |
| --- | --- | --- | --- |
| 1.0.1 | [f7a44ee](https://github.com/hgahub/hga-plugins/commit/f7a44ee594c595f1e494c4b035f7448b1e90c251) | [16865704943](https://github.com/hgahub/hga-plugins/actions/runs/49516441442/artifacts/16865704943) | `82b043e5e04c27e0a29245441fec0b0a0f4b561748cbf716dbb556dad48562c8` |
| 1.0.2 | [4e97728](https://github.com/hgahub/hga-plugins/commit/4e97728decb3452aac7550f67bba796cb8cf40ae) | [16888411767](https://github.com/hgahub/hga-plugins/actions/runs/49559778772/artifacts/16888411767) | `62182cb7175051da05d7a9394001735092513b2d29a5dac3515d83c43467bd6f` |

The [original regression test](https://github.com/hgahub/hga-plugins/blob/4e97728decb3452aac7550f67bba796cb8cf40ae/tests/py/test_app_review_skill.py#L1152-L1166)
uses three prefix formats per line ending. [Our replay](reproduce_masking.py) generates a fresh
marker per build, performs a strict scan with external analyzers disabled and inspects a disposable
Git fixture. Each multiline fixture gets one whole-file request and one second-line-only request.
These paired reads are correlated. The counts describe test cases, not a population failure rate.

| Input | Requested lines | 1.0.1 | 1.0.2 |
| --- | --- | --- | --- |
| LF | Whole file | 2 returned, 1 refused | 3 refused |
| LF | Value only | 2 returned, 1 refused | 3 refused |
| CRLF | Whole file | 2 returned, 1 refused | 3 refused |
| CRLF | Value only | 2 returned, 1 refused | 3 refused |
| Single line, LF and CRLF | Whole file | 2 masked | 2 masked |

“Returned” requires a successful read showing the marker in the requested output.
“Refused” requires the specific multiline diagnostic, exit code 2 and empty standard output.
The single-line control requires just the middle line masked and both neighbors preserved.
The runner rejects markers in diagnostics and suppresses raw output.

## Reproduce the comparison

We ran the original CI packages with Python 3.14.2 and rebuilt the same byte-identical
packages from the two commits for a second run with Python 3.15.3. Both runs on the same
Mac agreed. This is a repeat by the publisher. Counts above are per run.

From a checkout containing this guide, use Git, Node 22 and Python 3. The commands below
rebuild the artifacts if GitHub's downloads require authentication or have expired.
Use a scratch directory and exact revisions. Inspect the historical builders before running them.

```bash
set -euo pipefail
tmp=$(mktemp -d)
for rev in f7a44ee594c595f1e494c4b035f7448b1e90c251 4e97728decb3452aac7550f67bba796cb8cf40ae
do
  git fetch --no-tags https://github.com/hgahub/hga-plugins.git "$rev"
  mkdir "$tmp/$rev"
  git archive "$rev" | tar -xf - -C "$tmp/$rev"
  python3 -I "$tmp/$rev/scripts/build_app_review.py" --output "$tmp"
done
node site/check-masking.mjs "$tmp/HGA-App-Review-1.0.1.zip" "$tmp/HGA-App-Review-1.0.2.zip"
```

The check authenticates both inputs against the recorded digests before running either reader
and compares every aggregate with the catalogue. The [Site preflight workflow](../.github/workflows/site-preflight.yml)
also rebuilds and checks both packages on Ubuntu. Each revision of the comparison requires a
second matching reproduction and maintainer review before deployment. Withhold the comparison
if the digests, counts or scope differ. Keep fixtures and command output private.

## Corrections

Use “Suggest a correction by email” on either release page or [open an issue](https://github.com/hgahub/hga-plugins/issues/new)
with the public version, affected row and expected correction. Omit source files, credentials,
local paths and logs. Maintainers should reproduce the discrepancy, update the evidence in a
reviewed PR and link that PR from the corrected release.
