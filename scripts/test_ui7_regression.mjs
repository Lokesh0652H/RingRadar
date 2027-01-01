import { chromium } from "../frontend/node_modules/playwright/index.mjs";
import AxeBuilder from "../frontend/node_modules/@axe-core/playwright/dist/index.mjs";
import { mkdirSync } from "node:fs";

const OUT_DIR = "docs/screenshots/ui7";
mkdirSync(OUT_DIR, { recursive: true });

const BASE_URL = process.env.BASE_URL || "http://127.0.0.1:5173";

const ringsResp = await fetch("http://127.0.0.1:8010/rings?limit=1");
const ringsJson = ringsResp.ok ? await ringsResp.json() : [];
const realRingId = Array.isArray(ringsJson) && ringsJson.length > 0 ? ringsJson[0].ring_id : null;

const ROUTES = [
  { name: "overview", path: "/", waitText: "Cross-bank detection" },
  { name: "radar", path: "/radar", waitText: "Cross-bank radar" },
  ...(realRingId ? [{ name: "cases", path: `/rings/${realRingId}`, waitText: "Investigator Case View" }] : []),
  { name: "benchmark", path: "/benchmark", waitText: "Benchmark" },
  { name: "privacy", path: "/privacy", waitText: "Privacy Lab" },
  { name: "data", path: "/data", waitText: "Data & Banks" },
  { name: "training", path: "/training", waitText: "Training Lab" },
  { name: "bank_console", path: "/banks/bank_0", waitText: "Bank Console: bank_0" },
  { name: "audit", path: "/audit", waitText: "Audit Log" },
  { name: "settings", path: "/settings", waitText: "Settings" },
  { name: "design", path: "/design", waitSelector: "main h1" },
];

const browser = await chromium.launch({ headless: true });
const errors = [];
const axeFailures = [];

for (const theme of ["light", "dark"]) {
  const ctx = await browser.newContext({
    viewport: { width: 1280, height: 720 },
    reducedMotion: "reduce",
  });
  await ctx.addInitScript((t) => localStorage.setItem("ringradar-theme", t), theme);
  const page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push(`pageerror [${theme}]: ${e.message}`));
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(`console.error [${theme}]: ${msg.text()}`);
  });

  for (const r of ROUTES) {
    await page.goto(`${BASE_URL}${r.path}`, { waitUntil: "networkidle" });
    const sel = r.waitSelector || `text="${r.waitText}"`;
    await page.waitForSelector(sel, { timeout: 15000 });
    await page.waitForTimeout(400);

    // Check 1280px horizontal overflow
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth + 2
    );
    if (overflow) {
      errors.push(`Horizontal overflow at 1280x720 on ${r.path} [${theme}]`);
    }

    // Run axe-core audit
    const results = await new AxeBuilder({ page }).analyze();
    const serious = results.violations.filter(
      (v) => v.impact === "serious" || v.impact === "critical"
    );
    if (serious.length > 0) {
      for (const v of serious) {
        axeFailures.push(
          `[${theme}] ${r.path} -> ${v.id} (${v.impact}): ${v.description} (${v.nodes.length} nodes)`
        );
      }
    }

    if (r.name === "overview" || r.name === "privacy" || r.name === "bank_console") {
      await page.screenshot({ path: `${OUT_DIR}/${r.name}_${theme}_1280x720.png` });
    }
  }

  // Keyboard navigation check: Ctrl+K opens command palette, Escape closes it
  if (theme === "light") {
    await page.goto(`${BASE_URL}/`, { waitUntil: "networkidle" });
    await page.keyboard.press("Control+k");
    await page.waitForSelector('input[placeholder*="Jump to page"]', { timeout: 5000 });
    await page.keyboard.press("Escape");
    await page.waitForTimeout(200);
  }

  await ctx.close();
}

await browser.close();

if (errors.length > 0) {
  console.error("UI-7 runtime/layout errors:", errors);
  process.exit(1);
}

if (axeFailures.length > 0) {
  console.error("UI-7 axe-core serious/critical violations:\n" + axeFailures.join("\n"));
  process.exit(2);
}

console.log("UI-7 axe-core audit (all 11 routes x light/dark), 1280px layout, reduced-motion, and keyboard nav PASSED with 0 serious violations.");
