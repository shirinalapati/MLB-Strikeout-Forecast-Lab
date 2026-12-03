"""Score the frozen 2026 forecasts, the earlier held-out seasons and the development seasons.

Usage:  .venv/bin/python -m pipeline.score

Reads results/frozen/2026/predictions_2026.csv (committed before this script ever ran) and the
2026 outcomes, and writes results/evaluation.json, results/predictions_2026_scored.csv and
results/cases.json.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from scipy import stats

from . import config as C

RESOLVED = ["played", "verified_zero"]
VARIANTS = {"A": "Baseline: previous-season strikeouts", "B": "New workload x previous rate",
            "C": "Previous workload x new rate", "D": "Full model: new workload x new rate"}


def boot_mean_ci(x: np.ndarray, seed: int = C.BOOTSTRAP_SEED, n: int = C.BOOTSTRAP_RESAMPLES) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(x), size=(n, len(x)))
    means = x[idx].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(lo), float(hi)


def error_summary(s: pd.DataFrame) -> dict:
    """Metrics for one set of rows with outcomes. s must have y_so, y_bf, y_k_rate, A..D, bf_hat, rate_hat, base_bf, base_k_rate."""
    out = {"n": int(len(s)), "n_played": int((s["y_bf"] > 0).sum()), "n_verified_zero": int((s["y_bf"] == 0).sum()),
           "actual_mean_k": float(s["y_so"].mean())}
    for v in ["A", "A0", "B", "C", "D"]:
        e = s[v] - s["y_so"]
        out[v] = {"mae": float(e.abs().mean()), "median_ae": float(e.abs().median()), "bias": float(e.mean()), "rmse": float(np.sqrt((e ** 2).mean()))}
    out["workload_mae_bf"] = {"model": float((s["bf_hat"] - s["y_bf"]).abs().mean()), "previous_season": float((s["base_bf"] - s["y_bf"]).abs().mean()),
                              "model_bias": float((s["bf_hat"] - s["y_bf"]).mean()), "previous_bias": float((s["base_bf"] - s["y_bf"]).mean())}
    p = s[s["y_bf"] > 0]
    w = p["y_bf"]
    out["rate_error"] = {
        "rows_with_bf": int(len(p)), "denominator": "sum of actual batters faced over rows with actual BF > 0 (weighted); count of those rows (median)",
        "model_bf_weighted_mae": float((w * (p["rate_hat"] - p["y_k_rate"]).abs()).sum() / w.sum()),
        "previous_bf_weighted_mae": float((w * (p["base_k_rate"] - p["y_k_rate"]).abs()).sum() / w.sum()),
        "model_median_ae": float((p["rate_hat"] - p["y_k_rate"]).abs().median()),
        "previous_median_ae": float((p["base_k_rate"] - p["y_k_rate"]).abs().median()),
    }
    if {"pi80_lo", "pi80_hi"}.issubset(s.columns) and s["pi80_lo"].notna().any():
        q = s.dropna(subset=["pi80_lo"])
        inside = (q["y_so"] >= q["pi80_lo"]) & (q["y_so"] <= q["pi80_hi"])
        out["interval80"] = {"rows": int(len(q)), "coverage": float(inside.mean()), "mean_width": float((q["pi80_hi"] - q["pi80_lo"]).mean()),
                             "below": float((q["y_so"] < q["pi80_lo"]).mean()), "above": float((q["y_so"] > q["pi80_hi"]).mean())}
    return out


def paired_test(s: pd.DataFrame, base: str = "A") -> dict:
    d = ((s[base] - s["y_so"]).abs() - (s["D"] - s["y_so"]).abs()).to_numpy()
    lo, hi = boot_mean_ci(d)
    nz = d[d != 0]
    res = {"n": int(len(d)), "mean_improvement_k": float(d.mean()), "bootstrap95": [lo, hi], "median_difference_k": float(np.median(d)),
           "model_closer": int((d > 0).sum()), "ties": int((d == 0).sum()), "baseline_closer": int((d < 0).sum()),
           "definition": f"d = |{base} - actual| - |D - actual| in strikeouts; positive means the full model was closer"}
    for zm in ("wilcox", "pratt"):
        w = stats.wilcoxon(d, zero_method=zm, alternative="two-sided", method="asymptotic")
        res[f"wilcoxon_{zm}"] = {"statistic": float(w.statistic), "p_value": float(w.pvalue),
                                 "z": float(getattr(w, "zstatistic", np.nan)) if hasattr(w, "zstatistic") else None,
                                 "n_used": int(len(nz) if zm == "wilcox" else len(d))}
    # matched-pairs rank-biserial correlation as an effect size for the rank test
    ranks = stats.rankdata(np.abs(nz))
    res["rank_biserial"] = float((ranks[nz > 0].sum() - ranks[nz < 0].sum()) / ranks.sum()) if len(nz) else None
    sign = stats.binomtest(int((nz > 0).sum()), int(len(nz)), 0.5)
    res["sign_test_p"] = float(sign.pvalue)
    res["note"] = ("The Wilcoxon signed-rank test asks whether the paired differences are distributed symmetrically around zero; "
                   "it is not a test of the mean. The mean improvement and its bootstrap interval answer the 'how many strikeouts' question.")
    return res


def by_group(s: pd.DataFrame, col: str) -> list[dict]:
    rows = []
    for g, x in s.groupby(col, dropna=False):
        d = ((x["A"] - x["y_so"]).abs() - (x["D"] - x["y_so"]).abs()).to_numpy()
        lo, hi = boot_mean_ci(d) if len(d) > 1 else (np.nan, np.nan)
        rows.append({col: None if pd.isna(g) else g, "n": int(len(x)), "mae_A": float((x["A"] - x["y_so"]).abs().mean()),
                     "mae_D": float((x["D"] - x["y_so"]).abs().mean()), "mae_B": float((x["B"] - x["y_so"]).abs().mean()),
                     "mae_C": float((x["C"] - x["y_so"]).abs().mean()), "mean_improvement": float(d.mean()), "improvement_ci95": [lo, hi],
                     "median_ae_D": float((x["D"] - x["y_so"]).abs().median()), "bias_D": float((x["D"] - x["y_so"]).mean()),
                     "workload_mae_model": float((x["bf_hat"] - x["y_bf"]).abs().mean()), "workload_mae_previous": float((x["base_bf"] - x["y_bf"]).abs().mean()),
                     "verified_zero": int((x["y_bf"] == 0).sum()), "small_group": bool(len(x) < 30)})
    return rows


def decompose(s: pd.DataFrame) -> pd.DataFrame:
    """Split each miss (actual - forecast) into workload and rate parts that add up exactly."""
    out = s.copy()
    fc = out["bf_hat"] * out["rate_hat"]
    played = out["y_bf"] > 0
    r = out["y_so"] / out["y_bf"].where(played)
    out["miss"] = (out["y_so"] - fc).round(2)
    out["miss_workload_part"] = np.where(played, (out["y_bf"] - out["bf_hat"]) * (r + out["rate_hat"]) / 2, -fc).round(2)
    out["miss_rate_part"] = np.where(played, (r - out["rate_hat"]) * (out["y_bf"] + out["bf_hat"]) / 2, np.nan).round(2)
    out["miss_note"] = np.where(played, "", "did not appear in a 2026 MLB game; strikeout rate undefined")
    return out


def coverage_table(full: pd.DataFrame, league: pd.DataFrame) -> list[dict]:
    rows = []
    for T, g in full[full["target_status"].isin(RESOLVED + ["missing"]) & (full["target_season"] <= C.LAST_COMPLETED_SEASON)].groupby("target_season"):
        lk = float(league.loc[league["season"] == T, "league_so"].iloc[0])
        r = {"target_season": int(T), "pool": int(len(g)), "league_k": lk, "pool_k_share": float(g["y_so"].sum() / lk)}
        for t in C.COVERAGE_THRESHOLDS:
            e = g[g[f"eligible_{t}"]]
            r[f"eligible_{t}"] = int(len(e))
            r[f"pool_share_{t}"] = float(len(e) / len(g))
            r[f"k_share_{t}"] = float(e["y_so"].sum() / lk)
        rows.append(r)
    return rows


def pick_case(s: pd.DataFrame, role: str) -> dict:
    x = s[(s["role"] == role) & (s["y_bf"] > 0)].copy()
    x["abs_err"] = (x["D"] - x["y_so"]).abs()
    med = x["abs_err"].median()
    x["dist"] = (x["abs_err"] - med).abs()
    pick = x.sort_values(["dist", "y_bf"], ascending=[True, False]).iloc[0]
    return {"rule": f"2026 {role} (preseason role, actual BF > 0) whose |D - actual| is closest to the {role} median absolute error ({med:.1f} K); ties go to more actual BF",
            "pid": pick["pid"], "name": pick["name"], "role_median_abs_error": float(med), "abs_error": float(pick["abs_err"])}


def data_checks(full: pd.DataFrame) -> dict:
    """Rule-based spot checks of eligibility on real pitchers (nothing about any player is hard-coded)."""
    f27 = full[full["target_season"] == C.FORECAST_SEASON]
    e27 = f27[f27["eligible"]]
    out = {}
    lc = e27.sort_values("career_bf_before", ascending=False).iloc[0]
    out["long_career"] = {"rule": "2027 eligible pitcher with the most career BF", **_brief(lc)}
    pr = e27[(e27["gs_lag1"] == 0) & (e27["gs_lag2"].fillna(0) == 0) & (e27["gs_lag3"].fillna(0) == 0) & (e27["role"] == "reliever")]
    pr = pr.sort_values(["career_bf_before"], ascending=False).iloc[0]
    out["pure_reliever"] = {"rule": "2027 eligible reliever with no starts in 2024-2026 and the most career BF", **_brief(pr)}
    for cb, label in ((C.ELIGIBILITY_BF, "boundary_included"), (C.ELIGIBILITY_BF - 1, "boundary_excluded")):
        x = full[full["career_bf_before"] == cb].sort_values("target_season", ascending=False)
        out[label] = {"rule": f"most recent pool pitcher with exactly {cb} career BF before the target season",
                      **(_brief(x.iloc[0]) if len(x) else {"found": False})}
    ms = e27[e27["bf_lag1"] == 0].sort_values("base_bf", ascending=False).iloc[0]
    out["missed_previous_season"] = {"rule": "2027 eligible pitcher with no 2026 BF and the most 2025 BF (baseline and role fall back to 2025)", **_brief(ms)}
    return out


def _brief(r: pd.Series) -> dict:
    keys = ["pid", "name", "target_season", "career_bf_before", "eligible", "role", "role_source", "baseline_fallback",
            "bf_lag1", "bf_lag2", "target_status"]
    return {k: (None if pd.isna(r.get(k)) else (r.get(k).item() if hasattr(r.get(k), "item") else r.get(k))) for k in keys}


def find_person(first: str, last: str, birth_year: int) -> int | None:
    cols = ["key_mlbam", "name_first", "name_last", "birth_year"]
    ch = pd.concat([pd.read_csv(C.raw_dir("chadwick") / f"people-{c}.csv", dtype=str, usecols=cols) for c in "0123456789abcdef"])
    m = ch[(ch["name_first"] == first) & (ch["name_last"] == last) & (ch["birth_year"] == str(birth_year)) & ch["key_mlbam"].notna()]
    return int(m["key_mlbam"].iloc[0]) if len(m) == 1 else None


def person_status(full: pd.DataFrame, season_table: pd.DataFrame, mlbam: int) -> dict:
    pid = str(mlbam)
    seasons = season_table[season_table["pid"] == pid].sort_values("season")
    recent = seasons[seasons["season"] >= 2021][["season", "g", "gs", "bf", "so"]].to_dict("records")
    rows = full[full["pid"] == pid].sort_values("target_season")
    status = {}
    for T in (C.TEST_YEAR, C.FORECAST_SEASON):
        r = rows[rows["target_season"] == T]
        if len(r):
            r = r.iloc[0]
            status[str(T)] = {"in_pool": True, "career_bf_before": float(r["career_bf_before"]), "eligible": bool(r["eligible"]),
                              "role": r["role"], "role_source": r["role_source"], "baseline_fallback": bool(r["baseline_fallback"]),
                              "target_status": r["target_status"]}
        else:
            status[str(T)] = {"in_pool": False}
    return {"mlbam_id": mlbam, "recent_seasons": recent, "status": status}


def main() -> None:
    full = pd.read_csv(C.DATA_PRIVATE / "pitcher_seasons_full.csv", dtype={"pid": str}, low_memory=False)
    st = pd.read_csv(C.DATA_PRIVATE / "season_table.csv", dtype={"pid": str}, low_memory=False)
    league = pd.read_csv(C.RESULTS / "league_totals_by_season.csv")
    frozen = pd.read_csv(C.RESULTS / "frozen" / str(C.TEST_YEAR) / "predictions_2026.csv", dtype={"pid": str})
    cfg = json.loads((C.RESULTS / "frozen" / str(C.TEST_YEAR) / "config.json").read_text())
    out = full.set_index(["pid", "target_season"])[["y_bf", "y_so", "y_k_rate", "target_status", "actual_role"]]
    s26 = frozen.join(out, on=["pid", "target_season"])
    missing = s26[~s26["target_status"].isin(RESOLVED)]
    s26 = s26[s26["target_status"].isin(RESOLVED)].copy()

    hist = pd.read_csv(C.RESULTS / "backtest_dev_heldout.csv", dtype={"pid": str})
    dev = hist[hist["split"] == "development"]
    held = hist[hist["split"] == "earlier held-out"]

    ev = {"run_id": cfg["run_id"], "frozen_file": "results/frozen/2026/predictions_2026.csv",
          "variants": VARIANTS,
          "test_2026": {**error_summary(s26), "unresolved_rows_excluded": int(len(missing)),
                        "paired_vs_A": paired_test(s26, "A"), "paired_vs_A0_literal_zero": paired_test(s26, "A0"),
                        "fallback_rows": int(s26["baseline_fallback"].sum()),
                        "by_role": by_group(s26, "role"), "by_experience": by_group(s26, "experience_band")},
          "earlier_heldout": {"pooled": error_summary(held), "by_season": {int(t): error_summary(g) for t, g in held.groupby("target_season")},
                              "paired_vs_A_pooled": paired_test(held, "A")},
          "development": {"pooled": error_summary(dev), "by_season": {int(t): error_summary(g) for t, g in dev.groupby("target_season")},
                          "note": "Development seasons were used to choose the models; their errors are optimistic and are shown only for context."},
          "coverage": coverage_table(full, league)}
    (C.RESULTS / "evaluation.json").write_text(json.dumps(ev, indent=1, default=float))
    decompose(s26).to_csv(C.RESULTS / "predictions_2026_scored.csv", index=False)

    cases = {"presentation": {"starter": pick_case(s26, "starter"), "reliever": pick_case(s26, "reliever")},
             "data_checks": data_checks(full)}
    steele = find_person("Justin", "Steele", 1995)
    cases["justin_steele"] = {"lookup": "Chadwick register: first name Justin, last name Steele, born 1995", "mlbam_id": steele,
                              **(person_status(full, st, steele) if steele else {"found": False})}
    (C.RESULTS / "cases.json").write_text(json.dumps(cases, indent=1, default=str))
    t = ev["test_2026"]
    print(f"2026: n={t['n']}  MAE A={t['A']['mae']:.2f}  D={t['D']['mae']:.2f}  improvement={t['paired_vs_A']['mean_improvement_k']:.2f} "
          f"CI={t['paired_vs_A']['bootstrap95']}  Wilcoxon p={t['paired_vs_A']['wilcoxon_wilcox']['p_value']:.3g}")


if __name__ == "__main__":
    main()
