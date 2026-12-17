# Recognize pilot 1 · protocol before scoring

**Question.** On a fixed review task, does a local hypothesis lead to more useful
source inspections in the first three slots? The reviewer asks where to verify
repeatable HTTP load against a proposed p95 latency target. The target belongs to
the exercise. We make no claim about a project's stated goals or measured latency.

## Freeze

Use HGA [3f09328](https://github.com/hgahub/hga-plugins/commit/3f0932893ed835abbc823b21bb70efd497c38274)
and the three schema 1 cards as of 2026-12-17 UTC. Freeze the cohort, original
observations, candidate paths and baseline order before inspecting outcomes.
Keep labels separate. No adjusting weights, thresholds, membership or labels after
comparison. Changes require a new protocol and fresh families.

Use one public default-branch commit per independent service family, in this order.

1. GoogleCloudPlatform/microservices-demo
2. aws-containers/retail-store-sample-app
3. Azure-Samples/aks-store-demo
4. dotnet/eShop
5. spring-projects/spring-petclinic
6. grafana/quickpizza
7. stefanprodan/podinfo
8. microservices-demo/microservices-demo
9. fastapi/full-stack-fastapi-template
10. gothinkster/node-express-realworld-example-app
11. traefik/whoami
12. go-gitea/gitea

These are a convenience sample of demos, templates and services. Exclude forks,
mirrors, descendants, sibling releases, HGA, its calibration fixtures and all
derivatives of those training inputs. Check repository identity and fork metadata,
then check lineage manually. No replacement for missing or incomplete trees. Stop
and record an incomplete study if any source cannot be verified.

## Search space and arms

Use tracked regular files up to 256 KiB. Exclude vendored directories as in HGA.
Include source, script and test-plan files ending in py, js, mjs, ts, go, sh, java,
scala, kt, rs, cs, rb, php, lua, jmx, yaml or yml. Keep paths containing
`bench`, `performance`, `stress`, `load[-_]?(test|gen)`, `locust`, `jmeter`,
`gatling`, `vegeta`, `artillery`, a whole path token `k6`, `perf`, `wrk` or
`load`, or ending in .jmx. Match case-insensitively. Take the first 12 per family
in case-sensitive path order. Review the whole bounded pool, including files
neither arm suggests. Absence from the pool says nothing about other files.

- **A.** Freeze HGA's filename-only benchmark check on the slice with source
  context from the tree. No manifest contents or Go bodies are supplied. Recommend
  the paths identified by HGA first. Give A a keyword fallback for performance,
  perf, stress and load-test paths in the remaining slots. Sort ties by path.
  This fallback strengthens the baseline beyond HGA's built-in hints.
- **B.** Start with exactly A. Only for a failed benchmark check with a web-service
  target and an active matching card, look for unfamiliar workload names suggested
  by the latency-benchmark counterexample. Prioritize load generators, Locust, k6,
  JMeter/JMX, Gatling, Vegeta, Artillery and wrk paths in path order, then A.
  This hand-written mapping is part of the treatment. A card alone cannot rank files.
  No eligible new lead means explicit no-match and exact fallback to A.
- Both arms deduplicate paths and stop at three. No model calls, code execution
  from samples, external analyzers, network calls during evaluation or report writes.
  The other two cards concern handoff and masking. They must abstain.

## Reference and decision

Inspect each file at the pinned revision before scoring. A positive file defines
or drives repeated or concurrent HTTP requests to a service under test. Exclude
infrastructure definitions alone, framework dependencies, microbenchmarks,
single requests, unit mocks and documentation. Record a short rationale and
line range against its blob. This is a single-reviewer reference with access
to filenames, not an independent user study. No upstream source text is published.
A suggested path is a lead. Require a matching local blob and the positive
inspection record for a verified discovery. Keep the original result immutable.
Only append evidence to the experiment, never promote a benchmark or latency check.

Report useful files / returned files (micro precision at three), useful files /
all available slots, verified families / all families, missed positive files / all
positive files, false leads / returned files and no-match families / all families.
Also show missed positive families and paired gains and losses. A zero denominator
is undefined. Time both arms with a monotonic clock, one warm-up pair and 31
alternating pairs. Report median milliseconds per family including local selection
and checking suggested blobs, with one library load per B batch. Exclude acquisition,
reference construction, shared input validation and human time.

**GO for a read-only API experiment only if all hold** on this first run.

- Twelve distinct families, at least four with positives and three without.
  At least one no-match. Both arms must return leads.
- At least 10 percentage points higher micro precision and two more verified
  families net. No previously discovered family lost.
- No increase in missed files or false lead counts. Added median time at most
  1 ms per family, a local lookup budget for this small catalogue.

Otherwise record **NO-GO**. Two net gains guard against one lucky family.
The precision margin and count limits prevent winning by flooding or abstaining.
Do not infer human time saved, application quality, measured latency, general
accuracy or benefit from remote delivery. Keep production and #213 unchanged.
