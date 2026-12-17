import assert from "node:assert/strict";
import { createRequire } from "node:module";

export async function browserCheck(script, origin, send) {
  const { chromium } = createRequire(script)("playwright-core");
  const browser = await chromium.launch({ channel: "chrome", args: ["--host-resolver-rules=MAP * ~NOTFOUND"] });
  try {
    const page = await browser.newPage({ serviceWorkers: "block" });
    page.setDefaultTimeout(5000);
    const requests = [];
    const logout = "/cdn-cgi/access/logout";
    const team = "https://test-team.cloudflareaccess.com" + logout;
    let destination = "https://other-team.cloudflareaccess.com" + logout;
    // Playwright route handlers only see the first URL in a redirect chain.
    // Intercept every hop in Chrome so the browser enforces the real response CSP.
    const session = await page.context().newCDPSession(page);
    await session.send("Fetch.enable");
    session.on("Fetch.requestPaused", async ({ requestId, request }) => {
      const { method, url, headers, postData } = request;
      requests.push([method, url]);
      let result;
      if (url === origin + "/" || url === origin + "/logout") {
        result = await send(new URL(url).pathname, { method, headers, body: postData });
      } else if (url === origin + logout) {
        result = Response.redirect(destination, 302);
      } else if (url === team) {
        result = new Response('<link rel="icon" href="data:,"><p>Signed out</p>', {
          headers: { "Content-Type": "text/html" },
        });
      } else {
        return session.send("Fetch.failRequest", { requestId, errorReason: "BlockedByClient" });
      }
      await session.send("Fetch.fulfillRequest", {
        requestId, responseCode: result.status,
        responseHeaders: Array.from(result.headers, ([name, value]) => ({ name, value })),
        body: Buffer.from(await result.arrayBuffer()).toString("base64"),
      });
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
    const chain = [["POST", origin + "/logout"], ["GET", origin + logout]];
    await Promise.all([
      page.waitForEvent("console", (message) => message.text().includes("form-action")),
      page.keyboard.press("Enter"),
    ]);
    assert.deepEqual(requests, [["GET", origin + "/"], ...chain]);
    assert.equal((await send()).status, 403, "The cutoff must survive a blocked Access redirect");

    // Retry the same form after a failed redirect. Only the pinned team may finish logout.
    destination = team;
    await page.getByRole("button", { name: "Sign out" }).press("Enter");
    await page.getByText("Signed out", { exact: true }).waitFor();
    assert.equal(page.url(), team);
    assert.deepEqual(requests, [["GET", origin + "/"], ...chain, ...chain, ["GET", team]]);
  } finally {
    await browser.close();
  }
}
