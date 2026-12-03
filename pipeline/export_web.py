"""Export the small, versioned JSON files the static web app reads.

Usage:  .venv/bin/python -m pipeline.export_web

Every number on the site, in the report tables and in the presentation comes from these
files or from the results/ tables they are built from. Nothing is typed in by hand.
"""
from __future__ import annotations

import json
import shutil
import subprocess

import numpy as np
import pandas as pd

from . import config as C
from .backtest import RESOLVED, split
from .models import RateR1, add_features, league_rates
from .score import by_group

OUT = C.WEB_PUBLIC / "data"


def clean(x):
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating, float)):
        return None if not np.isfinite(x) else round(float(x), 4)
    if x is pd.NA or (isinstance(x, float) and np.isnan(x)):
        return None
    return x


def dump(name: str, obj) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(clean(obj), separators=(",", ":"), allow_nan=False))


def rate_components(full: pd.DataFrame, mu: dict, cfg: dict, T: int) -> pd.DataFrame:
    """Recompute the pieces of the shrunk rate for target season T (same fit as the forecast)."""
    elig = full[full["eligible"]]
    X = add_features(elig, mu, scale2020=cfg["treatment_2020"].startswith("scaled"))
    train, test = split(X, T)
    r = cfg["rate_model"]
    m = RateR1(w2=r["w2"], w3=r["w3"], m=r["m"], age=r["age"]).fit(train)
    w = (1.0, r["w2"], r["w3"])
    wk = sum(w[k - 1] * test[f"so_lag{k}"] for k in (1, 2, 3))
    wb = sum(w[k - 1] * test[f"bf_lag{k}"] for k in (1, 2, 3))
    return pd.DataFrame({"pid": test["pid"], "weighted_k": wk.round(2), "weighted_bf": wb.round(1),
                         "recent_rate": (wk / wb.where(wb > 0)).round(4), "prior_rate": test["mu"].round(4),
                         "prior_weight": (r["m"] / (wb + r["m"])).round(3),
                         "age_adjustment": (m.age_slope * test["age_c"]).round(4) if r["age"] else 0.0,
                         "age_slope": m.age_slope})


def history(st: pd.DataFrame, pids: set[str], first: int, last: int) -> dict[str, list]:
    h = st[st["pid"].isin(pids) & st["season"].between(first, last)].sort_values("season")
    out: dict[str, list] = {}
    for r in h.itertuples():
        out.setdefault(r.pid, []).append({"season": int(r.season), "bf": int(r.bf), "k": int(r.so), "g": int(r.g), "gs": int(r.gs),
                                          "rate": round(r.so / r.bf, 4) if r.bf > 0 else None,
                                          "src": "MLB Stats API" if r.source == "mlb" else "Lahman"})
    return out


def missed_season_stats(full: pd.DataFrame) -> dict:
    """How often eligible pitchers who faced no MLB batter in the previous season pitched again (target seasons 2010-2026).
    Explains why the median forecast for such pitchers is near zero."""
    e = full[full["eligible"] & full["target_status"].isin(RESOLVED) & (full["target_season"] >= C.DEV_YEARS[0])]
    fb = e[e["baseline_fallback"].astype(bool)]
    big = fb[fb["bf_lag2"] >= 300]
    return {"seasons": f"{C.DEV_YEARS[0]}-{C.TEST_YEAR}", "n": len(fb), "shareNoBf": float((fb["y_bf"] == 0).mean()),
            "nBig": len(big), "shareNoBfBig": float((big["y_bf"] == 0).mean()),
            "p90K": float(fb["y_so"].quantile(0.9)), "nOther": int((~e["baseline_fallback"].astype(bool)).sum()),
            "shareNoBfOther": float((e.loc[~e["baseline_fallback"].astype(bool), "y_bf"] == 0).mean())}


def workload_scale(st: pd.DataFrame) -> dict:
    """Typical full-season workloads in the last completed season, for the hypothetical slider's scale note."""
    s = st[st["season"] == C.LAST_COMPLETED_SEASON]
    sp = s[s["gs"] >= 28]
    rp = s[(s["gs"] == 0) & (s["g"] >= 55)]
    return {"season": C.LAST_COMPLETED_SEASON, "starterRule": "28+ starts", "nStarter": len(sp),
            "starterQ": [float(sp["bf"].quantile(0.25)), float(sp["bf"].quantile(0.75))],
            "relieverRule": "55+ games, no starts", "nReliever": len(rp),
            "relieverQ": [float(rp["bf"].quantile(0.25)), float(rp["bf"].quantile(0.75))]}


# Production address of the web app (verified signed-out after the first deployment on 2026-12-02).
APP_URL = "https://mlb-strikeout-forecast-lab.vercel.app/"
LARGEST_N = 50  # how many of the largest 2026 misses are summarized (the app lists the top 15)


def largest_misses(s: pd.DataFrame, n: int = LARGEST_N) -> dict:
    """Role changes and non-pitchers among the n largest absolute model misses in 2026.
    A role change: the pitcher pitched in 2026 and his 2026 role (same rule) differs from his preseason role."""
    s = s.assign(abs_miss=s["miss"].abs()).sort_values(["abs_miss", "name"], ascending=[False, True])
    top = s.head(n)
    played = s["target_status"] == "played"
    changed = played & s["actual_role"].notna() & (s["actual_role"] != s["role"])
    t_played = top["target_status"] == "played"
    t_changed = changed.loc[top.index]
    rate_part = top["miss_rate_part"].fillna(0).abs()
    return {"n": int(len(top)), "minAbsMiss": float(top["abs_miss"].min()),
            "roleChange": int(t_changed.sum()), "didNotPitch": int((~t_played).sum()),
            "sameRole": int((t_played & ~t_changed).sum()),
            "workloadLarger": int((top["miss_workload_part"].abs() > rate_part).sum()),
            "under": int((top["miss"] > 0).sum()), "underCareerBelow1000": int(((top["miss"] > 0) & (top["career_bf_before"] < 1000)).sum()),
            "over": int((top["miss"] < 0).sum()), "overCareer1000Plus": int(((top["miss"] < 0) & (top["career_bf_before"] >= 1000)).sum()),
            "played": int(played.sum()), "playedRoleChange": int(changed.sum())}


def main() -> None:
    full = pd.read_csv(C.DATA_PRIVATE / "pitcher_seasons_full.csv", dtype={"pid": str}, low_memory=False)
    st = pd.read_csv(C.DATA_PRIVATE / "season_table.csv", dtype={"pid": str}, low_memory=False)
    ev = json.loads((C.RESULTS / "evaluation.json").read_text())
    sel = json.loads((C.RESULTS / "selection.json").read_text())
    cfg = json.loads((C.RESULTS / "frozen" / str(C.TEST_YEAR) / "config.json").read_text())
    cases = json.loads((C.RESULTS / "cases.json").read_text())
    audit = json.loads((C.RESULTS / "data_audit.json").read_text())
    mu = league_rates(st)

    # ---- 2026 accuracy rows
    s = pd.read_csv(C.RESULTS / "predictions_2026_scored.csv", dtype={"pid": str})
    comp26 = rate_components(full, mu, cfg, C.TEST_YEAR).set_index("pid")
    acc = []
    for r in s.itertuples():
        c = comp26.loc[r.pid] if r.pid in comp26.index else None
        acc.append({"pid": r.pid, "name": r.name, "role": r.role, "roleSource": r.role_source, "exp": r.experience_band,
                    "careerBf": r.career_bf_before, "age": r.age, "fallback": bool(r.baseline_fallback),
                    "prevBf": r.base_bf, "prevK": r.base_so, "prevRate": r.base_k_rate,
                    "bfHat": r.bf_hat, "rateHat": r.rate_hat, "A": r.A, "A0": r.A0, "B": r.B, "C": r.C, "D": r.D,
                    "lo": r.pi80_lo, "hi": r.pi80_hi, "actualK": r.y_so, "actualBf": r.y_bf,
                    "actualRate": None if r.y_bf == 0 else r.y_k_rate, "status": r.target_status, "actualRole": r.actual_role,
                    "miss": r.miss, "missWorkload": r.miss_workload_part, "missRate": None if pd.isna(r.miss_rate_part) else r.miss_rate_part,
                    "recentRate": None if c is None else c["recent_rate"], "priorRate": None if c is None else c["prior_rate"],
                    "priorWeight": None if c is None else c["prior_weight"]})
    hist_pids = set(s["pid"])

    # ---- 2027 forecasts
    f = pd.read_csv(C.DATA_PRIVATE / "forecasts_2027_full.csv", dtype={"pid": str})
    comp27 = rate_components(full, mu, cfg, C.FORECAST_SEASON).set_index("pid")
    f27rows = full[full["target_season"] == C.FORECAST_SEASON].set_index("pid")
    fc = []
    for r in f.itertuples():
        c = comp27.loc[r.pid]
        src = f27rows.loc[r.pid]
        fc.append({"pid": r.pid, "name": r.name, "role": r.role, "roleSource": r.role_source, "exp": r.experience_band,
                   "careerBf": r.career_bf_before, "age": r.age, "fallback": bool(r.baseline_fallback),
                   "k": round(r.D, 1), "bf": round(r.bf_hat), "rate": r.rate_hat, "lo": r.pi80_lo, "hi": r.pi80_hi,
                   "intervalGroup": r.pi80_group, "prevK": r.base_so, "prevBf": r.base_bf, "prevRate": r.base_k_rate,
                   "lastActive": int(C.FORECAST_SEASON - src["last_active_lag"]), "starterShare": src["starter_share"],
                   "recentRate": c["recent_rate"], "priorRate": c["prior_rate"], "priorWeight": c["prior_weight"],
                   "weightedBf": c["weighted_bf"], "ageAdj": c["age_adjustment"]})
    hist_pids |= set(f["pid"])
    hist = history(st, hist_pids, 2019, C.LAST_COMPLETED_SEASON)

    excl = pd.read_csv(C.RESULTS / "exclusions_2027.csv", dtype={"pid": str})
    dump("exclusions.json", [{"pid": r.pid, "name": r.name, "reason": r.reason, "detail": r.detail} for r in excl.itertuples()])
    dump("accuracy_2026.json", acc)
    dump("forecasts_2027.json", fc)
    dump("history.json", hist)

    t = ev["test_2026"]
    summary = {
        "test2026": {k: t[k] for k in ["n", "n_played", "n_verified_zero", "actual_mean_k", "A", "A0", "B", "C", "D", "workload_mae_bf",
                                       "rate_error", "interval80", "fallback_rows", "unresolved_rows_excluded"]},
        "paired": t["paired_vs_A"], "pairedLiteralZero": t["paired_vs_A0_literal_zero"],
        "byRole": t["by_role"], "byExperience": t["by_experience"],
        # Descriptive split by what happened in 2026 (known only after the season), same bootstrap seed as the protocol.
        "byOutcome": by_group(s, "target_status"),
        "largestMisses": largest_misses(s),
        "heldout": {"pooled": {k: ev["earlier_heldout"]["pooled"][k] for k in ["n", "A", "B", "C", "D", "interval80"]},
                    "bySeason": {y: {k: v[k] for k in ["n", "A", "B", "C", "D"]} for y, v in ev["earlier_heldout"]["by_season"].items()}},
        "development": {"pooled": {k: ev["development"]["pooled"][k] for k in ["n", "A", "B", "C", "D"]},
                        "bySeason": {y: {k: v[k] for k in ["n", "A", "D"]} for y, v in ev["development"]["by_season"].items()},
                        "note": ev["development"]["note"]},
        "coverage": ev["coverage"],
        "selection": {"rate": {"chosen": sel["rate"]["chosen"], "spec": sel["rate"]["chosen_spec"], "candidates": sel["rate"]["candidates"]},
                      "workload": {"chosen": sel["workload"]["chosen"], "spec": sel["workload"]["chosen_spec"], "candidates": sel["workload"]["candidates"]},
                      "treatment2020": sel["treatment_2020"]["chosen"]},
        "cases": cases["presentation"],
        "forecast2027": {"n": len(fc), "byRole": f.groupby("role")["D"].agg(["count", "median", "max"]).round(1).reset_index().to_dict("records")},
        "missedSeason": missed_season_stats(full),
        "workloadScale": workload_scale(st),
    }
    dump("summary.json", summary)

    commit = subprocess.run(["git", "-C", str(C.ROOT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    meta = {
        "title": "Forecasting 2027 MLB Pitcher Strikeouts", "author": "Shirin Alapati",
        "course": "CS 133 — Introduction to Data Visualization, San José State University",
        "forecastCutoff": C.FORECAST_CUTOFF, "dataRetrieved": C.RETRIEVAL_DATE, "runId": cfg["run_id"],
        "frozenCommit": "7f653b9", "builtFromCommit": commit,
        "lastCompletedSeason": C.LAST_COMPLETED_SEASON, "forecastSeason": C.FORECAST_SEASON,
        "eligibilityBf": C.ELIGIBILITY_BF,
        "bootstrapResamples": C.BOOTSTRAP_RESAMPLES, "bootstrapSeed": C.BOOTSTRAP_SEED,
        "appUrl": APP_URL,
        "pool2027": int((full["target_season"] == C.FORECAST_SEASON).sum()),
        "rows": audit["rows"],
        "links": {"repo": "https://github.com/shirinalapati/MLB-Strikeout-Forecast-Lab",
                  "lab": "https://shirin-sports-analytics-lab.vercel.app/",
                  "report": "report.pdf", "forecastCsv": "downloads/forecasts_2027.csv", "accuracyCsv": "downloads/accuracy_2026.csv"},
        "sources": [
            {"name": "Lahman Baseball Database (SABR)", "url": "https://sabr.org/lahman-database/", "terms": "CC BY-SA 3.0",
             "use": "Season pitching totals 1871-2025: career batters faced, history, features and 2006-2025 outcomes"},
            {"name": "MLB Stats API (MLB Advanced Media)", "url": "https://statsapi.mlb.com", "terms": "Individual, non-commercial, non-bulk use (MLBAM notice)",
             "use": "2026 season totals (the test outcomes and the latest inputs) and starter/reliever splits for roles"},
            {"name": "Chadwick Baseball Bureau register", "url": "https://github.com/chadwickbureau/register", "terms": "ODC-By 1.0",
             "use": "Links Lahman and MLB player IDs; birth dates for players newer than the Lahman release"},
        ],
    }
    dump("meta.json", meta)

    dl = C.WEB_PUBLIC / "downloads"
    dl.mkdir(parents=True, exist_ok=True)
    shutil.copy(C.RESULTS / "forecasts_2027.csv", dl / "forecasts_2027.csv")
    s[["pid", "name", "role", "experience_band", "A", "B", "C", "D", "pi80_lo", "pi80_hi", "miss", "miss_workload_part", "miss_rate_part"]].rename(
        columns={"A": "forecast_A_baseline", "D": "forecast_D_model"}).to_csv(dl / "accuracy_2026.csv", index=False)
    figs = C.WEB_PUBLIC / "figures"
    if C.FIGURES.exists():
        figs.mkdir(parents=True, exist_ok=True)
        for p in C.FIGURES.glob("*.png"):
            shutil.copy(p, figs / p.name)
    fm = C.RESULTS / "figures_meta.json"
    if fm.exists():
        dump("figures.json", json.loads(fm.read_text()))
    print("exported:", ", ".join(sorted(p.name for p in OUT.glob("*.json"))))


if __name__ == "__main__":
    main()
