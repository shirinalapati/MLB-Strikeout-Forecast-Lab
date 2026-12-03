import type { Data } from "../data";
import { k1, int, pct, signed, ROLE_LABEL, roleSourceText } from "../format";
import { History, MissBar } from "../components/charts";
import { closer } from "./Accuracy";

export default function AccuracyPitcher({ data, pid }: { data: Data; pid: string }) {
  const r = data.accById.get(pid);
  if (!r) {
    return (
      <div className="wrap view">
        <p>
          <a href="#/accuracy">← All 2026 results</a>
        </p>
        <h1>Pitcher not in the 2026 test</h1>
        <p>No eligible pitcher with ID {pid} was scored for 2026. The test covers pitchers with 100+ career batters faced who pitched in 2024 or 2025.</p>
      </div>
    );
  }
  const hist = (data.history[pid] ?? []).filter((h) => h.season <= 2026);
  const inputSeason = r.fallback ? 2024 : 2025;
  const c = closer(r);
  const fc = data.fcById.get(pid);
  const isCase = data.summary.cases.starter.pid === pid || data.summary.cases.reliever.pid === pid;
  return (
    <div className="wrap view">
      <p>
        <a href="#/accuracy">← All 2026 results</a>
      </p>
      <p className="eyebrow">2026 held-out test · pitcher detail{isCase ? " · presentation case" : ""}</p>
      <h1>{r.name}</h1>
      <p className="lead">
        {ROLE_LABEL[r.role]} before 2026 (role {roleSourceText(r.roleSource)}) · {int(r.careerBf)} career batters faced before 2026
        {r.age != null && ` · age ${Math.floor(r.age)} on July 1, 2026`}
      </p>

      <div className="cards3">
        <section className="card">
          <h2>Before the season</h2>
          <dl className="kv">
            <dt>Last active season used</dt>
            <dd>{inputSeason}</dd>
            <dt>Batters faced</dt>
            <dd>{int(r.prevBf)}</dd>
            <dt>Strikeouts</dt>
            <dd>{int(r.prevK)}</dd>
            <dt>K rate</dt>
            <dd>{pct(r.prevRate)}</dd>
          </dl>
          {r.fallback && (
            <p className="note">He faced no MLB batters in 2025, so the baseline and role use 2024 (the last active season).</p>
          )}
        </section>
        <section className="card">
          <h2>Frozen forecasts</h2>
          <dl className="kv">
            <dt>
              <span className="dot dot-A" /> Baseline (repeat last season)
            </dt>
            <dd>{k1(r.A)} K</dd>
            <dt>
              <span className="dot dot-D" /> Model
            </dt>
            <dd>
              <strong>{k1(r.D)} K</strong>
            </dd>
            <dt>= forecast batters faced × forecast K rate</dt>
            <dd>
              {int(r.bfHat)} × {pct(r.rateHat)}
            </dd>
            <dt>Model 80% range</dt>
            <dd>
              {k1(r.lo)} to {k1(r.hi)} K
            </dd>
          </dl>
          {r.recentRate != null && r.priorRate != null && r.priorWeight != null && (
            <p className="muted small">
              Rate: recent weighted rate {pct(r.recentRate)}, pulled {pct(r.priorWeight, 0)} of the way toward the league {r.role === "starter" ? "starter" : r.role === "reliever" ? "reliever" : "mixed-role"} average of{" "}
              {pct(r.priorRate)}, plus an age adjustment.
            </p>
          )}
        </section>
        <section className="card">
          <h2>Verified 2026 result</h2>
          <p className="muted small">2026 regular season, MLB Stats API (season totals, not a forecast).</p>
          {r.status === "verified_zero" ? (
            <p>
              <strong>Did not pitch in MLB in 2026</strong> (0 batters faced, 0 strikeouts; strikeout rate undefined). The data say only that he did not
              appear; they do not say why.
            </p>
          ) : (
            <dl className="kv">
              <dt>Batters faced</dt>
              <dd>{int(r.actualBf)}</dd>
              <dt>Strikeouts</dt>
              <dd>
                <strong>{int(r.actualK)}</strong>
              </dd>
              <dt>K rate</dt>
              <dd>{pct(r.actualRate)}</dd>
              {r.actualRole && r.actualRole !== r.role && (
                <>
                  <dt>Role in 2026</dt>
                  <dd>{ROLE_LABEL[r.actualRole] ?? r.actualRole}</dd>
                </>
              )}
            </dl>
          )}
          <p className="verdict">
            {c === "model" ? "The model was closer." : c === "baseline" ? "The baseline was closer." : "Model and baseline tied."} Model miss {signed(r.miss)} K; baseline miss{" "}
            {signed(r.actualK - r.A)} K.
          </p>
        </section>
      </div>

      <section className="panel">
        <h2>Why the model missed by {signed(r.miss)} strikeouts</h2>
        <p className="muted">
          Miss = actual − forecast. It splits exactly into a workload part (more or fewer batters faced than forecast) and a rate part (a higher or lower
          strikeout rate than forecast). {r.status === "verified_zero" && "Because he did not pitch, the whole miss is workload and the rate is undefined."}
        </p>
        <MissBar workload={r.missWorkload} rate={r.missRate} total={r.miss} />
        {r.status === "played" && r.missRate != null && (
          <p className="small">
            Workload: ({int(r.actualBf)} − {int(r.bfHat)} batters) × average of the two rates ({pct(((r.actualRate ?? 0) + r.rateHat) / 2)}) = {signed(r.missWorkload)} K.
            Rate: ({pct(r.actualRate)} − {pct(r.rateHat)}) × average of the two workloads ({int((r.actualBf + r.bfHat) / 2)}) = {signed(r.missRate)} K. Sum{" "}
            {signed(r.missWorkload + r.missRate)} K.
          </p>
        )}
      </section>

      <section className="panel">
        <h2>Season history</h2>
        <p className="muted">Grey bars and black dots are actual seasons; the outlined blue bar for 2026* is the frozen model forecast, with its 80% range on strikeouts.</p>
        <History
          points={hist.filter((h) => h.season < 2026)}
          proj={{ season: 2026, bf: r.bfHat, rate: r.rateHat, k: r.D, lo: r.lo, hi: r.hi, label: "2026 forecast" }}
        />
        <p className="small muted">
          Actual 2026: {r.status === "verified_zero" ? "did not pitch" : `${int(r.actualBf)} batters faced, ${pct(r.actualRate)} K rate, ${int(r.actualK)} strikeouts`}. Seasons
          through 2025 from the Lahman database; 2026 from the MLB Stats API.
        </p>
        {fc && (
          <p>
            <a href={`#/forecasts/${pid}`}>See his 2027 forecast →</a>
          </p>
        )}
      </section>
    </div>
  );
}
