import { syncMarker } from "./identity.mjs";
import { syncPage } from "./sync-page.mjs";

const fields = {
  runs: "Total runs",
  median_lead_s: "Median lead time (seconds)",
  verified_issues: "Verified issues",
  multiple_reviews: "Runs with two or more reviews",
};

// Only accept the compact HGA format. Round-trip equality also rejects duplicate
// keys, lossy number conversions and hidden text. Normalize order for retries.
function parse(text) {
  let input;
  try { input = JSON.parse(text); } catch { return null; }
  if (input?.schema !== 1 || JSON.stringify(input) !== text) return null;
  const data = { schema: 1 };
  for (const key of Object.keys(fields)) {
    if (!Object.hasOwn(input, key)) continue;
    const value = input[key];
    if (value !== null && (!Number.isInteger(value) || value < 0 || value > 2147483647)) return null;
    data[key] = value;
  }
  if (Object.keys(data).length === 1 || Object.keys(data).length !== Object.keys(input).length) return null;
  return data;
}

async function readBody(request) {
  if (!request.body) return "";
  const bytes = new Uint8Array(512);
  let length = 0;
  for await (const chunk of request.body) {
    if (length + chunk.length > bytes.length) return null;
    bytes.set(chunk, length);
    length += chunk.length;
  }
  return new TextDecoder().decode(bytes.subarray(0, length));
}

export async function sync(request, env, actor, active, headers) {
  const reply = (status) => new Response(null, { status, headers });
  const action = request.headers.get("X-HGA-Action");
  let next = null;
  if (request.method === "POST") {
    const body = await readBody(request);
    if (action === "save-private") {
      if (request.headers.get("Content-Type") !== "application/json" || !body) return reply(400);
      const data = parse(body);
      if (!data) return reply(400);
      next = JSON.stringify(data);
    } else if (!["delete", "export"].includes(action) || body !== "") return reply(400);
  }

  const db = env.MEMBERS.withSession("first-primary");
  const current = () => db.prepare(
    `SELECT tenant, valid_from, expires, revision, snapshot FROM invites WHERE ${active}`
  ).bind(actor.key, actor.iat).first();
  const row = await current();
  if (!row) return reply(403);
  const marker = await syncMarker(actor, row);
  if (request.method === "GET") {
    const data = row.snapshot === null ? null : parse(row.snapshot);
    if ((row.snapshot !== null && !data) || !/^[a-z0-9-]{1,32}$/.test(row.tenant)) return reply(503);
    const nonce = crypto.randomUUID();
    return new Response(syncPage(nonce, row, marker, fields, data), { headers: {
      ...headers, "Content-Type": "text/html; charset=utf-8",
      "Content-Security-Policy": `default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; connect-src 'self'; style-src 'nonce-${nonce}'; script-src 'nonce-${nonce}'`,
    } });
  }
  if (request.headers.get("X-HGA-Session") !== marker) return reply(403);
  const version = request.headers.get("X-HGA-Revision");
  if (version === null) return reply(400);
  if (action === "export") {
    if (version !== String(row.revision)) return reply(409);
    if (row.snapshot === null) return reply(404);
    if (!parse(row.snapshot)) return reply(503);
    return new Response(row.snapshot, { headers: {
      ...headers, "Content-Type": "application/json",
      "Content-Disposition": 'attachment; filename="hga-metrics.json"',
    } });
  }
  if (next === row.snapshot) return reply(204);
  if (version !== String(row.revision)) return reply(409);
  // Recheck identity scope, membership, expiry and revision at the write itself.
  const result = await db.prepare(`UPDATE invites SET snapshot = ?3, revision = revision + 1
    WHERE ${active} AND tenant = ?4 AND valid_from = ?5 AND expires = ?6 AND revision = ?7`)
    .bind(actor.key, actor.iat, next, row.tenant, row.valid_from, row.expires, row.revision).run();
  if (!result.success) return reply(503);
  if (result.meta.changes === 1) return reply(204);
  const latest = await current();
  if (!latest || await syncMarker(actor, latest) !== marker) return reply(403);
  return reply(latest.snapshot === next ? 204 : 409);
}
