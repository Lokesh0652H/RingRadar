import { chromium } from "../frontend/node_modules/playwright/index.mjs";
import fs from "node:fs";
import path from "node:path";

const BASE_URL = process.env.FRONTEND_URL || "http://127.0.0.1:5173";
const OUT_DIR = path.resolve("docs/screenshots/ui4");
fs.mkdirSync(OUT_DIR, { recursive: true });

async function main() {
  const browser = await chromium.launch({ headless: true });
  const errors = [];

  for (const vp of [
    { name: "1440x900", width: 1440, height: 900 },
    { name: "1920x1080", width: 1920, height: 1080 },
    { name: "1280x720", width: 1280, height: 720 },
  ]) {
    const page = await browser.newPage({ viewport: { width: vp.width, height: vp.height } });
    page.on("console", (m) => {
      if (m.type() === "error") errors.push(m.text());
    });

    await page.goto(`${BASE_URL}/radar`, { waitUntil: "networkidle" });
    await page.waitForSelector("text=Cross-bank radar");
    await page.evaluate(() => {
      document.documentElement.setAttribute("data-theme", "light");
    });
    await page.waitForTimeout(400);
    await page.screenshot({ path: path.join(OUT_DIR, `radar_light_${vp.name}.png`), fullPage: true });

    await page.locator("button[aria-label='Toggle theme']").click();
    await page.waitForTimeout(300);
    await page.screenshot({ path: path.join(OUT_DIR, `radar_dark_${vp.name}.png`), fullPage: true });

    if (vp.name === "1440x900") {
      await page.locator("button[aria-label='Toggle theme']").click();
      const firstRing = page.locator("a[href^='/rings/']").first();
      if ((await firstRing.count()) > 0) {
        await firstRing.click();
        await page.waitForSelector("text=Investigator Case View");
        await page.locator("button:has-text('Why flagged')").first().click();
        await page.waitForSelector('text="Behavioural Reason Codes"');
        await page.waitForTimeout(400);
        await page.screenshot({ path: path.join(OUT_DIR, "case_light_1440x900.png"), fullPage: true });
        await page.locator("button[aria-label='Toggle theme']").click();
        await page.waitForTimeout(300);
        await page.screenshot({ path: path.join(OUT_DIR, "case_dark_1440x900.png"), fullPage: true });
      }
    }
    await page.close();
  }

  await browser.close();
  if (errors.length > 0) {
    console.error("Console errors:", errors);
    process.exit(1);
  }
  console.log("Captured UI-4 screenshots with 0 console errors.");
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
