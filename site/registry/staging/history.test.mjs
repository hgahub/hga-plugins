import assert from "node:assert/strict";
import { test } from "node:test";
import { mkdtempSync, readFileSync, rmSync, statSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { checkLegacyInventory, checkPrevious, savePending } from "./history.mjs";

function journal(t) {
  const root = mkdtempSync(join(tmpdir(), "hga-history-"));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  return join(root, "history.json");
}

const empty = { populated: false, alarm: null };
const names = ["a".repeat(64), "b".repeat(64)];

test("a failed check preserves every pending object until all are confirmed empty", async (t) => {
  const file = journal(t);
  savePending(file, names);
  assert.equal(statSync(file).mode & 0o077, 0);
  for (const result of [
    [empty, { populated: true, alarm: null }],
    [{ populated: false, alarm: 1 }, empty],
    [empty],
    [empty, {}],
  ]) {
    await assert.rejects(
      checkPrevious(file, assert.fail, async () => result),
      /cleanup not confirmed/,
    );
    assert.deepEqual(JSON.parse(readFileSync(file)), names);
  }
  await assert.rejects(
    checkPrevious(file, assert.fail, async () => {
      throw Error("offline");
    }),
    /offline/,
  );
  await checkPrevious(file, assert.fail, async (ids) => {
    assert.deepEqual(ids, names);
    return [empty, empty];
  });
  assert.deepEqual(JSON.parse(readFileSync(file)), []);
  await checkPrevious(file, assert.fail, assert.fail);
});

test("one interrupted deployment is tracked and invalid history cannot bypass inspection", async (t) => {
  const file = journal(t);
  savePending(file, [names[0]]);
  await checkPrevious(file, assert.fail, async (ids) => {
    assert.deepEqual(ids, [names[0]]);
    return [empty];
  });
  for (const invalid of [[names[0], names[0]], ["invalid"], null]) {
    savePending(file, invalid);
    await assert.rejects(checkPrevious(file, assert.fail, assert.fail), /Invalid staging history/);
  }
});

test("first use checks older objects across pages and ignores other Workers", async (t) => {
  const file = journal(t);
  const ns = { script: "stage", class: "StagingRegistry", id: "c".repeat(32), use_sqlite: true };
  let stored = true;
  const bootstrap = () =>
    checkLegacyInventory(async (path) => {
      if (path.includes("per_page="))
        return { result: [{ script: "pilot" }, ns], result_info: { total_count: 2 } };
      assert.ok(path.includes(ns.id));
      if (path.endsWith("cursor=next")) return { result: [{ hasStoredData: stored }] };
      return { result: [{ hasStoredData: false }], result_info: { cursor: "next" } };
    }, "stage");
  await assert.rejects(checkPrevious(file, bootstrap, assert.fail), /Previous staging data/);
  assert.throws(() => readFileSync(file), { code: "ENOENT" });
  stored = false;
  await checkPrevious(file, bootstrap, assert.fail);
  assert.deepEqual(JSON.parse(readFileSync(file)), []);
});
