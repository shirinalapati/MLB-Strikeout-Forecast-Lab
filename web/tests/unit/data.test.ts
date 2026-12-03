// Unit tests for the helpers the views rely on, run against the exported data files.
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { mae, normalize, searchForecasts, type AccuracyRow, type Exclusion, type ForecastRow, type Summary } from "../../src/data";
import { int, k1, signed } from "../../src/format";
import { closer, largestMisses, roleChanged, LARGEST_N } from "../../src/views/Accuracy";

const read = <T>(name: string): T => JSON.parse(readFileSync(new URL(`../../public/data/${name}`, import.meta.url), "utf8")) as T;
const accuracy = read<AccuracyRow[]>("accuracy_2026.json");
const forecasts = read<ForecastRow[]>("forecasts_2027.json");
const exclusions = read<Exclusion[]>("exclusions.json");
const summary = read<Summary>("summary.json");

describe("format", () => {
  it("uses the typographic minus for negative numbers", () => {
    expect(k1(-0.47)).toBe("−0.5");
    expect(k1(2.51)).toBe("2.5");
    expect(int(-1234)).toBe("−1,234");
    expect(signed(-3.44)).toBe("−3.4");
    expect(signed(5.61)).toBe("+5.6");
    expect(k1(null)).toBe("–");
  });
});

describe("mae", () => {
  it("is the mean absolute difference to the actual total", () => {
    const rows = [
      { A: 10, D: 12, actualK: 11 },
      { A: 0, D: 4, actualK: 8 },
    ] as AccuracyRow[];
    expect(mae(rows, "A")).toBeCloseTo((1 + 8) / 2);
    expect(mae(rows, "D")).toBeCloseTo((1 + 4) / 2);
    expect(Number.isNaN(mae([], "D"))).toBe(true);
  });

  it("matches the pipeline's 2026 results on the exported rows", () => {
    expect(accuracy.length).toBe(summary.test2026.n);
    expect(mae(accuracy, "A")).toBeCloseTo(summary.test2026.A.mae, 3); // the export rounds to 4 decimals
    expect(mae(accuracy, "D")).toBeCloseTo(summary.test2026.D.mae, 3);
    expect(mae(accuracy, "B")).toBeCloseTo(summary.test2026.B.mae, 3);
  });
});

describe("closer", () => {
  it("counts wins, ties and losses exactly as the paired test", () => {
    const tally = { model: 0, baseline: 0, tie: 0 };
    accuracy.forEach((r) => tally[closer(r)]++);
    expect(tally.model).toBe(summary.paired.model_closer);
    expect(tally.baseline).toBe(summary.paired.baseline_closer);
    expect(tally.tie).toBe(summary.paired.ties);
  });
});

describe("largest misses", () => {
  it("agrees with the counts computed by the pipeline", () => {
    const top = largestMisses(accuracy);
    const lm = summary.largestMisses;
    expect(top.length).toBe(LARGEST_N);
    expect(lm.n).toBe(LARGEST_N);
    expect(top.filter(roleChanged).length).toBe(lm.roleChange);
    expect(top.filter((r) => r.status === "verified_zero").length).toBe(lm.didNotPitch);
    expect(accuracy.filter(roleChanged).length).toBe(lm.playedRoleChange);
    expect(Math.abs(top[top.length - 1].miss)).toBeCloseTo(lm.minAbsMiss, 1);
  });

  it("never counts a pitcher who did not pitch as a role change", () => {
    expect(accuracy.filter((r) => r.status === "verified_zero").some(roleChanged)).toBe(false);
  });
});

describe("outcome split", () => {
  it("adds up to the whole test season", () => {
    const n = summary.byOutcome.reduce((s, g) => s + g.n, 0);
    expect(n).toBe(summary.test2026.n);
    const played = summary.byOutcome.find((g) => g.target_status === "played")!;
    expect(played.n).toBe(summary.test2026.n_played);
    expect(mae(accuracy.filter((r) => r.status === "played"), "D")).toBeCloseTo(played.mae_D, 3);
  });
});

describe("searchForecasts", () => {
  it("returns every row for an empty query", () => {
    expect(searchForecasts("   ", forecasts, exclusions).kind).toBe("empty");
  });

  it("finds a starter and a reliever, ignoring case and accents", () => {
    const s = searchForecasts("misiorowski", forecasts, exclusions);
    expect(s.kind).toBe("matches");
    if (s.kind === "matches") expect(s.rows[0].role).toBe("starter");
    const r = searchForecasts("MASON MILLER", forecasts, exclusions);
    expect(r.kind).toBe("matches");
    if (r.kind === "matches") expect(r.rows.some((x) => x.role === "reliever")).toBe(true);
    expect(normalize("José Álvarez")).toBe("jose alvarez");
  });

  it("explains a known exclusion instead of returning nothing", () => {
    const below = searchForecasts("Abraham Toro", forecasts, exclusions);
    expect(below.kind).toBe("excluded");
    if (below.kind === "excluded") expect(below.items[0].reason).toBe("below threshold");
    const outside = searchForecasts("Achter", forecasts, exclusions);
    expect(outside.kind).toBe("excluded");
    if (outside.kind === "excluded") expect(outside.items[0].reason).toBe("outside pool");
  });

  it("reports an unknown name", () => {
    expect(searchForecasts("Zzyzx Notapitcher", forecasts, exclusions).kind).toBe("unknown");
  });
});

describe("2027 forecasts", () => {
  it("cover the eligible pool once each, with ordered, non-negative ranges", () => {
    expect(forecasts.length).toBe(summary.forecast2027.n);
    expect(new Set(forecasts.map((r) => r.pid)).size).toBe(forecasts.length);
    for (const r of forecasts) {
      expect(r.lo).toBeGreaterThanOrEqual(0);
      expect(r.lo).toBeLessThanOrEqual(r.k + 1e-6);
      expect(r.k).toBeLessThanOrEqual(r.hi + 1e-6);
    }
  });

  it("never forecast an excluded pitcher", () => {
    const ids = new Set(forecasts.map((r) => r.pid));
    expect(exclusions.some((e) => ids.has(e.pid))).toBe(false);
  });
});
