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
