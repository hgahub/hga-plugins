import assert from "node:assert/strict";

// Exercise the bundled Worker over loopback. Only use the seeded public records.
export async function checkDirectory(chromium, url) {
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    const page = await browser.newPage({ javaScriptEnabled: false });
    page.setDefaultTimeout(5000);
    const key = (name) => page.keyboard.press(name);
    async function fit() {
      assert.equal(
        await page.evaluate(() => document.documentElement.scrollWidth),
        page.viewportSize().width,
      );
    }
    await page.goto(url);
    await fit();
    await key("Tab"); // home
    await key("Tab");
    assert.equal(await page.locator(":focus").getAttribute("name"), "app");
    await page.keyboard.type("missing");
    await key("Enter");
    await page.getByText(/No matching releases/).waitFor();
    await page.setViewportSize({ width: 320, height: 740 });
    await fit();
    await page.goto(url);
    await fit();
    await page.getByRole("link", { name: "Clear filters" }).focus();
    await key("Tab");
    await key("Enter");
    await page.getByRole("combobox", { name: /Compare/ }).waitFor();
    await fit();
    await key("Tab"); // home
    await key("Tab"); // all releases
    await key("Tab");
    assert.equal(await page.locator(":focus").getAttribute("name"), "compare");
    await key("Tab");
    await key("Enter");
    await page.getByText("Single release").waitFor();
    await fit();
    assert.equal(await page.getByRole("table").count(), 7);
    await page.getByText("Changed", { exact: true }).first().waitFor();
    await page.getByRole("link", { name: "Marketing data" }).focus();
    await key("Enter");
    await page.locator("tr:target").waitFor();
    assert.match(await page.locator("tr:target").innerText(), /Marketing data/);
    await page.setViewportSize({ width: 1280, height: 850 });
    await fit();
    console.log("Directory keyboard and layout checks passed");
  } finally {
    await browser.close();
  }
}
