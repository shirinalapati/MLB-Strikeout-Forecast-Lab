import { useState } from "react";
import type { Data } from "../data";
import { k1, int, pct, signed, ROLE_LABEL, roleSourceText, longDate } from "../format";
import { History } from "../components/charts";

export default function ForecastPitcher({ data, pid }: { data: Data; pid: string }) {
  const r = data.fcById.get(pid);
  const ex = data.exclusions.find((e) => e.pid === pid);
  const [bfAlt, setBfAlt] = useState<number | null>(null);
  if (!r) {
    return (
      <div className="wrap view">
        <p>
          <a href="#/forecasts">← All 2027 forecasts</a>
        </p>
        <h1>{ex ? ex.name : "Pitcher not found"}</h1>
        {ex ? (
          <p>
            No 2027 forecast: {ex.reason}: {ex.detail}.
          </p>
        ) : (
          <p>No pitcher with ID {pid} is in the 2027 forecasts.</p>
        )}
      </div>
    );
  }
  const { summary: s, meta } = data;
  const hist = data.history[pid] ?? [];
  const acc = data.accById.get(pid);
  const roleAvg = r.role === "starter" ? "starters" : r.role === "reliever" ? "relievers" : "mixed-role pitchers and openers";
  const maxBf = Math.max(900, Math.ceil((r.bf * 2) / 50) * 50);
  const alt = bfAlt ?? r.bf;
  return (
    <div className="wrap view">
      <p>
        <a href="#/forecasts">← All 2027 forecasts</a>
      </p>
      <p className="eyebrow">2027 forecast · issued {longDate(meta.forecastCutoff)}</p>
      <h1>{r.name}</h1>
      <p className="lead">
        {ROLE_LABEL[r.role]} (role {roleSourceText(r.roleSource)}) · {int(r.careerBf)} career batters faced
        {r.age != null && ` · age ${Math.floor(r.age)} on July 1, 2027`}
      </p>

      <section className="hero-forecast" aria-label="Issued forecast">
        <div>
          <div className="hero-label">Projected 2027 strikeouts</div>
          <div className="hero-value" data-testid="projected-k">
            {k1(r.k)}
          </div>
          <div className="hero-sub">
            80% range {k1(r.lo)} to {k1(r.hi)}
          </div>
        </div>
        <div className="hero-eq">
          <div>
            <span className="eq-num">{int(r.bf)}</span>
            <span className="eq-lab">projected batters faced</span>
          </div>
          <div className="eq-op">×</div>
          <div>
            <span className="eq-num">{pct(r.rate)}</span>
            <span className="eq-lab">projected K rate</span>
          </div>
          <div className="eq-op">≈</div>
          <div>
            <span className="eq-num">{k1(r.k)}</span>
            <span className="eq-lab">strikeouts</span>
          </div>
        </div>
      </section>

      <div className="cards3">
        <section className="card">
          <h2>Workload: how many chances</h2>
          <p>
            Last active season ({r.lastActive}): <strong>{int(r.prevBf)}</strong> batters faced. Projected for 2027: <strong>{int(r.bf)}</strong>.
          </p>
          <p className="small muted">
            The workload model is a median regression on the last three seasons' batters faced, games and starts, role, age and career length, fit on
            every eligible pitcher-season with a target season from 2006 to 2026 (2020 excluded). It predicts the middle outcome, so pitchers whose playing time is uncertain are pulled
            down.
          </p>
          {r.fallback && (
            <p className="note">
              He faced no MLB batters in {meta.lastCompletedSeason}. Of {int(s.missedSeason.n)} eligible pitchers in that situation since 2010,{" "}
              {pct(s.missedSeason.shareNoBf, 0)} did not pitch the next season either (including {pct(s.missedSeason.shareNoBfBig, 0)} of the {int(s.missedSeason.nBig)}{" "}
              who had 300+ batters faced two seasons earlier), so the middle forecast is near zero. The model does not know about injuries, contracts or
              rosters; the upper end of the range ({k1(r.hi)}) shows what a return could look like.
            </p>
          )}
        </section>
        <section className="card">
          <h2>Rate: how often</h2>
          {r.recentRate != null ? (
            <p>
              Recent weighted K rate <strong>{pct(r.recentRate)}</strong> (latest season counts fully, the one before half, the one before that a
              quarter; {int(r.weightedBf)} weighted batters faced), pulled <strong>{pct(r.priorWeight, 0)}</strong> of the way toward the 2026 league average
              for {roleAvg} (<strong>{pct(r.priorRate)}</strong>), plus an age adjustment of {signed(r.ageAdj * 100, 1)} points ={" "}
              <strong>{pct(r.rate)}</strong>.
            </p>
          ) : (
            <p>
              No recent batters faced, so the rate is the league average for {roleAvg} ({pct(r.priorRate)}) with an age adjustment: {pct(r.rate)}.
            </p>
          )}
          <p className="small muted">The fewer batters he has faced recently, the more the rate is pulled toward the average.</p>
        </section>
        <section className="card">
          <h2>Range</h2>
          <p>
            80% range: <strong>{k1(r.lo)}</strong> to <strong>{k1(r.hi)}</strong> strikeouts, from the model's past misses for{" "}
            {r.intervalGroup === "role x forecast bin" ? "pitchers with the same role and a similar forecast" : "pitchers with a similar forecast (all roles pooled, because his role group is small)"}.
          </p>
          {acc && (
            <p className="small">
              2026 check: the frozen 2026 forecast was {k1(acc.D)} K; he finished with {int(acc.actualK)}.{" "}
              <a href={`#/accuracy/${pid}`}>See the 2026 breakdown →</a>
            </p>
          )}
        </section>
      </div>

      <section className="panel">
        <h2>History and 2027 projection</h2>
        <p className="muted">Grey bars and black dots are actual seasons; the outlined blue bar or ring marked 2027* is the forecast, with its 80% range on strikeouts.</p>
        <History points={hist} proj={{ season: 2027, bf: r.bf, rate: r.rate, k: r.k, lo: r.lo, hi: r.hi, label: "2027 forecast" }} />
      </section>

      <section className="panel scenario" aria-labelledby="scenario-h">
        <h2 id="scenario-h">Hypothetical: what if his workload is different?</h2>
        <p className="muted">
          This is not a forecast. It multiplies a batters-faced number you choose by his projected K rate ({pct(r.rate)}). The issued forecast above stays{" "}
          {k1(r.k)} K.
        </p>
        <label className="slider">
          <span>Hypothetical batters faced: {int(alt)}</span>
          <input type="range" min={0} max={maxBf} step={5} value={alt} onChange={(e) => setBfAlt(Number(e.target.value))} aria-label="Hypothetical batters faced" />
        </label>
        <p data-testid="scenario-output">
          Hypothetical: {int(alt)} batters faced × {pct(r.rate)} = <strong>{k1(alt * r.rate)} strikeouts</strong>
          {bfAlt != null && bfAlt !== r.bf && (
            <>
              {" "}
              · <button type="button" className="linkish" onClick={() => setBfAlt(null)}>
                reset to the issued workload
              </button>
            </>
          )}
        </p>
        <p className="small muted">
          For scale, in {s.workloadScale.season} the middle half of starters with {s.workloadScale.starterRule} faced {int(s.workloadScale.starterQ[0])}–
          {int(s.workloadScale.starterQ[1])} batters (n = {s.workloadScale.nStarter}), and the middle half of relievers with {s.workloadScale.relieverRule} faced{" "}
          {int(s.workloadScale.relieverQ[0])}–{int(s.workloadScale.relieverQ[1])} (n = {s.workloadScale.nReliever}).
        </p>
      </section>
    </div>
  );
}
