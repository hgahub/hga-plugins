// Exercise the actual bundle with Miniflare's native dev Access context and a disposable D1.
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { principal } from "./identity.mjs";
import { snapshotCheck } from "./snapshot-check.mjs";

const script = resolve(process.argv[2]);
const { Miniflare } = createRequire(script)("miniflare");
const contents = readFileSync(script, "utf8");
const read = (file) => readFileSync(new URL(file, import.meta.url), "utf8");
const config = JSON.parse(read("./wrangler.jsonc"));
assert.deepEqual(config, {
  name: "hga-private-dashboard", main: "worker.mjs", compatibility_date: "2026-05-01",
  workers_dev: false, preview_urls: false, observability: { enabled: false }, logpush: false,
  d1_databases: [{ binding: "MEMBERS", database_name: "hga-dashboard-invites",
    database_id: "00000000-0000-0000-0000-000000000000" }],
}, "Review every new route, binding or logging capability");
assert.doesNotMatch(contents, /\bconsole\s*\./);

const origin = "https://hga-dashboard.duumbi.dev";
const audience = "synthetic-dashboard";
const now = Math.floor(Date.now() / 1000);
const github = { idp: { id: "gh", type: "github" }, user_uuid: "shared-user",
  email: "shared@example.invalid", iat: now - 60 };
// Access may assign the same user UUID to two logins with the same email.
const google = { ...github, idp: { id: "go", type: "google" } };
const key = (identity) => principal(audience, identity.idp.type, identity.idp.id, identity.user_uuid);
const root = mkdtempSync(resolve(script, "../members-"));
let outbound = 0;
const outboundService = {
  type: "fetcher",
  handler() {
    outbound++;
    return new Response(null, { status: 403 });
  },
};
function options(identity, aud = audience) {
  return {
    host: "127.0.0.1", cf: false, logRequests: false, resourcePersistencePath: root,
    workers: [{ dev: { outboundService }, config: {
      name: config.name, compatibilityDate: config.compatibility_date,
      manifest: { mainModule: "worker.js", modules: { "worker.js": { type: "esm", contents } } },
      access: identity ? { dev: { aud, identity } } : undefined,
      env: {
        MEMBERS: { type: "d1", id: "synthetic" },
        ACCESS_AUD: { type: "text", value: audience },
        ACCESS_TEAM: { type: "text", value: "test-team" },
        GITHUB_IDP: { type: "text", value: "gh" },
        GOOGLE_IDP: { type: "text", value: "go" },
      },
    } }],
  };
}
const mf = new Miniflare(options());
const send = (path = "/", init = {}) => mf.dispatchFetch(origin + path, { redirect: "manual", ...init });
const logout = (body, from = origin) => send("/logout", {
  method: "POST", headers: { Origin: from, "Content-Type": "application/x-www-form-urlencoded" }, body,
});
const as = (identity, aud) => mf.setOptions(options(identity, aud));
async function check(pending, status) {
  const response = await pending;
  assert.equal(response.status, status);
  assert.equal(response.headers.get("Cache-Control"), "private, no-store");
  assert.equal(response.headers.get("Access-Control-Allow-Origin"), null);
  assert.equal(response.headers.get("Set-Cookie"), null);
  const csp = response.headers.get("Content-Security-Policy");
  assert.match(csp, /default-src 'none'/);
  assert.equal(csp.split("; ").find((directive) => directive.startsWith("form-action ")),
    status === 200 ? "form-action 'self' https://test-team.cloudflareaccess.com" : "form-action 'self'");
  if (status === 303) assert.equal(response.headers.get("Location"), "/cdn-cgi/access/logout");
  else assert.equal(response.headers.get("Location"), null);
  if (status === 409) assert.match(await response.text(), /Reload the dashboard/);
  else if (status !== 200) assert.equal(await response.text(), "");
  return response;
}
async function workspace(expected, other, headers) {
  const response = await check(send("/", { headers }), 200);
  const html = await response.text();
  assert.ok(html.includes(`<dd>${expected}</dd>`));
  assert.ok(!html.includes(other));
  assert.doesNotMatch(html, /shared-user|shared@example|synthetic-dashboard/);
  const marker = html.match(/name="session" value="([a-f0-9]{64})"/);
  assert.ok(marker);
  return "session=" + marker[1];
}
async function invite(identity, tenant, start = now - 120, end = now + 3600) {
  const db = await mf.getD1Database("MEMBERS");
  await db.prepare("INSERT INTO invites(principal, tenant, valid_from, expires) VALUES (?, ?, ?, ?)")
    .bind(await key(identity), tenant, start, end).run();
}

try {
  await check(send("/", { headers: {
    "Cf-Access-Jwt-Assertion": "forged", "Cf-Access-Authenticated-User-Email": github.email,
    Cookie: "CF_Authorization=forged",
  } }), 403);
  await as(github);
  await check(send(), 503); // Missing membership table must fail closed.
  const db = await mf.getD1Database("MEMBERS");
  await db.prepare(read("./migrations/0001_invites.sql")).run();
  await check(send(), 403);
  await invite(github, "garden");
  const gardenForm = await workspace("garden", "harbor");
  assert.ok(!gardenForm.includes(await key(github)));
  await as(google);
  await check(send(), 403);
  await check(logout(gardenForm), 409);
  await invite(google, "harbor");
  const harborForm = await workspace("harbor", "garden");
  // Submitting the stale tab must leave the new account signed in.
  await check(logout(gardenForm), 409);
  await workspace("harbor", "garden", { "X-Tenant": "garden" });
  for (const path of ["/?tenant=garden", "/garden", "/metrics", "/reports", "/mcp", "/logout"]) {
    await check(send(path), 404);
  }
  await check(send("/", { method: "POST", body: "private-metrics" }), 404);
  await check(send("/", { method: "OPTIONS" }), 404);
  await check(logout(harborForm, "https://hga.duumbi.dev"), 403);
  await check(send("/logout", { method: "POST" }), 403);
  for (const invalid of ["", harborForm.slice(0, -1), harborForm + "&" + harborForm]) {
    await check(logout(invalid), 409);
  }
  for (const host of ["hga.duumbi.dev", "hga-private-dashboard.test.workers.dev",
    "preview-hga-private-dashboard.test.workers.dev", "hga-dashboard.duumbi.dev.example.invalid"]) {
    await check(mf.dispatchFetch("https://" + host + "/"), 404);
    await check(mf.dispatchFetch("https://" + host + "/logout",
      { method: "POST", headers: { Origin: origin } }), 404);
  }
  await check(mf.dispatchFetch(origin.replace("https:", "http:") + "/"), 404);
  await workspace("harbor", "garden");
  await check(logout(harborForm), 303);
  await check(send(), 403);
  await check(logout(harborForm), 303); // Lost first redirect.
  await check(send(), 403);
  const signedOut = await (await mf.getD1Database("MEMBERS")).prepare(
    "SELECT signed_out FROM invites WHERE principal = ?").bind(await key(google)).first();
  await as({ ...google, iat: signedOut.signed_out });
  await check(send(), 403);
  await as(github);
  await workspace("garden", "harbor");
  for (const invalid of [
    { user_uuid: "another" }, { idp: { type: "github", id: "wrong" } },
    { idp: { type: "other", id: "gh" } }, { service_token_status: true },
    { iat: now - 200 }, { iat: now + 3600 }, { iat: null }, { idp: null },
  ]) {
    await as({ ...github, ...invalid });
    await check(send(), 403);
  }
  await as(github, "other-application");
  await check(send(), 403);
  await check(logout(gardenForm), 403);
  const unconfigured = options(github);
  delete unconfigured.workers[0].config.env.ACCESS_AUD;
  await mf.setOptions(unconfigured);
  await check(send(), 403);
  for (const team of [undefined, "*", "another.team", "test-team; form-action *", "x".repeat(64)]) {
    const invalid = options(github);
    const env = invalid.workers[0].config.env;
    if (team === undefined) delete env.ACCESS_TEAM;
    else env.ACCESS_TEAM.value = team;
    await mf.setOptions(invalid);
    await check(send(), 503);
  }
  // A fresh login must be strictly newer, even on a fast test runner.
  await new Promise((resolve) => setTimeout(resolve, Math.max(0, (signedOut.signed_out + 1) * 1000 - Date.now())));
  await as({ ...google, iat: Math.floor(Date.now() / 1000) });
  await check(logout(harborForm), 409); // Same principal, new login.
  await workspace("harbor", "garden");
  await as(github);
  if (process.env.HGA_SITE_BROWSER === "1") {
    const { browserCheck } = await import("./browser.mjs");
    await browserCheck(script, origin, send);
    await check(send(), 403);
  }
  const expiring = { ...github, user_uuid: "expiring" };
  await as(expiring);
  await invite(expiring, "past");
  const expiringForm = await workspace("past", "garden");
  await (await mf.getD1Database("MEMBERS")).prepare("UPDATE invites SET expires = ? WHERE principal = ?")
    .bind(now - 1, await key(expiring)).run();
  await check(send(), 403);
  await check(logout(expiringForm), 303);
  await check(send(), 403);
  const third = { ...google, user_uuid: "independent" };
  await as(third);
  await invite(third, "cove");
  const coveForm = await workspace("cove", "garden");
  await (await mf.getD1Database("MEMBERS")).prepare("DELETE FROM invites WHERE principal = ?")
    .bind(await key(third)).run();
  await check(send(), 403);
  await check(logout(coveForm), 303);
  await check(send(), 403);
  await check(send("/sync"), 404);
  await check(send("/sync", { method: "POST", headers: { Origin: origin } }), 404);
  await snapshotCheck({ mf, script, origin, send, options, invite, key, read, github, google, now });
  await (await mf.getD1Database("MEMBERS")).prepare("DROP TABLE invites").run();
  await check(send("/sync"), 503);
  await as(third);
  await check(logout(coveForm), 503);
  assert.equal(outbound, 0, "The dashboard must not make any outbound requests");
  console.log("Private dashboard passed Access, tenant isolation, logout, revocation and host checks");
} finally {
  await mf.dispose();
  rmSync(root, { recursive: true, force: true });
}
