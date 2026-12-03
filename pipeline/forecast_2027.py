"""Issue the 2027 forecasts with the frozen method, refit on target seasons through 2026.

Usage:  .venv/bin/python -m pipeline.forecast_2027

Writes
  results/forecasts_2027.csv          public forecast table (no MLB-copied values)
  data/private/forecasts_2027_full.csv  same rows plus the previous-season inputs (class use)
  results/exclusions_2027.csv         names searched in the app that receive no forecast, and why
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import config as C
from .backtest import RESOLVED, add_intervals, predict_fold
from .models import add_features, league_rates


def main() -> None:
    full = pd.read_csv(C.DATA_PRIVATE / "pitcher_seasons_full.csv", dtype={"pid": str}, low_memory=False)
    st = pd.read_csv(C.DATA_PRIVATE / "season_table.csv", dtype={"pid": str}, low_memory=False)
    cfg = json.loads((C.RESULTS / "frozen" / str(C.TEST_YEAR) / "config.json").read_text())
    mu = league_rates(st)
    elig = full[full["eligible"]].copy()
    X = add_features(elig, mu, scale2020=cfg["treatment_2020"].startswith("scaled"))
    pred = predict_fold(X, C.FORECAST_SEASON, cfg["rate_model"], cfg["workload_model"])

    hist = pd.read_csv(C.RESULTS / "backtest_dev_heldout.csv", dtype={"pid": str})
    s26 = pd.read_csv(C.RESULTS / "predictions_2026_scored.csv", dtype={"pid": str})
    res = pd.concat([hist[["role", "D", "y_so", "target_status"]], s26[["role", "D", "y_so", "target_status"]]], ignore_index=True)
    res = res[res["target_status"].isin(RESOLVED)].assign(resid=lambda d: d["y_so"] - d["D"])
    pred = add_intervals(pred, res)
    pred["forecast_cutoff"] = C.FORECAST_CUTOFF
    pred["run_id"] = cfg["run_id"]
    pred = pred.sort_values("D", ascending=False)

    pred.to_csv(C.DATA_PRIVATE / "forecasts_2027_full.csv", index=False)
    public = pred.rename(columns={"D": "projected_k", "bf_hat": "projected_bf", "rate_hat": "projected_k_rate"})[
        ["pid", "mlbam_id", "name", "role", "role_source", "experience_band", "career_bf_before", "age",
         "projected_k", "projected_bf", "projected_k_rate", "pi80_lo", "pi80_hi", "pi80_group", "baseline_fallback", "forecast_cutoff", "run_id"]]
    public["projected_k"] = public["projected_k"].round(1)
    public["projected_bf"] = public["projected_bf"].round(0)
    public["projected_k_rate"] = public["projected_k_rate"].round(4)
    public.to_csv(C.RESULTS / "forecasts_2027.csv", index=False)

    # who gets no forecast, and why (for the app's search)
    f27 = full[full["target_season"] == C.FORECAST_SEASON]
    below = f27[~f27["eligible"]][["pid", "name", "career_bf_before"]].assign(
        reason="below threshold", detail=lambda d: d["career_bf_before"].astype(int).astype(str) + " career batters faced before 2027 (needs 100)")
    names = full.drop_duplicates("pid", keep="last").set_index("pid")["name"]
    career = st.groupby("pid")["bf"].sum()
    last = st[st["bf"] > 0].groupby("pid")["season"].max()
    outside = last[(last >= 2016) & (last <= C.LAST_COMPLETED_SEASON - 2)]
    outside = outside[career.reindex(outside.index).fillna(0) >= C.ELIGIBILITY_BF]
    nm = st.drop_duplicates("pid", keep="last").set_index("pid")
    out_df = pd.DataFrame({"pid": outside.index, "last_season": outside.values})
    out_df["name"] = out_df["pid"].map(names)
    lah_names = _lahman_names()
    out_df["name"] = out_df["name"].fillna(out_df["pid"].map(lah_names))
    out_df["career_bf_before"] = out_df["pid"].map(career)
    out_df["reason"] = "outside pool"
    out_df["detail"] = "no MLB batter faced in 2025 or 2026 (last in " + out_df["last_season"].astype(str) + ")"
    excl = pd.concat([below, out_df.drop(columns=["last_season"])], ignore_index=True).dropna(subset=["name"])
    excl.sort_values(["reason", "name"]).to_csv(C.RESULTS / "exclusions_2027.csv", index=False)
    print(f"2027 forecasts: {len(public)} eligible pitchers; exclusions listed: {len(excl)} "
          f"({(excl['reason'] == 'below threshold').sum()} below threshold, {(excl['reason'] == 'outside pool').sum()} outside pool)")


def _lahman_names() -> pd.Series:
    from .build_dataset import birth_dates, load_chadwick, load_people, map_ids
    ids, _ = map_ids(load_people(), load_chadwick())
    b = birth_dates(ids, load_chadwick())
    return b.assign(name=(b["first"].fillna("") + " " + b["last"].fillna("")).str.strip()).set_index("pid")["name"]


if __name__ == "__main__":
    main()
