// Explicit operator command. Never imported by CI or the public pilot.
import { execFileSync } from "node:child_process";
import { readFileSync, lstatSync, mkdtempSync, writeFileSync, rmSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { setTimeout as wait } from "node:timers/promises";
import { session } from "./session.mjs";
import { check, verifyRecovery } from "./check.mjs";

const name = "hga-registry-staging";
const domain = "hga-posta";
const action = process.argv[2];
const account = process.env.HGA_STAGE_ACCOUNT ?? "";
const config = fileURLToPath(new URL("./wrangler.jsonc", import.meta.url));
const target = JSON.parse(readFileSync(config));
const binding = target.durable_objects?.bindings;
const fields = [
  "name",
  "main",
  "compatibility_date",
  "workers_dev",
  "preview_urls",
  "logpush",
  "observability",
  "durable_objects",
  "migrations",
];
if (
  process.argv.length !== 3 ||
  !["test", "recover", "lock"].includes(action) ||
  !/^[a-f0-9]{32}$/.test(account) ||
  target.name !== name ||
  target.main !== "worker.mjs" ||
  target.workers_dev !== true ||
  target.preview_urls !== false ||
  target.logpush !== false ||
  target.observability?.enabled !== false ||
  Object.keys(target).some((k) => !fields.includes(k)) ||
  JSON.stringify(target.migrations) !==
    JSON.stringify([{ tag: "stage-v1", new_sqlite_classes: ["StagingRegistry"] }]) ||
  JSON.stringify(binding) !== JSON.stringify([{ name: "STAGE", class_name: "StagingRegistry" }])
)
  throw Error("Refusing unapproved staging target");

const file = join(homedir(), ".hga/staging-token");
const info = lstatSync(file);
if (!info.isFile() || info.uid !== process.getuid() || info.mode & 0o077)
  throw Error("Check token ownership and permissions");
const token = readFileSync(file, "utf8").trim();
if (!token || /\s/.test(token)) throw Error("Invalid staging token file");
async function page(path) {
  const response = await fetch(
    "https://api.cloudflare.com/client/v4/accounts/" + account + "/workers/" + path,
    { headers: { Authorization: "Bearer " + token }, redirect: "error", signal: AbortSignal.timeout(15000) },
  );
  if (!response.ok) throw Error("Cloudflare readback failed: " + response.status);
  return response.json();
}
async function api(path) {
  return (await page(path)).result;
}
if ((await api("subdomain")).subdomain !== domain) throw Error("Unexpected workers.dev account");
const binary = execFileSync("wrangler", ["--version"], { encoding: "utf8" }).trim();
if (binary !== "4.169.1") throw Error("Use Wrangler 4.169.1");
const tmp = mkdtempSync(join(tmpdir(), "hga-stage-"));
const url = "https://" + name + "." + domain + ".workers.dev";
const send = (path, init) =>
  fetch(url + path, { ...init, redirect: "error", signal: AbortSignal.timeout(15000) });

function deploy(settings) {
  const secrets = join(tmp, "secrets.json");
  writeFileSync(secrets, JSON.stringify({ STAGE_SESSION: JSON.stringify(settings) }), { mode: 0o600 });
  const env = {
    PATH: process.env.PATH,
    HOME: tmp,
    CI: "true",
    WRANGLER_SEND_METRICS: "false",
    CLOUDFLARE_LOAD_DEV_VARS_FROM_DOT_ENV: "false",
    CLOUDFLARE_ACCOUNT_ID: account,
    CLOUDFLARE_API_TOKEN: token,
    WRANGLER_LOG_PATH: join(tmp, "logs"),
  };
  try {
    execFileSync("wrangler", ["deploy", "--config", config, "--secrets-file", secrets, "--no-autoconfig"], {
      cwd: tmp,
      env,
      stdio: "ignore",
      timeout: 120000,
    });
  } catch {
    throw Error("Staging deploy failed. Verify target, token scope and Wrangler version.");
  }
}

async function confirm(key, expected) {
  for (let i = 0; i < 15; i++) {
    const response = await send("/reports", { headers: { "X-HGA-Stage": key } }).catch(() => null);
    if (response?.status === expected && response.headers.get("cache-control") === "no-store") return;
    await wait(2000);
  }
  throw Error("Staging access readback failed");
}

async function objects() {
  const namespaces = await api("durable_objects/namespaces?per_page=100");
  const ns = namespaces.find((n) => n.script === name && n.class === "StagingRegistry" && n.use_sqlite);
  if (!ns) throw Error("Missing staging SQLite namespace");
  const items = [];
  let cursor = "";
  do {
    const path = "durable_objects/namespaces/" + ns.id + "/objects?limit=100";
    const { result, result_info } = await page(
      path + (cursor ? "&cursor=" + encodeURIComponent(cursor) : ""),
    );
    items.push(...result);
    if (result.length < 100) break;
    const next = result_info?.cursor;
    if (!next || next === cursor) throw Error("Incomplete staging object inventory");
    cursor = next;
  } while (cursor);
  return items;
}

async function storedAfter(before) {
  for (let i = 0; i < 10; i++) {
    const added = (await objects()).filter((o) => o.hasStoredData === true && !before.has(o.id));
    if (added.length === 1) return added[0].id;
    if (added.length > 1) throw Error("Concurrent staging sessions");
    await wait(2000);
  }
  throw Error("No newly populated staging object observed");
}

let active;
async function start(s) {
  active = s;
  deploy(s.config);
  const route = await api("scripts/" + name + "/subdomain");
  if (!route.enabled || route.previews_enabled !== false) throw Error("Unexpected staging routing");
  await confirm(s.stage, 200);
}

async function lock() {
  deploy({});
  await confirm(active?.stage ?? session().stage, 403);
  active = undefined;
  console.log("Staging locked");
}

async function recover() {
  const initial = await objects();
  if (initial.some((o) => o.hasStoredData !== false)) throw Error("Prior staging data still present");
  const before = new Set(initial.map((o) => o.id));
  const first = session(210000, 90000);
  await start(first);
  let withdrawn, original;
  await check(send, first, async (id) => {
    withdrawn = id;
    original = await storedAfter(before);
    before.add(original);
    console.log("Original object contains stored data");
  });
  await lock();
  const next = session(120000);
  await start(next);
  await verifyRecovery(send, first, next, withdrawn);
  const replacement = await storedAfter(before);
  console.log("Replacement object contains stored data");
  await lock();
  const deadline = Math.max(first.config.end, next.config.end);
  await wait(Math.max(0, deadline - Date.now()));
  for (let i = 0; i < 24; i++) {
    const list = await objects();
    if ([original, replacement].every((id) => list.some((o) => o.id === id && o.hasStoredData === false))) {
      console.log("Both tracked objects changed from stored to empty after expiry");
      return;
    }
    await wait(5000);
  }
  throw Error("Could not verify both storage deletions");
}

try {
  if (action === "test") {
    const s = session();
    await start(s);
    await check(send, s);
  } else if (action === "recover") await recover();
} finally {
  try {
    if (action === "lock" || active) await lock();
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
}
