import { chromium } from "../frontend/node_modules/playwright/index.mjs";
import { mkdirSync } from "node:fs";

const OUT_DIR = "docs/screenshots/ui6";
mkdirSync(OUT_DIR, { recursive: true });

const BASE_URL = process.env.BASE_URL || "http://127.0.0.1:5173";

const PAGES = [
  { name: "privacy", path: "/privacy", waitText: "Privacy Lab" },
  { name: "data", path: "/data", waitText: "Data & Banks" },
  { name: "training", path: "/training", waitText: "Training Lab" },
  { name: "bank_console", path: "/banks/bank_0", waitText: "Bank Console: bank_0" },
  { name: "audit", path: "/audit", waitText: "Audit Log" },
  { name: "settings", path: "/settings", waitText: "Settings" },
];

const browser = await chromium.launch({ headless: true });
const errors = [];

for (const theme of ["light", "dark"]) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  await ctx.addInitScript((t) => localStorage.setItem("rr_theme", t), theme);
  const page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push(`pageerror [${theme}]: ${e.message}`));
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(`console.error [${theme}]: ${msg.text()}`);
  });

  for (const p of PAGES) {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(`${BASE_URL}${p.path}`, { waitUntil: "networkidle" });
    await page.waitForSelector(`text="${p.waitText}"`, { timeout: 15000 });
    await page.waitForTimeout(700);
    await page.screenshot({ path: `${OUT_DIR}/${p.name}_${theme}_1440x900.png` });

    if (p.name === "privacy" || p.name === "bank_console") {
      await page.setViewportSize({ width: 1280, height: 720 });
      await page.waitForTimeout(350);
      await page.screenshot({ path: `${OUT_DIR}/${p.name}_${theme}_1280x720.png` });

      await page.setViewportSize({ width: 1920, height: 1080 });
      await page.waitForTimeout(350);
      await page.screenshot({ path: `${OUT_DIR}/${p.name}_${theme}_1920x1080.png` });
    }
  }
  await ctx.close();
}

await browser.close();

if (errors.length > 0) {
  console.error("Console/page errors:", errors);
  process.exit(1);
}
console.log(`Captured UI-6 screenshots in ${OUT_DIR} with 0 errors.`);
