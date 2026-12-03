import { useMemo, useState } from "react";
import { searchForecasts, type Data, type ForecastRow, type Role } from "../data";
import { k1, int, pct, longDate, ROLE_LABEL } from "../format";
import { RangeBar } from "../components/charts";
import { Segmented, SortTable, type Column } from "../components/ui";

type RoleF = "all" | Role;

export default function Forecasts({ data }: { data: Data }) {
  const { meta, summary: s } = data;
  const [role, setRole] = useState<RoleF>("all");
  const [query, setQuery] = useState("");
  const outcome = useMemo(() => searchForecasts(query, data.forecasts, data.exclusions), [query, data.forecasts, data.exclusions]);
  const dupNames = useMemo(() => {
    const c = new Map<string, number>();
    data.forecasts.forEach((r) => c.set(r.name, (c.get(r.name) ?? 0) + 1));
    return new Set([...c].filter(([, n]) => n > 1).map(([n]) => n));
  }, [data.forecasts]);
  const base = outcome.kind === "matches" ? outcome.rows : outcome.kind === "empty" ? data.forecasts : [];
  const rows = base.filter((r) => role === "all" || r.role === role);
  const maxHi = Math.max(...data.forecasts.map((r) => r.hi));
  const label = (r: ForecastRow) => (dupNames.has(r.name) ? `${r.name} (age ${r.age != null ? Math.floor(r.age) : "?"}, ${ROLE_LABEL[r.role].toLowerCase()})` : r.name);

  const columns: Column<ForecastRow>[] = [
    { key: "name", label: "Pitcher", value: (r) => r.name, render: (r) => <a href={`#/forecasts/${r.pid}`}>{label(r)}</a> },
    { key: "role", label: "Role", value: (r) => r.role, render: (r) => ROLE_LABEL[r.role], hideSm: true },
    { key: "k", label: "Projected K", value: (r) => r.k, render: (r) => <strong>{k1(r.k)}</strong>, numeric: true },
    {
      key: "range",
      label: "80% range",
      value: (r) => r.hi - r.lo,
      render: (r) => (
        <span className="range-cell">
          <RangeBar lo={r.lo} hi={r.hi} mid={r.k} max={maxHi} width={120} />
          <span className="range-text">
            {k1(r.lo)}–{k1(r.hi)}
          </span>
        </span>
      ),
      numeric: true,
      title: "Sorts by width of the range",
    },
    { key: "bf", label: "Projected BF", value: (r) => r.bf, render: (r) => int(r.bf), numeric: true, title: "Batters faced", hideSm: true },
    { key: "rate", label: "Projected K rate", value: (r) => r.rate, render: (r) => pct(r.rate), numeric: true, hideSm: true },
    { key: "prevK", label: "2026 K", value: (r) => (r.lastActive === 2026 ? r.prevK : null), render: (r) => (r.lastActive === 2026 ? int(r.prevK) : <span title="Did not pitch in 2026">0*</span>), numeric: true, hideSm: true },
  ];

  return (
    <div className="wrap view">
      <p className="eyebrow">View 2 · 2027 projections</p>
      <h1>How many strikeouts will each pitcher record in 2027?</h1>
      <p className="lead">
        Forecasts for all {s.forecast2027.n} eligible pitchers: anyone who faced an MLB batter in 2025 or 2026 and has at least {meta.eligibilityBf} career
        batters faced. Each forecast is projected batters faced × projected strikeout rate, with an 80% range: in the 2026 test, {pct(s.test2026.interval80.coverage)}{" "}
        of actual totals fell inside their ranges.
      </p>
      <p className="cutoff" data-testid="cutoff">
        Issued {longDate(meta.forecastCutoff)} · data through the {meta.lastCompletedSeason} regular season · run {meta.runId} · these are forecasts, not
        results. The model knows past appearances only, not injuries, contracts or rosters.
      </p>

      <section className="panel">
        <div className="filters">
          <label className="select grow">
            <span className="seg-label">Find a pitcher</span>
            <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Type a name, e.g. Skenes" aria-describedby="search-status" data-testid="forecast-search" />
          </label>
          <Segmented<RoleF>
            label="Role"
            value={role}
            onChange={setRole}
            options={[{ value: "all", label: "All" }, ...(["starter", "reliever", "mixed", "opener"] as Role[]).map((r) => ({ value: r as RoleF, label: ROLE_LABEL[r] }))]}
          />
        </div>
        <div id="search-status" aria-live="polite" className="search-status" data-testid="search-status">
          {outcome.kind === "matches" && (
            <p>
              {outcome.rows.length} pitcher{outcome.rows.length === 1 ? "" : "s"} match “{query}”{role !== "all" && rows.length !== outcome.rows.length ? ` (${rows.length} with the role filter)` : ""}.
            </p>
          )}
          {outcome.kind === "excluded" && (
            <div className="explain">
              <p>
                <strong>No 2027 forecast for “{query}”.</strong> {outcome.items.length === 1 ? "This pitcher is" : "These pitchers are"} not forecast:
              </p>
              <ul>
                {outcome.items.map((e) => (
                  <li key={e.pid}>
                    <strong>{e.name}</strong>: {e.reason === "below threshold" ? "below the threshold" : "outside the pool"}: {e.detail}.
                  </li>
                ))}
              </ul>
              <p className="muted small">
                Forecasts cover pitchers who faced at least one MLB batter in 2025 or 2026 and have {meta.eligibilityBf}+ career batters faced. Pitchers
                below the threshold are too new to forecast reliably; pitchers outside the pool have not pitched in MLB for two seasons.
              </p>
            </div>
          )}
          {outcome.kind === "unknown" && (
            <div className="explain">
              <p>
                <strong>No pitcher named “{outcome.query}”</strong> is in the 2027 forecasts or the list of excluded pitchers (players who last pitched
                in 2016–2024, or are under the threshold).
              </p>
              <p className="muted small">
                Check the spelling. Position players, pitchers who have never faced an MLB batter, and pitchers last seen before 2016 are not listed.
              </p>
            </div>
          )}
        </div>
        <SortTable rows={rows} columns={columns} initialSort={{ key: "k", dir: "desc" }} rowKey={(r) => r.pid} caption="2027 strikeout forecasts" testId="forecast-table" />
        <p className="small muted">
          * 0 in 2026: did not pitch in MLB in 2026; his inputs come from 2025. For such pitchers the median forecast is low because{" "}
          {pct(s.missedSeason.shareNoBf, 0)} of {int(s.missedSeason.n)} similar cases since 2010 did not pitch in the next season either; the range shows
          what a return could look like.
        </p>
        <p className="downloads">
          <a href={`./${meta.links.forecastCsv}`} download data-testid="download-forecasts">
            Download all 2027 forecasts (CSV)
          </a>
        </p>
      </section>

      <section className="panel">
        <h2>Reading a forecast</h2>
        <div className="cards3">
          <div className="card">
            <h3>Projected K</h3>
            <p>The middle of the forecast: about half of outcomes should land above it and half below. It is not a ceiling or a goal.</p>
          </div>
          <div className="card">
            <h3>80% range</h3>
            <p>
              Built from the model's past misses for similar pitchers. In 2026, {pct(s.test2026.interval80.below)} of pitchers finished below their range
              and {pct(s.test2026.interval80.above)} above it. Average width: {k1(s.test2026.interval80.mean_width)} strikeouts.
            </p>
          </div>
          <div className="card">
            <h3>Projected BF × K rate</h3>
            <p>
              Batters faced (BF) counts chances; K rate is the share of those batters struck out. Their product is the projection, rounded here for
              display.
            </p>
          </div>
        </div>
      </section>
    </div>
  );
}
