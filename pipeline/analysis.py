"""Descriptive statistics and the tidy result tables used by the report, slides and web app.

Usage:  .venv/bin/python -m pipeline.analysis

Writes results/tables/*.csv. Every table is computed from the season table, the cleaned
pitcher-season rows or results/evaluation.json; nothing is typed in.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import config as C
from .build_dataset import role_from

T = C.RESULTS / "tables"
VARIANT_LABELS = {"A": "A: previous-season strikeouts (baseline)", "A0": "A0: baseline with literal zero after a missed season",
                  "B": "B: new workload x previous rate", "C": "C: previous workload x new rate", "D": "D: full model (new workload x new rate)"}


def describe(x: pd.Series) -> dict:
    x = x.dropna().astype(float)
    if len(x) == 0:
        return {"count": 0}
    q1, med, q3 = np.percentile(x, [25, 50, 75])
    return {"count": len(x), "mean": x.mean(), "sd": x.std(ddof=1) if len(x) > 1 else np.nan, "min": x.min(),
            "q25": q1, "median": med, "q75": q3, "iqr": q3 - q1, "max": x.max()}


def season_roles(st: pd.DataFrame) -> pd.DataFrame:
    s = st[(st["season"] >= C.FIRST_STAT_SEASON) & (st["bf"] > 0)].copy()
    s["role"] = [role_from(r.bf, r.gs, r.g, r.bf_sp, r.gs_sp)[0] for r in s.itertuples()]
    s["k_rate"] = s["so"] / s["bf"]
    return s


def descriptive_tables(st: pd.DataFrame, full: pd.DataFrame) -> dict[str, pd.DataFrame]:
    s = season_roles(st)
    rows = []
    for (season, role), g in pd.concat([s, s.assign(role="all")]).groupby(["season", "role"]):
        for var, col in (("BF", "bf"), ("K", "so"), ("K rate", "k_rate")):
            rows.append({"season": int(season), "role": role, "variable": var, **describe(g[col])})
        rows.append({"season": int(season), "role": role, "variable": "league K rate (BF-weighted)", "count": len(g),
                     "mean": g["so"].sum() / g["bf"].sum()})
    by_season_role = pd.DataFrame(rows)

    # the modeling sample: eligible pitchers, by target season
    e = full[full["eligible"]]
    ms = []
    for t, g in e.groupby("target_season"):
        resolved = g[g["target_status"].isin(["played", "verified_zero"])]
        ms.append({"target_season": int(t), "eligible": len(g), "resolved": len(resolved),
                   "played": int((g["target_status"] == "played").sum()), "verified_zero": int((g["target_status"] == "verified_zero").sum()),
                   "unresolved": int((g["target_status"] == "missing").sum()),
                   "mean_k": resolved["y_so"].mean() if len(resolved) else np.nan,
                   "median_k": resolved["y_so"].median() if len(resolved) else np.nan,
                   "mean_bf": resolved["y_bf"].mean() if len(resolved) else np.nan,
                   "share_zero": (resolved["y_bf"] == 0).mean() if len(resolved) else np.nan,
                   "starters": int((g["role"] == "starter").sum()), "relievers": int((g["role"] == "reliever").sum()),
                   "mixed": int((g["role"] == "mixed").sum()), "openers": int((g["role"] == "opener").sum()),
                   "baseline_fallback": int(g["baseline_fallback"].sum())})
    sample = pd.DataFrame(ms)

    # 2026 test rows by preseason role (count, centre, spread of the outcome)
    t26 = e[(e["target_season"] == C.TEST_YEAR)]
    r26 = []
    for role, g in pd.concat([t26, t26.assign(role="all")]).groupby("role"):
        for var, col in (("actual K", "y_so"), ("actual BF", "y_bf")):
            r26.append({"role": role, "variable": var, **describe(g[col])})
        played = g[g["y_bf"] > 0]
        r26.append({"role": role, "variable": "actual K rate (BF > 0)", **describe(played["y_k_rate"])})
    test_by_role = pd.DataFrame(r26)
    return {"descriptive_by_season_role": by_season_role, "modeling_sample_by_season": sample, "descriptive_2026_by_role": test_by_role}


def result_tables(ev: dict) -> dict[str, pd.DataFrame]:
    out = {}
    t = ev["test_2026"]
    v = []
    for period, block in (("2026 test", t), ("2023-2025 earlier held-out", ev["earlier_heldout"]["pooled"]),
                          ("development (2010-2019, 2021-2022)", ev["development"]["pooled"])):
        for k in ("A", "A0", "B", "C", "D"):
            v.append({"period": period, "variant": k, "label": VARIANT_LABELS[k], "n": block["n"], **block[k]})
    out["variants_by_period"] = pd.DataFrame(v)

    p = []
    for name, d in (("D vs A (2026, primary)", t["paired_vs_A"]), ("D vs A0 literal-zero baseline (2026, sensitivity)", t["paired_vs_A0_literal_zero"])):
        p.append({"comparison": name, "n": d["n"], "mean_improvement_k": d["mean_improvement_k"], "ci95_lo": d["bootstrap95"][0],
                  "ci95_hi": d["bootstrap95"][1], "median_difference_k": d["median_difference_k"], "model_closer": d["model_closer"],
                  "ties": d["ties"], "baseline_closer": d["baseline_closer"], "wilcoxon_p_wilcox": d["wilcoxon_wilcox"]["p_value"],
                  "wilcoxon_z_wilcox": d["wilcoxon_wilcox"]["z"], "wilcoxon_n_used": d["wilcoxon_wilcox"]["n_used"],
                  "wilcoxon_p_pratt": d["wilcoxon_pratt"]["p_value"], "rank_biserial": d["rank_biserial"], "sign_test_p": d["sign_test_p"]})
    out["paired_tests_2026"] = pd.DataFrame(p)

    def grp(rows, key):
        return pd.DataFrame([{key: r[key], "n": r["n"], "mae_A": r["mae_A"], "mae_D": r["mae_D"], "mae_B": r["mae_B"], "mae_C": r["mae_C"],
                              "mean_improvement": r["mean_improvement"], "ci95_lo": r["improvement_ci95"][0], "ci95_hi": r["improvement_ci95"][1],
                              "median_ae_D": r["median_ae_D"], "bias_D": r["bias_D"], "workload_mae_model": r["workload_mae_model"],
                              "workload_mae_previous": r["workload_mae_previous"], "verified_zero": r["verified_zero"], "small_group": r["small_group"]}
                             for r in rows])
    out["by_role_2026"] = grp(t["by_role"], "role")
    out["by_experience_2026"] = grp(t["by_experience"], "experience_band")

    hs = []
    for y, b in ev["earlier_heldout"]["by_season"].items():
        hs.append({"season": int(y), "n": b["n"], **{f"mae_{k}": b[k]["mae"] for k in ("A", "A0", "B", "C", "D")}})
    hs.append({"season": C.TEST_YEAR, "n": t["n"], **{f"mae_{k}": t[k]["mae"] for k in ("A", "A0", "B", "C", "D")}})
    out["mae_by_season_heldout_and_test"] = pd.DataFrame(hs)

    out["coverage_by_threshold"] = pd.DataFrame(ev["coverage"])
    iv = [{"period": "2026 test", **t["interval80"]}, {"period": "2023-2025 earlier held-out", **ev["earlier_heldout"]["pooled"]["interval80"]}]
    out["interval_coverage"] = pd.DataFrame(iv)
    w = []
    for period, b in (("2026 test", t), ("2023-2025 earlier held-out", ev["earlier_heldout"]["pooled"])):
        w.append({"period": period, "workload_mae_model_bf": b["workload_mae_bf"]["model"], "workload_mae_previous_bf": b["workload_mae_bf"]["previous_season"],
                  "rate_rows": b["rate_error"]["rows_with_bf"], "rate_bf_weighted_mae_model": b["rate_error"]["model_bf_weighted_mae"],
                  "rate_bf_weighted_mae_previous": b["rate_error"]["previous_bf_weighted_mae"], "rate_denominator": b["rate_error"]["denominator"]})
    out["workload_and_rate_error"] = pd.DataFrame(w)
    return out


def main() -> None:
    st = pd.read_csv(C.DATA_PRIVATE / "season_table.csv", dtype={"pid": str}, low_memory=False)
    full = pd.read_csv(C.DATA_PRIVATE / "pitcher_seasons_full.csv", dtype={"pid": str}, low_memory=False)
    ev = json.loads((C.RESULTS / "evaluation.json").read_text())
    T.mkdir(parents=True, exist_ok=True)
    tables = {**descriptive_tables(st, full), **result_tables(ev)}
    for name, df in tables.items():
        df.round(4).to_csv(T / f"{name}.csv", index=False)
    d = tables["descriptive_by_season_role"]
    last = d[(d["season"] == C.LAST_COMPLETED_SEASON) & (d["variable"] == "K")][["role", "count", "mean", "median", "sd", "max"]]
    print("wrote", len(tables), "tables to results/tables/. 2026 strikeouts by role (pitchers who appeared):")
    print(last.round(1).to_string(index=False))


if __name__ == "__main__":
    main()
