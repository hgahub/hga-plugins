# Publisher registry prototype

This is a separate, disabled Cloudflare Worker for [#168](https://github.com/hgahub/hga-plugins/issues/168). The static site still has no upload route. Opening or generating a pilot link never contacts this Worker. A fragment remains a self-report that can be copied forever. Only the live registry URL can reflect withdrawal.

**Maintainer review is required before writes.** Do not deploy this prototype with real data. The committed configuration disables the registry, workers.dev and preview URLs. The local smoke test opens a disposable instance with synthetic credentials. The normal site deployment does not include it.

For the separate synthetic integration environment, see the [private staging runbook](staging/README.md). Never deploy the prototype configuration for a staging test.

## Establishing control

The prototype consumes a maintainer decision. It does not automate domain, store or binary verification. Never accept the publisher, proof contents or a verification badge from the request body.

1. **App.** A maintainer takes the stable app identifier from the official store listing or a verified distribution site. Check the publisher and the support domain against that listing. Issue a single-use random challenge bound to the app ID, publisher ID and request date. Require the exact challenge under that domain's HTTPS `.well-known/hga-publisher` path or in the publisher-controlled listing within 24 hours. Check the original location without following redirects. Reject ambiguous, shared or transferred ownership pending manual resolution.
2. **Release.** Check the release in the same publisher-controlled channel. Match platform, public name, version and build ID. Compare the SHA-256 of the distribution artifact with a release manifest signed by the publisher's established release key. For a web release require a signed deployment manifest and use its SHA-256. If the artifact or signing authority cannot be confirmed, withhold the proof. A store URL, public source repository or login alone is insufficient.
3. **Record.** A maintainer records the decision, challenge outcome and evidence reference privately against a new proof ID. Never reuse proof, publisher or app IDs for different entities. Do not copy the raw HGA report or challenges into this registry. Issue a separate proof for each release for at most 90 days. The proof covers release control only. The reported checkout, runtime observations and statements remain unverified. The response always sets `independentReview` to `unknown`.
4. **Recheck.** On transfer, compromise or a credible ownership dispute, remove the proof and rotate the credential. Verify again before issuing a new ID. Removing or changing a proof invalidates pending and published content, even on renewal. Re-publication requires consent and moderation again. Keep the same proof during a routine credential rotation.

The Worker takes a private `PUBLICATION_TRUST` JSON secret. Its `credentials` map contains one moderator and a separate entry per approved publisher. Each value is the lowercase SHA-256 digest of the ASCII representation of a distinct random 32-byte bearer token encoded as 64 lowercase hex characters. Give each token only to its principal through a protected channel. Do not put credentials in the client, repository, URLs or logs. Publisher IDs are public pseudonyms. The moderator cannot submit or edit a disclosure.

The `proofs` array has at most 50 entries. The exact public fields are `id`, `publisher`, `app`, `name`, `platform` (nonzero v2 index), `version`, `build`, `artifactSha256`, `verifiedAt` and `expiresAt` (UTC epoch milliseconds). Keep one publisher per app and one proof per app/platform/version/build. A second release can coexist with the first. See [the synthetic fixture](smoke.mjs) for the complete structure.

## Protocol

Clients must preview the exact v2 fields, the public proof, retention period and redistribution limits. Ask for explicit consent to **store and publish** each revision. Permission to copy a fragment does not authorize submission. A future client must send only the decoded v2 array from [the disclosure contract](../README.md), never the local report. The server independently validates it and requires the identity fields to match the trusted release. Keep private details out of the public app name, version and build ID.

Use JSON POST bodies up to 4,096 bytes and `Authorization: Bearer <token>` for private operations. JSON endpoints reject query parameters. Every response sets `Cache-Control: no-store`. Below, `:id` is the random revision ID, never a mutable alias.

| Operation | Actor | Effect |
| --- | --- | --- |
| `POST /submissions` | Publisher | Send exactly `{proof, consent: true, disclosure, replaces}`. Use the proof ID and either null for a first submission or the current revision ID for a correction. Returns a pending ID. |
| `GET /moderation` | Moderator | Show pending revisions and current revisions with new flags. Verify scope, consent, release and data minimization before approval. |
| `POST /reports/:id/approve` or `/reject` | Moderator | Send `{}`. Approval publishes that specific pending revision. Rejection preserves any previous publication. |
| `GET /reports` and `GET /reports/:id` | Reader | Only current approved revisions. Fetch the registry URL again before relying on a result. A pending, stale, withdrawn, removed or expired ID returns 404. |
| `POST /reports/:id/feedback` | Reader | Send exactly one `reason` field with `correction`, `privacy`, `impersonation` or `abuse`. No free text or reporter identifier. Each reason is recorded once per revision. |
| `POST /reports/:id/dismiss` or `/remove` | Moderator | Send `{}`. Dismiss the current flags or remove the publication and any pending replacement. A moderator cannot rewrite the publisher's answer. |
| `POST /reports/:id/withdraw` | Publisher | Send `{}`. Withdrawing a pending revision cancels only that revision. Withdrawing a current one also cancels its pending correction. |
| `GET /history` | Publisher or moderator | Read the publisher's own audit events or, for moderators, all events. Follow `revision` and `replaces` to inspect revision history without retaining obsolete content. |

A correction request enters moderation and the publisher's history. A moderator reviews the issue with the publisher through the established contact channel. The publisher submits a replacement against the current ID. At most one replacement can be pending. The old revision stays listed until approval, withdrawal, removal or expiry. An obsolete predecessor or a second pending revision produces 409. Investigate abuse separately and remove disputed content when necessary. Feedback alone cannot take down a report.

## Release directory

The registry Worker serves a script-free HTML directory at `GET /directory` only when the registry is enabled. The static pilot stays separate. Each request reads one anonymous `/reports` snapshot after the normal expiry and trust checks. No extra index, browser storage or report payload in URLs. A withdrawn or replaced revision disappears on the next request, including from both sides of comparisons. Copies and already open pages can outlive a publication.

- Combine `app` (case-insensitive substring of the public app name or stable ID), `platform` (e.g. Android), `version` (exact) and `date` (source review day, YYYY-MM-DD). The newest review day comes first. The GET filters appear in browser history and can appear in infrastructure logs. Use public search terms only. Review query logging before deployment.
- Follow `?release=<revision>` to inspect one disclosure. Add `&compare=<revision>` for another build with the same app ID, platform and publisher. The selected release stays first. A 404 means at least one selection is missing or incompatible. Differences include changes in measurement coverage. A zero count is distinct from an unknown count. There is no aggregate trust score.
- Maintainers may supply an optional JSON object binding `REPRODUCTIONS` mapping an approved revision UUID to an HTTPS GitHub commit link (`https://github.com/<owner>/<repo>/commit/<40 lowercase hex digits>`). Check the independent author's identity, public release digest, procedure, outputs and permission to redistribute before adding a link. Remove stale references. The Worker never fetches these URLs or accepts links from submitters. A link cannot verify a review and does not carry over to a corrected revision.

Run `HGA_SITE_PREVIEW=1 bash site/preflight.sh` in a terminal to inspect two synthetic releases on loopback. Open the printed directory URL and press Enter in the terminal when done. The same run checks withdrawal and disposes the registry. Use `HGA_SITE_BROWSER=1 bash site/preflight.sh` with Chrome installed for automated keyboard navigation, empty results and narrow-screen checks, as in CI.

## Storage and retention

One SQLite-backed Durable Object serializes the small pilot. State and audit mutations share a [synchronous transaction](https://developers.cloudflare.com/durable-objects/api/sqlite-storage-api/#transactions). Listings read the current records directly. No secondary cache or search index survives a withdrawal.

- Pending content expires after seven days or when proof expires, whichever comes first. Approved content expires with its proof. Rejection, withdrawal, replacement and removal delete the affected payload from active storage in the same transaction. Old revision URLs never redirect to a new answer.
- The private event log keeps time, actor, action, app and release IDs, proof ID and revision lineage for 90 days per event. No disclosure content, credentials, reporter identity or raw report appears in the log. This is operational history with no independent tamper evidence.
- A sweep precedes each admitted request. A daily 02:17 UTC trigger also removes expired records, including during write suspension. Expired records cannot be read while waiting for cleanup. Monitor missed sweeps. Deletion from active storage cannot erase copies, and Cloudflare documents a [30-day point-in-time recovery window](https://developers.cloudflare.com/durable-objects/api/sqlite-storage-api/). Reconcile withdrawals and expired proofs before making any restored data accessible.

## Local verification

From the repository root, run `node --test site/disclosure.test.mjs site/registry.test.mjs` for the dependency-free contract tests. Use `bash site/preflight.sh` for the [full release checks](../README.md#release-workflow), including the bundled Worker. The local smoke test exercises disabled mode, submission, moderation, feedback, withdrawal, stale reads and scheduled cleanup inside workerd. It never uses a live binding.

## Operator decision and incident response

[Issue #207](https://github.com/hgahub/hga-plugins/issues/207) exercises a synthetic workflow. **Production writes remain closed.** A passing rehearsal, account login or merge grants no publication rights. Require a separate operator decision in a reviewed change recording the target, build, approver, on-call moderator, privacy review, evidence, traffic budget and rollback owner. Keep the static site separate. No live route, consent UI or credential delivery service is provided here.

| Operator setting | Effect |
| --- | --- |
| `PUBLICATION_MODE=disabled` (default) | All API and directory access stops. Scheduled retention continues. |
| `PUBLICATION_MODE=maintainer-reviewed-v1` with valid trust, intake closed (default) | Current reports, history, feedback, rejection, dismissal, withdrawal and moderator removal remain available to their usual roles. Submissions and approvals return 503. |
| Same mode with `PUBLICATION_INTAKE=approved-v1` | Allow new submissions and approvals subject to proof, consent and role checks. Any other or missing intake value keeps intake closed. |

Restrict deployment and secret access to operators. These settings express intent, they do not verify a GitHub approval. Before opening, verify a protected HTTPS route, the exact consent preview, private dispute and withdrawal contacts, moderation coverage, and the following controls.

- **Limit submissions.** The pilot accepts five revisions per publisher in a rolling 60 seconds across all proofs. A sixth otherwise valid submission returns 429. Retry after a minute. Only accepted submissions consume slots, even if later rejected or withdrawn. Credential rotation retains the publisher's window. Store at most five timestamps per publisher and drop inactive windows on sweep. This pilot threshold protects moderation capacity only. Before live use, load-test the single object and add ingress limits for anonymous reads, feedback and rejected traffic. Reserve a separate path for urgent withdrawal. Unbounded history reads and full record scans limit scale.
- **Minimize and monitor.** Exclude bodies, headers, IPs, query strings and identifiers from application telemetry. Review provider logging, retention and recovery access. Use aggregate status counts per operation and queue age. Investigate sustained 429s, unexpected 5xx responses or a missed daily sweep. Close intake on moderation backlog or abnormal cost. Treat any failed withdrawal or visibility after withdrawal as an incident and block public reads immediately.
- **Rotate.** Replace one token digest at a time in a complete validated trust snapshot. Verify the old token fails and the new token has only the intended scope. On compromise, close intake and revoke affected proofs. Confirm old links fail and check moderation history before reissuing. Never roll back secrets with code.
- **Recover and roll back.** Close intake first when safe to keep withdrawals online. For uncertain integrity, disable ingress, preserve cleanup and handle urgent requests through the private contact. Rebuild reviewed source with fresh credentials in an empty namespace. Keep backups offline. Reconcile revocations, withdrawals and expiry against current operator records. If uncertain, leave the entry absent. Require new consent and moderation before re-publication. Verify old IDs return 404, stale credentials fail and the empty directory cannot serve old comparisons before reopening. Repeat a synthetic publish and withdraw in isolation, record sanitized results and obtain a fresh decision. The [staging rehearsal](staging/README.md) checks isolation of a stale local backup. Provider point-in-time restore and production rollback still need separate validation.
