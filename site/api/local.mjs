// Exercise the actual Wrangler bundle with a local rate-limit binding, no routes or accounts.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { prepare } from "./prepare.mjs";

const bundle = resolve(process.argv[2]);
const { Miniflare } = createRequire(bundle)("miniflare");
const config = JSON.parse(readFileSync(new URL("./wrangler.jsonc", import.meta.url), "utf8"));
const [{ name, simple }] = config.ratelimits;
const mf = new Miniflare({
  host: "127.0.0.1", modules: true, script: readFileSync(bundle, "utf8"),
  compatibilityDate: config.compatibility_date, ratelimits: { [name]: { simple } },
});
async function get(path, status = 200) {
  const res = await mf.dispatchFetch("https://evidence.test/v1/" + path);
  const text = await res.text();
  assert.equal(res.status, status, text.slice(0, 250));
  assert.equal(res.headers.get("cache-control"), "no-store");
  return JSON.parse(text);
}
try {
  const snapshot = prepare();
  const day = new Date().toISOString().slice(0, 10);
  const active = snapshot.reviews.filter((r) => r.reviewed <= day && day < r.expires_on &&
    (r.withdrawn_on === null || day < r.withdrawn_on));
  assert.deepEqual((await get("patterns")).items, snapshot.patterns.slice(0, 5));
  assert.deepEqual((await get("reviews")).items, active.slice(0, 5));
  for (const id of ["latency-benchmark", "partial-handoff", "multiline-masking"]) {
    const card = snapshot.patterns.find((r) => r.id === id);
    const detail = await get("patterns/" + id, card ? 200 : 404);
    if (card) assert.deepEqual(detail.item, card);
  }
  const ids = ["desktop-1-0-1", "desktop-1-0-2"];
  for (const [left, right] of [ids, [...ids].reverse()]) {
    const from = active.find((r) => r.id === left);
    const to = active.find((r) => r.id === right);
    const detail = await get("evidence/" + left, from ? 200 : 404);
    if (from) assert.deepEqual(detail.item, from);
    const pair = await get("compare?from=" + left + "&to=" + right, from && to ? 200 : 404);
    if (from && to) assert.equal(pair.returned_delta, to.evidence.multiline.returned - from.evidence.multiline.returned);
  }
  await get("evidence/trails-20", 404);
  await get("patterns?path=private", 400);
  // A burst can straddle a window boundary. Stop at the first rejection.
  let blocked = false;
  for (let i = 0; i < simple.limit * 2 + 1; i++) {
    const res = await mf.dispatchFetch("https://evidence.test/v1/reviews");
    await res.text();
    if (res.status === 429) {
      assert.equal(res.headers.get("retry-after"), String(simple.period));
      blocked = true;
      break;
    }
    assert.equal(res.status, 200);
  }
  assert.ok(blocked, "Expected the local binding to limit a burst");
  console.log("Public evidence bundle, lifecycle and rate limit passed");
} finally {
  await mf.dispose();
}
