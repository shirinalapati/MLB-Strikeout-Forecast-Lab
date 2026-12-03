// The six presentation screens and their speaker notes. Every number is read from the data files;
// the two worked cases were picked by the rule fixed in the evaluation protocol before scoring.
import type { ReactNode } from "react";
import type { Data } from "../data";
import { k0, k1, int, pct, signed, longDate } from "../format";
import { COLORS, Dumbbell, RangeBar } from "../components/charts";

export interface Slide {
  id: string;
  title: string;
  minutes: string;
  body: ReactNode;
  notes: ReactNode;
}

export function buildSlides(data: Data): Slide[] {
  const { summary: s, meta } = data;
  const t = s.test2026;
  const p = s.paired;
  const st = data.accById.get(s.cases.starter.pid)!;
  const rl = data.accById.get(s.cases.reliever.pid)!;
  const sel = data.summary.selection;
  const CANDIDATE: Record<string, string> = {
    W1: "a role-specific linear rule",
    W2: "ridge regression",
    W3: "a two-stage model (chance of pitching × batters faced if he pitches)",
    W4: "median (least-absolute-error) regression",
    R1: "the shrinkage estimate",
    R2: "ridge regression",
  };
  const others = (c: { chosen: string; candidates?: { model: string }[] }) => {
    const names = (c.candidates ?? []).map((x) => x.model).filter((m) => m !== c.chosen).map((m) => CANDIDATE[m] ?? m);
    return names.length <= 1 ? names.join("") : `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
  };
  const workloadMethod = (CANDIDATE[sel.workload.chosen] ?? sel.workload.chosen).replace(/^m/, "M");
  const beatW = others(sel.workload);
  const beatR = others(sel.rate);
  const st27 = data.fcById.get(s.cases.starter.pid);
  const rl27 = data.fcById.get(s.cases.reliever.pid);
  const cov = s.coverage[s.coverage.length - 1];
  const below = data.exclusions.filter((e) => e.reason === "below threshold").length;
  const top = [...data.forecasts].filter((r) => r.role === "starter").sort((a, b) => b.k - a.k).slice(0, 6);
  const topRel = [...data.forecasts].filter((r) => r.role === "reliever").sort((a, b) => b.k - a.k).slice(0, 3);
  const maxHi = Math.max(...top.map((r) => r.hi), ...topRel.map((r) => r.hi));
  const roleRows = [...s.byRole].sort((a, b) => ["starter", "reliever", "mixed", "opener"].indexOf(a.role!) - ["starter", "reliever", "mixed", "opener"].indexOf(b.role!));
  const nOpeners = s.byRole.find((g) => g.role === "opener")?.n ?? 0;
  const pitched = s.byOutcome.find((g) => g.target_status === "played")!;
  const dnp = s.byOutcome.find((g) => g.target_status === "verified_zero")!;
  const pitchedCi = `${k1(pitched.improvement_ci95[0])} to ${k1(pitched.improvement_ci95[1])}`;

  return [
    {
      id: "question",
      title: "How many strikeouts will each MLB pitcher record in 2027?",
      minutes: "0:00–0:50",
      body: (
        <div className="slide-center">
          <div className="equation" aria-label="Strikeouts equals batters faced times strikeout rate">
            <div>
              <span className="eq-big">Strikeouts</span>
            </div>
            <div className="eq-op">=</div>
            <div>
              <span className="eq-big">Batters faced</span>
              <span className="eq-cap">how many chances</span>
            </div>
            <div className="eq-op">×</div>
            <div>
              <span className="eq-big">K rate</span>
              <span className="eq-cap">how often</span>
            </div>
          </div>
          <table className="slide-table eq-table">
            <caption className="slide-caption">The two pitchers used as examples throughout, in 2026</caption>
            <thead>
              <tr>
                <th scope="col">Pitcher</th>
                <th scope="col" className="num">
                  Batters faced
                </th>
                <th scope="col" className="num">
                  × K rate
                </th>
                <th scope="col" className="num">
                  = Strikeouts
                </th>
              </tr>
            </thead>
            <tbody>
              {[st, rl].map((c) => (
                <tr key={c.pid}>
                  <td>
                    {c.name} <span className="muted">({c.role} before 2026)</span>
                  </td>
                  <td className="num">{int(c.actualBf)}</td>
                  <td className="num">{pct(c.actualRate)}</td>
                  <td className="num">
                    <strong>{int(c.actualK)}</strong>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="slide-kicker">Two numbers to forecast, not one. Does forecasting them separately beat repeating last season?</p>
        </div>
      ),
      notes: (
        <>
          <p>
            "My question is simple: how many strikeouts will each major-league pitcher record next season, in 2027? You don't need to follow baseball for
            this. A season total is two things multiplied together."
          </p>
          <p>
            "<strong>Batters faced</strong> is how many chances a pitcher gets: every batter he faces is one chance. The <strong>strikeout rate</strong>{" "}
            is how often a chance ends in a strikeout: strikeouts divided by batters faced."
          </p>
          <p>
            Point to the table: "{rl.name} faced {int(rl.actualBf)} batters and struck out {pct(rl.actualRate)} of them, so {int(rl.actualK)} strikeouts.{" "}
            {st.name} faced {int(st.actualBf)} at {pct(st.actualRate)}: {int(st.actualK)}. So I forecast chances and rate separately, and I test whether that
            beats the obvious shortcut: assume each pitcher repeats last season."
          </p>
        </>
      ),
    },
    {
      id: "data",
      title: "Who gets a forecast?",
      minutes: "0:50–2:00",
      body: (
        <div>
          <div className="funnel">
            <div className="funnel-step">
              <span className="fn-num">{int(meta.pool2027)}</span>
              <span className="fn-lab">pitchers faced at least one MLB batter in 2025 or 2026</span>
            </div>
            <div className="funnel-arrow" aria-hidden="true">
              →
            </div>
            <div className="funnel-step strong">
              <span className="fn-num">{int(s.forecast2027.n)}</span>
              <span className="fn-lab">have 100+ career batters faced and get a 2027 forecast</span>
            </div>
            <div className="funnel-arrow" aria-hidden="true">
              ·
            </div>
            <div className="funnel-step">
              <span className="fn-num">{pct(cov.k_share_100, 0)}</span>
              <span className="fn-lab">of all {int(cov.league_k)} strikeouts in 2026 were thrown by that year's eligible group</span>
            </div>
          </div>
          <ul className="slide-list">
            <li>
              {int(below)} pitchers in the pool are below the threshold: too few batters faced to forecast. Debutants are not in the pool.
            </li>
            <li>Seasons through 2025: Lahman Baseball Database. 2026: MLB Stats API. Player IDs linked with the Chadwick register.</li>
            <li>Lahman and the MLB Stats API agree exactly on 2002–2025 season totals, apart from two player-seasons in 2008.</li>
            <li>Forecast cutoff {longDate(meta.forecastCutoff)}: only seasons before the target season are used.</li>
          </ul>
        </div>
      ),
      notes: (
        <>
          <p>
            "Who is in? Anyone who faced at least one MLB batter in either of the last two seasons: {int(meta.pool2027)} pitchers. To get a forecast, a
            pitcher also needs at least 100 career batters faced, so there is some track record. That leaves {int(s.forecast2027.n)}."
          </p>
          <p>
            "That rule covers most of the league: in 2026, the eligible pitchers threw {pct(cov.k_share_100, 0)} of all strikeouts. The rest came from
            newer pitchers under the threshold, debutants, and pitchers coming back after two or more years away."
          </p>
          <p>
            "The data: history through 2025 from the Lahman database, which is openly licensed, and the 2026 season from MLB's stats service. Where both
            cover the same seasons, the totals match exactly, apart from two player-seasons in 2008. I don't use roster or injury information."
          </p>
        </>
      ),
    },
    {
      id: "model",
      title: "Baseline vs model",
      minutes: "2:00–3:20",
      body: (
        <div className="vs vs-model">
          <div className="vs-card" style={{ borderColor: COLORS.A }}>
            <h3>
              <span className="dot dot-A" /> Baseline: repeat last season
            </h3>
            <p>Forecast = strikeouts in the last active season.</p>
            <p className="vs-example">
              {rl.name}, 2026 forecast: <strong>{int(rl.A)}</strong> (his 2025 total)
            </p>
          </div>
          <div className="vs-card" style={{ borderColor: COLORS.D }}>
            <h3>
              <span className="dot dot-D" /> Model: forecast chances × forecast rate
            </h3>
            <p>
              <strong>Chances (batters faced):</strong> {workloadMethod} on the last three seasons' batters faced, games and starts, plus role, starter share, age,
              career length and missed seasons.
            </p>
            <p>
              <strong>Rate (strikeouts per batter):</strong> recent seasons, latest weighted most, shrunk toward his role's league rate
              {sel.rate.spec.age ? ", then an age adjustment" : ""}:
            </p>
            <p className="formula" aria-label={`rate equals weighted strikeouts plus ${sel.rate.spec.m} times league rate, divided by weighted batters faced plus ${sel.rate.spec.m}`}>
              <span>rate =</span>
              <span className="frac">
                <span>K<sub>1</sub> + {sel.rate.spec.w2}K<sub>2</sub> + {sel.rate.spec.w3}K<sub>3</sub> + {int(sel.rate.spec.m)} × league rate</span>
                <span>BF<sub>1</sub> + {sel.rate.spec.w2}BF<sub>2</sub> + {sel.rate.spec.w3}BF<sub>3</sub> + {int(sel.rate.spec.m)}</span>
              </span>
            </p>
            <p className="vs-example">
              {rl.name}, 2026 forecast: {int(rl.bfHat)} × {pct(rl.rateHat)} = <strong>{k1(rl.D)}</strong>
            </p>
          </div>
          <p className="slide-foot">
            Both beat the alternatives (ridge regression, a two-stage model, a simple rule) on 2010–2022. 2026 forecasts were saved before any 2026 result was
            scored.
          </p>
        </div>
      ),
      notes: (
        <>
          <p>
            "The baseline is what a casual fan would do: take last season's strikeouts. For {rl.name}, a reliever, that's {int(rl.A)}."
          </p>
          <p>
            "The model forecasts the two parts separately. For chances, I use median regression: a linear regression on the last three seasons of
            batters faced, games and starts, plus role and age, that predicts the middle outcome instead of the average, so a few huge seasons don't drag
            it around. For rate, I use a shrinkage estimate: his last three seasons, with the latest counting most, plus {int(sel.rate.spec.m)} batters'
            worth of the league rate for his role. A pitcher with a few dozen batters faced ends up near the league average; a starter with 700 barely
            moves. That's the formula on the slide."
          </p>
          <p>
            "I didn't just pick these. I compared them against {beatW} for workload, and {beatR} for rate, on 2010 to 2022, and the
            one-standard-error rule picked these."
          </p>
          <p>
            "For {rl.name}: {int(rl.bfHat)} batters times {pct(rl.rateHat)} is about {k1(rl.D)}. I chose every setting using seasons up to 2022, then saved the
            2026 forecasts before looking at any 2026 results. That's what makes the next slide a fair test."
          </p>
        </>
      ),
    },
    {
      id: "results",
      title: "2026: frozen forecasts vs what happened",
      minutes: "3:20–5:00",
      body: (
        <div className="results-grid">
          <div>
            <p className="slide-big">
              Average miss: <span className="dot dot-D" /> model {k1(t.D.mae)} vs <span className="dot dot-A" /> baseline {k1(t.A.mae)} strikeouts
            </p>
            <p className="slide-mid">
              {k1(p.mean_improvement_k)} fewer per pitcher (95% interval {k1(p.bootstrap95[0])}–{k1(p.bootstrap95[1])}), n = {int(t.n)}. Model closer for{" "}
              {p.model_closer}, baseline for {p.baseline_closer}.
            </p>
            <p className="slide-small">
              Most of the gain: the {int(dnp.n)} who did not pitch in 2026 (model {k1(dnp.mae_D)} vs baseline {k1(dnp.mae_A)}). For the {int(pitched.n)} who
              pitched: {k1(pitched.mean_improvement)} closer, 95% interval {pitchedCi}.
            </p>
            <div className="case-row">
              {[st, rl].map((c) => (
                <div key={c.pid} className="case">
                  <strong>{c.name}</strong> ({c.role})
                  <br />
                  forecast {k1(c.D)}, actual {int(c.actualK)}: miss {signed(c.miss)}
                  <br />
                  <span className="muted">
                    = workload {signed(c.missWorkload)} + rate {c.missRate == null ? "n/a" : signed(c.missRate)}
                  </span>
                </div>
              ))}
            </div>
          </div>
          <div className="slide-chart">
            <Dumbbell rows={roleRows} labelKey="role" big />
          </div>
        </div>
      ),
      notes: (
        <>
          <p>
            "This is the test. For every pitcher, I took how far the forecast was from his real 2026 total, in strikeouts, and averaged those misses. That's
            the <strong>average miss</strong>. Smaller is better."
          </p>
          <p>
            "Repeating last season missed by {k1(t.A.mae)} strikeouts per pitcher. The model missed by {k1(t.D.mae)}. So the model was about{" "}
            {k1(p.mean_improvement_k)} strikeouts closer per pitcher. The 95% range for that gap is {k1(p.bootstrap95[0])} to {k1(p.bootstrap95[1])},
            {p.bootstrap95[0] > 0 ? " well above zero, so it isn't luck" : " which includes zero, so it could be luck"}. The model was closer for{" "}
            {p.model_closer} of the {int(t.n)} pitchers."
          </p>
          <p>
            "The chart on the right splits this by role. The model clearly helped starters and relievers. There are too few mixed-role pitchers to tell, and
            only {nOpeners} openers."
          </p>
          <p>
            "Here's the honest part. Most of the gain comes from one group: the {int(dnp.n)} pitchers who didn't pitch at all in 2026. Repeating last
            season assumed they'd have a normal year, so it missed them by {k1(dnp.mae_A)}. The model expected less playing time and missed by only{" "}
            {k1(dnp.mae_D)}. For the {int(pitched.n)} who did pitch, the two were almost tied: {k1(pitched.mae_A)} versus {k1(pitched.mae_D)}.
            {pitched.improvement_ci95[0] <= 0 ? " That small difference could be chance." : " The model was still a little better for them."}"
          </p>
          <p>
            "Two examples, picked by a rule I set in advance: the typical starter and the typical reliever. {st.name}, a starter: the model said{" "}
            {k1(st.D)}, and he finished with {int(st.actualK)}. He faced {int(st.actualBf)} batters instead of the {int(st.bfHat)} the model expected,
            and that alone explains {k0(Math.abs(st.missWorkload))} of the {k0(Math.abs(st.miss))}-strikeout miss."
          </p>
          <p>
            "{rl.name}, a reliever, went the other way: the model said {k1(rl.D)}, and he finished with {int(rl.actualK)}, because he faced{" "}
            {int(rl.actualBf)} batters instead of {int(rl.bfHat)}."
          </p>
          <p>
            "So the takeaway: the misses are mostly about how much a pitcher plays, not how well he strikes people out."
          </p>
        </>
      ),
    },
    {
      id: "forecasts",
      title: `2027 forecasts: ${int(s.forecast2027.n)} pitchers`,
      minutes: "5:00–6:00",
      body: (
        <div className="results-grid">
          <div>
            <table className="slide-table">
              <caption className="sr-only">Highest 2027 projections</caption>
              <thead>
                <tr>
                  <th scope="col">Highest projections</th>
                  <th scope="col" className="num">
                    K
                  </th>
                  <th scope="col">80% range</th>
                </tr>
              </thead>
              {[
                { label: "Starters", rows: top },
                { label: "Relievers", rows: topRel },
              ].map((g) => (
                <tbody key={g.label}>
                  <tr className="group-row">
                    <th scope="rowgroup" colSpan={3}>
                      {g.label}
                    </th>
                  </tr>
                  {g.rows.map((r) => (
                    <tr key={r.pid}>
                      <td className="nowrap">{r.name}</td>
                      <td className="num">{k1(r.k)}</td>
                      <td className="nowrap">
                        <RangeBar lo={r.lo} hi={r.hi} mid={r.k} max={maxHi} width={120} />{" "}
                        <span className="muted">
                          {k1(r.lo)}–{k1(r.hi)}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              ))}
            </table>
          </div>
          <div className="slide-side">
            <p>
              Our two cases in 2027: {st.name} <strong>{st27 ? k1(st27.k) : "–"}</strong>
              {st27 && ` (${k1(st27.lo)}–${k1(st27.hi)})`}; {rl.name} <strong>{rl27 ? k1(rl27.k) : "–"}</strong>
              {rl27 && ` (${k1(rl27.lo)}–${k1(rl27.hi)})`}.
            </p>
            <p>
              In 2026, the 80% ranges held <strong>{pct(t.interval80.coverage)}</strong> of actual totals, with no recalibration.
            </p>
            <p className="muted">Every eligible pitcher is searchable in the 2027 forecasts view; the full table downloads as CSV.</p>
          </div>
        </div>
      ),
      notes: (
        <>
          <p>
            "Refit with 2026 included, the same method gives forecasts for {int(s.forecast2027.n)} pitchers. These are the highest projections: top
            starters first, then the top relievers. Each comes with an 80% range."
          </p>
          <p>
            "The ranges are honest about uncertainty: in the 2026 test, {pct(t.interval80.coverage)} of actual totals landed inside their 80% ranges. They
            are also wide; the top projection's range spans {k1(top[0].hi - top[0].lo)} strikeouts."
          </p>
          <p>"Anyone can search a pitcher in the dashboard and see why the forecast is what it is." (If time allows, switch to the forecasts view and search one name.)</p>
        </>
      ),
    },
    {
      id: "limits",
      title: "What to trust, and what not to",
      minutes: "6:00–7:00",
      body: (
        <div className="two-lists">
          <div>
            <h3>Limitations</h3>
            <ul className="slide-list">
              <li>
                No injury, contract or roster data. Pitchers who missed 2026 get low middle forecasts: {pct(s.missedSeason.shareNoBf, 0)} of{" "}
                {int(s.missedSeason.n)} such cases since 2010 did not pitch the next season.
              </li>
              <li>
                For pitchers who did pitch in 2026, the gain was {k1(pitched.mean_improvement)} strikeouts (95% interval {pitchedCi}){pitched.improvement_ci95[0] <= 0 ? ": not clearly better than the baseline" : ""}.
              </li>
              <li>Ranges are wide: {k1(t.interval80.mean_width)} strikeouts on average.</li>
              <li>No measurable gain for the least experienced pitchers (100–299 career batters faced).</li>
              <li>2026 outcomes come from one source, checked internally.</li>
            </ul>
          </div>
          <div>
            <h3>Recommendation</h3>
            <ul className="slide-list">
              <li>
                <strong>Forecast playing time instead of repeating last season's total.</strong> That is where the {k1(p.mean_improvement_k)}-strikeout gain
                comes from.
              </li>
              <li>
                The rate half added nothing to the total: forecast workload × last season's rate scored {k1(t.B.mae)} vs the full model's {k1(t.D.mae)} in
                2026, and was as good in 2023–2025.
              </li>
              <li>Read every forecast with its range.</li>
            </ul>
          </div>
        </div>
      ),
      notes: (
        <>
          <p>
            "Limits. The model only sees past appearances, so it can't tell a pitcher rehabbing from surgery from one who has retired. Most pitchers who
            miss a whole season don't come back the next year, {pct(s.missedSeason.shareNoBf, 0)} historically, so their middle forecasts are low, and their
            ranges show what a comeback could look like. It doesn't help for very inexperienced pitchers. And for pitchers who did pitch, it was only{" "}
            {k1(pitched.mean_improvement)} strikeouts closer than the baseline{pitched.improvement_ci95[0] <= 0 ? ", which is within the noise" : ""}."
          </p>
          <p>
            "My recommendation: forecast playing time rather than repeating last season. That's where the gain is. A surprise: the fancier rate didn't
            improve totals. Workload forecast times last season's rate did just as well. Thank you. The dashboard, report and code are linked on the
            site."
          </p>
        </>
      ),
    },
  ];
}
