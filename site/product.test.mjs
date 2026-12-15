import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const html = readFileSync(new URL("./public/index.html", import.meta.url), "utf8");

test("readers can reach the sample, install, limits and optional feedback independently", () => {
  for (const id of ["install", "limits", "respond"]) {
    assert.ok(html.includes('href="#' + id + '"'));
    assert.ok(html.includes('<section id="' + id + '"'));
  }
  assert.ok(html.includes('href="#example"'));
  const readme = readFileSync(new URL("../README.md", import.meta.url), "utf8");
  const commands = html.match(/^(?:codex|claude) plugin .+$/gm);
  assert.equal(commands?.length, 4);
  for (const cmd of commands) assert.ok(readme.split(/\r?\n/).includes(cmd));
});

test("the workflow guide links out without loading third-party embeds", () => {
  const guide = html.match(/<div class="guide">([\s\S]*?)<\/section>/)?.[1];
  for (const url of [
    "https://youtu.be/PjG8Qn52Rk0",
    "https://gbor517420.substack.com/p/from-idea-to-reviewed-pull-request",
    "https://medium.com/@hga.posta/how-i-make-claude-code-show-what-it-checked-20e4121392dd",
    "https://x.com/GHeizer18469"
]) {
    assert.ok(guide?.includes('href="' + url + '"'), url);
  }
  assert.doesNotMatch(html, /<(iframe|embed|object)\b|\bsrc=["']https?:/i);
});

function tally(input) {
  return spawnSync(process.execPath, [fileURLToPath(new URL("./tally.mjs", import.meta.url))], {
    input, encoding: "utf8",
  });
}

test("count voluntary first attempts and useful reviews with separate denominators", () => {
  const run = tally("HGA1 first=yes useful=no\r\nHGA1 first=no useful=na\nHGA1 first=yes useful=yes\n");
  assert.equal(run.status, 0, run.stderr);
  assert.deepEqual(JSON.parse(run.stdout), {
    responses: 3, completed: 2, rated: 2, useful: 1, completionRate: 2 / 3, usefulnessRate: 0.5,
  });
  assert.deepEqual(JSON.parse(tally("").stdout), {
    responses: 0, completed: 0, rated: 0, useful: 0, completionRate: null, usefulnessRate: null,
  });
});

test("reject malformed replies and private extras without echoing them or printing partial totals", () => {
  for (const row of ["HGA1 first=yes useful=yes private", "HGA1 first=no useful=yes", "HGA1 first=yes useful=na"]) {
    const run = tally("HGA1 first=yes useful=yes\n" + row);
    assert.equal(run.status, 1);
    assert.equal(run.stdout, "");
    assert.equal(run.stderr.trim(), "Invalid response on line 2.");
  }
});

test("Desktop has independent version, digest, privacy and installation guidance", () => {
  const name = "HGA-App-Review-1.0.3.zip";
  const digest = "bfa7f9c1d7bc6172bd6c04b0cdd2588a513a659f3272e242982d84cb3e913d99";
  const install = html.match(/<section id="install"[^>]*>([\s\S]*?)<\/section>/)[1];
  assert.ok(install.includes(name));
  assert.ok(install.includes(`id="zip-sha">${digest}</code>`));
  assert.match(install, /https:\/\/github\.com\/hgahub\/hga-plugins\/releases"/);
  assert.ok(install.includes("docs/app-review-desktop.md#clean-installation-test"));
  assert.ok(install.includes("docs/hga-app-review-privacy.md"));
  assert.ok(install.includes("OpenAI Plugin Directory"));
  assert.ok(readFileSync(new URL("./public/_headers", import.meta.url), "utf8").includes("connect-src 'none'"));
});
