import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { setTimeout as wait } from "node:timers/promises";
import { projectV2 } from "../../public/disclosure.mjs";

export async function check(send, session, snapshot) {
  async function call(path, status, actor, body, filters, key = session.stage) {
    const headers = { "Content-Type": "application/json" };
    if (key) headers["X-HGA-Stage"] = key;
    if (actor) headers.Authorization = "Bearer " + session[actor];
    if (filters) headers["X-HGA-Filters"] = filters;
    const response = await send(path, {
      method: body ? "POST" : "GET",
      headers,
      redirect: "error",
      body: body && JSON.stringify(body),
    });
    assert.equal(response.status, status, path + " returned " + response.status);
    assert.equal(response.headers.get("Cache-Control"), "no-store");
    return response;
  }
  const [proof, second] = session.config.trust.proofs;
  const report = JSON.parse(readFileSync("plugins/hga/skills/app-review/assets/example-report.json"));
  const submission = (p) => ({
    proof: p.id,
    consent: true,
    replaces: null,
    disclosure: projectV2(report, p === second ? { ...p, answers: { marketing: 1 } } : p),
  });
  await call("/directory", 403, null, null, null, "");
  await call("/reports", 403, null, null, null, "0".repeat(64));
  await call("/submissions", 403, "alice", submission(proof), null, "");
  await call("/directory?app=test", 400);
  await call("/submissions", 403, "moderator", submission(proof));
  await call("/submissions", 400, "alice", { ...submission(proof), consent: false });
  await call("/submissions", 403, "alice", { ...submission(proof), proof: "unknown" });
  async function publish(p) {
    const { id } = await (await call("/submissions", 200, "alice", submission(p))).json();
    await call("/reports/" + id, 404);
    await call("/reports/" + id + "/approve", 200, "moderator", {});
    return id;
  }
  const first = await publish(proof);
  const other = await publish(second);
  const compare = "release=" + first + "&compare=" + other;
  const listing = async (filters) => (await call("/directory", 200, null, {}, filters)).text();
  assert.ok((await listing("app=pocket")).includes("Pocket Notes"));
  assert.ok(!(await listing("app=absent")).includes("Pocket Notes"));
  assert.ok((await listing(compare)).includes("Changed"));
  if (snapshot) await snapshot(first);
  await call("/reports/" + first + "/withdraw", 403, "alice", {}, null, "");
  await call("/reports/" + first, 403, null, null, null, "");
  await call("/reports/" + first + "/withdraw", 200, "alice", {});
  await call("/reports/" + first, 404);
  await call("/directory", 404, null, {}, compare);
  await call("/reports/" + other, 200);
  await wait(Math.max(0, second.expiresAt - Date.now() + 1200));
  await call("/reports/" + other, 404);
  assert.deepEqual(await (await call("/reports", 200)).json(), []);
  console.log("Staging access, proof, consent, moderation, search, comparison, withdrawal and expiry passed");
}

// Run after switching to a fresh session. The old ID must stay hidden even
// after another release of the same app is approved.
export async function verifyRecovery(send, previous, current, withdrawn) {
  async function get(path, key, status) {
    const response = await send(path, { headers: { "X-HGA-Stage": key } });
    assert.equal(response.status, status);
    assert.equal(response.headers.get("cache-control"), "no-store");
    return response;
  }
  await get("/reports", previous.stage, 403);
  const old = "/reports/" + withdrawn;
  await get(old, current.stage, 404);
  assert.deepEqual(await (await get("/reports", current.stage, 200)).json(), []);
  assert.ok(
    (await (await get("/directory", current.stage, 200)).text()).includes("No releases have been published"),
  );
  const [proof] = current.config.trust.proofs;
  const report = JSON.parse(readFileSync("plugins/hga/skills/app-review/assets/example-report.json"));
  const post = (path, actor, body) =>
    send(path, {
      method: "POST",
      headers: {
        "X-HGA-Stage": current.stage,
        Authorization: "Bearer " + actor,
        "Content-Type": "application/json",
      },
      body: JSON.stringify(body),
    });
  const body = { proof: proof.id, consent: true, disclosure: projectV2(report, proof), replaces: null };
  assert.equal((await post("/submissions", previous.alice, body)).status, 401);
  const pending = await post("/submissions", current.alice, body);
  assert.equal(pending.status, 200);
  const { id } = await pending.json();
  assert.notEqual(id, withdrawn);
  const path = "/reports/" + id;
  await get(path, current.stage, 404);
  assert.equal((await post(path + "/approve", current.moderator, {})).status, 200);
  await get(path, current.stage, 200);
  await get(old, current.stage, 404);
  assert.equal((await post(path + "/withdraw", current.alice, {})).status, 200);
  await get(path, current.stage, 404);
  console.log("Recovery passed: obsolete credentials denied, withdrawn ID absent, fresh moderation verified");
}

export async function verifyProbe(send, probe, first, next) {
  assert.deepEqual(probe.config.inspect, [first.config.digest, next.config.digest]);
  const request = (path, key, method = "GET") =>
    send(path, { method, headers: key ? { "X-HGA-Stage": key } : {} });
  for (const key of [null, first.stage, next.stage])
    assert.equal((await request("/storage-status", key)).status, 403);
  assert.equal((await request("/reports", probe.stage)).status, 403);
  assert.equal((await request("/submissions", probe.stage, "POST")).status, 403);
  return readProbe(send, probe);
}

export async function readProbe(send, probe) {
  const response = await send("/storage-status", { headers: { "X-HGA-Stage": probe.stage } });
  assert.equal(response.status, 200);
  assert.equal(response.headers.get("cache-control"), "no-store");
  const items = await response.json();
  assert.ok(Array.isArray(items));
  assert.equal(items.length, probe.config.inspect.length);
  for (const item of items) assert.deepEqual(Object.keys(item).sort(), ["alarm", "populated"]);
  return items;
}
