const { chromium } = require("playwright");
const fs = require("node:fs/promises");
const base = process.env.DEMO_URL || "http://127.0.0.1:8080";
const out = process.env.CAPTURE_DIR || "artifacts/shots";
const path = require("node:path");
const assert = require("node:assert/strict");
async function run() {
    const browser = await chromium.launch({
        executablePath:
            process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH || undefined,
        headless: true,
    });
    const ctx = await browser.newContext({
        viewport: { width: 1440, height: 960 },
        deviceScaleFactor: 2,
        locale: "en-GB",
        timezoneId: "UTC",
        reducedMotion: "reduce",
    });
    const page = await ctx.newPage();
    const trace = [];
    page.on("pageerror", (err) => trace.push(err.message));
    page.on("response", (resp) => {
        if (resp.status() >= 400)
            trace.push([resp.status(), new URL(resp.url()).pathname]);
    });
    page.on("console", (msg) => {
        if (msg.type() === "error") trace.push(msg.text());
    });
    const byTest = (id) => page.getByTestId(id);
    const screenshot = async (name) => {
        // Set the property directly. An injected <style> would violate the server's CSP.
        await page.evaluate(async () => {
            await document.fonts.ready;
            const clock = document.querySelector(".clock span");
            if (clock) clock.style.visibility = "hidden";
        });
        await page.screenshot({
            path: path.join(out, name + ".png"),
            fullPage: true,
            animations: "disabled",
        });
    };
    const click = async (id) => {
        await byTest(id).click({ timeout: 13500 });
    };
    try {
        await fs.mkdir(out, { recursive: true });
        await page.goto(base, { waitUntil: "domcontentloaded" });
        await page.waitForFunction(
            () => !document.querySelector('[data-testid="start"]')?.disabled,
            undefined,
            { timeout: 10000 },
        );
        await screenshot("setup");
        await page.waitForTimeout(420);
        await click("start");
        await click("approve");
        await click("continue");
        await byTest("compare-full").waitFor({ timeout: 19000 });
        await page.waitForFunction(
            () =>
                document
                    .querySelector('[data-testid="posting-count"]')
                    .textContent.trim() === "2",
        );
        console.log("naive", await byTest("paid-total").innerText());
        await page.waitForTimeout(450);
        await screenshot("double");
        await click("compare-full");
        await click("approve");
        await click("continue");
        await page.locator(".pair").waitFor({ timeout: 22000 });
        await page.waitForFunction(
            () =>
                document
                    .querySelector('[data-testid="posting-count"]')
                    .textContent.trim() === "1",
        );
        console.log("protected", await byTest("paid-total").innerText());
        const comparison = await page.locator(".pair").innerText();
        console.log(comparison);
        assert.match(comparison, /4,800\.00/);
        assert.match(comparison, /2,400\.00/);
        await page.waitForTimeout(700);
        await screenshot("comparison");
        // Capture the same outcome at the social preview aspect ratio.
        await page.setViewportSize({ width: 1280, height: 640 });
        await page.evaluate(() => window.scrollTo(0, 0));
        await page.screenshot({
            path: path.join(out, "social-preview.png"),
            scale: "css",
            animations: "disabled",
        });
        await page.setViewportSize({ width: 1440, height: 960 });
        await page.locator(".tools .iconbtn").click();
        await screenshot("dark");
        await page.getByRole("button", { name: "Switch language" }).click();
        await page.setViewportSize({ width: 390, height: 844 });
        await screenshot("mobile");
        assert.equal(
            await page.evaluate(
                () => document.body.scrollWidth <= window.innerWidth,
            ),
            true,
        );
        await page.locator(".tools .iconbtn").click();
        await page.locator(".panel-head button").first().click();
        await page.evaluate(() => scrollTo(0, 0));
        await screenshot("mobile-start");
        await page.locator("select").selectOption({ index: 1 });
        await click("variant-full");
        await click("mode-C");
        await click("start");
        await page.waitForFunction(
            () =>
                document
                    .querySelector(".outcome h2")
                    ?.textContent?.includes("Оператор"),
            undefined,
            { timeout: 14000 },
        );
        await screenshot("review");
        assert.equal(await byTest("posting-count").innerText(), "1");
        console.log("browser errors", trace);
        assert.equal(trace.length, 0);
    } catch (e) {
        console.log(
            (await page.locator("body").innerText()).slice(0, 1600),
            trace.slice(0, 8),
        );
        await screenshot("failure");
        throw e;
    } finally {
        await page
            .evaluate(() => window.dispatchEvent(new Event("pagehide")))
            .catch(() => {});
        await page.waitForTimeout(100);
        await browser.close();
    }
}
run().catch((e) => {
    console.error(e.message);
    process.exitCode = 1;
});
