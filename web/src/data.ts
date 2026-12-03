// Types and loader for the precomputed, versioned JSON written by pipeline/export_web.py.
// The app never computes a published metric itself except where it says so (filtered subsets),
// and it never calls an API: every file below is static.
import { useEffect, useState } from "react";

export type Role = "starter" | "reliever" | "mixed" | "opener";
export const ROLES: Role[] = ["starter", "reliever", "mixed", "opener"];
export const BANDS = ["100-299 BF", "300-999 BF", "1,000-2,999 BF", "3,000+ BF"] as const;

export interface AccuracyRow {
  pid: string;
  name: string;
  role: Role;
  roleSource: string;
  exp: string;
  careerBf: number;
  age: number | null;
  fallback: boolean;
  prevBf: number;
  prevK: number;
  prevRate: number | null;
  bfHat: number;
  rateHat: number;
  A: number;
  A0: number;
  B: number;
  C: number;
  D: number;
  lo: number;
  hi: number;
  actualK: number;
  actualBf: number;
  actualRate: number | null;
  status: "played" | "verified_zero";
  actualRole: string | null;
  miss: number;
  missWorkload: number;
  missRate: number | null;
  recentRate: number | null;
  priorRate: number | null;
  priorWeight: number | null;
}

export interface ForecastRow {
  pid: string;
  name: string;
  role: Role;
  roleSource: string;
  exp: string;
  careerBf: number;
  age: number | null;
  fallback: boolean;
  k: number;
  bf: number;
  rate: number;
  lo: number;
  hi: number;
  intervalGroup: string;
  prevK: number;
  prevBf: number;
  prevRate: number | null;
  lastActive: number;
  starterShare: number | null;
  recentRate: number | null;
  priorRate: number;
  priorWeight: number;
  weightedBf: number;
  ageAdj: number;
}

export interface SeasonLine {
  season: number;
  bf: number;
  k: number;
  g: number;
  gs: number;
  rate: number | null;
  src: string;
}

export interface Exclusion {
  pid: string;
  name: string;
  reason: "below threshold" | "outside pool";
  detail: string;
}

export interface ErrorStats {
  mae: number;
  median_ae: number;
  bias: number;
  rmse: number;
}

export interface GroupRow {
  role?: Role;
  experience_band?: string;
  target_status?: "played" | "verified_zero";
  n: number;
  mae_A: number;
  mae_D: number;
  mae_B: number;
  mae_C: number;
  mean_improvement: number;
  improvement_ci95: [number, number];
  median_ae_D: number;
  bias_D: number;
  workload_mae_model: number;
  workload_mae_previous: number;
  verified_zero: number;
  small_group: boolean;
}

export interface Paired {
  n: number;
  mean_improvement_k: number;
  bootstrap95: [number, number];
  median_difference_k: number;
  model_closer: number;
  ties: number;
  baseline_closer: number;
  definition: string;
  wilcoxon_wilcox: { statistic: number; p_value: number; z: number; n_used: number };
  wilcoxon_pratt: { statistic: number; p_value: number; z: number; n_used: number };
  rank_biserial: number;
  sign_test_p: number;
  note: string;
}

export interface Case {
  rule: string;
  pid: string;
  name: string;
  role_median_abs_error: number;
  abs_error: number;
}

export interface Summary {
  test2026: {
    n: number;
    n_played: number;
    n_verified_zero: number;
    actual_mean_k: number;
    A: ErrorStats;
    A0: ErrorStats;
    B: ErrorStats;
    C: ErrorStats;
    D: ErrorStats;
    workload_mae_bf: { model: number; previous_season: number; model_bias: number; previous_bias: number };
    rate_error: { rows_with_bf: number; denominator: string; model_bf_weighted_mae: number; previous_bf_weighted_mae: number; model_median_ae: number; previous_median_ae: number };
    interval80: { rows: number; coverage: number; mean_width: number; below: number; above: number };
    fallback_rows: number;
    unresolved_rows_excluded: number;
  };
  paired: Paired;
  pairedLiteralZero: Paired;
  byRole: GroupRow[];
  byExperience: GroupRow[];
  byOutcome: GroupRow[];
  largestMisses: { n: number; minAbsMiss: number; roleChange: number; didNotPitch: number; sameRole: number; workloadLarger: number; under: number; underCareerBelow1000: number; over: number; overCareer1000Plus: number; played: number; playedRoleChange: number };
  heldout: {
    pooled: { n: number; A: ErrorStats; B: ErrorStats; C: ErrorStats; D: ErrorStats; interval80: { rows: number; coverage: number; mean_width: number; below: number; above: number } };
    bySeason: Record<string, { n: number; A: ErrorStats; B: ErrorStats; C: ErrorStats; D: ErrorStats }>;
  };
  development: { pooled: { n: number; A: ErrorStats; B: ErrorStats; C: ErrorStats; D: ErrorStats }; bySeason: Record<string, { n: number; A: ErrorStats; D: ErrorStats }>; note: string };
  coverage: { target_season: number; pool: number; league_k: number; pool_k_share: number; eligible_50: number; k_share_50: number; eligible_100: number; k_share_100: number; eligible_200: number; k_share_200: number }[];
  selection: {
    rate: { chosen: string; spec: { age: boolean; m: number; w2: number; w3: number }; candidates?: { model: string }[] };
    workload: { chosen: string; spec: Record<string, number | string>; candidates?: { model: string }[] };
    treatment2020: string;
  };
  cases: { starter: Case; reliever: Case };
  forecast2027: { n: number; byRole: { role: Role; count: number; median: number; max: number }[] };
  missedSeason: { seasons: string; n: number; shareNoBf: number; nBig: number; shareNoBfBig: number; p90K: number; nOther: number; shareNoBfOther: number };
  workloadScale: { season: number; starterRule: string; nStarter: number; starterQ: [number, number]; relieverRule: string; nReliever: number; relieverQ: [number, number] };
}

export interface Meta {
  title: string;
  author: string;
  course: string;
  forecastCutoff: string;
  dataRetrieved: string;
  runId: string;
  frozenCommit: string;
  builtFromCommit: string;
  lastCompletedSeason: number;
  forecastSeason: number;
  eligibilityBf: number;
  bootstrapResamples: number;
  bootstrapSeed: number;
  appUrl?: string;
  pool2027: number;
  rows: number;
  links: { repo: string; lab: string; report: string; forecastCsv: string; accuracyCsv: string };
  sources: { name: string; url: string; terms: string; use: string }[];
}

export interface FigureMeta {
  file: string;
  title: string;
  question: string;
  finding: string;
  alt: string;
  design: string;
  mislead: string;
}

export interface Data {
  accuracy: AccuracyRow[];
  forecasts: ForecastRow[];
  history: Record<string, SeasonLine[]>;
  exclusions: Exclusion[];
  summary: Summary;
  meta: Meta;
  figures: FigureMeta[];
  accById: Map<string, AccuracyRow>;
  fcById: Map<string, ForecastRow>;
}

async function getJson<T>(name: string): Promise<T> {
  const r = await fetch(`./data/${name}`);
  if (!r.ok) throw new Error(`Could not load ${name} (${r.status})`);
  return (await r.json()) as T;
}

let cache: Promise<Data> | null = null;

export function loadData(): Promise<Data> {
  if (!cache) {
    cache = Promise.all([
      getJson<AccuracyRow[]>("accuracy_2026.json"),
      getJson<ForecastRow[]>("forecasts_2027.json"),
      getJson<Record<string, SeasonLine[]>>("history.json"),
      getJson<Exclusion[]>("exclusions.json"),
      getJson<Summary>("summary.json"),
      getJson<Meta>("meta.json"),
      getJson<FigureMeta[]>("figures.json"),
    ]).then(([accuracy, forecasts, history, exclusions, summary, meta, figures]) => ({
      accuracy,
      forecasts,
      history,
      exclusions,
      summary,
      meta,
      figures,
      accById: new Map(accuracy.map((r) => [r.pid, r])),
      fcById: new Map(forecasts.map((r) => [r.pid, r])),
    }));
  }
  return cache;
}

export function useData(): { data: Data | null; error: string | null } {
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    loadData()
      .then((d) => live && setData(d))
      .catch((e: unknown) => live && setError(String(e)));
    return () => {
      live = false;
    };
  }, []);
  return { data, error };
}

// ---- small, tested helpers (tests/unit)

export function mae(rows: AccuracyRow[], key: "A" | "A0" | "B" | "C" | "D"): number {
  if (rows.length === 0) return NaN;
  return rows.reduce((s, r) => s + Math.abs(r[key] - r.actualK), 0) / rows.length;
}

export function normalize(s: string): string {
  return s
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9 ]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

export type SearchOutcome =
  | { kind: "empty" }
  | { kind: "matches"; rows: ForecastRow[] }
  | { kind: "excluded"; items: Exclusion[] }
  | { kind: "unknown"; query: string };

/** Search the 2027 forecasts; when nothing matches, explain whether the name is excluded or unknown. */
export function searchForecasts(query: string, rows: ForecastRow[], exclusions: Exclusion[]): SearchOutcome {
  const q = normalize(query);
  if (!q) return { kind: "empty" };
  const hits = rows.filter((r) => normalize(r.name).includes(q));
  if (hits.length) return { kind: "matches", rows: hits };
  const ex = exclusions.filter((e) => normalize(e.name).includes(q));
  if (ex.length) return { kind: "excluded", items: ex.slice(0, 8) };
  return { kind: "unknown", query };
}
