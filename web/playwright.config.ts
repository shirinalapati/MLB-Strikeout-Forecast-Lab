import { defineConfig } from "@playwright/test";

// Runs against the local production build by default (npm run build first; the preview server is started if needed).
// Set BASE_URL to test the deployed site, e.g. BASE_URL=https://mlb-strikeout-forecast-lab.vercel.app npm run e2e
const external = process.env.BASE_URL;
const baseURL = (external ?? "http://localhost:4174").replace(/\/$/, "");

export default defineConfig({
  testDir: "tests/e2e",
  timeout: 30_000,
  fullyParallel: false,
  workers: 1,
  reporter: [["list"]],
  use: { baseURL, channel: "chrome", viewport: { width: 1280, height: 800 }, trace: "off" },
  webServer: external
    ? undefined
    : { command: "npm run preview", url: "http://localhost:4174", reuseExistingServer: true, timeout: 30_000 },
});
