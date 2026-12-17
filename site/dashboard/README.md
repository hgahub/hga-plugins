# Private dashboard access pilot

This Worker tests the invitation boundary for [#209](https://github.com/hgahub/hga-plugins/issues/209).
An invited user sees their assigned workspace alias, sign-in provider and sync status.
Metrics stay in the local HTML dashboard. The Worker has no upload, sync, account-linking,
public review or MCP endpoints. [#210](https://github.com/hgahub/hga-plugins/issues/210)
requires a separate decision about private metrics.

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

## Identity and storage

Only `GET /` and same-origin `POST /logout` are accepted on the exact HTTPS origin.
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
   Leave workers.dev, previews,
   Worker observability, Logpush and caching disabled. Check account-level logging separately.
   Access audit events and provider infrastructure metadata have their own retention policies.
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
