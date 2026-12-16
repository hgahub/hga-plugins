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
  const [proof, second, independent] = session.config.trust.proofs;
  const report = JSON.parse(readFileSync("plugins/hga/skills/app-review/assets/example-report.json"));
  const submission = (p, marketing = 0, replaces = null) => ({
    proof: p.id,
    consent: true,
    replaces,
    disclosure: projectV2(report, { ...p, answers: { marketing } }),
  });
  const read = async (path, actor) => (await call(path, 200, actor)).json();
  const listing = async (filters) => (await call("/directory", 200, null, {}, filters)).text();
  const revise = async (actor, body) => {
    const { id, state } = await (await call("/submissions", 200, actor, body)).json();
    assert.equal(state, "pending");
    await call("/reports/" + id, 404);
    await call("/directory", 404, null, {}, "release=" + id);
    return id;
  };
  const act = (id, action, actor, status = 200) =>
    call("/reports/" + id + "/" + action, status, actor, {});
  const original = submission(proof);
  await call("/directory", 403, null, null, null, "");
  await call("/reports", 403, null, null, null, "0".repeat(64));
  await call("/submissions", 403, "alice", original, null, "");
  await call("/directory?app=test", 400);
  for (const actor of [null, "moderator", "bob"]) await call("/submissions", 403, actor, original);
  for (const consent of [false, undefined, "true"]) {
    await call("/submissions", 400, "alice", { ...original, consent });
  }
  await call("/submissions", 400, "alice", { ...original, extra: "private" });
  await call("/submissions", 403, "alice", { ...original, proof: "unknown" });
  await call("/submissions", 400, "alice", { ...original, proof: second.id });
  await call("/moderation", 403, "alice");
  await call("/history", 403);

  const first = await revise("alice", original);
  await act(first, "approve", "alice", 403);
  await act(first, "reject", "bob", 403);
  await act(first, "approve", "moderator");
  const timer = await revise("bob", submission(independent));
  await act(timer, "approve", "moderator");
  await act(timer, "withdraw", "alice", 403);
  await call("/reports/" + first + "/feedback", 200, null, { reason: "correction" });
  const correction = submission(proof, 2, first);
  await call("/submissions", 400, "alice", { ...correction, consent: false });
  const rejected = await revise("alice", correction);
  const queue = await read("/moderation", "moderator");
  assert.equal(queue.length, 1);
  assert.equal(queue[0].pending.id, rejected);
  assert.ok(queue[0].current.flags.includes("correction"));
  await act(rejected, "reject", "moderator");
  await act(rejected, "approve", "moderator", 404);
  const current = await revise("alice", correction);
  await call("/submissions", 409, "alice", correction);
  assert.equal((await read("/reports/" + first)).disclosure[6].marketing, 0);
  await act(current, "approve", "moderator");
  await call("/reports/" + first, 404);
  await call("/directory", 404, null, {}, "release=" + first);
  await call("/submissions", 409, "alice", correction);
  const approved = await read("/reports/" + current);
  assert.equal(approved.replaces, first);
  assert.equal(approved.disclosure[6].marketing, 2);
  assert.equal(approved.independentReview, "unknown");

  const pending = await revise("alice", submission(proof, 1, current));
  const other = await revise("alice", submission(second, 1));
  await act(other, "approve", "moderator");
  const compare = "release=" + current + "&compare=" + other;
  assert.ok((await listing("app=pocket")).includes("Pocket Notes"));
  assert.ok(!(await listing("app=absent")).includes("Pocket Notes"));
  assert.ok((await listing(compare)).includes("Changed"));
  if (snapshot) await snapshot(current);
  await call("/reports/" + current + "/withdraw", 403, "alice", {}, null, "");
  await call("/reports/" + current, 403, null, null, null, "");
  await act(current, "withdraw", "bob", 403);
  await act(current, "withdraw", "alice");
  await call("/reports/" + current, 404);
  await call("/directory", 404, null, {}, compare);
  assert.ok(!(await listing("app=pocket&version=1")).includes("Pocket Notes"));
  await act(pending, "approve", "moderator", 404);
  assert.equal((await read("/moderation", "moderator")).length, 0);
  const visible = await read("/reports");
  assert.deepEqual(visible.map((r) => r.id).sort(), [timer, other].sort());
  const history = await read("/history", "alice");
  assert.ok(history.every((e) => e.publisher === "alice" && !("disclosure" in e)));
  for (const [revision, action] of [[first, "superseded"], [pending, "cancelled"], [current, "withdraw"]]) {
    assert.ok(history.some((e) => e.revision === revision && e.action === action));
  }
  const bob = await read("/history", "bob");
  assert.equal(bob.length, 2);
  assert.ok(bob.every((e) => e.revision === timer));
  await act(timer, "withdraw", "bob");
  await call("/reports/" + other, 200);
  await wait(Math.max(0, second.expiresAt - Date.now() + 1200));
  await call("/reports/" + other, 404);
  await call("/submissions", 403, "alice", submission(second));
  assert.equal((await read("/reports")).length, 0);
  assert.ok((await listing("app=pocket")).includes("No releases have been published"));
  console.log("Staging passed for two publishers, consent, correction, moderation, withdrawal and expiry");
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
