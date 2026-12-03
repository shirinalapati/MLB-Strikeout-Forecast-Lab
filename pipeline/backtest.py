"""Development tuning, model selection, earlier held-out folds and the frozen 2026 forecast.

Usage:  .venv/bin/python -m pipeline.backtest

Writes
  results/selection.json                    every candidate's development score and the choice made
  results/backtest_dev_heldout.csv          forecasts with outcomes for 2010-2025 (development + earlier held-out)
  results/frozen/2026/predictions_2026.csv  2026 forecasts WITHOUT outcomes (frozen before scoring)
  results/frozen/2026/config.json           the configuration and run ID behind the frozen file

It never reads a 2026 outcome: the 2026 rows are stripped of every target column before prediction.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import subprocess
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from . import config as C
from .models import COMPLEXITY, RateR1, RateR2, WorkW1, WorkW2, WorkW3, WorkW4, add_features, league_rates, make_rate, make_work

TARGET_COLS = ["y_bf", "y_so", "y_g", "y_gs", "y_k_rate", "target_source", "target_status", "actual_role"]
RESOLVED = ["played", "verified_zero"]


def load() -> tuple[pd.DataFrame, dict]:
    df = pd.read_csv(C.DATA_PRIVATE / "pitcher_seasons_full.csv", dtype={"pid": str}, low_memory=False)
    st = pd.read_csv(C.DATA_PRIVATE / "season_table.csv", dtype={"pid": str}, low_memory=False)
    return df[df["eligible"]].copy(), league_rates(st)


def split(X: pd.DataFrame, T: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    train = X[(X["target_season"] < T) & X["target_status"].isin(RESOLVED)]
    test = X[X["target_season"] == T]
    return train, test


# ---------------------------------------------------------------- tuning


def rate_grid() -> list[dict]:
    g = [{"model": "R1", "w2": w2, "w3": w3, "m": m, "age": age}
         for w2, w3, m, age in itertools.product([0.5, 0.67, 0.8, 1.0], [0.0, 0.25, 0.5, 0.8], [25, 50, 100, 200, 300, 500, 800], [False, True])]
    return g + [{"model": "R2", "alpha": a} for a in [0.1, 1, 10, 100]]


def work_grid() -> list[dict]:
    return ([{"model": "W1"}] + [{"model": "W2", "alpha": a} for a in [0.1, 1, 10, 100]]
            + [{"model": "W3", "C": c, "alpha": a} for c in [0.1, 1, 10] for a in [0.1, 1, 10, 100]]
            + [{"model": "W4", "alpha": a} for a in [0.0, 0.1, 1.0]])


def key(spec: dict) -> str:
    return json.dumps(spec, sort_keys=True)


def tune(X: pd.DataFrame, kind: str, years: list[int]) -> pd.DataFrame:
    """Score every candidate configuration fold by fold on the given target seasons."""
    grid = rate_grid() if kind == "rate" else work_grid()
    rows = []
    for T in years:
        train, test = split(X, T)
        test = test[test["target_status"].isin(RESOLVED)]
        if kind == "rate":
            test = test[test["y_bf"] > 0]
        for spec in grid:
            m = (make_rate(spec) if kind == "rate" else make_work(spec)).fit(train)
            p = m.predict(test)
            if kind == "rate":
                num, den = float((test["y_bf"] * (test["y_k_rate"] - p).abs()).sum()), float(test["y_bf"].sum())
            else:
                num, den = float((test["y_bf"] - p).abs().sum()), float(len(test))
            rows.append({"spec": key(spec), "model": spec["model"], "T": T, "num": num, "den": den})
    return pd.DataFrame(rows)


def one_se_choice(scores: pd.DataFrame) -> dict:
    """Best configuration per candidate, then the simplest candidate within one SE of the best (per-fold differences)."""
    pooled = scores.groupby(["model", "spec"]).agg(num=("num", "sum"), den=("den", "sum")).reset_index()
    pooled["score"] = pooled["num"] / pooled["den"]
    best_per_model = pooled.loc[pooled.groupby("model")["score"].idxmin()].set_index("model")
    fold = scores.assign(score=scores["num"] / scores["den"])
    per_fold = {m: fold[fold["spec"] == best_per_model.loc[m, "spec"]].set_index("T")["score"] for m in best_per_model.index}
    best = best_per_model["score"].idxmin()
    table = []
    for m in sorted(best_per_model.index, key=lambda x: COMPLEXITY[x]):
        diff = (per_fold[m] - per_fold[best]).dropna()
        se = float(diff.std(ddof=1) / np.sqrt(len(diff))) if len(diff) > 1 else 0.0
        table.append({"model": m, "spec": json.loads(best_per_model.loc[m, "spec"]), "dev_score": float(best_per_model.loc[m, "score"]),
                      "mean_fold_diff_vs_best": float(diff.mean()), "se_of_diff": se, "within_1se": bool(diff.mean() <= se)})
    chosen = next(t for t in table if t["within_1se"])
    return {"best_by_score": best, "chosen": chosen["model"], "chosen_spec": chosen["spec"], "candidates": table}


def choose_2020_treatment(df: pd.DataFrame, mu: dict, work_spec: dict) -> dict:
    res = {}
    for scale in (False, True):
        X = add_features(df, mu, scale)
        s = tune_single(X, work_spec, [2021, 2022])
        res[scale] = s
    diff = res[True] - res[False]
    se = float(diff.std(ddof=1) / np.sqrt(len(diff)))
    scaled = bool(diff.mean() < -se)
    return {"raw_mae_by_fold": res[False].round(3).to_dict(), "scaled_mae_by_fold": res[True].round(3).to_dict(),
            "mean_diff_scaled_minus_raw": float(diff.mean()), "se": se, "chosen": "scaled x162/60" if scaled else "raw counts", "scale2020": scaled}


def tune_single(X: pd.DataFrame, spec: dict, years: list[int]) -> pd.Series:
    out = {}
    for T in years:
        train, test = split(X, T)
        test = test[test["target_status"].isin(RESOLVED)]
        p = make_work(spec).fit(train).predict(test)
        out[T] = float((test["y_bf"] - p).abs().mean())
    return pd.Series(out)


# ---------------------------------------------------------------- running the selected method


def predict_fold(X: pd.DataFrame, T: int, rate_spec: dict, work_spec: dict) -> pd.DataFrame:
    train, test = split(X, T)
    blind = test.drop(columns=[c for c in TARGET_COLS if c in test.columns])
    rate = make_rate(rate_spec).fit(train)
    work = make_work(work_spec).fit(train)
    out = blind[["pid", "mlbam_id", "name", "target_season", "role", "role_source", "experience_band", "career_bf_before",
                 "baseline_fallback", "base_bf", "base_so", "base_k_rate", "so_lag1", "age"]].copy()
    out["rate_hat"] = rate.predict(blind).round(5)
    out["bf_hat"] = work.predict(blind).round(2)
    if hasattr(work, "p_active"):
        out["p_active"] = work.p_active(blind).round(4)
    out["A"] = out["base_so"].astype(float)
    out["A0"] = np.where(blind["bf_lag1"] > 0, blind["so_lag1"], 0).astype(float)
    out["B"] = (out["bf_hat"] * out["base_k_rate"]).round(2)
    out["C"] = (out["base_bf"] * out["rate_hat"]).round(2)
    out["D"] = (out["bf_hat"] * out["rate_hat"]).round(2)
    return out.drop(columns=["so_lag1"])


def add_intervals(pred: pd.DataFrame, residuals: pd.DataFrame) -> pd.DataFrame:
    """Empirical 80% prediction intervals from out-of-sample residuals of earlier seasons."""
    lo_q, hi_q = (1 - C.INTERVAL_LEVEL) / 2, 1 - (1 - C.INTERVAL_LEVEL) / 2
    bins = C.INTERVAL_FORECAST_BINS
    res = residuals.assign(bin=pd.cut(residuals["D"], bins, right=False, labels=False))
    p = pred.assign(bin=pd.cut(pred["D"], bins, right=False, labels=False))
    lo, hi, src = [], [], []
    for r in p.itertuples():
        g = res[(res["role"] == r.role) & (res["bin"] == r.bin)]
        level = "role x forecast bin"
        if len(g) < C.INTERVAL_MIN_GROUP:
            g, level = res[res["bin"] == r.bin], "forecast bin (pooled roles)"
        if len(g) < C.INTERVAL_MIN_GROUP:
            g, level = res, "all residuals"
        q = g["resid"].quantile([lo_q, hi_q]).to_numpy()
        lo.append(max(0.0, r.D + q[0]))
        hi.append(max(0.0, r.D + q[1]))
        src.append(level)
    out = pred.copy()
    out["pi80_lo"], out["pi80_hi"], out["pi80_group"] = np.round(lo, 1), np.round(hi, 1), src
    return out


def git_sha() -> str:
    try:
        return subprocess.run(["git", "-C", str(C.ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return "unknown"


def main() -> None:
    df, mu = load()
    X_raw = add_features(df, mu, scale2020=False)

    rate_scores = tune(X_raw, "rate", C.DEV_YEARS)
    rate_sel = one_se_choice(rate_scores)
    work_scores = tune(X_raw, "work", C.DEV_YEARS)
    work_sel = one_se_choice(work_scores)
    t2020 = choose_2020_treatment(df, mu, work_sel["chosen_spec"])
    X = add_features(df, mu, scale2020=t2020["scale2020"])
    rate_spec, work_spec = rate_sel["chosen_spec"], work_sel["chosen_spec"]

    folds = C.DEV_YEARS + C.HELDOUT_YEARS + [C.TEST_YEAR]
    preds = {T: predict_fold(X, T, rate_spec, work_spec) for T in folds}
    outcomes = df.set_index(["pid", "target_season"])[["y_bf", "y_so", "y_k_rate", "target_status", "actual_role"]]

    # residuals and intervals use only earlier seasons
    scored = []
    for T in folds:
        p = preds[T]
        if scored:
            earlier = pd.concat(scored)
            preds[T] = p = add_intervals(p, earlier[earlier["target_status"].isin(RESOLVED)])
        if T == C.TEST_YEAR:
            continue
        s = p.join(outcomes, on=["pid", "target_season"])
        s["resid"] = s["y_so"] - s["D"]
        scored.append(s)
    hist = pd.concat(scored, ignore_index=True)
    hist["split"] = np.where(hist["target_season"].isin(C.DEV_YEARS), "development", "earlier held-out")
    C.RESULTS.mkdir(exist_ok=True)
    hist.to_csv(C.RESULTS / "backtest_dev_heldout.csv", index=False)

    selection = {"rate": rate_sel, "workload": work_sel, "treatment_2020": t2020,
                 "rule": "best configuration per candidate on pooled development score; simplest candidate within one SE of the best (per-fold differences)",
                 "dev_years": C.DEV_YEARS, "heldout_years": C.HELDOUT_YEARS, "test_year": C.TEST_YEAR}
    (C.RESULTS / "selection.json").write_text(json.dumps(selection, indent=1))
    rate_scores.to_csv(C.RESULTS / "tuning_rate.csv", index=False)
    work_scores.to_csv(C.RESULTS / "tuning_workload.csv", index=False)

    frozen_dir = C.RESULTS / "frozen" / str(C.TEST_YEAR)
    frozen_dir.mkdir(parents=True, exist_ok=True)
    test_pred = preds[C.TEST_YEAR]
    assert not any(c in test_pred.columns for c in ["y_bf", "y_so", "y_k_rate"]), "frozen file must not contain outcomes"
    test_pred.to_csv(frozen_dir / "predictions_2026.csv", index=False)
    cfg = {"rate_model": rate_spec, "workload_model": work_spec, "treatment_2020": t2020["chosen"],
           "interval": {"level": C.INTERVAL_LEVEL, "bins": [b if np.isfinite(b) else "inf" for b in C.INTERVAL_FORECAST_BINS],
                        "min_group": C.INTERVAL_MIN_GROUP, "residual_seasons": [y for y in folds if y < C.TEST_YEAR]},
           "training_seasons": f"{C.FIRST_TARGET_SEASON}-{C.TEST_YEAR - 1} (2020 never a target)",
           "code_commit_at_run": git_sha(), "data_manifest_sha256": hashlib.sha256((C.DATA_RAW / "MANIFEST.csv").read_bytes()).hexdigest(),
           "rows": int(len(test_pred)), "created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    cfg["run_id"] = hashlib.sha256(json.dumps(cfg, sort_keys=True).encode() + (frozen_dir / "predictions_2026.csv").read_bytes()).hexdigest()[:12]
    (frozen_dir / "config.json").write_text(json.dumps(cfg, indent=1))
    print("rate:", rate_sel["chosen"], rate_spec, "| workload:", work_sel["chosen"], work_spec, "| 2020:", t2020["chosen"], "| run", cfg["run_id"])


if __name__ == "__main__":
    main()
