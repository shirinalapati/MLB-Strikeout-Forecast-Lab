import { useMemo, useState } from "react";
import { BANDS, mae, type AccuracyRow, type Data, type Role } from "../data";
import { k0, k1, int, pct, pval, signed, ROLE_LABEL, longDate } from "../format";
import { go } from "../router";
import { Dumbbell, PredVsActual, VariantBars } from "../components/charts";
import { Segmented, SortTable, Stat, type Column } from "../components/ui";

type RoleF = "all" | Role;
type OutF = "all" | "played" | "verified_zero";

export function closer(r: AccuracyRow): "model" | "baseline" | "tie" {
  const a = Math.abs(r.A - r.actualK);
  const d = Math.abs(r.D - r.actualK);
  return Math.abs(a - d) < 1e-9 ? "tie" : d < a ? "model" : "baseline";
}

/** How many of the largest misses are summarized, and how many are listed. */
export const LARGEST_N = 50;
const LIST_N = 15;

/** A pitcher who pitched in 2026 in a different role from his preseason role (same rule, applied to 2026). */
export function roleChanged(r: AccuracyRow): boolean {
  return r.status === "played" && r.actualRole != null && r.actualRole !== r.role;
}

export function largestMisses(rows: AccuracyRow[], n = LARGEST_N): AccuracyRow[] {
  return [...rows].sort((a, b) => Math.abs(b.miss) - Math.abs(a.miss) || a.name.localeCompare(b.name)).slice(0, n);
}

const role2026 = (r: AccuracyRow) => (r.status === "verified_zero" ? "did not pitch" : (ROLE_LABEL[r.actualRole ?? ""] ?? r.actualRole ?? "–").toLowerCase());

export default function Accuracy({ data }: { data: Data }) {
  const { summary: s, meta } = data;
  const t = s.test2026;
  const p = s.paired;
  const [role, setRole] = useState<RoleF>("all");
  const [band, setBand] = useState<string>("all");
  const [out, setOut] = useState<OutF>("all");
  const [query, setQuery] = useState("");

  const rows = useMemo(
    () =>
      data.accuracy.filter(
        (r) =>
          (role === "all" || r.role === role) &&
          (band === "all" || r.exp === band) &&
          (out === "all" || r.status === out) &&
          (!query || r.name.toLowerCase().includes(query.toLowerCase())),
      ),
    [data.accuracy, role, band, out, query],
  );
  const filtered = role !== "all" || band !== "all" || out !== "all" || !!query;
  const fA = mae(rows, "A");
  const fD = mae(rows, "D");
  const wins = rows.filter((r) => closer(r) === "model").length;
  const losses = rows.filter((r) => closer(r) === "baseline").length;
  const cases = [
    { pid: s.cases.starter.pid, label: `${s.cases.starter.name} (starter case)` },
    { pid: s.cases.reliever.pid, label: `${s.cases.reliever.name} (reliever case)` },
  ];
  const roleRows = [...s.byRole].sort((a, b) => ["starter", "reliever", "mixed", "opener"].indexOf(a.role!) - ["starter", "reliever", "mixed", "opener"].indexOf(b.role!));
  const expRows = [...s.byExperience].sort((a, b) => BANDS.indexOf(a.experience_band as (typeof BANDS)[number]) - BANDS.indexOf(b.experience_band as (typeof BANDS)[number]));
  const nOpeners = s.byRole.find((g) => g.role === "opener")?.n ?? 0;
  const pitched = s.byOutcome.find((g) => g.target_status === "played");
  const dnp = s.byOutcome.find((g) => g.target_status === "verified_zero");
  const top = useMemo(() => largestMisses(data.accuracy), [data.accuracy]);
  const topChanged = top.filter(roleChanged).length;
  const topDnp = top.filter((r) => r.status === "verified_zero").length;
  const topWorkload = top.filter((r) => Math.abs(r.missWorkload) > Math.abs(r.missRate ?? 0)).length;
  const playedRows = data.accuracy.filter((r) => r.status === "played");
  const playedChanged = playedRows.filter(roleChanged).length;
  const topPlayed = top.length - topDnp;

  const columns: Column<AccuracyRow>[] = [
    { key: "name", label: "Pitcher", value: (r) => r.name, render: (r) => <a href={`#/accuracy/${r.pid}`}>{r.name}</a> },
    { key: "role", label: "Preseason role", value: (r) => r.role, render: (r) => ROLE_LABEL[r.role], hideSm: true },
    { key: "D", label: "Model forecast", value: (r) => r.D, render: (r) => k1(r.D), numeric: true },
    { key: "A", label: "Baseline", value: (r) => r.A, render: (r) => int(r.A), numeric: true, title: "Previous season's strikeouts" },
    { key: "actual", label: "Actual 2026", value: (r) => r.actualK, render: (r) => (r.status === "verified_zero" ? <span title="Did not pitch in MLB in 2026">0 (did not pitch)</span> : int(r.actualK)), numeric: true },
    { key: "miss", label: "Model miss", value: (r) => r.miss, render: (r) => signed(r.miss), numeric: true, title: "Actual minus model forecast" },
    {
      key: "gain",
      label: "Baseline error − model error",
      value: (r) => Math.abs(r.A - r.actualK) - Math.abs(r.D - r.actualK),
      render: (r) => signed(Math.abs(r.A - r.actualK) - Math.abs(r.D - r.actualK)),
      numeric: true,
      title: "Positive: the model was closer",
      hideSm: true,
    },
  ];

  return (
    <div className="wrap view">
      <p className="eyebrow">View 1 · Historical accuracy</p>
      <h1>How accurate were the frozen 2026 forecasts?</h1>
      <p className="lead">
        Forecasts for all {t.n} eligible pitchers were made with data through the 2025 season and saved (commit {meta.frozenCommit}) before any 2026
        result was scored. This page compares them with what happened in 2026 and with the simple baseline of repeating each pitcher's previous
        season. The test was run after the season ended ({longDate(meta.forecastCutoff)}), so it is a retrospective held-out test, scored once.
      </p>
      <div className="badges">
        <span className="badge badge-test">Held-out test · 2026 · scored once</span>
        <span className="badge">Earlier held-out · 2023–2025</span>
        <span className="badge badge-dev">Development · 2010–2019, 2021–2022 (used to choose settings)</span>
      </div>

      <section className="stats" aria-label="2026 headline results">
        <Stat label="Model: average miss (MAE)" value={`${k1(t.D.mae)} K`} sub={`median miss ${k1(t.D.median_ae)} K · bias ${signed(t.D.bias)} K`} accent="D" />
        <Stat label="Baseline: average miss (MAE)" value={`${k1(t.A.mae)} K`} sub={`median miss ${k1(t.A.median_ae)} K · bias ${signed(t.A.bias)} K`} accent="A" />
        <Stat
          label="Difference per pitcher"
          value={`${k1(p.mean_improvement_k)} K`}
          sub={`95% bootstrap interval ${k1(p.bootstrap95[0])} to ${k1(p.bootstrap95[1])} K`}
        />
        <Stat label="Pitchers scored" value={int(t.n)} sub={`${int(t.n_played)} pitched · ${int(t.n_verified_zero)} did not pitch (counted as 0)`} />
      </section>
      <p className="note">
        The model was closer for <strong>{p.model_closer}</strong> pitchers, the baseline for <strong>{p.baseline_closer}</strong>, with {p.ties} ties. A
        Wilcoxon signed-rank test ({pval(p.wilcoxon_wilcox.p_value)}, n = {p.wilcoxon_wilcox.n_used} non-tied pairs) says the paired differences are not
        centred on zero; it is not a test of the mean, which is what the bootstrap interval above describes. The model's 80% ranges contained{" "}
        {pct(t.interval80.coverage)} of actual 2026 totals (no recalibration). Repeating the previous season with a literal zero after a missed season
        would have scored {k1(t.A0.mae)} K; the model still beat it by {k1(s.pairedLiteralZero.mean_improvement_k)} K [{k1(s.pairedLiteralZero.bootstrap95[0])},{" "}
        {k1(s.pairedLiteralZero.bootstrap95[1])}].
      </p>

      <section className="panel" aria-labelledby="filters-h">
        <h2 id="filters-h" className="sr-only">
          Filters
        </h2>
        <div className="filters">
          <Segmented<RoleF>
            label="Role"
            value={role}
            onChange={setRole}
            options={[{ value: "all", label: "All" }, ...(["starter", "reliever", "mixed", "opener"] as Role[]).map((r) => ({ value: r as RoleF, label: ROLE_LABEL[r] }))]}
          />
          <label className="select">
            <span className="seg-label">Career batters faced</span>
            <select value={band} onChange={(e) => setBand(e.target.value)}>
              <option value="all">All</option>
              {BANDS.map((b) => (
                <option key={b} value={b}>
                  {b}
                </option>
              ))}
            </select>
          </label>
          <Segmented<OutF>
            label="2026 outcome"
            value={out}
            onChange={setOut}
            options={[
              { value: "all", label: "All" },
              { value: "played", label: "Pitched" },
              { value: "verified_zero", label: "Did not pitch" },
            ]}
          />
          <label className="select">
            <span className="seg-label">Name</span>
            <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="e.g. Legumina" aria-label="Filter by pitcher name" />
          </label>
        </div>
        <p className="filter-summary" aria-live="polite" data-testid="filter-summary">
          {filtered ? "Filtered: " : "All pitchers: "}
          <strong>{rows.length}</strong> pitchers · model MAE <strong>{k1(fD)} K</strong> · baseline MAE <strong>{k1(fA)} K</strong> ·
          difference <strong>{rows.length ? k1(fA - fD) : "–"} K</strong> · model closer for {wins}, baseline for {losses}
          {filtered && " (computed in your browser from the same frozen rows; small groups are noisy)"}
        </p>
        <div className="two-col">
          <figure>
            <figcaption>
              <strong>Baseline</strong>: previous season's strikeouts
            </figcaption>
            <PredVsActual rows={rows} variant="A" highlight={cases} onSelect={(pid) => go(`/accuracy/${pid}`)} />
          </figure>
          <figure>
            <figcaption>
              <strong>Model</strong>: forecast workload × forecast rate
            </figcaption>
            <PredVsActual rows={rows} variant="D" highlight={cases} onSelect={(pid) => go(`/accuracy/${pid}`)} />
          </figure>
        </div>
        <p className="chart-note">
          Each dot is a pitcher; distance from the dashed line is the miss. Pitchers who did not pitch in 2026 sit on the bottom edge. Click a dot for the
          pitcher's details. The labelled cases were picked by a rule fixed before scoring: the starter and reliever whose miss was closest to their
          role's median miss.
        </p>
      </section>

      <section className="panel">
        <h2>Where does the model help?</h2>
        <p className="muted">All {t.n} test pitchers. Improvement = baseline error − model error, averaged, with a 95% bootstrap interval.</p>
        <div className="two-col">
          <figure>
            <figcaption>By preseason role</figcaption>
            <Dumbbell rows={roleRows} labelKey="role" />
          </figure>
          <figure>
            <figcaption>By career batters faced before 2026</figcaption>
            <Dumbbell rows={expRows} labelKey="experience_band" />
          </figure>
        </div>
        <p className="chart-note">
          The gain is clear for starters and relievers and grows with experience; for pitchers with 100–299 career batters faced there is no evidence of
          a gain. The {nOpeners} openers are too few to judge.
        </p>
      </section>

      {pitched && dnp && (
        <section className="panel" data-testid="largest-misses">
          <h2>Where did the model miss most?</h2>
          <h3 className="h3-tight">Pitchers who pitched in 2026 and pitchers who did not</h3>
          <p>
            This split uses what happened in 2026, so it explains the result; a forecaster could not know it in advance. For the{" "}
            <strong>{int(pitched.n)}</strong> pitchers who pitched, the model's average miss was <strong>{k1(pitched.mae_D)} K</strong> against{" "}
            {k1(pitched.mae_A)} K for the baseline: {k1(pitched.mean_improvement)} K closer, 95% interval {k1(pitched.improvement_ci95[0])} to{" "}
            {k1(pitched.improvement_ci95[1])} K{pitched.improvement_ci95[0] <= 0 ? ", which includes zero" : ""}. For the{" "}
            <strong>{int(dnp.n)}</strong> who did not pitch, the baseline still predicted their previous season (average miss {k1(dnp.mae_A)} K), while the
            model's lower workload forecasts missed by {k1(dnp.mae_D)} K. Most of the overall gain comes from that group: the model is better at
            expecting less playing time, not at predicting how many strikeouts an active pitcher will record.
          </p>
          <h3 className="h3-tight">The {LARGEST_N} largest misses</h3>
          <p>
            Each of these misses was {k0(Math.abs(top[top.length - 1]?.miss ?? 0))} K or more. <strong>{topChanged}</strong> involved a role change (the
            pitcher's 2026 role differed from his preseason role), <strong>{topDnp}</strong> were pitchers who did not pitch in 2026, and{" "}
            {top.length - topChanged - topDnp} kept their role. Among all {int(playedRows.length)} pitchers who pitched, {int(playedChanged)} (
            {pct(playedChanged / playedRows.length, 0)}) changed role, so role changes are {topPlayed && topChanged / topPlayed > playedChanged / playedRows.length ? "somewhat more common" : "not more common"}{" "}
            among the largest misses ({pct(topPlayed ? topChanged / topPlayed : 0, 0)} of those who pitched). In {topWorkload} of the {LARGEST_N}, the workload
            part of the miss was larger than the rate part.
          </p>
          <div className="table-wrap">
            <table data-testid="largest-misses-table">
              <caption className="sr-only">The {LIST_N} largest misses of the model in 2026</caption>
              <thead>
                <tr>
                  <th scope="col">Pitcher</th>
                  <th scope="col" className="hide-sm">Role: preseason → 2026</th>
                  <th scope="col" className="num">Forecast</th>
                  <th scope="col" className="num">Actual</th>
                  <th scope="col" className="num" title="Actual minus model forecast">Miss</th>
                  <th scope="col" className="num hide-sm">Workload part</th>
                  <th scope="col" className="num hide-sm">Rate part</th>
                </tr>
              </thead>
              <tbody>
                {top.slice(0, LIST_N).map((r) => (
                  <tr key={r.pid}>
                    <td>
                      <a href={`#/accuracy/${r.pid}`}>{r.name}</a>
                      <span className="show-sm small muted">
                        {ROLE_LABEL[r.role]} → {role2026(r)}
                        {roleChanged(r) && " (role change)"}
                      </span>
                    </td>
                    <td className="hide-sm">
                      {ROLE_LABEL[r.role]} → {role2026(r)}
                      {roleChanged(r) && <strong className="tag-inline">role change</strong>}
                    </td>
                    <td className="num">{k1(r.D)}</td>
                    <td className="num">
                      {r.status === "verified_zero" ? (
                        <>
                          0<span className="hide-sm"> (did not pitch)</span>
                        </>
                      ) : (
                        int(r.actualK)
                      )}
                    </td>
                    <td className="num">{signed(r.miss)}</td>
                    <td className="num hide-sm">{signed(r.missWorkload)}</td>
                    <td className="num hide-sm">{r.missRate == null ? "–" : signed(r.missRate)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="chart-note">
            Miss = actual − forecast; workload part + rate part = miss. The 2026 role uses the same rule as the preseason role (share of batters faced in
            starts), applied to the 2026 season. The full list is in the table below; sort it by “Model miss”.
          </p>
        </section>
      )}

      <section className="panel">
        <h2>Which half of the model does the work?</h2>
        <p className="muted">
          Four variants on exactly the same pitchers. B and C swap in one half of the model at a time.
        </p>
        <VariantBars
          periods={[
            { label: "Development", sub: "2010–19, 21–22", n: s.development.pooled.n, values: { A: s.development.pooled.A.mae, B: s.development.pooled.B.mae, C: s.development.pooled.C.mae, D: s.development.pooled.D.mae }, note: "used to choose settings (optimistic)" },
            { label: "Earlier held-out", sub: "2023–2025", n: s.heldout.pooled.n, values: { A: s.heldout.pooled.A.mae, B: s.heldout.pooled.B.mae, C: s.heldout.pooled.C.mae, D: s.heldout.pooled.D.mae } },
            { label: "Test", sub: "2026", n: t.n, values: { A: t.A.mae, B: t.B.mae, C: t.C.mae, D: t.D.mae } },
          ]}
        />
        <p className="chart-note">
          Forecasting workload (B) captures the whole gain; forecasting only the rate (C) does not beat the baseline. B was{" "}
          {t.B.mae < t.D.mae ? "slightly better than" : "no better than"} the full model in 2026 ({k1(t.B.mae)} vs {k1(t.D.mae)} K) and{" "}
          {s.heldout.pooled.B.mae < s.heldout.pooled.D.mae ? "also slightly better" : "no better"} in 2023–2025 ({k1(s.heldout.pooled.B.mae)} vs{" "}
          {k1(s.heldout.pooled.D.mae)} K). The development seasons were used to choose settings, so they show the pattern but are not evidence.
        </p>
      </section>

      <section className="panel">
        <h2>Every 2026 forecast</h2>
        <p className="muted">Sort by any column; select a name for the pitcher's inputs, forecast and miss breakdown. Uses the filters above.</p>
        <SortTable rows={rows} columns={columns} initialSort={{ key: "D", dir: "desc" }} rowKey={(r) => r.pid} caption="2026 forecasts and outcomes" testId="accuracy-table" />
        <p className="downloads">
          <a href={`./${meta.links.accuracyCsv}`} download>
            Download the 2026 accuracy table (CSV)
          </a>
        </p>
      </section>
    </div>
  );
}
