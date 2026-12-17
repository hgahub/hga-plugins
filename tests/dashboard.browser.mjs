// Generate only synthetic data. Reject every request except the initial local document.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const { chromium } = await import(pathToFileURL(process.argv[2]));
const browser = await chromium.launch({ channel: "chrome" });
const root = mkdtempSync(join(tmpdir(), "hga-dashboard-"));
try {
  const file = join(root, "Dashboard demo.html");
  const url = pathToFileURL(file).href;
  const record = {
    schema: 1, repo: "team/mac", issue: 7, stage: "recorded", finished: true,
    started_at: "2025-01-02T18:00:00-08:00", elapsed: { wall_s: 7200, pause_s: 300 },
    verified: true, closure: "verified_complete", unverified_criteria: 0, review_rounds: 2,
    effort: "high", astra_executions: [{ observed_model: "astra", observed_effort: "medium", estimated_usd: 2 }],
  };
  writeFileSync(join(root, "mac.json"), JSON.stringify(record));
  const label = "</script><img src=https://invalid.example/>";
  writeFileSync(join(root, "windows.json"), "\uFEFF" + JSON.stringify({
    ...record, repo: "team/win", started_at: "2025-02-01T01:00:00+01:00",
    astra_executions: [{ observed_model: label }], verified: null, review_rounds: null, elapsed: {},
  }));
  execFileSync("python3", ["-I", "plugins/hga/skills/dashboard/scripts/dashboard.py",
    "--input", root, "--output", file], { env: { ...process.env, HGA_USER_CONFIG: join(root, "user.json") } });

  const page = await browser.newPage({ offline: true });
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  page.on("console", msg => { if (msg.type() === "error") errors.push(msg.text()); });
  page.on("request", req => { if (req.url() !== url) errors.push("unexpected request"); });
  page.setDefaultTimeout(4000);
  await page.goto(url);
  const repo = page.getByRole("combobox", { name: "Repository" });
  const week = page.getByRole("button", { name: "7 days" });
  for (const width of [1280, 375, 320]) {
    await page.setViewportSize({ width, height: 900 });
    await repo.selectOption("(all)");
    await page.getByRole("button", { name: "All dates" }).click();
    assert.match(await page.locator("#period").innerText(), /2 runs/);
    assert.ok((await page.locator("#models").innerText()).includes(label));
    assert.equal(await page.locator("img").count(), 0);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width);
    await repo.selectOption("team/mac");
    assert.match(await page.locator("#tiles").innerText(), /1h 55m/);
    assert.match(await page.locator("#costs").innerText(), /\$2\.00/);
    await week.press("Enter");
    assert.equal(await week.getAttribute("aria-pressed"), "true");
    assert.ok(await page.locator("#empty").isVisible());
    await repo.selectOption("team/win");
    assert.ok(await page.locator("#results").isVisible());
    assert.match(await page.locator("#tiles").innerText(), /Unknown/);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width);
  }
  await page.locator("#transfer summary").click();
  const save = page.getByRole("button", { name: "Download selection" });
  assert.ok(await save.isDisabled());
  for (const name of ["Total runs", "Median lead time", "Verified issues", "Runs with two"]) {
    await page.getByRole("checkbox", { name: new RegExp(name) }).check();
  }
  const preview = JSON.parse(await page.locator("#preview").innerText());
  assert.deepEqual(preview, { schema: 1, runs: 1, median_lead_s: null, verified_issues: null, multiple_reviews: null });
  await page.getByRole("checkbox", { name: /Runs with two/ }).uncheck();
  const [download] = await Promise.all([page.waitForEvent("download"), save.click()]);
  assert.equal(download.suggestedFilename(), "hga-metrics.json");
  assert.equal(readFileSync(await download.path(), "utf8"), '{"schema":1,"runs":1,"median_lead_s":null,"verified_issues":null}');
  await page.getByRole("button", { name: "All dates" }).click();
  assert.ok(await save.isDisabled());
  await page.getByRole("checkbox", { name: /Verified issues/ }).check();
  await repo.selectOption("team/mac");
  assert.ok(await save.isDisabled());
  await repo.selectOption("(all)");
  assert.equal(await page.getByRole("checkbox").count(), 0);
  assert.ok(await save.isDisabled());
  assert.deepEqual(errors, []);
  console.log("Offline dashboard passed with keyboard filters, inert labels and no remote requests");
} finally {
  await browser.close();
  rmSync(root, { force: true, recursive: true });
}
