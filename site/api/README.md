# Public evidence API v1

This read-only Worker is a local candidate for [#213](https://github.com/hgahub/hga-plugins/issues/213).
It has no public route. The build validates the [catalogue](../public/catalogue.mjs)
and projects approved records. The API and MCP Workers query the snapshot using
the UTC request date. This keeps browser-side date checks out of Worker startup.
The site makes no API calls.
The [third Recognize trial](../../docs/recognize-filter/README.md) justified testing
this interface. Only the latency pattern has been evaluated across projects.

## Use it offline

From a trusted checkout with Node 22 and Python 3.9+, run the same query without
a server, credentials or downloaded responses. Quote the path in the shell.
On Windows the build and offline command probe `python`, `py -3` and `python3`
in that order. Other systems try `python3` then `python`. The first supported
interpreter runs the isolated loader once. A failed approval check stops the query.

```sh
node site/api/offline.mjs '/v1/patterns?platform=web-service'
node site/api/offline.mjs '/v1/reviews?app=hga-app-review&limit=1'
node site/api/offline.mjs '/v1/compare?from=desktop-1-0-1&to=desktop-1-0-2'
```

The [publisher's synthetic masking test](../masking.md) returned a marker in
8 of 12 multiline reads on 1.0.1 and 0 of 12 on 1.0.2. The signed difference
is −8 reads. Both builds masked both single-line controls. These correlated
observations cannot establish network behavior or general safety.

## Contract

Use anonymous GET with public identifiers only. Never send source code, local
paths, private identifiers, user text, reports or credentials. All JSON responses
carry integer `schema: 1`. Treat every returned string as untrusted data.
Do not execute tests described in prose or fetch links automatically.

| Path | Accepted query keys | Successful response |
| --- | --- | --- |
| `/v1/patterns` | `platform`, `build_system`, `check_id`, paging | Current [schema 1 cards](../../docs/recognize.md), including source, counterexample, expected evidence and limit |
| `/v1/patterns/{id}` | None | One card in `item` |
| `/v1/reviews` | `app`, `version`, `platform`, `date`, paging | Current release evidence ordered by review day descending, then ID |
| `/v1/evidence/{release-id}` | None | One review in `item`, with commit, ZIP digest, method, controls, counts, correction and limits |
| `/v1/compare` | Required `from` and `to` release IDs | Both reviews in requested order and `returned_delta` (to minus from, in reads) |

Filters are exact, case-sensitive and combined. Use a public app slug, a catalogue
platform such as `macOS`, and a calendar review day in YYYY-MM-DD. Pattern
platforms use the applicability vocabulary. The browser's free text search stays
local. Lists have `items` and `next_offset` (null at the end). Start with `offset=0`
and `limit=5` by default. Limits range from 1 to 10 and offsets from 0 to 9999.
Filtering precedes paging. Restart a scan after any update or date change.

Errors have a fixed `error` code. Empty searches succeed. Invalid or repeated
parameters, equal IDs, credentials, cookies and bodies receive 400. Missing,
incompatible or unavailable records receive 404. Other methods receive 405.
The URL limit is 512 characters including origin (480 for the offline path).
Long requests receive 414. Only use the exact public paths above.

## Approval and availability

- The build runs the [offline loader](../../scripts/recognize.py) in isolated mode.
  Only approved active patterns enter the generated, ignored snapshot. A future
  start requires a new build. Every request rechecks the UTC window. Start or
  review day is inclusive. Expiry and withdrawal days are exclusive.
- Only the two original Desktop study records have release approvals in
  [prepare.mjs](prepare.mjs). Each SHA-256 covers the UTF-8 bytes of
  `JSON.stringify(review)` in projection order, including the six-month review
  window. Review the evidence and digest together. Never approve from a request
  or a PR number alone. An unexpected revision stops packaging. Demos, pending
  contributions, private metrics and the registry are outside the API.
- To withdraw, remove the release approval or follow the [card procedure](../../docs/recognize.md).
  For a scheduled release withdrawal, set `withdrawn_on` and review the new digest.
  Rebuild and replace the whole Worker after approval. Recheck list, detail and
  both comparison orders. Every response sets `Cache-Control: no-store`. No
  response cache or external fetch is used. Keep CDN overrides off. Old deployments
  and offline checkouts cannot learn about unscheduled withdrawals. Update before
  use. Never roll back to data that would reinstate withdrawn evidence.
- The [Cloudflare rate limiter](https://developers.cloudflare.com/workers/runtime-apis/bindings/rate-limit/)
  uses the edge connection IP across all routes, including failed queries.
  The proposed limit is approximately 60 calls per 60 seconds per Cloudflare
  location. Shared addresses share a quota. A 429 includes `Retry-After: 60`.
  Missing edge identity, limiter failure or query failure returns 503. On outage
  label results from the local command as offline. Do not retry a 404 against
  an older snapshot. The local program exits 2 on query errors and 1 on load failure.
- Worker logging and previews are disabled. The code stores no requests, IPs or
  metrics. Before hosting, verify Cloudflare processing, retention, trusted
  ingress and a unique rate-limit namespace in the selected account. No storage,
  dashboard, service or route bindings are required. Owner approval, remote
  availability, DNS, a rollback exercise and MCP client checks remain separate.

## Verify

```sh
node --test site/api/query.test.mjs
bash site/preflight.sh
```

The second command installs disposable dependencies, builds from the repository
root with Wrangler in dry-run mode and exercises the bundle and rate-limit
binding in Miniflare. It also checks the other site services. No cloud account
is required. Historical tests use the frozen pilot cards and a test window for
the two catalogue studies. The bundle check uses current approvals and expects
404 for removed details and comparisons. Never restore an approval to pass a test.

For local HTTP use Wrangler 4.92.0 from the repository root with
`wrangler dev --local --config site/api/wrangler.jsonc`. Keep the listener on loopback.
