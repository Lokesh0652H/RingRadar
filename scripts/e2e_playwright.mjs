import { chromium } from "../frontend/node_modules/playwright/index.mjs";
import fs from "node:fs";
import path from "node:path";

const BASE_URL = process.env.FRONTEND_URL || "http://127.0.0.1:5173";
const SCREENSHOT_DIR = path.resolve("docs/screenshots");
fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });

async function main() {
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });

  const consoleErrors = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(msg.text());
  });
  page.on("pageerror", (err) => consoleErrors.push(String(err)));

  // 1. Overview
  await page.goto(`${BASE_URL}/`, { waitUntil: "domcontentloaded" });
  try {
    await page.waitForSelector("text=RingRadar Operations Overview", { timeout: 15000 });
  } catch (e) {
    console.error("BODY TEXT:", await page.textContent("body"));
    console.error("CONSOLE ERRORS:", consoleErrors);
    throw e;
  }
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "overview.png"), fullPage: true });

  // 2. Data & Banks
  await page.goto(`${BASE_URL}/data`, { waitUntil: "networkidle" });
  await page.waitForSelector("text=Data & Bank Partitions");
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "data.png"), fullPage: true });

  // 3. Training Lab
  await page.goto(`${BASE_URL}/training`, { waitUntil: "networkidle" });
  await page.waitForSelector("text=Training Lab");
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "training.png"), fullPage: true });

  // 4. Live Radar
  await page.goto(`${BASE_URL}/radar`, { waitUntil: "networkidle" });
  await page.waitForSelector("text=Live Cross-Bank Radar");
  await page.waitForSelector("text=Alert Feed");
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "radar.png"), fullPage: true });

  // Open first ring from Alert Feed
  const ringLink = page.locator("a[href^='/rings/']").first();
  if ((await ringLink.count()) > 0) {
    await ringLink.click();
    await page.waitForSelector("text=Investigator Case:");
    // Exercise Why flagged + Reveal + Freeze recommendation
    await page.locator("button:has-text('Why flagged')").first().click();
    await page.locator("button:has-text('Reveal at owning bank')").first().click();
    await page.waitForTimeout(500);
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, "ring_case.png"), fullPage: true });

    await page.locator("button:has-text('Generate freeze recommendation')").click();
    await page.locator("button:has-text('Send to banks')").click();
    await page.waitForTimeout(500);
  }

  // 5. Bank Console (Acknowledge -> Freeze)
  await page.goto(`${BASE_URL}/banks/bank_0`, { waitUntil: "networkidle" });
  await page.waitForSelector("text=Bank Console: bank_0");
  const ackBtn = page.locator("button:has-text('Acknowledge')").first();
  if ((await ackBtn.count()) > 0) {
    await ackBtn.click();
    await page.waitForTimeout(400);
    const frzBtn = page.locator("button:has-text('Freeze')").first();
    if ((await frzBtn.count()) > 0) {
      await frzBtn.click();
      await page.waitForTimeout(400);
    }
  }
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "bank_console.png"), fullPage: true });

  // 6. Benchmark
  await page.goto(`${BASE_URL}/benchmark`, { waitUntil: "networkidle" });
  await page.waitForSelector("text=Benchmark & Ablations");
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "benchmark.png"), fullPage: true });

  // 7. Privacy Lab
  await page.goto(`${BASE_URL}/privacy`, { waitUntil: "networkidle" });
  await page.waitForSelector("text=Privacy Lab & Leakage Attacks");
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "privacy.png"), fullPage: true });

  // 8. Audit Log -> Verify chain integrity
  await page.goto(`${BASE_URL}/audit`, { waitUntil: "networkidle" });
  await page.waitForSelector("text=Append-Only Audit Log");
  await page.locator("button:has-text('Verify chain integrity')").click();
  await page.waitForSelector("text=Chain integrity VERIFIED");
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "audit.png"), fullPage: true });

  // 9. Settings
  await page.goto(`${BASE_URL}/settings`, { waitUntil: "networkidle" });
  await page.waitForSelector("text=Settings");
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "settings.png"), fullPage: true });

  await browser.close();

  if (consoleErrors.length > 0) {
    console.error("Console errors detected:", consoleErrors);
    process.exit(1);
  }
  console.log("Playwright E2E demo path PASSED with 0 console errors.");
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
