import assert from "node:assert/strict";
import { createRequire } from "node:module";

export async function browserCheck(script, origin, send) {
  const { chromium } = createRequire(script)("playwright-core");
  const browser = await chromium.launch({ channel: "chrome", args: ["--host-resolver-rules=MAP * ~NOTFOUND"] });
  try {
    const page = await browser.newPage({ serviceWorkers: "block" });
    page.setDefaultTimeout(5000);
    const requests = [];
    await page.route("**/*", async (route) => {
      const request = route.request();
      const url = new URL(request.url());
      requests.push([request.method(), url.href]);
      if (url.origin !== origin) return route.abort();
      const result = await send(url.pathname + url.search, {
        method: request.method(), headers: request.headers(), body: request.postDataBuffer(),
      });
      // Stop at the Worker boundary. The Access logout endpoint belongs to the provider.
      if (result.status === 303 && result.headers.get("Location") === "/cdn-cgi/access/logout") {
        return route.fulfill({ contentType: "text/plain", body: "Logout requested" });
      }
      await route.fulfill({ status: result.status, headers: Object.fromEntries(result.headers),
        body: await result.text() });
    });
    await page.goto(origin);
    for (const width of [1280, 320]) {
      await page.setViewportSize({ width, height: 800 });
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width);
      assert.equal(await page.locator("dd").first().textContent(), "garden");
      const actual = await page.locator("main").evaluate((el) => el.getBoundingClientRect().width);
      assert.ok(Math.abs(actual - Math.min(576, width * 0.92)) < 1);
    }
    await page.keyboard.press("Tab");
    assert.equal(await page.evaluate(() => document.activeElement.textContent), "Sign out");
    await page.keyboard.press("Enter");
    await page.getByText("Logout requested").waitFor();
    assert.deepEqual(requests, [["GET", origin + "/"], ["POST", origin + "/logout"]]);
  } finally {
    await browser.close();
  }
}
