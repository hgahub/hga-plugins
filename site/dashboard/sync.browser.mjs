import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";

// Two independent browser contexts, one synthetic Access principal. All network
// requests terminate in the local Worker or fail the test.
export async function syncBrowser(script, origin, send) {
  const { chromium } = createRequire(script)("playwright-core");
  const browser = await chromium.launch({ channel: "chrome", args: ["--host-resolver-rules=MAP * ~NOTFOUND"] });
  const errors = [];
  const posts = [];
  async function device(width) {
    const page = await browser.newPage({ serviceWorkers: "block", viewport: { width, height: 900 } });
    page.setDefaultTimeout(5000);
    page.on("pageerror", e => errors.push(e.message));
    await page.route("**/*", async route => {
      const req = route.request();
      if (req.url() !== origin + "/sync") {
        errors.push("Unexpected request");
        return route.abort();
      }
      if (req.method() === "POST") posts.push(req.postData());
      const response = await send("/sync", {
        method: req.method(), headers: req.headers(), body: req.postDataBuffer(),
      });
      await route.fulfill({ status: response.status, headers: Object.fromEntries(response.headers),
        body: await response.text() });
    });
    await page.goto(origin + "/sync");
    return page;
  }
  const choose = (page, text) => page.locator("#file").setInputFiles({
    name: "private-repository.json", mimeType: "application/json", buffer: Buffer.from(text),
  });
  const accepted = '{"schema":1,"runs":1,"median_lead_s":null,"verified_issues":null}';
  const save = page => page.getByRole("button", { name: "Save once" });
  try {
    const a = await device(320);
    const b = await device(1280);
    assert.ok(await b.locator("#reload").isHidden());
    await choose(a, '{"schema":1,"runs":1,"repo":"private"}');
    await a.getByText(/No data was sent/).waitFor();
    assert.ok(await save(a).isHidden());
    await choose(a, accepted);
    await a.locator("#preview").waitFor();
    assert.deepEqual(await a.locator("#values dd").allTextContents(), ["1", "Unknown", "Unknown"]);
    assert.ok(await save(a).isDisabled());
    await a.getByRole("checkbox").check();
    assert.equal(await a.evaluate(() => document.documentElement.scrollWidth), 320);
    assert.deepEqual(posts, []);
    await save(a).click();
    await a.getByRole("heading", { name: "Saved metrics" }).waitFor();
    assert.deepEqual(posts, [accepted]);
    await choose(b, '{"schema":1,"runs":8}');
    await b.getByRole("checkbox").check();
    await save(b).click();
    await b.getByText(/Another device changed/).waitFor();
    await b.getByText("Reload current snapshot").click();
    await b.getByRole("heading", { name: "Saved metrics" }).waitFor();
    const [download] = await Promise.all([b.waitForEvent("download"), b.getByText("Export JSON").click()]);
    assert.equal(readFileSync(await download.path(), "utf8"), accepted);
    await b.getByText("Delete snapshot").click();
    await b.getByRole("button", { name: "Delete saved metrics" }).click();
    await b.getByText("No snapshot saved.").waitFor();
    await a.reload();
    await a.getByText("No snapshot saved.").waitFor();
    assert.deepEqual(errors, []);
    console.log("Chrome passed local preview, opt-in, conflict recovery, export and deletion across devices");
  } finally {
    await browser.close();
  }
}
