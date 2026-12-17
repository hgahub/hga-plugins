# Local ranking trial 2 · protocol before scoring

Use the [pilot 1](../recognize-pilot/README.md) projects only for development.
The task again assumes a web service with an explicit latency objective. Find at
most three paths worth inspecting for repeatable HTTP traffic. A hint cannot
change a finding or establish measured latency.

## Cohort

Screen the ordered frame below by public metadata and paths only. Take one
default-branch commit per independent family. Exclude forks, mirrors, related
editions, training and pilot 1 projects, incomplete trees and projects with
no candidates. Require distinct file objects across families. Do not select
on contents or labels. Use pilot 1's exact filename pool, sort and cap (12).
Prefer the first eight cases where B adds paths and the first four remaining
cases where A returns paths. Fill empty slots in frame order from other eligible
cases. This deliberately enriches opportunities to rerank. It cannot estimate
prevalence. Freeze the screening log, selected cohort and ranking code before
reading the new files, then freeze the complete reference before scoring.

1. kubernetes/perf-tests
2. knative/serving
3. argoproj/argo-cd
4. linkerd/linkerd2
5. istio/istio
6. dapr/quickstarts
7. fluxcd/flagger
8. Kong/kong
9. keycloak/keycloak
10. nginx/kubernetes-ingress
11. cilium/hubble
12. openfaas/faas
13. hashicorp/consul
14. Azure-Samples/azure-voting-app-redis
15. aws-samples/amazon-ecs-microservices-demo
16. elastic/apm-server
17. getsentry/sentry
18. open-telemetry/opentelemetry-collector-contrib
19. grafana/tempo
20. jaegertracing/jaeger
21. prometheus/prometheus
22. influxdata/influxdb
23. mattermost/mattermost
24. nextcloud/server
25. owncloud/ocis
26. immich-app/immich
27. gitlabhq/gitlabhq
28. goharbor/harbor
29. apache/apisix
30. minio/minio
31. supabase/supabase
32. AppFlowy-IO/AppFlowy-Cloud
33. nocodb/nocodb
34. hasura/graphql-engine
35. strapi/strapi
36. directus/directus
37. fastify/fastify
38. go-chi/chi
39. caddyserver/caddy
40. zalando/skipper

### Frame extension before source inspection

Only one of the first 40 projects yielded an additional path under B. Before
fetching candidate contents, extend the frame in order with public API workload
examples and tools from GitHub description searches for k6, Locust and JMeter.
This is a convenience supplement, including standalone HTTP exercise suites.
Retain the same eligibility, quotas, tie order, labels and thresholds. The
first 40 and all screen outcomes remain in the audit. No outcome labels were
used in selecting the supplement.

41. matt-bentley/PerformanceTesting
42. athrvk/vayu
43. SouhailXedits/k6-boilerplate
44. farhanlabib/k6-faker-load-testing
45. aliexpressru/alilo-backend
46. michal-franc/docker-k6-influxdb-grafana
47. kolomiichenko/telegym
48. kerenoded/k6-fargate-runner
49. mms-gianni/locust-admin
50. pedrodeoliveira/locust-rest-grpc
51. nprovotorov/rasa-rest-api-loadtest
52. amalsgit/pytest-locust-api-automation
53. Imanm02/Flight-Booking-Microservices
54. uttesh/JmeterAPISample

## Comparisons

- A is the frozen HGA path-only check plus the pilot keyword fallback.
- B is the frozen pilot 1 workload-name heuristic on the same input.
- C uses local bytes only for a failed benchmark check and an eligible active
  latency card. Prefer explicit traffic and workload drivers, then A. Return
  A exactly with no-match if no new path reaches the first three. Ties use
  path order. No reference labels, repository names or remote services in ranking.
- Recheck each selected Git blob including misses. Compute micro precision on
  returned paths, useful slots out of 36, missed positive files and families,
  false leads, families found and no-match. Report paired gains and losses.
  Zero denominators are undefined. Time one warm-up and 31 batches per arm,
  rotating the starting arm, and divide median batch time by 12. Include library
  loads for B and C, local content reads for C and verification of returned
  paths for all. Exclude common preflight, downloads and human time.

## Labels

A positive file specifies both HTTP traffic to the target and a workload
driver with explicit repetition or concurrency. A request schedule, task set
or load-tool invocation with explicit load settings qualifies. A deployment
counts only with an inline workload invocation. Exclude readiness retries,
passive environment settings, helper functions alone, mocked requests, unrelated
metrics sinks, client microbenchmarks and a single browser journey. Two distinct
concurrent scenarios qualify. Record line ranges and reasons for all candidates.
Ambiguous files get no credit. Never run project code. One agent reads the
sources with filenames visible. This is a static reference, without independent
adjudication.

## Decision

Report local progress separately from the API decision. Require all of these
for local progress over B.

- 12 independent families, at least four positive and three negative, at least
  one C no-match, and both B and C returning paths.
- At least 10 percentage points higher precision, strictly fewer false leads,
  no lost positive family and no increase in missed files. Refusing every
  suggestion cannot win.
- Median C overhead over B at most 5 ms per family including source reads.

For #213 require local progress **and** the original pilot gate vs A, including
two net new families, no lost family, at least 10 points higher precision, no
additional false leads or misses and at most 1 ms overhead. The false-lead
budget remains zero extra against A. Do not loosen a failed gate after scoring.
Record NO-GO if any condition fails. No deployment follows from this trial.
