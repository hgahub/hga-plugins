# Recognize trial 3 · filtering and performance

**The local filter and the #213 evaluation gate passed on this sample.**
The filter kept the same five useful paths as #234 and removed 12 false
leads. It still missed five useful paths. The API remains a separate task.

## Use the local filter

From a trusted HGA checkout with Python 3.9+ and Git, give the root of a
local web service checkout with an explicit latency objective.

```sh
python3 scripts/recognize_rank.py /path/to/checkout --latency-target --filtered
```

The [existing CLI](../recognize-ranking/README.md#try-it-locally) still
works without the last flag. Both modes use a single Git batch for candidate
content once the scope check passes. They inspect committed HEAD only. The
filter reads at most 12 regular files of up to 256 KiB each. It uses no
network service and never runs a workload.

- The original path check is unchanged. With a failed check, filtered
  suggestions need a local workload signal. With a passing check, the
  filter may only retain or drop baseline paths. An ineligible check,
  missing explicit goal or inactive card produces no filtered suggestions.
- Each returned path has a reason. The list can be empty. A match of
  `no-match` means no new path beyond the baseline, even if a supported
  baseline path remains. Inspect `suggestions` to see the actual shortlist.
- Fast byte checks skip expensive text scans when necessary markers are absent.
  A Go HTTP rate driver can also support a colocated manifest that names its
  package with a ko image, target and duration. Only a sibling main.go inside
  the bounded pool is considered. No imports are resolved outside the pool.
  All signals are heuristics. They cannot establish actual response times.

## Fresh comparison

The [screening log](screen.json), [protocol](protocol.md), [baseline](baseline.json)
and ranking code were [frozen together](https://github.com/hgahub/hga-plugins/commit/66a30602315c51334dd86f91ad56308825d79818)
before acquiring source files. The [labels](reference.json) were [frozen separately](https://github.com/hgahub/hga-plugins/commit/1f9beea82de4bed9c8125e1467a632b461e100c8)
before scoring. The [first run](result.json) used 12 new families, 42 candidate
files and the same reviewed card snapshot as trial 2. A single assessor
classified 10 files in six families as useful. The sample deliberately
includes load tools and Go frameworks. Five correct suggestions provide
limited evidence about precision on other projects.

| Measure | A · path baseline | C · #234 | D · filtered |
| --- | ---: | ---: | ---: |
| Useful / returned | 1/13 | 5/17 | 5/5 |
| Useful / possible slots | 1/36 | 5/36 | 5/36 |
| False leads | 12 | 12 | 0 |
| Missed useful files | 9/10 | 5/10 | 5/10 |
| Positive families found | 1/6 | 5/6 | 5/6 |
| Median ms per family | 0.090 | 0.765 | 0.660 |

D reduced the median by 13.7% against C. Compared with A it gained four
families, lost none and added 0.570 ms against a budget of 1 ms. Both C and D
had eight no-match cases. The distinction between an empty list and a retained
baseline path matters here.

Four misses came from cloud-ledger. The workflow launches scenarios using
environment settings, transfer scenarios call wrappers and a single iteration
can still issue a concurrent batch. A JMeter concurrency plug-in in the Azure
sample accounts for the fifth miss. The filter cannot infer all such behavior.
Retire this cohort before tuning those rules.

After the trial, [review #236](https://github.com/hgahub/hga-plugins/pull/236#discussion_r4978692558)
identified a false match in a Go comment. The driver check now ignores
comments and literals when looking for workload signals. Replaying all
three trials reproduced every non-timing result. The table retains the
original measurements.

## What was measured

The offline times above are medians over 31 rotating batches after warm-up.
They include local digest and evidence checks, plus library loads for C and D.
C repeats verification reads as in #234. D verifies ranges using the bytes
already checked in the same family. Both validate the entire reference before
timing. Download, tree enumeration, interpreter startup and human time are
excluded. CPU and filesystem conditions affect timing.

Two separate development checks on the same Mac used the previous cohorts.
On trial 2 with the corrected reference, D kept all 10 useful paths and removed
14 false leads. On pilot 1 it kept eight useful paths and removed four false
leads. These cohorts informed implementation choices.

A separate synthetic CLI check included process startup and Git. Twelve distinct
committed Locust-named Python files contained three HTTP tasks and nine helpers,
each padded with a 1 KiB comment. With one warm-up and 31 rotating runs per
variant, the median fell from 284 ms at a0f99cb to 129 ms with batching alone
and 128 ms with filtering enabled. All three printed identical JSON. These
figures apply to that small checkout.

## Replay

Run the [pilot acquisition snippet](../recognize-pilot/README.md#reproduce)
from the repository root, substituting `docs/recognize-filter/baseline.json`
for its original manifest. Keep Git objects outside the checkout. Then run offline.

```sh
python3 scripts/recognize_filter_eval.py --trees "$work" --blobs "$work"
python3 -m pytest -q tests/py/test_recognize_rank.py tests/py/test_recognize_filter_eval.py
```

The replay checks Git hashes and line ranges, including an empty Python module
with no evidence lines. It reconstructs the original check when supplied with
tree JSON. Missing objects invalidate the run. CI checks the saved trace
arithmetic and synthetic fixtures without downloading third-party code.
