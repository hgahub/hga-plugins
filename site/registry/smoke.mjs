// Run a Wrangler dry-run bundle inside a temporary Miniflare installation (see README).
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { readFileSync } from "node:fs";
import { randomBytes, createHash } from "node:crypto";
import assert from "node:assert/strict";
import { projectV2 } from "../public/disclosure.mjs";
const bundle = resolve(process.argv[2]);
const { Miniflare } = createRequire(bundle)("miniflare");
const script = readFileSync(bundle, "utf8");
const config = JSON.parse(readFileSync(new URL("./wrangler.jsonc", import.meta.url), "utf8"));
assert.equal(config.name, "hga-disclosure-registry-prototype");
assert.equal(config.vars.PUBLICATION_MODE, "disabled");
const [binding] = config.durable_objects.bindings;
assert.ok(config.migrations.some((m) => m.new_sqlite_classes?.includes(binding.class_name)));
const tokens = {},
  credentials = {};
for (const name of ["moderator", "alice", "bob"]) {
  tokens[name] = randomBytes(32).toString("hex");
  credentials[name] = createHash("sha256").update(tokens[name]).digest("hex");
}
const now = Date.now();
const proof = {
  id: "p1",
  app: "demo.app",
  publisher: "alice",
  name: "Pocket Notes",
  version: "1",
  platform: 1,
  build: "109",
  artifactSha256: "a".repeat(64),
  verifiedAt: now - 60000,
  expiresAt: now + 86400000,
};
const second = { ...proof, id: "p2", version: "2", build: "220", artifactSha256: "b".repeat(64) };
const grant = JSON.stringify({ credentials, proofs: [proof, second] });
const data = projectV2(
  JSON.parse(readFileSync("plugins/hga/skills/app-review/assets/example-report.json")),
  proof,
);
const opts = {
  host: "127.0.0.1",
  script,
  modules: true,
  compatibilityDate: config.compatibility_date,
  durableObjects: { [binding.name]: { className: binding.class_name, useSQLite: true } },
  bindings: { ...config.vars, PUBLICATION_TRUST: grant },
};
const mf = new Miniflare(opts);
async function call(path, actor, body, expected = 200) {
  const req = await mf.dispatchFetch("https://registry.test" + path, {
    method: body ? "POST" : "GET",
    headers: {
      "Content-Type": "application/json",
      ...(actor ? { Authorization: "Bearer " + tokens[actor] } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const msg = await req.text();

  assert.equal(req.status, expected, msg.slice(0, 240));
  return msg ? JSON.parse(msg) : null;
}
async function directory(query = "", status = 200) {
  const response = await mf.dispatchFetch("https://registry.test/directory" + query);
  assert.equal(response.status, status);
  assert.equal(response.headers.get("cache-control"), "no-store");
  return response.text();
}
try {
  await directory("", 503);
  const submission = { proof: "p1", consent: true, replaces: null, disclosure: data };
  await call("/submissions", "alice", submission, 503);
  const enabled = { ...opts.bindings, PUBLICATION_MODE: "maintainer-reviewed-v1" };
  await mf.setOptions({ ...opts, bindings: enabled });
  await call("/submissions", "alice", submission, 503);
  await mf.setOptions({ ...opts, bindings: { ...enabled, PUBLICATION_INTAKE: "approved-v1" } });
  await call("/submissions", "bob", submission, 403);
  const { id } = await call("/submissions", "alice", submission);
  const path = "/reports/" + id;
  await call(path, null, null, 404);
  assert.match(await directory(), /No releases have been published/);
  await directory("?release=" + id, 404);
  await call(path + "/approve", "moderator", {});
  assert.equal((await call("/reports")).length, 1);
  assert.deepEqual((await call(path)).disclosure, data);
  assert.match(await directory("?app=pocket&platform=Android"), /Pocket Notes/);
  await call(path + "/feedback", null, { reason: "correction" });
  assert.equal((await call("/moderation", "moderator"))[0].current.flags[0], "correction");
  await call(path + "/withdraw", "bob", {}, 403);
  await call(path + "/withdraw", "alice", {});
  await call(path, null, null, 404);
  assert.deepEqual(await call("/reports"), []);
  const actions = (await call("/history", "moderator")).map((e) => e.action);
  assert.deepEqual(actions.sort(), ["approve", "consented-submission", "correction", "withdraw"]);
  const next = await call("/submissions", "alice", submission);
  await call("/reports/" + next.id + "/approve", "moderator", {});
  const updated = structuredClone(data);
  updated[2] = second.version;
  updated[8] = second.build;
  updated[5] = "+" + updated[5].slice(1);
  updated[6].marketing = 1;
  updated[6].export = 1;
  updated[10] = { date: data[3], transfer: 1, sessions: 50, crashed: 0, unresponsive: null };
  const other = await call("/submissions", "alice", { ...submission, proof: second.id, disclosure: updated });
  const comparison = "?release=" + next.id + "&compare=" + other.id;
  await directory(comparison, 404);
  await call("/reports/" + other.id + "/approve", "moderator", {});
  assert.match(await directory(comparison), /Changed/);
  if (process.env.HGA_SITE_BROWSER === "1") {
    const { chromium } = createRequire(bundle)("playwright-core");
    const { checkDirectory } = await import("./browser.mjs");
    await checkDirectory(chromium, new URL("/directory", await mf.ready).href);
  }
  if (process.env.HGA_SITE_PREVIEW === "1" && process.stdin.isTTY) {
    const { createInterface } = await import("node:readline/promises");
    const prompt = createInterface({ input: process.stdin, output: process.stdout });
    try {
      console.log("Synthetic local directory", new URL("/directory", await mf.ready).href);
      await prompt.question("Press Enter to test withdrawal and close the preview. ");
    } finally {
      prompt.close();
    }
  }
  const pending = await call("/submissions", "alice", { ...submission, replaces: next.id });
  await mf.setOptions({ ...opts, bindings: enabled });
  await call("/reports/" + pending.id + "/approve", "moderator", {}, 503);
  await call("/reports/" + pending.id + "/reject", "moderator", {});
  await call("/reports/" + other.id + "/withdraw", "alice", {});
  await directory(comparison, 404);
  assert.doesNotMatch(await directory(), /Build 220/);
  await mf.setOptions({
    ...opts,
    bindings: {
      PUBLICATION_MODE: "maintainer-reviewed-v1",
      PUBLICATION_TRUST: JSON.stringify({ credentials, proofs: [] }),
    },
  });
  await (await mf.getWorker()).scheduled();
  await call("/reports/" + next.id, null, null, 404);
  assert.deepEqual(await call("/reports"), []);
  const events = await call("/history", "moderator");
  assert.ok(events.some((e) => e.revision === next.id && e.action === "proof-ended"));
  console.log("Cloudflare local registry checks passed");
} finally {
  await mf.dispose();
}
