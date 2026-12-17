import { authenticate } from "./identity.mjs";
import { page } from "./page.mjs";

const origin = "https://hga-dashboard.duumbi.dev";
const headers = {
  "Cache-Control": "private, no-store",
  "Referrer-Policy": "same-origin",
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Cross-Origin-Resource-Policy": "same-origin",
  "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
};

function deny(status = 403) {
  return new Response(null, { status, headers });
}

// Evaluate the invitation at the database clock on every request. Logout advances
// a per-principal cutoff atomically, including during Access token revocation.
const active = `principal = ?1 AND valid_from <= ?2 AND ?2 <= unixepoch()
  AND signed_out < ?2 AND unixepoch() < expires`;

export default {
  async fetch(request, env, ctx) {
    const logout = request.method === "POST" && request.url === origin + "/logout";
    if (logout) {
      if (request.headers.get("Origin") !== origin) return deny();
    } else if (request.method !== "GET" || request.url !== origin + "/") {
      return deny(404);
    }

    try {
      const actor = await authenticate(ctx.access, env);
      if (!actor) return deny();
      const sql = logout
        ? `UPDATE invites SET signed_out = unixepoch() WHERE ${active} RETURNING tenant`
        : `SELECT tenant FROM invites WHERE ${active}`;
      const row = await env.MEMBERS.withSession("first-primary").prepare(sql)
        .bind(actor.key, actor.iat).first();
      if (typeof row?.tenant !== "string" || !/^[a-z0-9-]{1,32}$/.test(row.tenant)) return deny();
      if (logout) {
        return new Response(null, { status: 303, headers: {
          ...headers, Location: "/cdn-cgi/access/logout", "Clear-Site-Data": '"cache", "storage"',
        } });
      }

      const nonce = crypto.randomUUID();
      return new Response(page(row.tenant, actor.provider, nonce), { headers: {
        ...headers,
        "Content-Type": "text/html; charset=utf-8",
        "Content-Security-Policy": headers["Content-Security-Policy"] + `; style-src 'nonce-${nonce}'`,
      } });
    } catch {
      // No request, identity, token or DB exception goes to a log or response.
      return deny(503);
    }
  },
};
