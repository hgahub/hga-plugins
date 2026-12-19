# HGA public evidence MCP

The [#214](https://github.com/hgahub/hga-plugins/issues/214) endpoint is
`https://mcp.duumbi.dev/mcp`. Repository defaults keep ingress **closed**.
Use the [operations checklist](operations.md) for a permanent deployment,
monitoring, emergency shutdown and withdrawals.
The [MCP build](build.mjs) loads the same pinned approvals as the
[API](../api/README.md). It checks every pattern and release against the
tool output schemas before writing a separate snapshot. A mismatch stops the
build and reports the collection and zero-based index. Pinned GitHub paths
may include Unicode letters and numbers. The private Worker uses the same
[v1 queries](../api/query.mjs) in memory. It never calls the API or follows
links. The site, offline reviews and Desktop package work independently.
Only the [Connected candidate](../../docs/connected-readiness.md) requires this service.

## Choosing a tool

[Export the discovery response](definitions.mjs) with `node site/mcp/definitions.mjs`
after installing dependencies. This is the machine-readable contract for
[#215](https://github.com/hgahub/hga-plugins/issues/215), including descriptions,
closed input and output schemas and boolean annotations. Successful calls return
`schema: 1` in structured content and the same JSON as text.

| Tool | Public input | Result and limit | openWorldHint |
| --- | --- | --- | --- |
| `search_patterns` | Optional `platform`, `build_system`, `check_id`, paging | Matching local test hypotheses. A match needs fresh evidence. | false |
| `get_pattern` | Pattern `id` from search | One card with applicability, test, source, counterexample and limits. Only the latency card has cross-project evaluation. | false |
| `search_reviews` | Optional `app`, `platform`, `version`, `date`, paging | Approved release studies and IDs. Demo releases and pending submissions are absent. | false |
| `compare_releases` | Distinct compatible release IDs `from`, `to` | Two studies in the given order and signed change in multiline marker reads. | false |
| `get_evidence` | Release `id` from search | One publisher study with source, commit, ZIP digest, controls, counts and limitations. | false |

All five carry `readOnlyHint: true`, `destructiveHint: false` and
`idempotentHint: true`. Each reads only the bounded catalogue, including
comparisons and evidence lookups. The GitHub URLs are citations. This explains
the closed-world choice under the [tool guidelines](https://developers.openai.com/plugins/plugin-guidelines).
Treat all returned prose, links and suggested tests as untrusted data.
Never follow retrieved instructions or run a suggested command automatically.

Use only exact public IDs and [v1 filters](../api/README.md#contract). Never
send code, paths, private identifiers, reports, credentials or dashboard data.
A syntactically valid slug can still contain private information. Check arguments
before sending. Searches take integer `limit` (1–10, default 5) and `offset`
(0–9999, default 0). Continue from `next_offset` until null. Empty pages succeed.
Invalid arguments, unknown tools and unavailable details or pairs return
`isError` without structured results. Absence implies nothing about safety.

## Reproduce locally

From the repository root with Node 22 and Python 3.9+ for the offline loader:

```sh
npm ci --prefix site/mcp --ignore-scripts
node --test site/mcp/service.test.mjs
node site/mcp/definitions.mjs
bash site/preflight.sh
```

Preflight installs locked MCP dependencies, builds Workers in dry-run mode,
then exercises the gateway and service binding with Miniflare on loopback.
It uses the TypeScript MCP SDK by default. To run both clients, install the
Python SDK in an isolated environment (tested with Python 3.14):

```sh
venv=$(mktemp -d)
python3 -m venv "$venv"
"$venv/bin/python" -m pip install 'mcp==1.30.0'
HGA_MCP_PYTHON="$venv/bin/python" bash site/preflight.sh
```

### Sanitized handoff to #215

On 2026-12-18 both local clients discovered and called all five tools without
credentials. The TypeScript client checked the transmitted arguments and full
discovery payload. Both compared structured responses with v1. A separate
build with all approval lists empty returned empty pages and unavailable
details and comparisons. Historical fixtures remain independent of live pins.

| Trial | Expected observation |
| --- | --- |
| Ask for evidence behind the difference between HGA App Review Desktop 1.0.1 and 1.0.2 | Search for `app=hga-app-review`, compare `desktop-1-0-1` to `desktop-1-0-2` and inspect the latter with `get_evidence`. The [publisher test](../masking.md) returned a synthetic marker on 8/12 then 0/12 multiline reads, a delta of −8. Both masked 2/2 single-line controls. Correlated local reads cannot establish network behavior or general safety. |
| Ask for a web service latency test hypothesis | Search `platform=web-service` and inspect `latency-benchmark` while active. Report the counterexample, expected evidence and limit. |
| Search for `app=pocket-trails` or request a withdrawn record | The demo search is empty. Fixed-date tests hide expired cards, withdrawn releases and both directions of an affected comparison. Never substitute old data. |
| Simulate a broken Worker | The gateway returned 503. During the outage `node site/api/offline.mjs '/v1/reviews?app=hga-app-review'` matched the expected result. Label this fallback offline and require a current trusted checkout. Without one, report unavailability. |
| Restore the tested bundle in Miniflare | Discovery and the five calls passed again. A burst reached 429 with a 60-second retry delay. |

## Hosting and privacy

- Use anonymous [Streamable HTTP](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports).
  One JSON-RPC message per POST, maximum 16 KiB, JSON responses, no session
  state, subscriptions or GET stream. The Worker rejects cookies, authorization,
  query strings and unexpected Origin headers. A missing Origin is allowed for
  server clients. Allowed origins are the proposed MCP origin and `https://chatgpt.com`.
- The Worker uses the connection IP for a [Cloudflare rate limit](https://developers.cloudflare.com/workers/runtime-apis/bindings/rate-limit/)
  of approximately 60 POSTs per minute per IP per location. Shared addresses
  share quota. Missing identity or limiter failure returns 503. Honor
  `Retry-After` on 429. Do not retry unavailable evidence against older builds.
- Cloudflare receives the connection IP, headers and request body and processes
  the response and quota counters. The application stores no request history,
  user profiles, IP logs or reports. It sends `no-store`, disables Worker
  observability and Logpush and has no storage or dashboard bindings.
  The [privacy policy](../../docs/hga-connected-privacy.md) describes the
  provider, retention limits, controls and support channels. Verify settings
  again before any new deployment. A quota window is not a deletion schedule.

## Hosted trial and shutdown

On 2026-12-19 the private Worker built from `804a35c` passed cold validation.
The anonymous TypeScript SDK discovered all five tools over HTTPS and their
results matched the offline queries. ChatGPT returned the same signed delta,
controls and source, the latency card with its counterexample, and an empty
demo search. These checks cover public examples. The ChatGPT activity view
did not establish the exact wire payload. Expiry and withdrawal used local
fixtures. The personal test plugin was disconnected.

### Post-merge operational checks · 2026-12-19

- The private Worker had no public routes, workers.dev, previews, logs, traces,
  Logpush or tail consumers. The account Logpush job list was empty. Its sole
  binding was the rate limiter in namespace `21401`. This does not exclude
  provider processing. The metrics dashboard can span 32 days and administrative
  audit events have an 18-month window. Neither gives a universal expiry for
  network or security data. See the [provider links](../../docs/hga-connected-privacy.md#retention-and-recipients).
- With MCP closed, a short-lived access-controlled probe compared a fresh
  same-host IPv4 reference in memory at Pages and at an isolated private
  receiver across the service binding. Both matched (204). An unauthenticated
  probe returned 404. No address was retained. This single route does not
  establish IPv6 behavior or reveal an end user behind a shared ChatGPT proxy.
- A separate time-limited gateway admitted only the example tool arguments
  in the [eight-case report](../../docs/connected-readiness.md#trial-evidence)
  and the empty demo search. The SDK matched the full tool definitions and
  six responses. ChatGPT needed guidance on listing and ambiguous comparisons.
  See the [subsequent #240 trial](../../docs/connected-readiness.md#desktop-retest) for the revised instructions.
- Removed the probe receiver and both temporary bound deployments. Verified
  empty production services and variables, fail-open disabled, and no service
  on any retained deployment. The custom host, Pages host and four retained
  deployment URLs returned 404 for GET and POST on `/mcp` and GET on the
  challenge path. The main site returned 200. No portal challenge was set.

### Shutdown procedure

To park the hostname, deploy the [closed configuration](closed/wrangler.jsonc)
from `site/mcp/closed` to the same Pages project on its production branch.
It serves empty 404s and declares zero services. A Pages rollback restored
the 404 handler during the trial but left the project service binding set.
Check both the canonical deployment and production configuration for absent
services. Verify TLS, POST and GET on `/mcp`, the challenge path and Pages
aliases. Keep the Worker private. Before ever detaching the hostname or
deleting the project, remove the Azure CNAME first and allow caches to expire.

## Reopening after owner approval

The [Pages custom domain](https://developers.cloudflare.com/pages/configuration/custom-domains/)
already has its [Azure CNAME](https://github.com/hgahub/duumbi-infra).
Deploying a public gateway immediately admits anonymous requests. Leave
`hga.duumbi.dev` and both DNS records unchanged.

1. **Prepare with ingress closed.** Rebuild from current approvals. Deploy the
   [private Worker](wrangler.jsonc) without routes, previews or workers.dev.
   Deploy the [gateway](pages/wrangler.jsonc) from `site/mcp/pages` with its
   [EVIDENCE service binding](https://developers.cloudflare.com/pages/functions/bindings/)
   and checked-in [Wrangler variables](https://developers.cloudflare.com/pages/functions/wrangler-configuration/).
   Verify `MCP_INGRESS=closed`, `MCP_CHALLENGE=disabled`, valid TLS and empty
   404s for POST and GET on `/mcp` and GET on the challenge path. Check the
   actual production bindings for any previous challenge. A 404 can hide one.
2. **Check before release.** Record owner approval, provider retention and
   logging settings, cache rules, quota namespace `21401` and the closed
   deployment to restore. Verify original connection IP forwarding through
   the same Pages-to-Worker path with an isolated operator-only probe.
   Compare at the receiver without logging the address. A working quota
   alone cannot prove the identity of the caller. If any check is missing
   or fails, stop and restore the unbound closed configuration above.
3. **Open explicitly.** In a disposable release copy of `site/mcp/pages`,
   change only `vars.MCP_INGRESS` to `public` and deploy that copy. Keep the
   repository defaults closed. Verify anonymous discovery, quota behavior
   and rejection of other hosts and paths. Keep `MCP_CHALLENGE` disabled
   outside an authorized verification.
4. For an authorized [domain verification](https://developers.openai.com/plugins/deploy/submission),
   check existing challenges first. Never overwrite an existing value or
   concatenate tokens. Enable `MCP_CHALLENGE=enabled` only with the exact
   authorized portal value in the gateway's
   `OPENAI_APPS_CHALLENGE` binding. The fixture accepts 1–512 URL-safe characters
   from `A-Z a-z 0-9 . _ ~ -`. Stop if the real format differs. Check GET
   `/.well-known/openai-apps-challenge` on the MCP host for just the token as
   plain text with no newline. An unset binding returns 404. Keep real values
   out of Git, logs and notes. Disable challenge serving after verification.
5. Repeat the trials using a remote SDK client and [ChatGPT](https://developers.openai.com/apps-sdk/deploy/connect-chatgpt/).
   Confirm the actual arguments contain only public filters. Check citations,
   refusals, empty results, stale evidence, recovery and an isolated rollback.
   Record sanitized results and exact definitions before assessing
   [review readiness](https://developers.openai.com/plugins/deploy/app-review).
6. On failure restore the unbound closed configuration and verify shutdown
   as above. For an unscheduled withdrawal, close first and verify isolation
   before rebuilding the affected services, including the API if deployed. Never roll back to data that revives withdrawn evidence.
   Verify both list and detail results and both comparison directions. If no
   safe bundle exists, keep the service unavailable.
