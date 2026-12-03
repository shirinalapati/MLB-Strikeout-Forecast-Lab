import type { Data } from "../data";
import { k1, int, pct, longDate } from "../format";

export default function Overview({ data }: { data: Data }) {
  const { summary: s, meta } = data;
  const t = s.test2026;
  const p = s.paired;
  const pitched = s.byOutcome.find((g) => g.target_status === "played");
  const dnp = s.byOutcome.find((g) => g.target_status === "verified_zero");
  return (
    <div className="wrap view">
      <p className="eyebrow">CS 133 final project · Shirin Alapati</p>
      <h1 className="big">How many strikeouts will each MLB pitcher record in 2027?</h1>
      <p className="lead">
        A pitcher's season total is <strong>how many chances</strong> he gets (batters faced) times <strong>how often</strong> he strikes them out (strikeout
        rate). This project forecasts the two parts separately and checks whether that beats simply repeating last season.
      </p>

      <section className="answer" aria-label="Answer">
        <p>
          On the held-out 2026 season, the model's forecasts missed by <strong>{k1(t.D.mae)}</strong> strikeouts on average, against{" "}
          <strong>{k1(t.A.mae)}</strong> for repeating each pitcher's 2025 total: <strong>{k1(p.mean_improvement_k)} fewer per pitcher</strong> (95%
          interval {k1(p.bootstrap95[0])} to {k1(p.bootstrap95[1])}; n = {int(t.n)} pitchers). Almost all of the gain comes from forecasting workload.
        </p>
        {pitched && dnp && (
          <p className="answer-sub">
            Most of it comes from the {int(dnp.n)} eligible pitchers who did not pitch in 2026, where the model expected less playing time than repeating
            last season did. For the {int(pitched.n)} who pitched, the model was {k1(pitched.mean_improvement)} strikeouts closer (95% interval{" "}
            {k1(pitched.improvement_ci95[0])} to {k1(pitched.improvement_ci95[1])}){pitched.improvement_ci95[0] <= 0 ? ", which is not clearly better than the baseline" : ""}.
          </p>
        )}
      </section>

      <div className="cards3">
        <a className="card card-link" href="#/accuracy">
          <h2>2026 accuracy →</h2>
          <p>Frozen 2026 forecasts against what happened, for every eligible pitcher, with the baseline beside them.</p>
        </a>
        <a className="card card-link" href="#/forecasts">
          <h2>2027 forecasts →</h2>
          <p>
            Search {int(s.forecast2027.n)} pitchers: projected strikeouts, batters faced, strikeout rate and an 80% range for each.
          </p>
        </a>
        <a className="card card-link" href="#/present/1">
          <h2>Presentation mode →</h2>
          <p>Six screens for a seven-minute class talk. Arrow keys move between screens; press N for speaker notes.</p>
        </a>
      </div>

      <section className="panel">
        <h2>Three terms used everywhere</h2>
        <dl className="defs">
          <dt>Batters faced (BF)</dt>
          <dd>Every batter a pitcher faces is one chance to strike someone out. Starters face several hundred a season; relievers far fewer.</dd>
          <dt>Strikeout rate (K rate)</dt>
          <dd>Strikeouts divided by batters faced: how often a chance ends in a strikeout. A 25% K rate means one strikeout per four batters.</dd>
          <dt>Mean absolute error (MAE)</dt>
          <dd>The average size of a miss in strikeouts, ignoring whether the forecast was too high or too low. Lower is better.</dd>
        </dl>
        <p className="small muted">
          Forecasts issued {longDate(meta.forecastCutoff)} with data through the {meta.lastCompletedSeason} season. In the 2026 test, the 80% ranges held{" "}
          {pct(t.interval80.coverage)} of actual totals. <a href="#/methods">Sources, rules and limitations →</a>
        </p>
      </section>
    </div>
  );
}
