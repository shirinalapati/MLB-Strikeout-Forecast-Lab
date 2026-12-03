// Capture screenshots of the running site (default: local preview) for visual checks and the report.
//   node scripts/screenshots.mjs <outDir> [baseUrl]
import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";

const [out = "shots", base = "http://localhost:4174/"] = process.argv.slice(2);
mkdirSync(out, { recursive: true });
const pages = [
  ["overview", "#/", 1366, 900],
  ["accuracy", "#/accuracy", 1366, 900],
  ["accuracy-full", "#/accuracy", 1366, 900, true],
  ["pitcher-2026", "#/accuracy/663568", 1366, 900, true],
  ["forecasts", "#/forecasts", 1366, 900],
  ["pitcher", "#/forecasts/694819", 1366, 900, true],
  ["fallback", "#/forecasts/657006", 1366, 900, true],
  ["methods", "#/methods", 1366, 900],
  ["present", "#/present/1", 1280, 720],
  ["present-2", "#/present/2", 1280, 720],
  ["present-3", "#/present/3", 1280, 720],
  ["present-4", "#/present/4", 1280, 720],
  ["present-5", "#/present/5", 1280, 720],
  ["present-6", "#/present/6", 1280, 720],
  ["present-1024", "#/present/4", 1024, 768],
  ["mobile-forecasts", "#/forecasts", 390, 844, true],
  ["mobile-accuracy", "#/accuracy", 390, 844],
];
const browser = await chromium.launch({ channel: "chrome" });
const errors = [];
for (const [name, hash, w, h, full] of pages) {
  const page = await browser.newPage({ viewport: { width: w, height: h }, deviceScaleFactor: 1 });
  page.on("pageerror", (e) => errors.push(`${name}: ${e}`));
  page.on("console", (m) => m.type() === "error" && errors.push(`${name}: ${m.text()}`));
  await page.goto(base + hash, { waitUntil: "networkidle" });
  await page.waitForTimeout(500);
  await page.screenshot({ path: `${out}/${name}.png`, fullPage: !!full });
  await page.close();
}
await browser.close();
if (errors.length) console.log("ERRORS:\n" + errors.join("\n"));
console.log(`wrote ${pages.length} screenshots to ${out}`);
