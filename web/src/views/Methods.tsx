import type { Data } from "../data";
import { k1, int, pct, longDate } from "../format";

export default function Methods({ data }: { data: Data }) {
  const { meta, summary: s, figures } = data;
  const r = s.selection.rate.spec;
  const cov26 = s.coverage[s.coverage.length - 1];
  const repo = meta.links.repo;
  return (
    <div className="wrap view prose">
      <p className="eyebrow">Methods & data</p>
      <h1>How the forecasts were made and checked</h1>

      <h2>Question and target</h2>
      <p>
        The target is a pitcher's total MLB regular-season strikeouts in the target season, whatever his role (starter, reliever, opener or a mix). A
        pitcher who does not appear counts as zero; the forecast is not conditional on pitching. Forecasts are issued at an offseason cutoff (
        {longDate(meta.forecastCutoff)} for 2027); every historical test uses the equivalent cutoff, so only seasons before the target season are used.
      </p>

      <h2>Who is forecast</h2>
      <ul>
        <li>
          <strong>Pool:</strong> every pitcher who faced at least one MLB batter in either of the two previous seasons ({int(meta.pool2027)} pitchers for
          2027). Dated 40-man roster snapshots could not be verified for every season, so rosters are not used; unsigned players are not removed. This
          rule misses debutants and pitchers returning after two or more seasons away.
        </li>
        <li>
          <strong>Eligible:</strong> at least {meta.eligibilityBf} career MLB batters faced before the target season, counted from complete season
          records. No minimum starts or innings. {int(s.forecast2027.n)} pitchers are eligible for 2027.
        </li>
        <li>
          <strong>Coverage:</strong> in {cov26.target_season}, eligible pitchers threw {pct(cov26.k_share_100)} of the league's {int(cov26.league_k)}{" "}
          strikeouts (a 50-BF rule would have covered {pct(cov26.k_share_50)}, a 200-BF rule {pct(cov26.k_share_200)}).
        </li>
        <li>
          <strong>Roles</strong> come from past appearances only: the share of batters faced in starts in the last active season (starter ≥ 80%, reliever ≤
          20%, otherwise mixed; opener = 5+ starts averaging 9 or fewer batters). If a pitcher faced no batters in the previous season, the season before
          is used.
        </li>
      </ul>

      <h2>The baseline and the model</h2>
      <ul>
        <li>
          <strong>Baseline (A):</strong> repeat the strikeouts from the pitcher's last active season. A literal-zero version (A0) is also scored.
        </li>
        <li>
          <strong>Rate:</strong> a recency-weighted strikeout rate over the last three seasons (weights 1, {r.w2}, {r.w3}) shrunk toward the previous
          season's league rate for the pitcher's role, as if he had faced {r.m} extra batters at that average, plus a small age adjustment fit on past
          seasons.
        </li>
        <li>
          <strong>Workload:</strong> a median (absolute-loss) linear regression of batters faced on the last three seasons' batters faced, games and
          starts, starter share, seasons since last active, age and career length. It was chosen over a role-specific linear rule, a ridge
          regression and a two-stage model by development-season error using a one-standard-error rule.
        </li>
        <li>
          <strong>Forecast (D):</strong> projected batters faced × projected rate. B (new workload × previous rate) and C (previous workload × new rate)
          separate the two halves.
        </li>
        <li>
          <strong>80% ranges:</strong> the 10th and 90th percentiles of past out-of-sample misses for pitchers with the same role and a similar forecast
          (pooled across roles where a group has fewer than 100 past misses), added to the forecast and floored at zero. Coverage was checked on 2026
          without recalibration: {pct(s.test2026.interval80.coverage)}.
        </li>
      </ul>

      <h2>Evaluation</h2>
      <p>
        The protocol was committed before any model was fit (<a href={`${repo}/blob/main/docs/evaluation_protocol.md`}>evaluation protocol</a>). Settings
        were chosen on development seasons 2010–2019 and 2021–2022 with expanding training windows; 2023–2025 were checked as earlier held-out seasons;
        2026 forecasts were frozen (commit {meta.frozenCommit}) and scored once. 2020 (60 games) is never a target. The primary measure is mean
        absolute error in strikeouts; the paired comparison uses a bootstrap interval ({int(meta.bootstrapResamples)} resamples, seed {meta.bootstrapSeed}), wins/ties/losses and a Wilcoxon
        signed-rank test. The method was then refit through 2026 for the 2027 forecasts.
      </p>
      <p>
        Workload error in 2026: model {k1(s.test2026.workload_mae_bf.model)} batters faced vs {k1(s.test2026.workload_mae_bf.previous_season)} for the previous
        season. Rate error, weighted by actual batters faced over the {int(s.test2026.rate_error.rows_with_bf)} pitchers who pitched: model{" "}
        {pct(s.test2026.rate_error.model_bf_weighted_mae)} vs {pct(s.test2026.rate_error.previous_bf_weighted_mae)} (percentage points).
      </p>

      <h2>Limitations and fairness</h2>
      <ul>
        <li>
          The model sees past appearances only. It knows nothing about injuries, contracts, trades, roster spots or minor-league performance, so it
          cannot tell a pitcher recovering from surgery from one who has left baseball. Pitchers who missed the previous season get low middle forecasts
          because {pct(s.missedSeason.shareNoBf, 0)} of {int(s.missedSeason.n)} such cases since 2010 did not pitch the next season.
        </li>
        <li>No miss is attributed to injury: a pitcher who did not appear is recorded as "did not pitch", with the strikeout rate undefined.</li>
        <li>
          2026 outcomes come from one source (the MLB Stats API). They were checked internally (player totals = team totals = starter + reliever
          splits), but no independent 2026 aggregate exists yet. Seasons 2002–2025 agree exactly between Lahman and the MLB Stats API except two
          player-seasons in 2008.
        </li>
        <li>Pitchers with little experience (100–299 career batters faced) gained nothing from the model in 2026.</li>
        <li>Ranges are wide (average {k1(s.test2026.interval80.mean_width)} strikeouts in 2026): individual forecasts are uncertain even when the average error is small.</li>
      </ul>

      <h2>Data sources and terms</h2>
      <table className="plain">
        <thead>
          <tr>
            <th scope="col">Source</th>
            <th scope="col">Used for</th>
            <th scope="col">Terms</th>
          </tr>
        </thead>
        <tbody>
          {meta.sources.map((x) => (
            <tr key={x.name}>
              <td>
                <a href={x.url}>{x.name}</a>
              </td>
              <td>{x.use}</td>
              <td>{x.terms}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="small">
        The public dataset in the repository leaves out values copied from the MLB Stats API; the pipeline regenerates the full table locally. This site
        shows, for each evaluated pitcher, the 2026 strikeouts and batters faced that his forecast is scored against. Data retrieved{" "}
        {longDate(meta.dataRetrieved)}.
      </p>

      <h2>Downloads</h2>
      <ul>
        <li>
          <a href={`./${meta.links.forecastCsv}`} download>
            2027 forecasts (CSV)
          </a>
        </li>
        <li>
          <a href={`./${meta.links.accuracyCsv}`} download>
            2026 accuracy table (CSV)
          </a>
        </li>
        <li>
          <a href="./report.pdf">Written report (PDF)</a>
        </li>
        <li>
          <a href="./slides.pdf">Presentation slides (PDF, offline fallback)</a> · <a href="#/notes">speaker notes</a>
        </li>
        <li>
          <a href={repo}>Source code, data pipeline and rebuild instructions</a>
        </li>
      </ul>

      <h2>Figures</h2>
      <p className="small muted">The same figures appear in the report. Colour identifies a forecast variant only: model blue, baseline orange, B aqua, C yellow.</p>
      {figures.map((f, i) => (
        <figure key={f.file} className="fig">
          <img src={`./figures/${f.file}.png`} alt={f.alt} loading="lazy" width={1100} />
          <figcaption>
            <strong>
              Figure {i + 1}. {f.title}
            </strong>{" "}
            <em>{f.question}</em> {f.finding}
            <br />
            <span className="muted">Design: {f.design} What could mislead: {f.mislead}</span>
          </figcaption>
        </figure>
      ))}

      <p className="small muted">
        Run {meta.runId} · frozen 2026 forecasts in commit {meta.frozenCommit} · data built from commit {meta.builtFromCommit} · site build {__BUILD_SHA__}
      </p>
      <p>
        <a href="https://shirin-sports-analytics-lab.vercel.app/">← Back to the Sports Analytics Lab</a>
      </p>
    </div>
  );
}
