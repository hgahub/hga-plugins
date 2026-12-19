# Operating HGA Evidence MCP

The service owner operates the gateway and can close it immediately.
Use [deployment steps](README.md#reopening-after-owner-approval) and
[shutdown steps](README.md#shutdown-procedure) with this checklist.
Directory submission and domain verification require separate authorization.

## Before opening

- Record the approved [privacy notice](../../docs/hga-connected-privacy.md)
  revision and date, operator, account plan, current daily usage, other services
  sharing the budget, agreed thresholds and last isolated deployment. Keep
  account identifiers and operational evidence out of the public repository.
- Check both Pages environments and retained deployments for old bindings,
  challenge values, cache overrides and fail-open. Keep previews isolated.
  Disable Worker logs, traces, Logpush, public routes, workers.dev and preview
  URLs. Check account Logpush and tail consumers. Never stream production
  requests from Pages or the Worker, even during debugging. Reproduce with
  synthetic fixtures locally. Use aggregate metrics for production.
- Verify that only this Worker uses rate-limit namespace 21401 among active
  versions. Run the local preflight with current approvals and compare the
  exported definitions with the [candidate](../../docs/connected-readiness.md).
  Record the source commit, bundle and snapshot hashes, Worker version and
  Pages deployment. A bundle hash alone cannot identify the active version.
- Check IP forwarding with a short-lived, operator-only receiver as described
  in the runbook. Record equality only and document the address families tested.
  Remove that deployment and receiver before opening. With ingress closed,
  verify the single EVIDENCE binding points to the intended private Worker.
  Confirm the challenge is disabled and no challenge secret is bound.
- Use only a release copy of the gateway for public ingress. No temporary
  example allowlist, debug endpoints or test credentials. Confirm the
  challenge stays disabled. On a failed check, restore isolation.

## Observe without request logs

At opening, one hour later and daily, check account request usage since
00:00 UTC, Pages and Worker invocations, errors and CPU p99. Record aggregate
counts, time and decisions. A daily check can miss a sudden spike.

On [Workers Free](https://developers.cloudflare.com/pages/functions/pricing/),
Pages Functions share the daily 100,000-request account budget. A rejected
request can still invoke the gateway. The [per-location limiter](https://developers.cloudflare.com/workers/runtime-apis/bindings/rate-limit/)
is approximate. Shared addresses share a counter. It provides no account-wide
spending or availability guarantee. Use account totals rather than assuming
a fixed number of billable invocations per service binding.

- Investigate at 50,000 daily requests or a trend likely to reach the stop
  threshold before the next check. At 70,000 close MCP and reassess account
  capacity. Use a stricter threshold if required by other workloads. Closing
  stops evidence calls but the parked gateway can still consume requests.
  Escalate persistent traffic to the owner. Never upgrade billing automatically.
- Investigate unexpected 429s, CPU p99 approaching the plan limit or a rising
  error rate. Close on repeated 5xx from normal probes, resource exhaustion
  (1027 or 1102), an unexpected public route, challenge exposure, possible
  request logging, unapproved evidence or a mismatch with the approved output.
- After opening, check TLS, anonymous discovery, annotations, initialization
  text and offline parity for all tools plus an empty search. Verify GET 405,
  disallowed Origin 403, unrelated paths, query strings, alternate hosts and
  challenge 404. Limit any quota check to a single bounded series on the
  operator connection with sufficient budget. Stop on 429 and respect the
  retry interval. Confirm recovery. Avoid load testing production.

## Withdraw or close

1. **Close before rebuilding.** Deploy the unbound `closed` configuration.
   A Pages rollback alone can leave a binding. Preserve the domain and TLS.
   If a separate public API serves the same data, suspend the affected
   delivery there too. Keep unrelated services independent.
2. Check both active deployment and project configuration for empty services
   and variables. Confirm fail-open is off. Verify MCP GET and POST and
   challenge GET return empty 404s on custom, Pages and deployment hosts.
   Remove obsolete public or bound deployments only after verifying their
   IDs, project, inactive status and replacement. Inspect previews too.
3. For an unscheduled withdrawal record the affected public IDs, effective
   UTC time and replacement approvals. Rebuild all affected snapshots. Never
   roll back to an artifact predating the withdrawal. Check list and detail
   responses and both comparison directions, including empty results.
4. Verify the fresh Worker while isolated, then repeat the opening checks.
   If any stale data or other uncertainty remains, leave ingress closed.
