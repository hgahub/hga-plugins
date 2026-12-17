# Recognize pilot 1 · keep the lookup local

**NO-GO for [#213](https://github.com/hgahub/hga-plugins/issues/213), 2026-12-17.**
The assisted search found three additional useful files across two new families.
False leads rose from four to eleven under the frozen labels. Their count also
increased under every alternative deployment-manifest labeling tested below.
The precision change depends on that labeling. The trial completed successfully
with a negative decision.

## What was measured

Given a request to investigate a service latency target, which three files should
a reviewer open first to find a repeatable HTTP workload? A uses frozen HGA
filename evidence and a keyword fallback. B adds a path heuristic derived from
the [archived latency card](cards.json) when the original check failed. The unit
is a file worth inspecting. No one ran a load test or measured a service.
A false lead here is an irrelevant suggestion, never a defect attributed to an app.

| Measure | A · baseline | B · assisted | Predeclared rule |
| --- | ---: | ---: | --- |
| Useful among returned paths, up to three per family | 2/6 | 5/16 | **Fail** · −2.08 pp vs required +10 pp |
| Useful per available slot | 2/36 | 5/36 | Descriptive |
| Families with verified discoveries | 1/12 | 3/12 | Pass · two gained, zero lost |
| Missed positive families | 4/5 | 2/5 | Descriptive |
| Missed useful files | 10/12 | 7/12 | Pass · no increase |
| False leads | 4/6 | 11/16 | **Fail** · seven more |
| Median batch time divided by 12 families | 0.0353 ms | 0.1141 ms | Pass · +0.0788 ms within 1 ms |

The 33 files come from 12 independently maintained project families, one revision
each. Five families have a positive file and seven have none in this bounded pool.
B returned **no-match for 8/12** and kept A intact in those families. Both arms
returned paths. All sample requirements passed. Five families have no candidate
paths at all. The other three no-matches include Azure's environment loader, Sock
Shop's existing leads and Gitea's already recognized benchmarks.

The first run used macOS arm64, Python 3.14.2, one warm-up pair and 31 alternating
pairs. The clock includes local blob verification of suggested paths and B's library
load. Python 3.9.6 reproduced the decision, paths and counts. Timings vary with the
machine and file cache. We did not measure human investigation time.

## How much depends on the labels?

The original review counted two [Sock Shop manifests](https://github.com/microservices-demo/microservices-demo/blob/9dff06fae4981921caec6a62393a6ebfce4b3e3f/deploy/kubernetes/manifests-loadtest/loadtest-dep.yaml#L26-L28)
that explicitly loop a Locust invocation. It excluded three [Online Boutique manifests](https://github.com/GoogleCloudPlatform/microservices-demo/blob/fd0795a8eb3adc8087d66280e6be2b80ee3f2e0f/kubernetes-manifests/loadgenerator.yaml#L87-L94)
that supply a frontend address, user count and rate to an image. Either can be
useful when looking for load settings. The protocol leaves this boundary open.

The following **post-hoc sensitivity check** varies only those five labels in
memory. Rankings, thresholds and the first result remain frozen.

| Manifests counted as useful | A | B | Precision change | False leads A → B |
| --- | ---: | ---: | ---: | ---: |
| Sock Shop only (recorded) | 2/6 | 5/16 | −2.08 pp | 4 → 11 |
| Both families | 2/6 | 8/16 | +16.67 pp | 4 → 8 |
| Neither family | 0/6 | 3/16 | +18.75 pp | 6 → 13 |
| Online Boutique only | 0/6 | 6/16 | +37.50 pp | 6 → 10 |

Every row fails the false-lead rule. B retained all six A paths and added ten,
so **all ten** additions would have to be useful to avoid increasing the count.
A future protocol should explicitly budget extra inspections and define whether
parameterized deployments qualify. QuickPizza browser examples 04–06 count as
positive for two parallel scenarios each, even though each journey runs once.
All three are misses in both arms.

## Audit trail

- [Protocol and frozen A](https://github.com/hgahub/hga-plugins/commit/17ff397772e89c1ad0b996973ecbec364f38b27d)
  preceded inspection. The [protocol](protocol.md) defines the thresholds and scope.
  GitHub reported no forks or mirrors in the selected projects. The two similarly
  named microservices demos are Online Boutique and Sock Shop. Neither is HGA or a
  derivative of its calibration projects. Ancestry screening relies on public
  metadata and project identity. It cannot rule out every copied file.
- [Reference labels](https://github.com/hgahub/hga-plugins/commit/9944c68425293840fa5c2e0c9a52a1d6f00c752e)
  were frozen before scoring. Join the path in [baseline.json](baseline.json) to
  [reference.json](reference.json) by Git blob ID for the line range and reason.
  Labels are a single static assessment by the implementing agent, without
  independent adjudication or blinding. The evaluator checks the bytes and ranges.
  It cannot establish the correctness of that judgment.
- [Cards](cards.json) and [approval fingerprints](approvals.json) preserve the
  reviewed state of the pilot on its fixed date. The replay verifies both files
  independently of later live curation. Historical approvals do not authorize
  current suggestions. Use the [live loader](../recognize.md) for those.
- [First result](result.json) stores numerator/denominator pairs, baseline and
  assisted paths, match status and extra verified blob IDs. Each baseline row is
  the unmodified output of the path-only check. Its built-in listing summary
  describes the supplied tree context. It is not a command receipt or a full scan.
  No card changes any report or supplies evidence by itself.

The gains came from the [retail scenario](https://github.com/aws-containers/retail-store-sample-app/blob/d7a380b843e0759e58754f74188ea18252a51415/src/load-generator/scenario.yml#L8-L25),
[its runner](https://github.com/aws-containers/retail-store-sample-app/blob/d7a380b843e0759e58754f74188ea18252a51415/src/load-generator/scripts/run-docker.sh#L113-L121)
and [Petclinic thread group](https://github.com/spring-projects/spring-petclinic/blob/3be767b4d6ebde5e331302c546d31a3e6884737c/src/test/jmeter/petclinic_test_plan.jmx#L34-L113).
The ranking spent all three slots on deployment manifests before the
[Online Boutique workload](https://github.com/GoogleCloudPlatform/microservices-demo/blob/fd0795a8eb3adc8087d66280e6be2b80ee3f2e0f/src/loadgenerator/locustfile.py#L34-L92).
In QuickPizza, three single browser journeys displaced a
[hybrid load scenario](https://github.com/grafana/quickpizza/blob/afed99fe3f06eb85743493c4fd1878285ab8eeeb/k6/browser/07.hybrid.js#L14-L73).

Try explicit workload signals such as a loop, arrival rate or thread group before
path order in a future local trial. Retire these families from evaluation if they
inform that change. The pilot measures one mapping on a small, lexically sampled
pool. It cannot estimate whole-project recall or the value of the other cards.
Network delivery cannot fix the ranking.

## Reproduce

Use the trusted pilot checkout and Python 3.9+. The optional acquisition step
requires GitHub CLI access to public Git objects. Run from the repository root.
Keep this temporary directory outside the checkout. The sample code only reads
public objects and writes opaque files in a fresh directory.

```sh
work=$(mktemp -d)
python3 - "$work" <<'PY'
import json, subprocess, sys
from pathlib import Path
out = Path(sys.argv[1])
for case in json.loads(Path("docs/recognize-pilot/baseline.json").read_text(encoding="utf-8")):
    root = "repos/" + case["repo"] + "/git/"
    commit = case["commit"]
    tree = subprocess.check_output(["gh", "api", root + "trees/" + commit + "?recursive=1"])
    (out / (commit + ".json")).write_bytes(tree)
    for sha in case["files"].values():
        raw = subprocess.check_output(["gh", "api", "-H", "Accept: application/vnd.github.raw+json",
                                       root + "blobs/" + sha])
        (out / sha).write_bytes(raw)
PY
```

Everything below runs offline. No upstream file is executed. Do not commit the
temporary files. Remove the scratch directory after the audit.

```sh
python3 scripts/recognize_cohort.py "$work"
python3 scripts/recognize_eval.py --blobs "$work"
python3 -m pytest -q tests/py/test_recognize_eval.py
```

The first command reconstructs A from the pinned trees. The second requires all
33 blobs, rejects mismatches before scoring and writes a new comparison only to
stdout. Missing evidence is an error, distinct from a measured NO-GO. CI can
replay the rankings and counts against the recorded labels and test verification
with synthetic bytes. A full source replay requires the separate local objects.
