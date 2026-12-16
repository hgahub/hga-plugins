// Approve the static asset set before packaging. Contact the pilot only on explicit readback.
import assert from "node:assert/strict";
import { readFileSync, readdirSync, lstatSync } from "node:fs";
import { createHash } from "node:crypto";

const site = new URL("./", import.meta.url);
const assets = new URL("public/", site);
const publicConfig = JSON.parse(readFileSync(new URL("wrangler.jsonc", site), "utf8"));
const targets = new Map([
  ["--live", "https://hga-app-reviews.hga-posta.workers.dev"],
  ["--domain", "https://hga.duumbi.dev"],
  ["--pages", "https://hga-app-reviews.pages.dev"],
]);
const files = ["app.mjs", "catalogue.mjs", "disclosure.mjs", "index.html", "style.css"];
const origin = targets.get(process.argv[2]);
assert.ok(process.argv.length === 2 || (origin && process.argv.length === 3),
  "Usage: node site/check-pilot.mjs [--live | --domain | --pages]");

assert.equal(publicConfig.name, "hga-app-reviews");
assert.equal(publicConfig.assets.directory, "./public");
assert.equal(publicConfig.main, undefined, "The pilot must remain static");
// A trailing slash would dereference a symlink before lstat sees it.
assert.ok(lstatSync(new URL("public", site)).isDirectory(), "Expected the public directory");
assert.deepEqual(readdirSync(assets).sort(), ["_headers", ...files], "Review changes to the public file list");
for (const file of ["_headers", ...files]) {
  assert.ok(lstatSync(new URL(file, assets)).isFile(), "Expected a regular file: " + file);
}
// Validate the reviewed module only after checking the public directory and file types.
await import("./public/catalogue.mjs");

const [rule, ...lines] = readFileSync(new URL("_headers", assets), "utf8").trim().split(/\r?\n/);
assert.equal(rule, "/*");
assert.ok(lines.length > 0);
const headers = lines.map((line) => {
  const split = line.indexOf(":");
  assert.ok(split > 0, "Expected a response header");
  return [line.slice(0, split).trim(), line.slice(split + 1).trim()];
});
const sha = (data) => createHash("sha256").update(data).digest("hex");
for (const file of files) {
  const expected = sha(readFileSync(new URL(file, assets)));
  console.log(expected, file);
  if (!origin) continue;
  const url = new URL(file === "index.html" ? "/" : file, origin);
  const response = await fetch(url, { redirect: "error", cache: "no-store", signal: AbortSignal.timeout(15000) });
  assert.equal(response.status, 200, url.href);
  for (const [name, value] of headers) {
    if (response.headers.get(name) !== value) {
      console.error("Different or missing live header:", file, name);
      process.exitCode = 1;
    }
  }
  if (sha(new Uint8Array(await response.arrayBuffer())) !== expected) {
    console.error("Different live asset:", file);
    process.exitCode = 1;
  }
}
if (origin && !process.exitCode) console.log(origin, "matches the local assets and headers.");
