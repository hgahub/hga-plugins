import { authenticate, logoutMarker } from "./identity.mjs";
import { page } from "./page.mjs";
import { sync } from "./snapshot.mjs";

const origin = "https://hga-dashboard.duumbi.dev";
const basePolicy = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'";
const headers = {
  "Cache-Control": "private, no-store",
  "Referrer-Policy": "same-origin",
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Cross-Origin-Resource-Policy": "same-origin",
  "Content-Security-Policy": basePolicy + "; form-action 'self'",
};

function deny(status = 403) {
  return new Response(null, { status, headers });
}

// The form has exactly one fixed-size ASCII field. Reject extra data without
// buffering an arbitrary request body, including when Content-Length is absent.
async function matchesForm(request, marker) {
  if (!request.body || request.headers.get("Content-Type")?.split(";")[0] !== "application/x-www-form-urlencoded")
    return false;
  const expected = "session=" + marker;
  let offset = 0;
  for await (const chunk of request.body) {
    if (offset + chunk.length > expected.length) return false;
    for (const byte of chunk) if (byte !== expected.charCodeAt(offset++)) return false;
  }
  return offset === expected.length;
}

// Evaluate the invitation at the database clock on every request. Logout advances
// a per-principal cutoff atomically, including during Access token revocation.
const active = `principal = ?1 AND valid_from <= ?2 AND ?2 <= unixepoch()
  AND signed_out < ?2 AND unixepoch() < expires`;

export default {
  async scheduled(_event, env) {
    // Keep cleaning up expired invitations even when new imports are disabled.
    await env.MEMBERS.prepare("DELETE FROM invites WHERE expires <= unixepoch()").run();
  },

  async fetch(request, env, ctx) {
    const enabled = env.METRIC_SYNC === "enabled";
    const metrics = enabled && request.url === origin + "/sync";
    const logout = request.method === "POST" && request.url === origin + "/logout";
    if (logout || (metrics && request.method === "POST")) {
      if (request.headers.get("Origin") !== origin) return deny();
    } else if (request.method !== "GET" || (!metrics && request.url !== origin + "/")) {
      return deny(404);
    }

    try {
      const actor = await authenticate(ctx.access, env);
      if (!actor) return deny();
      if (logout) {
        if (!(await matchesForm(request, await logoutMarker(actor)))) {
          return new Response('Sign-in changed or form invalid. <a href="/">Reload the dashboard</a> before signing out.', {
            status: 409, headers: { ...headers, "Content-Type": "text/html; charset=utf-8" },
          });
        }
        // Expiry, deletion or a previous attempt may leave no active row. A
        // successful no-op must still let this login finish Access logout.
        const result = await env.MEMBERS.withSession("first-primary")
          .prepare(`UPDATE invites SET signed_out = unixepoch() WHERE ${active}`)
          .bind(actor.key, actor.iat).run();
        if (!result.success) return deny(503);
        return new Response(null, { status: 303, headers: {
          ...headers, Location: "/cdn-cgi/access/logout", "Clear-Site-Data": '"cache", "storage"',
        } });
      }

      // Chrome also checks form-action on the redirect from Access to the team domain.
      // Accept one configured DNS label, never a request-supplied URL or CSP fragment.
      const team = env.ACCESS_TEAM;
      if (typeof team !== "string" || !/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(team)) return deny(503);
      if (metrics) return await sync(request, env, actor, active, headers);
      const row = await env.MEMBERS.withSession("first-primary")
        .prepare(`SELECT tenant FROM invites WHERE ${active}`).bind(actor.key, actor.iat).first();
      if (typeof row?.tenant !== "string" || !/^[a-z0-9-]{1,32}$/.test(row.tenant)) return deny();
      const nonce = crypto.randomUUID();
      return new Response(page(row.tenant, actor.provider, nonce, await logoutMarker(actor), enabled), { headers: {
        ...headers,
        "Content-Type": "text/html; charset=utf-8",
        "Content-Security-Policy": `${basePolicy}; form-action 'self' https://${team}.cloudflareaccess.com; style-src 'nonce-${nonce}'`,
      } });
    } catch {
      // No request, identity, token or DB exception goes to a log or response.
      return deny(503);
    }
  },
};
