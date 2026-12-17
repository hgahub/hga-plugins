# Private dashboard access pilot

This Worker tests the invitation boundary for [#209](https://github.com/hgahub/hga-plugins/issues/209).
An invited user sees their assigned workspace alias, sign-in provider and sync status.
Metrics stay local by default. [#210](https://github.com/hgahub/hga-plugins/issues/210)
adds a manual, one-snapshot transfer for invited users. The Worker has no account-linking,
public review, pattern contribution or MCP endpoints.

## Transfer a selection

1. In the [offline dashboard](../../plugins/hga/README.md#offline-dashboard), choose a single named
   repository and period. Open **Prepare a private snapshot**. Start with no fields selected.
   Review the exact values, then **Download selection**. The report makes no network requests.
2. In your private workspace, open **Manage private snapshot**. Choose the JSON file. The browser
   checks it locally. Confirm the workspace alias and preview before checking consent and choosing
   **Save once**. This sends only the selected metrics. The file name stays on the device.
3. Sign in through the same provider on another device. Reload to see the latest selection.
   **Export JSON** downloads a reusable copy. **Delete snapshot** requires a second click and
   removes the active copy on all devices. Local files and pages already displayed remain.
   Neither action authorizes pattern sharing. That requires an independent future opt-in.

The compact JSON object has `schema: 1` and at least one of `runs`, `median_lead_s`,
`verified_issues` and `multiple_reviews` (runs with at least two review rounds). Values are
integers from 0 to 2147483647 or `null` for unknown. Omitted fields were not selected.
The browser and server reject extra keys, duplicate keys, strings, unsupported values and files
over 512 bytes. Keep the compact output intact. There are no repository or model names, dates,
prompts, source, logs, device IDs or unrelated account activity. Treat even aggregate counts as private.

### Conflicts, retention and recovery

The invitation stores one selection and its revision. Imports replace the entire selection.
There is no background polling, history, addition of overlapping counts or automatic merge.
Repeating an identical save or delete leaves the revision unchanged. For a different value,
the write checks the current invitation, session cutoff and expected revision atomically.
An older editor gets 409. Reload, compare and export the saved version if needed before choosing
the local file again. If a response was lost, reload before retrying. A new login requires a new page.

Access expires with the invitation, at most 24 hours after its start. Writing does not extend it.
The scheduled handler deletes expired invitation rows including their snapshots. Until cleanup succeeds
an expired row can remain in D1 but the Worker rejects reads and writes. Deleting a snapshot clears
the payload and advances the revision. Revoking the invitation deletes the entire row. Never extend or
reassign an invitation in place. Delete it and issue a new one with a fresh alias.
There is no user undo. [D1 Time Travel](https://developers.cloudflare.com/d1/platform/limits/)
can retain previous states for 7 days on Free or 30 days on Paid. Never serve a restored copy.
Recover by re-enrolling in an empty database and explicitly importing a local export.

## Reproduce locally

Run `HGA_SITE_BROWSER=1 bash site/preflight.sh` from the repository root with Node 22.19+
and Chrome. Omit the variable to skip Chrome. Wrangler bundles the Worker without deploying.
Miniflare 5 injects [synthetic Access contexts](https://developers.cloudflare.com/workers/configuration/cloudflare-access/)
only into the local runtime. The checked-in Worker has no development identity or header bypass.
The test uses disposable D1 storage and intercepts Worker egress. Chrome follows the Worker's
real 303 and a simulated Access 302 without contacting an identity provider.

- Two providers with the same email and Access user UUID need separate invitations. A different
  user at the same provider also needs a separate invitation. Changing a tenant header cannot select a workspace.
- The test checks missing Access, forged headers, wrong audience or provider, service tokens, invalid
  login times, expiry, logout retries, stale forms after account switches or fresh logins, revocation
  and unavailable storage.
- Even with an authenticated context, the public host, HTTP, direct and preview URLs fail.
  The Chrome check submits the form by keyboard. A redirect to a different Access team must be
  blocked before the request leaves the browser. The same form must still complete sign-out on
  retry through the configured team, even though the Worker already denied further dashboard reads.
- These checks cover Worker behavior. They cannot establish DNS ownership, OAuth client configuration,
  actual Access policy enforcement, IdP response shape or provider-side session revocation.
- The [snapshot tests](snapshot-check.mjs) exercise racing writes, invalid data, revocation,
  expiry and manual dispatch of scheduled cleanup. [Two Chrome contexts](sync.browser.mjs)
  cover the preview, consent, conflict recovery, export and deletion with synthetic data.
  The local checks do not exercise hosted scheduling or provider backups.

## Identity and storage

The exact HTTPS origin serves `GET /` and same-origin `POST /logout`. With the operator
switch enabled it also serves `GET /sync` and same-origin `POST /sync`. Only the sync page
allows nonce-bound JavaScript and same-origin fetch. Each POST requires an explicit action,
the displayed revision and a marker bound to the session and invitation. The server derives
the workspace from Access and D1 on every request.
Access owns the sign-in flow. The Worker trusts only the runtime's `ctx.access`, verifies its
application audience and checks the provider type and configured connection ID on every request.
No static assets or upstream router Worker may sit between Access and this Worker.

The [Access user identifier](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/authorization-cookie/application-token/)
can be shared across logins with the same email. The invitation key is the SHA-256 digest of the
JSON array `[audience, providerType, connectionId, user_uuid]` using [principal](identity.mjs).
Email is never a lookup key. Treat the digest as pseudonymous personal data. One principal gets one
unique workspace. Never reuse an alias or transfer invitations between providers. This identifies an
Access user on a pinned connection, not an immutable upstream account. Exclude shared or reassigned
mailboxes from the pilot and revoke invitations before changing provider ownership.

The only binding for persistence is a dedicated D1 database. Each operation uses a new
[primary session](https://developers.cloudflare.com/d1/worker-api/d1-database/) and a parameterized
membership check. The login must be at or after the invitation start and strictly after the last logout.
An invitation lasts at most 24 hours. Deleting its row revokes workspace access immediately, including
for users with an active Access session. A page already served cannot be recalled.

The sign-out form carries a digest of the principal and Access login time. It only detects stale
forms. Authentication and the database key always come from the current Access context. A different
principal or login time returns 409 and prompts a reload without changing any sessions. Two logins
for the same principal in the same second share the marker and cutoff.

Logout records a cutoff for an active invitation before redirecting to `/cdn-cgi/access/logout`.
Chrome applies [`form-action`](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/form-action)
to subsequent redirects. The dashboard allows its own origin and exactly one HTTPS team origin
so the provider can finish the redirect. The form still posts to the dashboard. The Worker
checks the POST origin and session marker independently of browser CSP enforcement.
If the invitation expired, was deleted or was already signed out, a matching form still reaches
that redirect after a successful database check. No workspace data is returned. Database failures
return 503 without redirecting. [Cloudflare logout](https://developers.cloudflare.com/cloudflare-one/access-controls/access-settings/session-management/)
affects the organization's other Access apps and may take time to invalidate tokens. The upstream
GitHub or Google session can remain active. If the redirect fails, retry from the same session
or finish logout at Access directly.

## Before any hosted test

The configuration is deliberately unrouted with a placeholder D1 ID. No production changes are
part of this check. An operator must approve the hostname, account, provider clients, test users,
cost, retention, recovery window and rollback before exposing the service.

1. Confirm a separate, Access-protected hostname. `hga-dashboard.duumbi.dev` is a proposed name.
   The existing public Pages mapping uses Azure DNS. A Worker [Custom Domain](https://developers.cloudflare.com/workers/configuration/routing/custom-domains/)
   requires an active Cloudflare zone. Resolve that routing prerequisite separately. Keep the public
   origin unchanged. Review any change to the pinned origin in code and tests.
2. Set up a dedicated self-hosted Access application covering the entire hostname. Configure the
   [GitHub](https://developers.cloudflare.com/cloudflare-one/integrations/identity-providers/github/)
   and [Google](https://developers.cloudflare.com/cloudflare-one/integrations/identity-providers/google/)
   providers at Access. Allow only invited testers through these connections with short sessions.
   Exclude bypass, service tokens, email OTP and wildcard rules. Keep OAuth client secrets at Access.
3. Use a separate deployment configuration with a fresh private D1 database, apply
   [the migration](migrations/0001_invites.sql) and set `ACCESS_AUD`, `GITHUB_IDP` and `GOOGLE_IDP`
   to the exact application audience and provider connection IDs. Set the text binding `ACCESS_TEAM`
   to the single lowercase DNS label in `https://<team>.cloudflareaccess.com`. Verify it against
   the Access organization's authentication domain. A missing or malformed label returns 503
   instead of rendering a dashboard. A valid but incorrect label can still block logout.
   Leave workers.dev, previews, Worker observability, Logpush and caching disabled.
   Check account-level logging separately.
   Access audit events and provider infrastructure metadata have their own retention policies.
   For a separately approved sync pilot, apply [migration 0002](migrations/0002_snapshot.sql)
   and configure a [Cron Trigger](https://developers.cloudflare.com/workers/configuration/cron-triggers/)
   every five minutes (`*/5 * * * *`). Verify cleanup with synthetic records before setting the
   Worker text binding `METRIC_SYNC` to `enabled`. Any other value disables the endpoint.
   Check for missed cleanup runs. If cleanup fails, disable imports and purge expired rows manually.
   Keep the trigger until all pilot data is removed. Disabling sync alone does not delete data.
4. Verify the trusted identity fields privately for each invited tester. Stop if `user_uuid`, `iat`,
   `idp.id` or the expected `github` / `google` type is unavailable. Use the helper above offline
   to compute the key. Insert the digest, a random non-identifying alias and UTC epoch seconds
   for `valid_from` and `expires` via a restricted administrator session. Require a fresh login.
   There is no self-enrollment. Keep credentials, raw identity responses and invitation values out of Git.
5. Test two isolated browser profiles, wrong-provider and uninvited access, logout, expiration,
   deletion during a session, direct and preview URLs. Confirm the original tab reaches the Access
   sign-out confirmation and a fresh request requires sign-in. Check the public catalogue remains unchanged.
   Record only pass/fail, build revision and limitations. Never use real metrics during the pilot.
6. To stop, deny all requests at Access, detach the private route, revoke sessions and remove
   invitations, including expired rows. Expiration blocks use but does not erase the row.
   Remove disposable resources under the agreed recovery policy. Never restore an old invitation
   database into service. Start empty and re-enroll explicitly.
