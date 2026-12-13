import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { cpSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { session } from "./session.mjs";
import { checkPrevious, savePending } from "./history.mjs";
import { check, verifyRecovery, verifyProbe, readProbe } from "./check.mjs";

const scriptPath = resolve(process.argv[2]);
const { Miniflare } = createRequire(scriptPath)("miniflare");
const config = JSON.parse(readFileSync(new URL("./wrangler.jsonc", import.meta.url)));
assert.equal(config.name, "hga-registry-staging");
assert.equal(config.preview_urls, false);
assert.equal(config.observability.enabled, false);
assert.equal(config.logpush, false);
const [binding] = config.durable_objects.bindings;
assert.deepEqual(binding, { name: "STAGE", class_name: "StagingRegistry" });
const root = mkdtempSync(resolve(scriptPath, "../state-"));
const active = root + "/active";
const backup = root + "/backup";
const opts = {
  host: "127.0.0.1",
  durableObjectsPersist: active,
  script: readFileSync(scriptPath, "utf8"),
  modules: true,
  compatibilityDate: config.compatibility_date,
  durableObjects: { STAGE: { className: binding.class_name, useSQLite: true } },
};
let mf = new Miniflare(opts);
const send = (path, init) => mf.dispatchFetch("https://stage.test" + path, init);
const activate = (config) => mf.setOptions({ ...opts, bindings: { STAGE_SESSION: JSON.stringify(config) } });
const read = (s) => send("/reports", { headers: { "X-HGA-Stage": s.stage } });
try {
  const s = session(60000, 12000);
  assert.equal((await read(s)).status, 403);
  await activate({ ...s.config, end: s.config.start + 86400001 });
  assert.equal((await read(s)).status, 403);
  await activate({});
  assert.equal((await read(s)).status, 403);
  await activate(s.config);
  let withdrawn;
  const restart = (path, config) =>
    new Miniflare({
      ...opts,
      durableObjectsPersist: path,
      bindings: { STAGE_SESSION: JSON.stringify(config) },
    });
  await check(send, s, async (id) => {
    withdrawn = id;
    await mf.dispose();
    cpSync(active, backup, { recursive: true });
    mf = restart(active, s.config);
  });
  await activate({ ...s.config, end: Date.now() - 1 });
  assert.equal((await read(s)).status, 403);
  const recovery = session();
  await mf.dispose();
  // Verify the fixture offline. The backup really predates the withdrawal.
  mf = restart(backup, s.config);
  assert.ok((await (await read(s)).json()).some((item) => item.id === withdrawn));
  await mf.dispose();
  mf = restart(backup, recovery.config);
  await verifyRecovery(send, s, recovery, withdrawn);
  const probe = session();
  delete probe.config.trust;
  probe.config.inspect = [s.config.digest, recovery.config.digest];
  await mf.dispose();
  mf = restart(backup, probe.config);
  assert.deepEqual(await verifyProbe(send, probe, s, recovery), [
    { populated: true, alarm: s.config.end },
    { populated: true, alarm: recovery.config.end },
  ]);
  const history = root + "/history.json";
  savePending(history, [s.config.digest]);
  probe.config.inspect = [s.config.digest];
  await mf.dispose();
  mf = restart(backup, probe.config);
  await assert.rejects(
    checkPrevious(history, assert.fail, async (names) => {
      assert.deepEqual(names, probe.config.inspect);
      return readProbe(send, probe);
    }),
    /cleanup not confirmed/,
  );
  console.log("Isolated pre-withdrawal backup and rejected obsolete credentials");
} finally {
  await mf.dispose();
  rmSync(root, { recursive: true, force: true });
}
