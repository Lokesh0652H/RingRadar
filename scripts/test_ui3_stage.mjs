import { chromium } from "../frontend/node_modules/playwright/index.mjs";
import fs from "node:fs";
import path from "node:path";

const BASE_URL = process.env.FRONTEND_URL || "http://127.0.0.1:5173";
const OUT_DIR = path.resolve("docs/screenshots/ui3");
fs.mkdirSync(OUT_DIR, { recursive: true });

async function main() {
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const errors = [];
  page.on("console", (m) => {
    if (m.type() === "error") errors.push(m.text());
  });

  await page.goto(`${BASE_URL}/design`, { waitUntil: "networkidle" });
  await page.locator("button:has-text('Stage & 1k/5k Perf')").click();
  await page.screenshot({ path: path.join(OUT_DIR, "stage_empty.png"), fullPage: true });

  await page.locator("button:has-text('Render 1k / 5k Graph')").click();
  await page.waitForSelector("[data-testid='stage-fps']");
  await page.waitForTimeout(1200);

  const fpsText = await page.locator("[data-testid='stage-fps']").textContent();
  const fps = parseFloat(fpsText || "0");
  console.log(`Measured Stage 1k-node / 5k-edge FPS: ${fps}`);
  if (fps < 30) {
    throw new Error(`FPS ${fps} is below 30 fps threshold!`);
  }

  await page.screenshot({ path: path.join(OUT_DIR, "stage_1k_5k_light.png"), fullPage: true });
  await page.locator("button[aria-label='Toggle theme']").click();
  await page.waitForTimeout(300);
  await page.screenshot({ path: path.join(OUT_DIR, "stage_1k_5k_dark.png"), fullPage: true });

  await browser.close();
  if (errors.length > 0) {
    console.error("Console errors:", errors);
    process.exit(1);
  }
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
