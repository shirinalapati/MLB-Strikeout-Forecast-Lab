// End-to-end checks of the built site: lookups, filters, exclusions, drill-down, presentation controls,
// mobile layout and downloads. Expected numbers are read from the site's own data files.
import { expect, test, type Page } from "@playwright/test";

type Json = Record<string, any>;
const getJson = async (page: Page, name: string): Promise<any> => (await page.request.get(`./data/${name}`)).json();
const k1 = (x: number) => (x < 0 ? "−" : "") + Math.abs(x).toFixed(1);

test.beforeEach(async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  (page as any)._errors = errors;
});
test.afterEach(async ({ page }) => {
  expect((page as any)._errors as string[]).toEqual([]);
});

test("overview states the 2026 result from the data files", async ({ page }) => {
  await page.goto("./#/");
  const s: Json = await getJson(page, "summary.json");
  const answer = page.locator(".answer");
  await expect(answer).toContainText(`missed by ${k1(s.test2026.D.mae)} strikeouts`);
  await expect(answer).toContainText(`against ${k1(s.test2026.A.mae)}`);
  await expect(answer).toContainText(`${k1(s.paired.mean_improvement_k)} fewer per pitcher`);
});

test("starter lookup opens the pitcher's 2027 forecast", async ({ page }) => {
  const fc: Json[] = await (await page.request.get("./data/forecasts_2027.json")).json();
  const top = [...fc].filter((r) => r.role === "starter").sort((a, b) => b.k - a.k)[0];
  await page.goto("./#/forecasts");
  await page.getByTestId("forecast-search").fill(top.name.split(" ").slice(-1)[0]);
  await expect(page.getByTestId("search-status")).toContainText("match");
  await page.getByTestId("forecast-table").getByRole("link", { name: top.name }).click();
  await expect(page).toHaveURL(new RegExp(`#/forecasts/${top.pid}$`));
  await expect(page.locator("h1")).toHaveText(top.name);
  await expect(page.locator("main")).toContainText(k1(top.k));
  await expect(page.locator("main")).toContainText("not a forecast"); // the hypothetical control is labelled
});

test("reliever lookup shows the projection and range in the table", async ({ page }) => {
  const fc: Json[] = await (await page.request.get("./data/forecasts_2027.json")).json();
  const rel = [...fc].filter((r) => r.role === "reliever").sort((a, b) => b.k - a.k)[0];
  await page.goto("./#/forecasts");
  await page.getByTestId("forecast-search").fill(rel.name);
  const row = page.getByTestId("forecast-table").locator("tbody tr").first();
  await expect(row).toContainText(rel.name);
  await expect(row).toContainText(k1(rel.k));
  await expect(row).toContainText(`${k1(rel.lo)}–${k1(rel.hi)}`);
});

test("role filter keeps only that role", async ({ page }) => {
  await page.goto("./#/forecasts");
  await page.getByRole("group", { name: "Role" }).getByRole("button", { name: "Reliever" }).click();
  const roles = await page.getByTestId("forecast-table").locator("tbody tr td:nth-child(2)").allInnerTexts();
  expect(roles.length).toBeGreaterThan(0);
  expect(new Set(roles)).toEqual(new Set(["Reliever"]));
});

test("a known exclusion is explained, and an unknown name is reported", async ({ page }) => {
  await page.goto("./#/forecasts");
  const search = page.getByTestId("forecast-search");
  await search.fill("Abraham Toro");
  await expect(page.getByTestId("search-status")).toContainText("No 2027 forecast");
  await expect(page.getByTestId("search-status")).toContainText("below the threshold");
  await search.fill("Achter");
  await expect(page.getByTestId("search-status")).toContainText("outside the pool");
  await search.fill("Zzyzx Notapitcher");
  await expect(page.getByTestId("search-status")).toContainText("No pitcher named");
  await expect(page.getByTestId("forecast-table")).toContainText("No pitchers match these filters.");
});

test("empty result when a search and a role filter do not overlap", async ({ page }) => {
  const fc: Json[] = await (await page.request.get("./data/forecasts_2027.json")).json();
  const rel = [...fc].filter((r) => r.role === "reliever").sort((a, b) => b.k - a.k)[0];
  await page.goto("./#/forecasts");
  await page.getByTestId("forecast-search").fill(rel.name);
  await page.getByRole("group", { name: "Role" }).getByRole("button", { name: "Opener" }).click();
  await expect(page.getByTestId("forecast-table")).toContainText("No pitchers match these filters.");
});

test("2026 drill-down shows the frozen forecast, the actual total and the miss", async ({ page }) => {
  const s: Json = await getJson(page, "summary.json");
  const acc: Json[] = await (await page.request.get("./data/accuracy_2026.json")).json();
  const c = acc.find((r) => r.pid === s.cases.reliever.pid)!;
  await page.goto("./#/accuracy");
  await expect(page.getByTestId("largest-misses")).toContainText(`${s.largestMisses.roleChange} involved a role change`);
  await page.getByRole("searchbox", { name: "Filter by pitcher name" }).fill(c.name);
  await page.getByTestId("accuracy-table").getByRole("link", { name: c.name }).click();
  await expect(page).toHaveURL(new RegExp(`#/accuracy/${c.pid}$`));
  const main = page.locator("main");
  await expect(main).toContainText(k1(c.D));
  await expect(main).toContainText(String(c.actualK));
});

test("presentation: keys, direct link, refresh, notes and exit", async ({ page }) => {
  await page.goto("./#/present/1");
  const present = page.getByTestId("present");
  const progress = page.getByTestId("progress");
  await expect(present).toHaveAttribute("data-slide", "1");
  await page.keyboard.press("ArrowRight");
  await expect(page).toHaveURL(/#\/present\/2$/);
  await expect(progress).toHaveText("2 / 6");
  await page.keyboard.press("End");
  await expect(page).toHaveURL(/#\/present\/6$/);
  await page.keyboard.press("ArrowRight"); // pressed at once: must still stay on the last slide
  await expect(progress).toHaveText("6 / 6");
  await expect(page).toHaveURL(/#\/present\/6$/);
  await page.keyboard.press("Home");
  await expect(page).toHaveURL(/#\/present\/1$/);
  await expect(progress).toHaveText("1 / 6");
  for (let k = 0; k < 3; k++) await page.keyboard.press("ArrowRight"); // rapid presses advance one slide each
  await expect(progress).toHaveText("4 / 6");
  await page.goto("./#/present/4");
  await page.reload();
  await expect(present).toHaveAttribute("data-slide", "4");
  await expect(page.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "4");
  await page.keyboard.press("n");
  await expect(page.getByTestId("notes")).toBeVisible();
  await page.keyboard.press("n");
  await expect(page.getByTestId("notes")).toHaveCount(0);
  await page.goto("./#/present/99");
  await expect(page).toHaveURL(/#\/present\/6$/); // out-of-range links are clamped
  await page.keyboard.press("Escape");
  await expect(page).toHaveURL(/#\/$/);
});

test.describe("phone", () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });
  for (const route of ["#/", "#/accuracy", "#/forecasts", "#/methods", "#/present/4"]) {
    test(`no sideways scrolling on ${route}`, async ({ page }) => {
      await page.goto(`./${route}`);
      await page.waitForLoadState("networkidle");
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      expect(overflow).toBeLessThanOrEqual(1);
    });
  }
});

test("presentation stopwatch: start, keeps running across slides and refresh, pause, reset", async ({ page }) => {
  await page.goto("/#/present/1");
  const time = page.getByTestId("stopwatch-time");
  await expect(time).toContainText("0:00");
  await page.keyboard.press("t");
  await expect(page.getByTestId("stopwatch-toggle")).toHaveText("Pause (T)");
  await page.waitForTimeout(1300);
  await page.keyboard.press("ArrowRight");
  await expect(page.getByTestId("progress")).toHaveText("2 / 6");
  await expect(time).not.toContainText("0:00 ");
  await page.reload();
  await expect(page.getByTestId("stopwatch-toggle")).toHaveText("Pause (T)");
  await page.keyboard.press("t");
  await expect(page.getByTestId("stopwatch-toggle")).toHaveText("Resume (T)");
  const paused = await time.textContent();
  await page.waitForTimeout(1200);
  await expect(time).toHaveText(paused!);
  await page.getByRole("button", { name: "Reset stopwatch" }).click();
  await expect(time).toContainText("0:00");
  await expect(page.getByTestId("stopwatch-toggle")).toHaveText("Start (T)");
});

test("downloads: CSV, report and slides", async ({ page }) => {
  const fc: Json[] = await (await page.request.get("./data/forecasts_2027.json")).json();
  const csv = await page.request.get("./downloads/forecasts_2027.csv");
  expect(csv.status()).toBe(200);
  const lines = (await csv.text()).trim().split("\n");
  expect(lines[0]).toContain("pid");
  expect(lines.length - 1).toBe(fc.length);
  for (const pdf of ["./report.pdf", "./slides.pdf"]) {
    const r = await page.request.get(pdf);
    expect(r.status()).toBe(200);
    expect(r.headers()["content-type"]).toContain("pdf");
  }
  await page.goto("./#/forecasts");
  const [download] = await Promise.all([page.waitForEvent("download"), page.getByTestId("download-forecasts").click()]);
  expect(download.suggestedFilename()).toBe("forecasts_2027.csv");
});
