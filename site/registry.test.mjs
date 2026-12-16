import { directory } from "./registry/directory.mjs";
import { test } from "node:test";
import assert from "node:assert/strict";
import { createHash, randomBytes } from "node:crypto";
import { readFileSync } from "node:fs";
import { projectV2 } from "./public/disclosure.mjs";
import { handle, prune } from "./registry/registry.mjs";

const day = 86_400_000;
const start = Date.now();
const original = JSON.parse(
  readFileSync(new URL("../plugins/hga/skills/app-review/assets/example-report.json", import.meta.url)),
);
const proof = {
  id: "proof-a",
  publisher: "alice",
  app: "test.app",
  name: "Demo",
  version: "1.0",
  build: "108",
  platform: 1,
  artifactSha256: "a".repeat(64),
  verifiedAt: start,
  expiresAt: start + 30 * day,
};
const disclosure = projectV2(original, proof);
const submission = { proof: proof.id, disclosure, consent: true, replaces: null };

function fixture() {
  // Emulate the synchronous SQLite-backed storage surface, including commit/rollback and copy semantics.
  let rows = new Map();
  const storage = {
    kv: {
      get: (key) => structuredClone(rows.get(key)),
      put: (key, value) => rows.set(key, structuredClone(value)),
      delete: (key) => rows.delete(key),
      list: ({ prefix }) =>
        [...rows.keys()]
          .sort()
          .filter((k) => k.startsWith(prefix))
          .map((k) => [k, structuredClone(rows.get(k))]),
    },
    transactionSync(fn) {
      const before = new Map(rows);
      try {
        return fn();
      } catch (error) {
        rows = before;
        throw error;
      }
    },
  };
  const tokens = {};
  const credentials = {};
  for (const actor of ["alice", "bob", "moderator"]) {
    tokens[actor] = randomBytes(32).toString("hex");
    credentials[actor] = createHash("sha256").update(tokens[actor]).digest("hex");
  }
  const env = {
    PUBLICATION_MODE: "maintainer-reviewed-v1",
    PUBLICATION_INTAKE: "approved-v1",
    PUBLICATION_TRUST: JSON.stringify({ credentials, proofs: [proof] }),
  };
  let time = start;
  async function send(path, actor, input, expected = 200) {
    const headers = { "content-type": "application/json" };
    if (actor) headers.authorization = "Bearer " + (tokens[actor] ?? actor);
    const request = new Request("https://registry.test" + path, {
      method: input === undefined ? "GET" : "POST",
      headers,
      body: JSON.stringify(input),
    });
    const response = await handle(request, storage, env, () => time++);
    if (Array.isArray(expected)) assert.ok(expected.includes(response.status), path);
    else assert.equal(response.status, expected, path);
    assert.equal(response.headers.get("cache-control"), "no-store");
    return response.json();
  }
  async function publish() {
    const { id } = await send("/submissions", "alice", submission);
    await send("/reports/" + id + "/approve", "moderator", {});
    return id;
  }
  return {
    send,
    publish,
    env,
    storage,
    advance: (ms) => {
      time += ms;
    },
    sweep: () => prune(storage, env, time),
    stored: () => JSON.stringify([...rows]),
    history: () => send("/history", "moderator"),
  };
}

test("the prototype ships disabled and missing or ambiguous trust fails closed", async () => {
  const config = JSON.parse(readFileSync(new URL("./registry/wrangler.jsonc", import.meta.url)));
  assert.equal(config.vars.PUBLICATION_MODE, "disabled");
  assert.equal(config.vars.PUBLICATION_INTAKE, "closed");
  assert.equal(config.workers_dev, false);
  assert.equal(config.preview_urls, false);
  const f = fixture();
  const { credentials } = JSON.parse(f.env.PUBLICATION_TRUST);
  const mode = f.env.PUBLICATION_MODE;
  for (const value of [undefined, config.vars.PUBLICATION_MODE, "true"]) {
    f.env.PUBLICATION_MODE = value;
    await f.send("/submissions", "alice", submission, 503);
  }
  f.env.PUBLICATION_MODE = mode;
  for (const value of [
    undefined,
    "{}",
    JSON.stringify({ credentials: { ...credentials, bob: credentials.alice }, proofs: [proof] }),
    JSON.stringify({ credentials, proofs: [proof, { ...proof, id: "duplicate" }] }),
    JSON.stringify({ credentials, proofs: [{ ...proof, expiresAt: start + 91 * day }] }),
    JSON.stringify({
      credentials,
      proofs: [proof, { ...proof, id: "other", publisher: "bob", version: "2" }],
    }),
  ]) {
    f.env.PUBLICATION_TRUST = value;
    await f.send("/submissions", "alice", submission, 503);
  }
  assert.equal(f.stored(), "[]");
});

test("closing intake blocks even authorized publication but preserves safety actions", async () => {
  const f = fixture();
  const current = await f.publish();
  const correction = { ...submission, replaces: current };
  const { id } = await f.send("/submissions", "alice", correction);
  for (const setting of [undefined, "true", "closed"]) {
    f.env.PUBLICATION_INTAKE = setting;
    await f.send("/submissions", "alice", correction, 503);
    await f.send("/reports/" + id + "/approve", "moderator", {}, 503);
    assert.equal((await f.send("/reports/" + current)).id, current);
  }
  await f.send("/reports/" + current + "/feedback", null, { reason: "privacy" });
  await f.send("/reports/" + current + "/withdraw", "alice", {});
  f.env.PUBLICATION_INTAKE = "approved-v1";
  await f.send("/reports/" + id + "/approve", "moderator", {}, 404);
  assert.deepEqual(await f.send("/reports"), []);
  const replacement = await f.publish();
  f.env.PUBLICATION_INTAKE = "closed";
  await f.send("/reports/" + replacement + "/remove", "moderator", {});
  assert.deepEqual(await f.send("/reports"), []);
});

test("only accepted revisions count against a rolling publisher limit across releases", async () => {
  const f = fixture();
  const first = await f.publish();
  const correction = { ...submission, replaces: first };
  f.advance(30_000);
  for (let i = 0; i < 4; i++) {
    await f.send("/submissions", "alice", submission, 409);
    const { id } = await f.send("/submissions", "alice", correction);
    await f.send("/reports/" + id + "/withdraw", "alice", {});
  }
  const grant = { ...proof, id: "another", build: "222" };
  const trust = JSON.parse(f.env.PUBLICATION_TRUST);
  trust.proofs.push(grant);
  f.env.PUBLICATION_TRUST = JSON.stringify(trust);
  const another = { ...submission, proof: grant.id, disclosure: projectV2(original, grant) };
  await f.send("/submissions", "alice", another, 429);
  await f.send("/reports/" + first + "/withdraw", "alice", {});
  await f.send("/submissions", "alice", submission, 429);
  await extraRelease(f, { app: "second.app", publisher: "bob" });
  const history = await f.send("/history", "alice");
  assert.equal(history.filter((e) => e.action === "consented-submission").length, 5);
  f.advance(30_000);
  await f.send("/submissions", "alice", another);
  await f.send("/submissions", "alice", submission, 429);
  f.advance(60_000);
  f.sweep();
  assert.doesNotMatch(f.stored(), /quota:/);
});

test("proofs reject names that cannot be encoded in a disclosure", async () => {
  const f = fixture();
  const trust = JSON.parse(f.env.PUBLICATION_TRUST);
  for (const name of ["Demo: Notes", "a".repeat(61), "   ", null]) {
    trust.proofs[0].name = name;
    f.env.PUBLICATION_TRUST = JSON.stringify(trust);
    assert.throws(() => projectV2(original, { ...proof, name }), /Invalid disclosure/);
    await f.send("/reports", null, undefined, 503);
  }
  assert.equal(f.stored(), "[]");
});

test("a matching proof and disclosure accept 60 Unicode code points", async () => {
  const f = fixture();
  const trust = JSON.parse(f.env.PUBLICATION_TRUST);
  const name = "Árvíz " + "𐐀".repeat(54);
  trust.proofs[0].name = name;
  f.env.PUBLICATION_TRUST = JSON.stringify(trust);
  const data = projectV2(original, { ...proof, name });
  const { id } = await f.send("/submissions", "alice", { ...submission, disclosure: data });
  await f.send("/reports/" + id + "/approve", "moderator", {});
  assert.equal((await f.send("/reports/" + id)).proof.name, name);
});

test("only explicit consent and an active proof for the exact release can create a submission", async () => {
  const f = fixture();
  for (const actor of [null, "bob", "moderator"]) await f.send("/submissions", actor, submission, 403);
  await f.send("/submissions", randomBytes(32).toString("hex"), submission, 401);
  await f.send("/submissions", "alice", { ...submission, proof: "unknown" }, 403);
  for (const [index, value] of [
    [0, 1],
    [1, "Other"],
    [2, "2.0"],
    [7, 2],
    [8, "109"],
  ]) {
    await f.send("/submissions", "alice", { ...submission, disclosure: disclosure.with(index, value) }, 400);
  }
  const trust = JSON.parse(f.env.PUBLICATION_TRUST);
  trust.proofs[0].verifiedAt += day;
  f.env.PUBLICATION_TRUST = JSON.stringify(trust);
  await f.send("/submissions", "alice", submission, 403);
  assert.equal(f.stored(), "[]");
});

test("raw reports, nested extra fields, oversized input and implicit consent never reach storage", async () => {
  const f = fixture();
  const raw = { ...original, checks: original.checks.slice(0, 1) };
  for (const changes of [
    { consent: false },
    { consent: undefined },
    { consent: 1 },
    { report: raw },
    { publisher: "alice" },
    { disclosure: raw },
    { disclosure: disclosure.with(6, { ...disclosure[6], notes: "private" }) },
    { disclosure: [...disclosure, "private"] },
  ]) {
    await f.send("/submissions", "alice", { ...submission, ...changes }, 400);
  }
  await f.send("/submissions", "alice", { text: "x".repeat(4097) }, 413);
  assert.equal(f.stored(), "[]");
  await f.publish();
  assert.doesNotMatch(f.stored(), /acme|repository|excerpt|command|evidence|Authorization|Bearer/);
  assert.doesNotMatch(JSON.stringify(await f.history()), /disclosure|Demo|credentials/);
});

test("pending content is private and a publisher cannot approve their own submission", async () => {
  const f = fixture();
  const { id } = await f.send("/submissions", "alice", submission);
  const path = "/reports/" + id;
  assert.deepEqual(await f.send("/reports"), []);
  await f.send(path, null, undefined, 404);
  await f.send(path + "/approve", "alice", {}, 403);
  await f.send(path + "/feedback", null, { reason: "abuse" }, 404);
  await f.send("/moderation", "alice", undefined, 403);
  assert.equal((await f.send("/moderation", "moderator"))[0].pending.id, id);
  await f.send(path + "/approve", "moderator", {});
  await f.send(path + "/approve", "moderator", {}, 409);
  const view = await f.send(path);
  assert.equal(view.independentReview, "unknown");
  assert.deepEqual(view.proof, proof);
  assert.deepEqual(view.disclosure, disclosure);
  assert.deepEqual(await f.send("/reports"), [view]);
  assert.deepEqual(await f.send("/history", "bob"), []);
  await f.send("/history", null, undefined, 403);
});

test("revisions use a current predecessor, remain private until approval and invalidate old links", async () => {
  const f = fixture();
  const first = await f.publish();
  const correction = {
    ...submission,
    replaces: first,
    disclosure: disclosure.with(6, { ...disclosure[6], consent: 2 }),
  };
  await f.send("/submissions", "bob", correction, 403);
  await f.send("/submissions", "alice", submission, 409);
  const { id } = await f.send("/submissions", "alice", correction);
  await f.send("/submissions", "alice", correction, 409);
  assert.equal((await f.send("/reports"))[0].id, first);
  await f.send("/reports/" + id + "/approve", "moderator", {});
  await f.send("/reports/" + first, null, undefined, 404);
  await f.send("/submissions", "alice", correction, 409);
  const listed = await f.send("/reports");
  assert.equal(listed.length, 1);
  assert.equal(listed[0].replaces, first);
  assert.equal(listed[0].disclosure[6].consent, 2);
  assert.ok((await f.history()).some((e) => e.action === "superseded" && e.revision === first));
});

test("withdrawal removes the listing, content and pending correction together", async () => {
  const f = fixture();
  const first = await f.publish();
  const { id } = await f.send("/submissions", "alice", { ...submission, replaces: first });
  for (const actor of [null, "bob", "moderator"])
    await f.send("/reports/" + first + "/withdraw", actor, {}, 403);
  await f.send("/reports/" + first + "/withdraw", "alice", {});
  await f.send("/reports/" + id + "/approve", "moderator", {}, 404);
  await f.send("/reports/" + first, null, undefined, 404);
  assert.deepEqual(await f.send("/reports"), []);
  assert.doesNotMatch(f.stored(), /disclosure|Demo/);
  const replacement = await f.publish();
  assert.notEqual(first, replacement);
  await f.send("/reports/" + first, null, undefined, 404);
});

test("feedback is bounded per revision and case handling cannot change the report", async () => {
  const f = fixture();
  const path = "/reports/" + (await f.publish());
  await f.send(path + "/feedback", null, { reason: "correction", comment: "private" }, 400);
  for (const reason of ["correction", "abuse", "abuse"]) await f.send(path + "/feedback", null, { reason });
  const queue = await f.send("/moderation", "moderator");
  assert.deepEqual(queue[0].current.flags, ["correction", "abuse"]);
  assert.equal((await f.history()).filter((e) => e.action === "abuse").length, 1);
  assert.equal((await f.send(path)).flags, undefined);
  await f.send(path + "/dismiss", "moderator", {});
  assert.deepEqual(await f.send("/moderation", "moderator"), []);
  await f.send(path + "/feedback", null, { reason: "privacy" });
  assert.equal((await f.send("/moderation", "moderator")).length, 1);
  await f.send(path + "/remove", "bob", {}, 403);
  await f.send(path + "/remove", "moderator", {});
  assert.deepEqual(await f.send("/reports"), []);
  assert.doesNotMatch(f.stored(), /disclosure|Demo|private/);
});

test("proof expiry and revocation immediately hide published copies, with bounded audit retention", async () => {
  for (const revoke of [true, false]) {
    const f = fixture();
    const id = await f.publish();
    if (revoke)
      f.env.PUBLICATION_TRUST = JSON.stringify({ ...JSON.parse(f.env.PUBLICATION_TRUST), proofs: [] });
    else f.advance(30 * day);
    await f.send("/reports/" + id, null, undefined, 404);
    assert.deepEqual(await f.send("/reports"), []);
    assert.doesNotMatch(f.stored(), /disclosure|Demo/);
    await f.send("/submissions", "alice", submission, 403);
    assert.ok((await f.history()).some((e) => e.action === "proof-ended"));
    f.advance(90 * day);
    f.sweep();
    assert.equal(f.stored(), "[]");
  }
});

test("pending rejection, cancellation and timeout preserve the prior approved version", async () => {
  const f = fixture();
  const first = await f.publish();
  for (const action of ["reject", "withdraw", "timeout"]) {
    const { id } = await f.send("/submissions", "alice", { ...submission, replaces: first });
    if (action === "timeout") {
      f.advance(7 * day);
      f.sweep();
    } else await f.send("/reports/" + id + "/" + action, action === "reject" ? "moderator" : "alice", {});
    await f.send("/reports/" + id + "/approve", "moderator", {}, 404);
    assert.equal((await f.send("/reports"))[0].id, first);
  }
});

test("an audit write failure rolls back the content change", async () => {
  const f = fixture();
  const put = f.storage.kv.put;
  f.storage.kv.put = (key, value) => {
    if (key.startsWith("event:")) throw Error("unavailable");
    put(key, value);
  };
  await f.send("/submissions", "alice", submission, 503);
  assert.equal(f.stored(), "[]");
});

test("two simultaneous owner updates cannot create two pending heads", async () => {
  const f = fixture();
  const id = await f.publish();
  const input = { ...submission, replaces: id };
  const outcomes = await Promise.all(
    [0, 1].map(async () => {
      const reply = await f.send("/submissions", "alice", input, [200, 409]);
      return reply.state ?? reply.error;
    }),
  );
  assert.deepEqual(outcomes.sort(), ["pending", "unavailable"]);
  assert.equal((await f.history()).filter((e) => e.action === "consented-submission").length, 2);
});

test("approval for one build never grants another build, and removal is scoped to the release", async () => {
  const f = fixture();
  const trust = JSON.parse(f.env.PUBLICATION_TRUST);
  const second = { ...proof, id: "proof-b", version: "2.0", build: "201" };
  trust.proofs.push(second);
  f.env.PUBLICATION_TRUST = JSON.stringify(trust);
  const first = await f.publish();
  const secondInput = { ...submission, proof: second.id, disclosure: projectV2(original, second) };
  const { id } = await f.send("/submissions", "alice", secondInput);
  await f.send("/reports/" + id + "/approve", "moderator", {});
  assert.equal((await f.send("/reports")).length, 2);
  await f.send("/reports/" + first + "/withdraw", "alice", {});
  const listed = await f.send("/reports");
  assert.deepEqual(
    listed.map((r) => r.id),
    [id],
  );
  assert.equal(listed[0].proof.version, "2.0");
});

test("an invalid trust snapshot blocks access but retention still runs on schedule", async () => {
  const f = fixture();
  await f.publish();
  f.env.PUBLICATION_MODE = "disabled";
  delete f.env.PUBLICATION_TRUST;
  await f.send("/reports", null, undefined, 503);
  f.sweep();
  assert.match(f.stored(), /disclosure/);
  f.advance(30 * day);
  f.sweep();
  assert.doesNotMatch(f.stored(), /disclosure/);
  f.advance(90 * day);
  f.sweep();
  assert.equal(f.stored(), "[]");
});

test("replacing proof metadata under an existing ID cannot transfer old reports to the new proof", async () => {
  const f = fixture();
  const id = await f.publish();
  const trust = JSON.parse(f.env.PUBLICATION_TRUST);
  trust.proofs[0].artifactSha256 = "b".repeat(64);
  f.env.PUBLICATION_TRUST = JSON.stringify(trust);
  await f.send("/reports/" + id, null, undefined, 404);
  assert.deepEqual(await f.send("/reports"), []);
});

// Use the same anonymous snapshot as the Worker, including the registry sweep on every read.
async function browse(f, query = "", status = 200, links) {
  const registry = {
    async fetch(url) {
      assert.equal(url, "https://registry.test/reports");
      return Response.json(await f.send("/reports"));
    },
  };
  const page = await directory(registry, new URL("https://registry.test/directory" + query), links);
  assert.equal(page.status, status);
  assert.equal(page.headers.get("cache-control"), "no-store");
  assert.equal(page.headers.get("referrer-policy"), "no-referrer");
  assert.match(page.headers.get("content-security-policy"), /default-src 'none'/);
  return page.text();
}

async function extraRelease(f, changes, patch = {}) {
  const grant = { ...proof, id: "second", version: "2.0", ...changes };
  const trust = JSON.parse(f.env.PUBLICATION_TRUST);
  trust.proofs.push(grant);
  f.env.PUBLICATION_TRUST = JSON.stringify(trust);
  const data = projectV2(original, { ...grant, ...patch });
  const { id } = await f.send("/submissions", grant.publisher, {
    ...submission,
    proof: grant.id,
    disclosure: data,
  });
  await f.send("/reports/" + id + "/approve", "moderator", {});
  return id;
}

test("directory composes filters on app ID or name, exact version, platform and source review day", async () => {
  const f = fixture();
  const id = await f.publish();
  const next = await extraRelease(f, { platform: 2, name: "Arts & Crafts" });
  const found = await browse(f, "?app=TEST.APP&version=1.0&platform=Android&date=" + disclosure[3]);
  assert.ok(found.includes(id) && !found.includes(next));
  assert.match(await browse(f, "?app=cRaFt"), /Arts &amp; Crafts/);
  for (const filter of [
    "date=2001-01-01",
    "version=1",
    "platform=Web",
    "app=missing",
    "app=Demo&platform=iOS",
  ])
    assert.match(await browse(f, "?" + filter), /No matching releases/);
  assert.match(await browse(f, "?app=%22%3E%3Ctest%3E"), /&quot;&gt;&lt;test&gt;/);
  for (const query of ["?app=a&app=b", "?compare=x", "?release=x&app=b", "?url=private"])
    await browse(f, query, 400);
});

test("directory never serves pending, superseded, withdrawn or expired data", async () => {
  const f = fixture();
  const { id } = await f.send("/submissions", "alice", submission);
  assert.match(await browse(f), /No releases have been published/);
  await browse(f, "?release=" + id, 404);
  await f.send("/reports/" + id + "/approve", "moderator", {});
  const { id: replacement } = await f.send("/submissions", "alice", { ...submission, replaces: id });
  assert.ok(!(await browse(f)).includes(replacement));
  await f.send("/reports/" + replacement + "/approve", "moderator", {});
  await browse(f, "?release=" + id, 404);
  const peer = await extraRelease(f, {});
  const pair = "?release=" + peer + "&compare=" + replacement;
  await browse(f, pair);
  await f.send("/reports/" + replacement + "/withdraw", "alice", {});
  assert.doesNotMatch(await browse(f, pair, 404), /Demo/);
  assert.ok(!(await browse(f, "?release=" + peer)).includes(replacement));
  f.advance(31 * day);
  await browse(f, "?release=" + peer, 404);
  assert.match(await browse(f), /No releases have been published/);
});

test("comparison requires distinct releases from the same app, publisher and platform", async () => {
  for (const changes of [{ app: "other.app" }, { app: "different.app", publisher: "bob" }, { platform: 2 }]) {
    const f = fixture();
    const id = await f.publish();
    const other = await extraRelease(f, changes);
    const query = "?release=" + id;
    assert.doesNotMatch(await browse(f, query), /name="compare"/);
    await browse(f, query + "&compare=" + other, 404);
    await browse(f, query + "&compare=" + id, 404);
  }
});

test("evidence tables retain unknowns, zero counts, discrepancies and all source topics", async () => {
  const f = fixture();
  const first = await f.publish();
  const second = await extraRelease(
    f,
    {},
    {
      answers: { marketing: 1 },
      run: { date: disclosure[3], transfer: 3, sessions: 30, crashed: 0, unresponsive: null },
    },
  );
  const html = await browse(f, "?release=" + first + "&compare=" + second);
  assert.equal(html.match(/<h2>Source checks ·/g).length, 5);
  assert.match(html, /excludes marketing/);
  assert.match(html, /Sessions with a crash<small class="change">Changed.*Unknown.*0 of 30/);
  assert.match(
    html,
    /Sessions with a freeze<\/th><td class="unknown">Unknown<\/td><td class="unknown">Unknown/,
  );
  assert.match(html, /Marketing data<small class="change">Changed/);
  assert.match(html, /href="#difference-0"/);
  assert.doesNotMatch(html, /credentials|evidence":|moderation|replaces/);
});

test("only operator-supplied commit links for this exact revision appear, without elevating trust", async () => {
  const f = fixture();
  const id = await f.publish();
  const query = "?release=" + id;
  const url = "https://github.com/example/reproduction.v2/commit/" + "a".repeat(40);
  const html = await browse(f, query, 200, { [id]: url });
  assert.ok(html.includes(url));
  assert.match(html, /Independent review · Unknown/);
  for (const links of [
    { other: url },
    { [id]: url.replace("reproduction.v2", ".") },
    { [id]: url.replace("reproduction.v2", "..") },
    { [id]: url + "?extra" },
    { [id]: "https://other.example/" },
    { [id]: 42 },
  ])
    assert.match(await browse(f, query, 200, links), /No reproduction linked/);
});

test("directory failures never look like an empty or cached directory", async () => {
  for (const fetch of [
    () => new Response(null, { status: 503 }),
    () => Promise.reject(new Error("offline")),
  ]) {
    const response = await directory({ fetch }, new URL("https://registry.test/directory"));
    assert.equal(response.status, 503);
    assert.match(await response.text(), /Directory unavailable/);
  }
});
