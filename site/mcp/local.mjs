// Both SDKs use a loopback listener. Only this test adapter simulates the HTTPS host.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { execFileSync, spawn } from "node:child_process";
import { once } from "node:events";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StreamableHTTPClientTransport } from "@modelcontextprotocol/sdk/client/streamableHttp.js";
import { prepare } from "../api/prepare.mjs";
import { queryV1 } from "../api/query.mjs";
import { definitions } from "./tools.mjs";

const bundle = resolve(process.argv[2]);
const { Miniflare } = createRequire(bundle)("miniflare");
const read = (file) => readFileSync(new URL(file, import.meta.url), "utf8");
const config = JSON.parse(read("./wrangler.jsonc"));
const pages = JSON.parse(read("./pages/wrangler.jsonc"));
const [{ name, simple }] = config.ratelimits;
const [{ binding, service }] = pages.services;
assert.equal(service, config.name);
const gateway = read("./pages/gateway/_worker.js");
const deployed = readFileSync(bundle, "utf8");
const snapshot = prepare();
const day = new Date().toISOString().slice(0, 10);
const from = "desktop-1-0-1", to = "desktop-1-0-2";
function sample(args, path) {
  const result = queryV1(new URL("https://offline.invalid/v1/" + path), snapshot, day);
  return [args, result.status ? null : { schema: 1, ...result }];
}
const cases = {
  search_patterns: sample({ limit: 1 }, "patterns?limit=1"),
  get_pattern: sample({ id: "latency-benchmark" }, "patterns/latency-benchmark"),
  search_reviews: sample({ app: "hga-app-review" }, "reviews?app=hga-app-review"),
  compare_releases: sample({ from, to }, "compare?from=" + from + "&to=" + to),
  get_evidence: sample({ id: to }, "evidence/" + to),
};

function options(script, vars = pages.vars) {
  return {
    host: "127.0.0.1", compatibilityDate: config.compatibility_date,
    workers: [
      { name: "loopback", modules: true, serviceBindings: { FRONT: pages.name },
        script: `export default { fetch(request, env) {
          const url = new URL(request.url);
          return env.FRONT.fetch(new Request("https://mcp.duumbi.dev" + url.pathname + url.search, request));
        } }` },
      { name: pages.name, modules: true, script: gateway, serviceBindings: { [binding]: service },
        bindings: { ...vars, OPENAI_APPS_CHALLENGE: "fixture_214" } },
      { name: service, modules: true, script, ratelimits: { [name]: { simple } } },
    ],
  };
}
const mf = new Miniflare(options(deployed));
const publicTrial = { MCP_INGRESS: "public", MCP_CHALLENGE: "enabled" };
async function exercise() {
  const endpoint = new URL("/mcp", await mf.ready);
  const transport = new StreamableHTTPClientTransport(endpoint, {
    fetch: async (url, init) => {
      assert.equal(String(url), endpoint.href);
      const h = new Headers(init.headers);
      assert.ok(!h.has("authorization") && !h.has("cookie"));
      if (init.body) {
        const rpc = JSON.parse(init.body);
        if (rpc.method === "tools/call") assert.deepEqual(rpc.params.arguments, cases[rpc.params.name][0]);
      }
      return fetch(url, init);
    },
  });
  const client = new Client({ name: "hga-local", version: "1.0" });
  try {
    await client.connect(transport);
    const { tools } = await client.listTools();
    assert.deepEqual(tools, definitions);
    for (const [name, [args, expected]] of Object.entries(cases)) {
      const out = await client.callTool({ name, arguments: args });
      assert.equal(!!out.isError, expected === null);
      assert.deepEqual(out.structuredContent ?? null, expected);
      if (expected) assert.deepEqual(JSON.parse(out.content[0].text), expected);
    }
  } finally {
    await client.close();
  }
  console.log("TypeScript MCP client passed discovery and five calls");
  return endpoint;
}

try {
  // Stop before cutover, with the real service binding and a leftover fixture.
  for (const [method, path] of [["POST", "/mcp"], ["GET", "/.well-known/openai-apps-challenge"]]) {
    const res = await mf.dispatchFetch("https://local.test" + path, { method });
    assert.equal(res.status, 404);
    assert.equal(await res.text(), "");
  }
  await mf.setOptions(options(deployed, publicTrial));
  const endpoint = await exercise();
  const challenge = await fetch(new URL("/.well-known/openai-apps-challenge", endpoint));
  assert.equal(await challenge.text(), "fixture_214");
  assert.match(challenge.headers.get("content-type"), /^text\/plain/);
  if (process.argv[3]) {
    const child = spawn(process.argv[3], ["-I", "site/mcp/python_client.py", endpoint.href],
      { stdio: ["pipe", "inherit", "inherit"] });
    const done = once(child, "exit");
    child.stdin.end(JSON.stringify(cases));
    assert.equal((await done)[0], 0);
  }
  await mf.setOptions(options("export default {fetch(){return new Response(null,{status:503})}}", publicTrial));
  assert.equal((await mf.dispatchFetch("https://local.test/mcp", { method: "POST" })).status, 503);
  const offline = execFileSync(process.execPath, ["site/api/offline.mjs", "/v1/reviews?app=hga-app-review"]);
  assert.deepEqual(JSON.parse(offline), cases.search_reviews[1]);
  await mf.setOptions(options(deployed, publicTrial));
  await exercise();
  // Allow for straddling a quota window. Exercise the real local binding.
  let blocked = false;
  for (let i = 0; i <= 2 * simple.limit; i++) {
    const res = await mf.dispatchFetch("https://local.test/mcp", {
      method: "POST", headers: { "Content-Type": "application/json", Accept: "application/json, text/event-stream" },
      body: JSON.stringify({ jsonrpc: "2.0", method: "ping", id: i }),
    });
    await res.text();
    if (res.status === 429) {
      assert.equal(res.headers.get("retry-after"), String(simple.period));
      blocked = true;
      break;
    }
    assert.equal(res.status, 200);
  }
  assert.ok(blocked, "Expected the local binding to limit a burst");
  console.log("Local challenge, outage, offline CLI parity, rollback and quota passed");
} finally {
  await mf.dispose();
}
