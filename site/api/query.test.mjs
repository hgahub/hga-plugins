import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { execFileSync, spawnSync } from "node:child_process";
import { releases, maskingSummary, selection } from "../public/catalogue.mjs";
import { prepare, prepareReviews, projectStudy, pythonCommand } from "./prepare.mjs";
import { queryV1 } from "./query.mjs";
import { serve } from "./handler.mjs";

const origin = "https://evidence.test/v1/";
const from = "desktop-1-0-1", to = "desktop-1-0-2";
const compare = "compare?from=" + from + "&to=" + to;
const snapshot = prepare();
// Historical query fixtures never enter the Worker or depend on current API approvals.
const sample = {
  schema: 1,
  patterns: JSON.parse(readFileSync(new URL("../../docs/recognize-pilot/cards.json", import.meta.url)))
    .patterns.sort((a, b) => a.id.localeCompare(b.id)),
  reviews: selection("#release/" + from + "/" + to).map((r) =>
    projectStudy(r, { expires_on: "2027-06-16", withdrawn_on: null })),
};
const query = (path, data = sample, day = "2026-12-18") => queryV1(new URL(origin + path), data, day);

test("select an isolated Python 3.9+ before reading evidence, including Windows launcher-only installs", () => {
  const probe = (available) => (command, args) => {
    assert.deepEqual(args.slice(0, -1), command === "py" ? ["-3", "-I", "-c"] : ["-I", "-c"]);
    return available[command] ?? { status: null, error: Error("ENOENT") };
  };
  const ready = { status: 0, stdout: "True\r\n" };
  assert.deepEqual(pythonCommand("win32", probe({ python: ready })), ["python"]);
  assert.deepEqual(pythonCommand("win32", probe({ python: { status: 49 }, py: ready })), ["py", "-3"]);
  assert.deepEqual(pythonCommand("win32", probe({ python3: ready })), ["python3"]);
  assert.deepEqual(pythonCommand("linux", probe({ python3: { status: 0, stdout: "False" }, python: ready })),
    ["python"]);
  assert.throws(() => pythonCommand("win32", probe({})), /Python 3.9/);
});

test("the API has no routes, private bindings, assets or Worker logging", () => {
  const config = JSON.parse(readFileSync(new URL("./wrangler.jsonc", import.meta.url)));
  assert.deepEqual(Object.keys(config).sort(), ["build", "compatibility_date", "logpush", "main", "name",
    "observability", "preview_urls", "ratelimits", "workers_dev"]);
  assert.equal(config.workers_dev, false);
  assert.equal(config.preview_urls, false);
  assert.equal(config.logpush, false);
  assert.equal(config.observability.enabled, false);
  assert.equal(config.ratelimits.length, 1);
  assert.equal(config.ratelimits[0].name, "PUBLIC_LIMIT");
  assert.deepEqual(config.ratelimits[0].simple, { limit: 60, period: 60 });
});

test("only pinned publisher builds are eligible, including when a demo has a source PR", () => {
  assert.deepEqual(prepareReviews([{ ...releases.at(-1), sourcePR: 196 }]), []);
  for (const review of snapshot.reviews) {
    const [record] = selection("#release/" + review.id);
    assert.throws(() => prepareReviews([{ ...record }]), /Unexpected evidence source/);
    const old = record.build;
    try {
      record.build = "different";
      assert.throws(() => prepareReviews([record]), /Unapproved review revision/);
    } finally {
      record.build = old;
    }
  }
  assert.equal(query("evidence/trails-20").status, 404);
  assert.equal(query("compare?from=trails-20&to=trails-21").status, 404);
  assert.equal(query("compare?from=trails-20&to=" + to).status, 404);
  assert.equal(query("compare?from=missing&to=" + to).status, 404);
});

test("combine public filters before pagination, with no free text or demo fallback", () => {
  const page = query("patterns?limit=1");
  assert.equal(page.next_offset, 1);
  assert.equal(page.items[0].id, "latency-benchmark");
  assert.deepEqual(query("patterns?limit=2&offset=1"), { items: sample.patterns.slice(1), next_offset: null });
  const result = query("patterns?check_id=performance.benchmarks_exist&platform=web-service&build_system=independent");
  assert.deepEqual(result.items, page.items);
  const card = query("patterns/latency-benchmark").item;
  assert.deepEqual(card, result.items[0]);
  for (const field of ["expected_evidence", "counterexample", "limit", "safe_test"]) assert.ok(card[field]);
  assert.match(card.source.evidence, /\/blob\/[0-9a-f]{40}\//);
  assert.equal(query("patterns/unknown").status, 404);
  assert.deepEqual(query("reviews?app=hga-app-review&version=1.0.2&platform=macOS&date=2026-12-16").items,
    [query("evidence/" + to).item]);
  assert.equal(query("reviews?limit=1&offset=1").items[0].id, to);
  for (const path of ["reviews?app=hga", "reviews?app=pocket-trails", "reviews?offset=90",
    "patterns?check_id=inspect.masking&platform=github"])
    assert.deepEqual(query(path), { items: [], next_offset: null });
});

test("Worker import does not require a live clock before the first request", () => {
  // A fresh module graph prevents an earlier catalogue import from hiding the failure.
  execFileSync(process.execPath, ["--input-type=module", "-e",
    'Date.now = () => 0; await import("./query.mjs");'], { cwd: new URL(".", import.meta.url) });
});

test("snapshot comparisons require matching apps, platforms and evidence kinds", () => {
  for (const key of ["app", "platform", "kind"]) {
    const data = structuredClone(sample);
    const other = data.reviews[1];
    if (key === "kind") other.evidence.kind = "other";
    else other[key] = "other";
    assert.equal(query(compare, data).status, 404);
  }
});

test("comparisons preserve direction, controls, counts, source and limitations", () => {
  const result = query(compare);
  assert.equal(result.returned_delta, -8);
  assert.equal(query("compare?to=" + from + "&from=" + to).returned_delta, 8);
  assert.deepEqual(result.from.evidence.multiline, { returned: 8, refused: 4 });
  assert.deepEqual(result.to.evidence.multiline, { returned: 0, refused: 12 });
  for (const r of [result.from, result.to]) {
    assert.deepEqual(query("evidence/" + r.id).item, r);
    assert.deepEqual(r.evidence.single_line, { masked: 2, total: 2 });
    assert.ok(r.counterexample && r.limit && r.source.review && r.source.evidence);
    assert.match(r.source.sha256, /^[0-9a-f]{64}$/);
    assert.ok(r.source.commit.split("/").at(-1).startsWith(r.build));
    assert.equal(maskingSummary(selection("#release/" + r.id)[0]), r.evidence.multiline.returned +
      " of 12 reads returned the marker.");
  }
});

test("recheck the UTC window on every call, including both sides of comparisons", () => {
  assert.equal(query("reviews", sample, "2026-12-15").items.length, 0);
  assert.equal(query("patterns", sample, "2026-12-17").items.length, 3);
  assert.equal(query("patterns", sample, "2027-06-17").items.length, 0);
  assert.equal(query("patterns/multiline-masking", sample, "2027-06-17").status, 404);
  assert.equal(query(compare, sample, "2027-06-15").returned_delta, -8);
  assert.equal(query(compare, sample, "2027-06-16").status, 404);
  const next = structuredClone(sample);
  next.reviews[1].withdrawn_on = next.patterns[0].withdrawn_on = "2026-12-19";
  assert.equal(query(compare, next).returned_delta, -8);
  const after = (path) => query(path, next, "2026-12-19");
  assert.equal(after("reviews").items.length, 1);
  assert.equal(after("patterns").items.length, 2);
  for (const path of ["patterns/latency-benchmark", "evidence/" + to, compare, "compare?to=" + from + "&from=" + to])
    assert.equal(after(path).status, 404);
});

const ok = { limit: async () => ({ success: true }) };
async function call(path, status, { limiter = ok, data = snapshot, method = "GET", headers = {} } = {}) {
  const req = new Request(origin + path, { method, headers: { "CF-Connecting-IP": "192.0.2.1", ...headers } });
  const res = await serve(req, limiter, data);
  assert.equal(res.status, status, path);
  assert.equal(res.headers.get("cache-control"), "no-store");
  assert.equal(res.headers.get("etag"), null);
  const body = await res.json();
  assert.equal(body.schema, 1);
  if (status !== 200) assert.deepEqual(Object.keys(body), ["schema", "error"]);
  return { body, headers: res.headers };
}

test("closed routes, parameters and bounds, no echo of private inputs", async () => {
  for (const name of ["dashboard", "metrics", "submissions", "registry", "../v2/patterns", "snapshot.json"])
    await call(name, 404);
  for (const method of ["POST", "PUT", "DELETE", "PATCH", "HEAD"])
    assert.equal((await call("reviews", 405, { method })).headers.get("allow"), "GET");
  for (const path of ["reviews?limit=0", "reviews?limit=11", "patterns?limit=1&limit=2",
    "patterns?offset=-1", "patterns?offset=10000", "patterns?offset=1e2", "reviews?version=",
    "patterns?prompt=private", "patterns?__proto__=x", "reviews?constructor=x", "patterns?day=2026-12-18",
    "reviews?app=private%20code", "reviews?date=2026-02-29", "reviews?platform=..",
    "patterns/latency-benchmark?path=private", "evidence/%2Fprivate", "compare?from=x&to=x",
    "compare?from=x", compare + "&limit=1", "reviews?version=1%0A"])
    assert.equal((await call(path, 400)).body.error, "invalid_query");
  await call("patterns?" + "a".repeat(512), 414);
  for (const headers of [{ Cookie: "private" }, { Authorization: "private" }])
    await call("patterns", 400, { headers });
});

test("charge the same edge key across routes, throttle and fail closed on binding errors", async () => {
  const keys = [];
  const limiter = { limit: async ({ key }) => ({ success: keys.push(key) <= 2 }) };
  await call("patterns", 200, { limiter });
  await call("reviews?bad=1", 400, { limiter });
  const res = await call("evidence/" + from, 429, { limiter, headers: { "X-Forwarded-For": "192.0.2.9" } });
  assert.equal(res.headers.get("retry-after"), "60");
  assert.deepEqual(keys, Array(3).fill("192.0.2.1"));
  for (const broken of [null, { limit: () => ({}) }, { limit: () => { throw Error("private"); } }])
    await call("patterns", 503, { limiter: broken });
  assert.equal((await serve(new Request(origin), ok, snapshot)).status, 503);
});

test("no stale response on removal or outage, offline site and CLI stay available", async () => {
  const data = structuredClone(snapshot);
  const current = await call("reviews", 200, { data });
  const headers = { "If-None-Match": "*", "If-Modified-Since": new Date().toUTCString() };
  const replaced = { ...data, reviews: [] };
  assert.deepEqual((await call("reviews", 200, { data: replaced, headers })).body.items, []);
  await call("evidence/" + to, 404, { data: replaced, headers });
  await call(compare, 404, { data: replaced, headers });
  await call("reviews", 503, { data: { schema: 2 } });
  assert.deepEqual((await call("reviews", 200)).body, current.body);
  assert.equal(selection("#release/" + from + "/" + to).length, 2);
  const opts = { cwd: new URL("../../", import.meta.url), encoding: "utf8" };
  for (const path of ["patterns", "reviews", compare]) {
    const offline = spawnSync(process.execPath, ["site/api/offline.mjs", "/v1/" + path], opts);
    const { status, ...expected } = query(path, snapshot, new Date().toISOString().slice(0, 10));
    assert.equal(offline.status, status ? 2 : 0);
    assert.deepEqual(JSON.parse(offline.stdout), { schema: 1, ...expected });
  }
  const [command, ...args] = pythonCommand();
  const offline = execFileSync(command, [...args, "-I", "scripts/recognize.py"], opts);
  assert.deepEqual(JSON.parse(offline).patterns, snapshot.patterns);
});
