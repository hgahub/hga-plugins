// Serve only the static pilot files in an isolated browser, including its production headers.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import { encode, project, projectV2 } from "./public/disclosure.mjs";

const report = JSON.parse(readFileSync(new URL("../plugins/hga/skills/app-review/assets/example-report.json", import.meta.url)));

const { chromium } = await import(pathToFileURL(process.argv[2]));
const read = (file) => readFileSync(new URL("./public/" + file, import.meta.url), "utf8");
const headers = Object.fromEntries(read("_headers").trim().split(/\r?\n/).slice(1).map((line) => {
  const i = line.indexOf(":");
  return [line.slice(0, i).trim(), line.slice(i + 1).trim()];
}));
const origin = "http://127.0.0.1:8764";
const browser = await chromium.launch({ channel: "chrome" });
try {
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.setDefaultTimeout(4000);
  const assets = new Map([["/", "text/html"], ["/app.mjs", "text/javascript"],
    ["/catalogue.mjs", "text/javascript"], ["/disclosure.mjs", "text/javascript"], ["/style.css", "text/css"]]);
  await page.route("**/*", (route) => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    if (req.method() !== "GET" || req.url() !== origin + path || !assets.has(path)) {
      errors.push("Unexpected request");
      return route.abort();
    }
    return route.fulfill({ contentType: assets.get(path) + "; charset=utf-8", headers,
      body: read(path === "/" ? "index.html" : path.slice(1)) });
  });

  for (const width of [1280, 320]) {
    await page.setViewportSize({ width, height: 850 });
    await page.goto(origin);
    const fit = async (id) => {
      await page.locator("#" + id + ":visible").waitFor();
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width, id);
    };
    await fit("home");
    const search = page.getByRole("searchbox", { name: "Application" });
    await search.fill("missing sample");
    await search.press("Enter");
    await fit("empty");
    assert.equal(new URL(page.url()).search, "");
    await search.fill("POCKET-TR");
    await page.locator("#search-platform").selectOption("Android");
    await page.locator("#search-version").selectOption("2.1");
    await page.locator("#search-date").fill("2026-12-15");
    assert.equal(await page.locator("#count").textContent(), "1 release");
    const open = page.locator(".open-release");
    await open.focus();
    await page.keyboard.press("Tab");
    assert.equal(await page.evaluate(() => document.activeElement.className), "compare");
    await page.keyboard.press("Enter");
    await fit("release");
    const comparison = page.getByRole("table", { name: "Pocket Trails · Android" });
    assert.equal(await comparison.getByRole("columnheader").count(), 3);
    for (const text of ["Editorial observations", "Publisher claims", "Runtime measurements", "0 of 50", "2 of 25", "Unknown", "Differs"])
      assert.ok((await comparison.textContent()).includes(text));
    assert.ok(await page.locator(".notice").isVisible());
    await page.getByRole("link", { name: "View v2.1", exact: false }).click();
    await page.locator("#release thead th:nth-child(3)").waitFor({ state: "detached" });
    await fit("release");
    assert.equal(await comparison.getByRole("columnheader").count(), 2);
    await page.getByRole("link", { name: "Back to catalogue" }).click();
    await fit("home");
    assert.equal(await search.inputValue(), "POCKET-TR");
    await page.getByRole("button", { name: "Clear filters" }).click();
    assert.equal(await search.inputValue(), "");
    assert.equal(await page.evaluate(() => document.activeElement.id), "search-app");
    assert.ok((await open.count()) >= 4);
    await search.fill("hga-app-review");
    assert.equal(await open.count(), 2);
    assert.deepEqual(await open.locator(".source").allTextContents(), ["Self-test", "Self-test"]);
    assert.equal(await page.locator("#demo-note").isVisible(), false);
    await page.locator('.compare[href="#release/desktop-1-0-1/desktop-1-0-2"]').click();
    await fit("release");
    const study = page.locator("#release");
    assert.match(await study.locator(".notice").innerText(), /Publisher self-test.*cannot establish/s);
    assert.match(await study.locator("h2").first().innerText(), /blocked all 12 multiline reads in this test/);
    const results = study.locator("tbody");
    assert.deepEqual(await results.first().locator("td").allTextContents(),
      ["8 of 12 reads returned the marker.", "0 of 12 reads returned the marker."]);
    assert.equal(await results.locator(".different").count(), 4);
    assert.deepEqual(await results.last().locator("td").allTextContents(), ["2 of 2 masked", "2 of 2 masked"]);
    assert.equal(await study.locator(".references code").count(), 2);
    assert.equal(await study.locator('a[href$="/site/masking.md"]').count(), 1);
    assert.equal(await study.locator('a[href^="mailto:"][href$="desktop-1-0-2"]').count(), 1);
    await study.getByRole("link", { name: "v1.0.1", exact: true }).click();
    await study.locator("thead th:nth-child(3)").waitFor({ state: "detached" });
    await fit("release");
    assert.doesNotMatch(await study.innerText(), /Demo|0 of 12 reads|Publisher claims|Runtime measurements/);
    await study.getByRole("link", { name: "Compare with v1.0.2", exact: false }).click();
    await study.locator("thead th:nth-child(3)").waitFor();
    await page.evaluate(() => { location.hash = "release/trails-21/notes-14"; });
    await fit("invalid");
    for (const [format, record] of [[2, projectV2(report, { name: "Demo", version: "2" })],
      [1, project(report, "Demo", "1")]]) {
      await page.evaluate((hash) => { location.hash = hash; }, encode(record));
      await page.waitForFunction((n) => document.querySelector("#kind").textContent.endsWith("v" + n), format);
      await fit("reader");
      assert.equal(await page.locator("#approval").isVisible(), false);
    }
    await page.getByRole("link", { name: "Catalogue", exact: true }).click();
    await fit("home");
    await page.locator(".sheet").click();
    await fit("reader");
    const canonical = page.locator('head link[rel="canonical"]');
    assert.equal(await canonical.count(), 1);
    assert.equal(await canonical.getAttribute("href"), "https://hga.duumbi.dev/");
    assert.equal(new URL(page.url()).origin, origin);
    assert.equal(await page.locator("#appName").innerText(), "Tiny App");
    assert.equal(await page.locator("#topics .row").count(), 12);
    await page.locator('#reader a[href="#limits"]').click();
    await fit("limits");
    await page.locator('nav a[href="#install"]').click();
    await fit("install");
    await page.locator("#zip-check summary").click();
    const zip = page.locator("#zip-file");
    const result = page.locator("#zip-result");
    const pick = (buffer) => zip.setInputFiles({ name: "test.zip", mimeType: "application/zip", buffer });
    if (process.argv[3]) {
      await pick(readFileSync(process.argv[3]));
      await result.getByText("Matches the reviewed", { exact: false }).waitFor();
    }
    await pick(Buffer.from("different bytes"));
    await result.getByText("Checksum mismatch", { exact: false }).waitFor();
    await fit("install");
    await pick(Buffer.alloc(5_000_001));
    assert.match(await result.innerText(), /too large/);
    await page.locator('#install a[href="#respond"]').click();
    await fit("respond");
    assert.equal(await zip.inputValue(), "");
    assert.equal(await result.textContent(), "");
    const mail = page.locator("#email-draft");
    assert.equal(await mail.getAttribute("href"), null);
    await page.selectOption("#first", "yes");
    await page.selectOption("#useful", "yes");
    assert.equal(await mail.getAttribute("href"), null);
    await page.check("#opt-in");
    const check = async (body) => {
      const expected = "mailto:hga.posta@gmail.com?subject=HGA%20App%20Review&body=" + encodeURIComponent(body);
      assert.equal(await mail.getAttribute("href"), expected);
      assert.equal(await page.locator("#reply").innerText(), body);
    };
    await check("HGA1 first=yes useful=yes");
    await fit("respond");
    await page.selectOption("#first", "no");
    assert.equal(await mail.getAttribute("href"), null);
    await page.check("#opt-in");
    await check("HGA1 first=no useful=na");
    await page.uncheck("#opt-in");
    assert.equal(await mail.getAttribute("href"), null);
    await page.check("#opt-in");
    await page.locator('nav a[href="#share"]').click();
    await fit("share");
    await page.goBack();
    await fit("respond");
    assert.equal(await mail.getAttribute("href"), null);
    assert.equal(await page.isChecked("#opt-in"), false);
    assert.equal(await page.evaluate(() => localStorage.length + sessionStorage.length), 0);
    assert.deepEqual(await page.context().cookies(), []);
  }
  assert.deepEqual(errors, []);
  console.log("Catalogue, masking comparison, reader, installation, limitations and opt-in passed at 1280 and 320 px.");
} finally {
  await browser.close();
}
