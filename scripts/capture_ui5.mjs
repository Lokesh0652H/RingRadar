import { chromium } from "../frontend/node_modules/playwright/index.mjs";
import fs from "node:fs";
import path from "node:path";

const BASE_URL = process.env.FRONTEND_URL || "http://127.0.0.1:5173";
const OUT_DIR = path.resolve("docs/screenshots/ui5");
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

    await page.goto(`${BASE_URL}/`, { waitUntil: "networkidle" });
    await page.waitForSelector("text=Good morning, Consortium Operator");
    await page.evaluate(() => document.documentElement.setAttribute("data-theme", "light"));
    await page.waitForTimeout(450);
    await page.screenshot({ path: path.join(OUT_DIR, `overview_light_${vp.name}.png`), fullPage: true });

    await page.locator("button[aria-label='Toggle theme']").click();
    await page.waitForTimeout(350);
    await page.screenshot({ path: path.join(OUT_DIR, `overview_dark_${vp.name}.png`), fullPage: true });

    await page.goto(`${BASE_URL}/benchmark`, { waitUntil: "networkidle" });
    await page.waitForSelector("text=Benchmark & ablations");
    await page.evaluate(() => document.documentElement.setAttribute("data-theme", "light"));
    await page.waitForTimeout(350);
    await page.screenshot({ path: path.join(OUT_DIR, `benchmark_light_${vp.name}.png`), fullPage: true });

    await page.locator("button[aria-label='Toggle theme']").click();
    await page.waitForTimeout(350);
    await page.screenshot({ path: path.join(OUT_DIR, `benchmark_dark_${vp.name}.png`), fullPage: true });

    await page.close();
  }

  await browser.close();
  if (errors.length > 0) {
    console.error("Console errors:", errors);
    process.exit(1);
  }
  console.log("Captured UI-5 screenshots with 0 console errors.");
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
