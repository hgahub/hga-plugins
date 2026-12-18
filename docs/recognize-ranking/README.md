# Recognize trial 2 · local HTTP workload ranking

**Keep C as an opt-in local aid. Hold the public API (#213).** On 12 new
project families C found useful files in all six families with a workload in
the sampled pool. It still returned many irrelevant paths and took an extra
1.754 ms per family over A, above the 1 ms budget.

## Try it locally

Run from a trusted HGA checkout with Python 3.9+ and Git. Supply the root of
a local web service repository. Use the flag only with an explicit latency goal.

```sh
python3 scripts/recognize_rank.py /path/to/checkout --latency-target
```

The command lists committed HEAD and reads at most 12 regular candidate blobs
of at most 256 KiB each, in path order. Uncommitted edits, symlinks, submodules
and vendored paths are excluded. It disables Git transport and lazy fetching.
Use a trusted local Git configuration. Unavailable objects can stop the run.
No workload is executed, no data is sent and no review file is changed.

Git paths can contain non-UTF-8 bytes. The JSON uses escaped surrogate code
points for those bytes. In Python, recover the original bytes with
`path.encode("utf-8", "surrogateescape")` after JSON decoding. Some JSON
readers reject lone surrogates.

The JSON includes the commit, the original path check on this slice and up to
three suggestions. A failed check, explicit target and active reviewed v1 card
are required to add suggestions. Direct signals such as a Locust HTTP task
take priority over wrappers. Ties use path order. A reason is a clue for
inspection. The static rules can match inert examples and miss indirect calls.
`no-match` preserves the original suggestions, which can include nonempty
fallbacks with reason `baseline`. A successful path check says nothing about
the service meeting its latency goal.

## Results

The [protocol](protocol.md), [screening log](screen.json), [baseline](baseline.json)
and ranker were [frozen before source inspection](https://github.com/hgahub/hga-plugins/commit/5cb6fefb071068fd7a558c34e4fb909bc2b05948).
The [83 reference labels](reference.json) were [frozen before scoring](https://github.com/hgahub/hga-plugins/commit/5aa961bd704eade6436b38083f1d3c30de4dcb08).
The [recorded trace](result.json) keeps these results under `frozen` and
the subsequent correction under `corrected`. New evidence IDs in the trace
use the frozen labels. There are 36 possible slots per arm.

| Frozen comparison | A · baseline | B · filename pilot | C · content |
| --- | ---: | ---: | ---: |
| Useful / returned | 4/18 | 7/31 | 9/24 |
| Precision | 22.22% | 22.58% | 37.50% |
| False leads | 14 | 24 | 15 |
| Families found / positive | 2/6 | 4/6 | 6/6 |
| Missed files | 7/11 | 4/11 | 2/11 |
| No new suggestion | — | 5/12 | 8/12 |
| Median ms per family | 0.149 | 0.277 | 1.903 |

C gained 14.92 percentage points over B, removed nine false leads and kept
every family found by B. It added locust-admin and locust-rest-grpc. Versus
A, C exceeded the false-lead budget by one and the time budget by 0.754 ms.

### Label correction after scoring

I initially marked a ConfigMap as metadata only. [Line 16](https://github.com/mms-gianni/locust-admin/blob/cce96a4e0acda0cb6063d067ed36dda776ad6c92/app/chart/configmapLocustfile.js#L16)
embeds an entire Locust HTTP task set as a string. Counting it as a useful
file changes B to **8/31** (25.81%, 23 false leads, five families) and C to
**10/24** (41.67%, 14 false leads, six families). A stays at 4/18. There are
12 positive files. The embedded task and its standalone version are related
evidence within one family. Only locust-rest-grpc is a new family over B.
With this correction C meets A's false-lead budget exactly. The same timings
still block #213. Both analyses pass the local gate. Neither changes any
ranking, threshold or source observation.

### Review follow-up

The original run used the ranker in 5cb6fef. Review fixes preserve quoted
HTTP wildcards such as `*/*` during comment removal and handle non-UTF-8 Git
paths in the local CLI. Replaying all 83 objects after these fixes reproduced
every recorded path, reason, count and decision. The saved timings still
describe the original run.

### Limits and next step

- The first 40 projects yielded only one case where B added paths. Extending
  the frame to 54 before reading source enriched the pool with load-tool
  examples. The sample is small, includes related files within families and
  has one assessor. The first pilot was development data only.
- C added six paths to A, all through the Locust rule. The other tool rules
  have fixture coverage. Their incremental value remains unproven here.
  All 14 remaining false leads after correction come from A. Both misses are
  in Knative where the original check passed and three slots were already
  occupied. Filename preselection also limits recall beyond the 83 files.
- Timing includes local blob verification, library loads for B and C, and
  content reads for C. It excludes Git tree listing, CLI startup, network,
  human inspection and actual workload execution. These are warm local
  replay costs, not service performance measurements.
- Next, profile repeated reads and scanning. Evaluate a separate mode that
  can withhold low-confidence fallback paths without changing the original
  check. Retire both cohorts before measuring a changed rule.

## Reproduce

Use the [pilot acquisition snippet](../recognize-pilot/README.md#reproduce)
once, changing the manifest path to `docs/recognize-ranking/baseline.json`.
Keep the temporary directory outside the checkout. The following replay
runs offline. Omit `--trees` to skip reconstructing the path check.

```sh
python3 scripts/recognize_trial.py --trees "$work" --blobs "$work"
python3 -m pytest -q tests/py/test_recognize_rank.py tests/py/test_recognize_trial.py
```

All 83 Git blob IDs and line ranges must verify, including misses. The replay
uses the original reviewed cards and approvals as of 2026-12-17. It rotates
three arms across 31 batches after warm-up. Timings and time-dependent gates
may vary by machine. CI tests the recorded arithmetic and synthetic inputs
without downloading the public sources. Keep downloaded files out of Git.
