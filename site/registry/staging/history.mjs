// The single operator keeps this across checkouts, token rotation and failed deployments.
// Only the names used by STAGE.getByName belong here. Never persist a session or its keys.
import { readFileSync, writeFileSync, renameSync } from "node:fs";
import { randomUUID } from "node:crypto";

export function savePending(file, names) {
  const temp = file + "." + randomUUID();
  writeFileSync(temp, JSON.stringify(names), { mode: 0o600, flag: "wx", flush: true });
  renameSync(temp, file);
}

export async function checkPrevious(file, bootstrap, inspect) {
  let names;
  try {
    names = JSON.parse(readFileSync(file, "utf8"));
  } catch (error) {
    if (error.code !== "ENOENT") throw error;
    await bootstrap();
    savePending(file, []);
    return;
  }
  if (
    !Array.isArray(names) ||
    names.length > 2 ||
    new Set(names).size !== names.length ||
    names.some((n) => typeof n !== "string" || !/^[a-f0-9]{64}$/.test(n))
  )
    throw Error("Invalid staging history. Reconcile previous sessions before proceeding.");
  if (!names.length) return;
  const items = await inspect(names);
  if (
    !Array.isArray(items) ||
    items.length !== names.length ||
    !items.every((item) => item?.populated === false && item.alarm === null)
  )
    throw Error("Previous staging cleanup not confirmed. Wait for expiry or investigate the alarm.");
  savePending(file, []);
}

// Sessions predating the journal have no saved names. On first use, refuse
// existing data or an inconclusive inventory. A delayed listing can require a retry.
export async function checkLegacyInventory(page, worker) {
  const { result, result_info } = await page("durable_objects/namespaces?per_page=1000");
  if (!Array.isArray(result) || result_info?.total_count !== result.length)
    throw Error("Incomplete staging namespace inventory");
  const namespaces = result.filter((n) => n.script === worker);
  if (!namespaces.length) return;
  const [ns] = namespaces;
  if (
    namespaces.length !== 1 ||
    ns.class !== "StagingRegistry" ||
    !ns.use_sqlite ||
    !/^[a-f0-9]{32}$/.test(ns.id)
  )
    throw Error("Unexpected staging namespace");
  let cursor = "";
  for (;;) {
    const path = "durable_objects/namespaces/" + ns.id + "/objects?limit=100";
    const batch = await page(path + (cursor ? "&cursor=" + encodeURIComponent(cursor) : ""));
    if (!Array.isArray(batch.result) || batch.result.some((o) => o.hasStoredData !== false))
      throw Error("Previous staging data may remain. Verify cleanup before initializing history.");
    if (!batch.result.length) return;
    const next = batch.result_info?.cursor;
    if (!next && batch.result.length < 100) return;
    if (!next || next === cursor) throw Error("Incomplete staging object inventory");
    cursor = next;
  }
}
