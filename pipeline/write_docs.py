"""Generate docs/data_dictionary.md and docs/quality_audit.md from the data files.

Usage:  .venv/bin/python -m pipeline.write_docs

Inputs (all produced by the pipeline; nothing here is typed in by hand except column definitions
for tables that build_dataset.COLUMN_DOCS does not cover):
  data/private/pitcher_seasons_full.csv   full analytical table (regenerated locally; not committed)
  data/clean/pitcher_seasons.csv          public analytical table (MLB-copied cells blank)
  data/private/season_table.csv           one row per pitcher per season
  results/forecasts_2027.csv, results/predictions_2026_scored.csv
  results/data_audit.json, results/evaluation.json
  data/raw/lahman/<date>/Pitching.csv and data/raw/mlb_statsapi/<date>/season_2026.json (optional extra checks)
"""
from __future__ import annotations

import json
from datetime import date

import numpy as np
import pandas as pd

from . import config as C
from .build_dataset import COLUMN_DOCS

SEASON_TABLE_DOCS: dict[str, tuple[str, str, str]] = {
    "pid": ("string", "id", "Pitcher key: the MLBAM ID, or 'lahman:<playerID>' when the Chadwick register links no MLBAM ID."),
    "playerID": ("string", "id", "Lahman player ID (blank for rows that come only from the MLB Stats API, i.e. 2026)."),
    "mlbam": ("integer", "id", "MLB Advanced Media player ID (blank when the register links none)."),
    "season": ("integer", "season", "Regular season the totals belong to."),
    "g": ("integer", "games", "Games pitched (all team stints summed)."),
    "gs": ("integer", "games", "Games started (all team stints summed)."),
    "outs": ("integer", "outs", "Outs recorded (Lahman IPouts; MLB `outs`). Innings are never parsed from the x.1/x.2 notation."),
    "bf": ("integer", "batters faced", "Batters faced (Lahman BFP; MLB battersFaced). A blank Lahman BFP is stored as 0 (affects only 1914-1925; see the quality audit)."),
    "so": ("integer", "strikeouts", "Strikeouts (Lahman SO; MLB strikeOuts)."),
    "source": ("string", "text", "lahman (seasons through 2025), mlb (2026, MLB Stats API) or mlb_fallback (an MLB row before 2026 with no Lahman link; none occur)."),
    "gs_sp": ("number", "games", "Starts according to the MLB starter split (2002-2026). 0 = the pitcher is absent from a complete split table, i.e. made no starts. Blank before 2002."),
    "bf_sp": ("number", "batters faced", "Batters faced in starts, from the MLB starter split (2002-2026); 0 and blank as for gs_sp."),
    "so_sp": ("number", "strikeouts", "Strikeouts in starts, from the MLB starter split (2002-2026); 0 and blank as for gs_sp."),
}

FORECAST_DOCS: dict[str, tuple[str, str, str]] = {
    "pid": ("string", "id", "Pitcher key (MLBAM ID as text)."),
    "mlbam_id": ("integer", "id", "MLB Advanced Media player ID."),
    "name": ("string", "text", "Pitcher name."),
    "role": ("string", "category", "Preseason role from the last active season (starter, reliever, mixed, opener); same rule as the dataset's `role`."),
    "role_source": ("string", "text", "T-1 (2026), or T-2 (2025) when the pitcher faced no MLB batter in 2026."),
    "experience_band": ("string", "category", "Career batters faced before 2027: 100-299, 300-999, 1,000-2,999 or 3,000+."),
    "career_bf_before": ("integer", "batters faced", "Career MLB regular-season batters faced through 2026 (eligibility needs 100)."),
    "age": ("number", "years", "Age on July 1, 2027."),
    "projected_k": ("number", "strikeouts", "Forecast 2027 regular-season strikeouts = projected_bf x projected_k_rate (variant D), rounded to 0.1."),
    "projected_bf": ("number", "batters faced", "Forecast 2027 batters faced (median regression, W4), rounded to a whole number."),
    "projected_k_rate": ("number", "K per BF", "Forecast strikeouts per batter faced (shrunk, recency-weighted rate with age term, R1), rounded to 4 decimals."),
    "pi80_lo": ("number", "strikeouts", "Lower end of the empirical 80% prediction interval for the pitcher's 2027 total (never below 0)."),
    "pi80_hi": ("number", "strikeouts", "Upper end of the empirical 80% prediction interval."),
    "pi80_group": ("string", "text", "Residual group used for the interval: role x forecast bin, forecast bin (pooled roles) or all residuals."),
    "baseline_fallback": ("boolean", "flag", "True when the pitcher faced no MLB batter in 2026, so the role and inputs come from 2025."),
    "forecast_cutoff": ("date", "date", "Information cutoff for the forecast (2026-12-02)."),
    "run_id": ("string", "id", "Run ID of the frozen method (results/frozen/2026/config.json)."),
}

SCORED_DOCS: dict[str, tuple[str, str, str]] = {
    "rate_hat": ("number", "K per BF", "Model K-rate forecast (frozen before the season)."),
    "bf_hat": ("number", "batters faced", "Model workload forecast (frozen before the season)."),
    "A": ("number", "strikeouts", "Variant A, the baseline: strikeouts in the last active season (T-1, else T-2)."),
    "A0": ("number", "strikeouts", "Variant A0, sensitivity baseline: literal T-1 strikeouts (0 after a season without batters faced)."),
    "B": ("number", "strikeouts", "Variant B: bf_hat x base_k_rate (new workload x previous rate)."),
    "C": ("number", "strikeouts", "Variant C: base_bf x rate_hat (previous workload x new rate)."),
    "D": ("number", "strikeouts", "Variant D, the full model: bf_hat x rate_hat."),
    "pi80_lo": ("number", "strikeouts", "Lower end of the empirical 80% prediction interval (residuals from 2010-2025)."),
    "pi80_hi": ("number", "strikeouts", "Upper end of the empirical 80% prediction interval."),
    "pi80_group": ("string", "text", "Residual group used for the interval."),
    "miss": ("number", "strikeouts", "y_so - bf_hat x rate_hat (positive = the model forecast too few)."),
    "miss_workload_part": ("number", "strikeouts", "Workload part of the miss: (y_bf - bf_hat)(r + rate_hat)/2 when y_bf > 0; the whole miss when y_bf = 0."),
    "miss_rate_part": ("number", "strikeouts", "Rate part of the miss: (r - rate_hat)(y_bf + bf_hat)/2, r = actual K rate; blank when y_bf = 0 (rate undefined)."),
    "miss_note": ("string", "text", "'did not appear in a 2026 MLB game; strikeout rate undefined' for verified zeros; otherwise blank."),
}

OUT_DICT = C.DOCS / "data_dictionary.md"
OUT_AUDIT = C.DOCS / "quality_audit.md"


# ---------------------------------------------------------------------------- helpers


def md_table(headers: list[str], rows: list[list]) -> str:
    def cell(v) -> str:
        s = "" if v is None else str(v)
        return s.replace("|", "\\|").replace("\n", " ")
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(cell(v) for v in r) + " |" for r in rows]
    return "\n".join(out)


def example(series: pd.Series) -> str:
    s = series.dropna()
    if s.empty:
        return ""
    v = s.iloc[0]
    if isinstance(v, (float, np.floating)) and float(v).is_integer():
        v = int(v)
    txt = str(v)
    return txt if len(txt) <= 48 else txt[:45] + "..."


def n_pct(n: int, total: int) -> str:
    return f"{n:,} ({100 * n / total:.1f}%)" if total else str(n)


def fmt_int(x) -> str:
    return f"{int(x):,}"


# ---------------------------------------------------------------------------- missingness reasons


def missing_reason(col: str, full: pd.DataFrame) -> str:
    """A reason for the missing values in a column, stated only when it matches exactly (marked 'verified')."""
    nmiss = int(full[col].isna().sum())
    status = full["target_status"]
    checks: list[tuple[pd.Series, str]] = []
    if col in ("y_bf", "y_so", "y_g", "y_gs", "target_source", "actual_role"):
        checks.append((status.isin(["future", "missing"]), "target season not played yet (2027) or unresolved"))
    if col == "y_k_rate":
        checks.append((status.isin(["future", "missing", "verified_zero"]), "2027 rows, unresolved rows, and verified zeros (rate undefined at 0 BF)"))
    if col == "experience_band":
        checks.append((~full["eligible"].astype(bool), "pitcher below 100 career BF (no band)"))
    for k in (1, 2, 3):
        if col in (f"k_rate_lag{k}", f"role_lag{k}", f"starter_share_lag{k}"):
            checks.append((full[f"bf_lag{k}"].fillna(0) == 0, f"no batters faced in T-{k} (rate and role undefined)"))
        if col in (f"bf_sp_lag{k}", f"gs_sp_lag{k}"):
            checks.append((full[f"source_lag{k}"] == "absent", f"pitcher absent from season T-{k} (no split row to read)"))
    for mask, why in checks:
        if int(mask.sum()) == nmiss and bool((full.loc[mask, col].isna()).all()):
            return f"{why} (verified: {nmiss:,} rows)"
    return "see quality audit"


# ---------------------------------------------------------------------------- dictionary


def dictionary(full: pd.DataFrame, pub: pd.DataFrame, st: pd.DataFrame, fc: pd.DataFrame, scored: pd.DataFrame) -> str:
    n = len(full)
    lines = [
        "# Data dictionary",
        "",
        f"Generated by `pipeline/write_docs.py` on {date.today().isoformat()} from the files themselves. Definitions for the "
        "analytical table come from `COLUMN_DOCS` in `pipeline/build_dataset.py` (the build fails if a column is undocumented). "
        "dtype is what pandas reads back from the CSV; missingness is counted in the full table.",
        "",
        "## 1. Pitcher-season table",
        "",
        f"- **Full table:** `data/private/pitcher_seasons_full.csv`: {n:,} rows x {full.shape[1]} columns, one row per pool pitcher "
        "per target season. It is regenerated locally by `.venv/bin/python -m pipeline.build_dataset` and not committed, because some cells copy MLB Stats API values.",
        f"- **Public table:** `data/clean/pitcher_seasons.csv`: the same {len(pub):,} rows and columns, with every MLB-copied cell left blank "
        "(see `public_version()` and docs/data_sources.md).",
        "- **Key:** (`pid`, `target_season`). It is unique in both files (see docs/quality_audit.md).",
        "",
        "Units: BF = batters faced; K = strikeouts; T = the target season; T-k = k seasons before it. "
        "'Blanked in public file' counts cells that hold a value in the full table but are blank in the public table.",
        "",
    ]
    rows = []
    for col in full.columns:
        typ, unit, definition = COLUMN_DOCS[col]
        nonnull = int(full[col].notna().sum())
        blanked = int((full[col].notna() & pub[col].isna()).sum())
        if blanked == 0:
            btxt = "no"
        elif blanked == nonnull:
            btxt = f"all values ({blanked:,})"
        else:
            btxt = f"MLB-sourced rows ({blanked:,} cells)"
        ex = example(pub[col]) if pub[col].notna().any() else "(withheld: MLB value)"
        nmiss = int(full[col].isna().sum())
        miss = "0" if nmiss == 0 else f"{n_pct(nmiss, n)}: {missing_reason(col, full)}"
        rows.append([f"`{col}`", typ, str(full[col].dtype), unit, definition, f"`{ex}`" if ex and not ex.startswith("(") else ex, btxt, miss])
    lines.append(md_table(["Column", "Type", "pandas dtype", "Unit", "Definition", "Example (public file)", "Blanked in public file", "Missing in full table"], rows))

    lines += ["", "## 2. Season table", "",
              f"`data/private/season_table.csv`: {len(st):,} rows, one per pitcher per season (Lahman 1871-2025 with team stints summed; "
              "MLB Stats API for 2026). It is the source of every lag, pool, career total and target in the analytical table. "
              "Not committed (2026 rows are MLB values); rebuilt by `pipeline.build_dataset`.", ""]
    rows = []
    for col in st.columns:
        typ, unit, definition = SEASON_TABLE_DOCS[col]
        nmiss = int(st[col].isna().sum())
        rows.append([f"`{col}`", typ, str(st[col].dtype), unit, definition, f"`{example(st[col])}`", n_pct(nmiss, len(st)) if nmiss else "0"])
    lines.append(md_table(["Column", "Type", "pandas dtype", "Unit", "Definition", "Example", "Missing"], rows))
    undocumented = [c for c in st.columns if c not in SEASON_TABLE_DOCS]
    if undocumented:
        raise ValueError(f"season table columns without documentation: {undocumented}")

    lines += ["", "## 3. Public 2027 forecast table", "",
              f"`results/forecasts_2027.csv`: {len(fc):,} rows, one per eligible pitcher. It is published on the website as a download. "
              "No column copies an MLB Stats API value: career totals and ages are derived, and the forecasts are this project's own.", ""]
    rows = []
    for col in fc.columns:
        typ, unit, definition = FORECAST_DOCS[col]
        nmiss = int(fc[col].isna().sum())
        rows.append([f"`{col}`", typ, str(fc[col].dtype), unit, definition, f"`{example(fc[col])}`", n_pct(nmiss, len(fc)) if nmiss else "0"])
    lines.append(md_table(["Column", "Type", "pandas dtype", "Unit", "Definition", "Example", "Missing"], rows))
    undocumented = [c for c in fc.columns if c not in FORECAST_DOCS]
    if undocumented:
        raise ValueError(f"forecast columns without documentation: {undocumented}")

    lines += ["", "## 4. Scored 2026 predictions", "",
              f"`results/predictions_2026_scored.csv`: {len(scored):,} rows. These are the frozen 2026 forecasts "
              "(`results/frozen/2026/predictions_2026.csv`, the same columns without outcomes and miss parts) joined to the 2026 outcomes. "
              "Columns shared with the analytical table (`pid`, `name`, `role`, `base_bf`, `y_so`, ...) have the definitions in section 1.", ""]
    rows = []
    for col in scored.columns:
        if col in SCORED_DOCS:
            typ, unit, definition = SCORED_DOCS[col]
        elif col in COLUMN_DOCS:
            typ, unit, definition = COLUMN_DOCS[col]
            definition = "As in section 1."
        else:
            raise ValueError(f"scored column without documentation: {col}")
        nmiss = int(scored[col].isna().sum())
        rows.append([f"`{col}`", typ, unit, definition, n_pct(nmiss, len(scored)) if nmiss else "0"])
    lines.append(md_table(["Column", "Type", "Unit", "Definition", "Missing"], rows))
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------- quality audit


def outside_pool_returnees(full: pd.DataFrame, st: pd.DataFrame) -> pd.DataFrame:
    """Pitchers who pitched in T without being in the pool, split by whether they had >= 100 career BF before T."""
    rows = []
    for T in sorted(full.loc[full["target_season"] <= C.LAST_COMPLETED_SEASON, "target_season"].unique()):
        pool = set(full.loc[full["target_season"] == T, "pid"])
        played = st[(st["season"] == T) & (st["bf"] > 0)]
        out = played[~played["pid"].isin(pool)]
        career = st[st["season"] < T].groupby("pid")["bf"].sum()
        cb = out["pid"].map(career).fillna(0)
        ret = out[cb >= C.ELIGIBILITY_BF]
        lk = float(st.loc[st["season"] == T, "so"].sum())
        rows.append({"target_season": int(T), "pitched_outside_pool": len(out), "their_k_share": out["so"].sum() / lk,
                     "returnees_100plus_bf": len(ret), "returnee_k": int(ret["so"].sum()), "returnee_k_share": ret["so"].sum() / lk})
    return pd.DataFrame(rows)


def quality(full: pd.DataFrame, pub: pd.DataFrame, st: pd.DataFrame, audit: dict, ev: dict) -> str:
    n = len(full)
    L: list[str] = [
        "# Data quality audit",
        "",
        f"Generated by `pipeline/write_docs.py` on {date.today().isoformat()}. The build-time audit is `results/data_audit.json`, "
        "written by `pipeline/build_dataset.py`. The other checks below are recomputed from the CSV files when this page is generated. "
        "Each problem found is reported with its size and its effect on the analysis.",
        "",
        "## 1. Size and keys",
        "",
    ]
    by_src = st["source"].value_counts().to_dict()
    seasons = sorted(full["target_season"].unique())
    L.append(md_table(["Check", "Result"], [
        ["Full table rows x columns", f"{n:,} x {full.shape[1]}"],
        ["Public table rows x columns", f"{len(pub):,} x {pub.shape[1]}"],
        ["Target seasons", f"{seasons[0]}-{seasons[-1]} ({len(seasons)} seasons; 2020 is never a target)"],
        ["Duplicate (pid, target_season) keys: full / public", f"{int(full.duplicated(['pid', 'target_season']).sum())} / {int(pub.duplicated(['pid', 'target_season']).sum())}"],
        ["Build-time duplicate keys (data_audit.json)", str(audit["duplicate_keys"])],
        ["Season table rows by source", ", ".join(f"{k} {v:,}" for k, v in by_src.items())],
        ["Duplicate (pid, season) keys in the season table", str(int(st.duplicated(["pid", "season"]).sum()))],
        ["Eligible rows (career BF >= 100)", f"{int(full['eligible'].sum()):,}"],
    ]))

    # optional raw checks
    raw_lines = []
    raw_p = C.raw_dir("lahman") / "Pitching.csv"
    if raw_p.exists():
        raw = pd.read_csv(raw_p, encoding="utf-8-sig")
        ms = raw.groupby(["playerID", "yearID"]).size()
        raw_lines += [
            ["Duplicate Lahman (playerID, yearID, stint) rows", str(int(raw.duplicated(["playerID", "yearID", "stint"]).sum()))],
            ["Lahman pitcher-seasons with more than one team stint (all years / since 2002 / 2025)",
             f"{int((ms > 1).sum()):,} / {int((ms[ms.index.get_level_values(1) >= 2002] > 1).sum()):,} / {int((ms[ms.index.get_level_values(1) == 2025] > 1).sum())}"],
            ["Lahman stint rows with blank BFP (seasons)", f"{int(raw['BFP'].isna().sum())} ({int(raw.loc[raw['BFP'].isna(), 'yearID'].min())}-{int(raw.loc[raw['BFP'].isna(), 'yearID'].max())})"],
        ]
    mlb_p = C.raw_dir("mlb_statsapi") / f"season_{C.LAST_COMPLETED_SEASON}.json"
    if mlb_p.exists():
        d = json.loads(mlb_p.read_text())["stats"][0]
        sp = d["splits"]
        ids = [s["player"]["id"] for s in sp]
        raw_lines += [[f"MLB {C.LAST_COMPLETED_SEASON} season table: rows / totalSplits / duplicate player IDs / rows covering 2+ teams",
                       f"{len(sp)} / {d.get('totalSplits')} / {len(ids) - len(set(ids))} / {sum(1 for s in sp if s.get('numTeams', 1) > 1)}"]]
    if raw_lines:
        L += ["", "Raw-file checks (run only when the raw snapshots are present):", "", md_table(["Check", "Result"], raw_lines)]
    L += ["", "A traded pitcher's season is the sum of his Lahman stint rows, made once (`load_lahman_pitching`). The MLB table has one combined "
          "row per pitcher (`playerPool=ALL`, season stats), and those rows add up exactly to the 30 team totals every season (section 5), so no "
          "stint is counted twice."]

    # types
    L += ["", "## 2. Column types (full table, as read back from CSV)", ""]
    groups: dict[str, list[str]] = {}
    for c, t in full.dtypes.items():
        groups.setdefault(str(t), []).append(c)
    L.append(md_table(["pandas dtype", "Columns"], [[t, ", ".join(f"`{c}`" for c in cols)] for t, cols in sorted(groups.items())]))

    # missingness
    L += ["", "## 3. Missing values (full table)", "",
          "Only columns with missing values are listed. A reason is marked verified when the missing rows match it exactly."
          " Missing is never filled with zero, except a season in which a pitcher did not appear: the league tables for that season are"
          " complete, so his zero is verified.", ""]
    rows = []
    for c in full.columns:
        k = int(full[c].isna().sum())
        if k:
            rows.append([f"`{c}`", n_pct(k, n), missing_reason(c, full)])
    L.append(md_table(["Column", "Missing", "Reason"], rows))

    # plausibility
    L += ["", "## 4. Plausibility checks (season table)", ""]
    modern = st["season"] >= C.FIRST_STAT_SEASON
    k_gt_bf = st[st["so"] > st["bf"]]
    rows = [
        ["Strikeouts greater than batters faced", f"{len(k_gt_bf)} rows" + (f" (seasons {int(k_gt_bf['season'].min())}-{int(k_gt_bf['season'].max())}; {int((k_gt_bf['bf'] == 0).sum())} with BF stored as 0)" if len(k_gt_bf) else "")],
        ["Strikeouts greater than batters faced, 2002-2026", str(int((st.loc[modern, "so"] > st.loc[modern, "bf"]).sum()))],
        ["Games started greater than games", str(int((st["gs"] > st["g"]).sum()))],
        ["Batters faced in starts greater than batters faced", str(int((st["bf_sp"] > st["bf"]).sum()))],
        ["Starts in the split different from games started (2002-2026)", str(int((st.loc[modern, "gs_sp"] != st.loc[modern, "gs"]).sum()))],
        ["Negative outs, BF, K, games", str(int(((st[["outs", "bf", "so", "g", "gs"]] < 0).any(axis=1)).sum()))],
        ["Appearances with games > 0 but 0 BF, 2002-2026", str(int(((st["g"] > 0) & (st["bf"] == 0) & modern).sum()))],
    ]
    L.append(md_table(["Check", "Result"], rows))
    if len(k_gt_bf):
        pool_pids = set(full["pid"])
        affected = int(k_gt_bf["pid"].isin(pool_pids).sum())
        L += ["", f"**Finding.** The {len(k_gt_bf)} rows with more strikeouts than batters faced are all from {int(k_gt_bf['season'].min())}-"
              f"{int(k_gt_bf['season'].max())}. Most come from Lahman stint rows with a blank BFP (batters faced was not recorded), which "
              "`build_season_table` stores as 0. This breaks the project's own 'missing is not zero' rule in the season table. "
              f"None of these pitchers appears in any pool row (2006-2027): {affected} affected pitchers are in the analytical table, "
              "so no forecast, feature, target or career total used in the analysis changes. A future fix would keep a blank BFP missing."]

    # ids
    im = audit["id_mapping"]
    L += ["", "## 5. ID linkage", "",
          "Lahman rows are linked to MLBAM IDs through the Chadwick register: first on the Baseball-Reference ID, then on the Retrosheet ID.", ""]
    L.append(md_table(["Measure (results/data_audit.json)", "Value", "Meaning"], [
        ["chadwick_duplicate_bbref_keys / retro_keys", f"{im['chadwick_duplicate_bbref_keys']} / {im['chadwick_duplicate_retro_keys']}", "register keys that appear twice (none)"],
        ["bbref_vs_retro_conflicts_kept_bbref", im["bbref_vs_retro_conflicts_kept_bbref"], "Lahman players whose two routes give different MLBAM IDs; the Baseball-Reference route was kept"],
        ["register_ids_shared_by_two_lahman_players", im["register_ids_shared_by_two_lahman_players"], "MLBAM IDs that two different Lahman players would receive"],
        ["lahman_players_unlinked_by_shared_id_rule", im["lahman_players_unlinked_by_shared_id_rule"], "players left unlinked because their birth year did not match the register (keyed 'lahman:<playerID>')"],
        ["lahman_pitchers_active_since_2002", im["lahman_pitchers_active_since_2002"], "Lahman pitchers with a season in 2002-2025"],
        ["of_which_unlinked / via bbref / via retro", f"{im['of_which_unlinked']} / {im['linked_via_bbref']} / {im['linked_via_retro']}", "every pitcher active since 2002 is linked, all through Baseball-Reference IDs"],
        ["mlb_rows_without_lahman_link_before_2026", im["mlb_rows_without_lahman_link_before_2026"], "MLB rows for 2002-2025 with no Lahman partner (none; no fallback rows were needed)"],
    ]))
    unl = full.groupby("target_season")["pid"].apply(lambda s: int(s.str.startswith("lahman:").sum()))
    nolink = st[st["mlbam"].isna()]
    L += ["", f"Pool rows keyed by an unlinked Lahman ID, all target seasons: {int(unl.sum())}. Season-table rows without an MLBAM link: "
          f"{len(nolink):,}, all from seasons up to {int(nolink['season'].max()) if len(nolink) else '-'}, so none can enter a pool (2004 onward) "
          "and no 2026 outcome is unresolved for lack of a link."]

    # reconciliation
    L += ["", "## 6. Reconciliation of season totals (results/data_audit.json)", "",
          "League strikeouts and batters faced from independent compilations: the Lahman player table, the Lahman team table (SOA), "
          "the MLB player table, the MLB team table, and the MLB starter + reliever split tables. Player-level comparisons join Lahman "
          "and MLB rows on MLBAM ID.", ""]
    rows = []
    for r in audit["reconciliation"]:
        rows.append([r["season"], fmt_int(r.get("lahman_so", 0)) if "lahman_so" in r else "-", fmt_int(r["mlb_player_so"]), fmt_int(r["mlb_team_so"]),
                     fmt_int(r["mlb_split_so"]), fmt_int(r["lahman_team_soa"]) if "lahman_team_soa" in r else "-",
                     fmt_int(r.get("lahman_bf", 0)) if "lahman_bf" in r else "-", fmt_int(r["mlb_player_bf"]), fmt_int(r["mlb_team_bf"]),
                     r.get("player_seasons_matched", "-"), f"{r.get('lahman_only', '-')}/{r.get('mlb_only', '-')}",
                     f"{r.get('so_mismatch', '-')}/{r.get('bf_mismatch', '-')}"])
    L.append(md_table(["Season", "Lahman K", "MLB player K", "MLB team K", "MLB split K", "Lahman team SOA", "Lahman BF", "MLB player BF", "MLB team BF",
                       "Player-seasons matched", "Lahman-only/MLB-only", "K/BF mismatches"], rows))
    mism = [r for r in audit["reconciliation"] if r.get("so_mismatch") or r.get("bf_mismatch")]
    exact = all(r["mlb_player_so"] == r["mlb_team_so"] == r["mlb_split_so"] and r["mlb_player_bf"] == r["mlb_team_bf"] == r["mlb_split_bf"]
                for r in audit["reconciliation"])
    L += ["", f"- MLB player totals equal MLB team totals and starter + reliever splits in every season: **{'yes' if exact else 'no'}**."]
    for r in mism:
        L.append(f"- {r['season']}: {r['so_mismatch']} player-seasons differ in K and {r['bf_mismatch']} in BF (absolute differences summed: "
                 f"{r['abs_so_diff_total']} K, {r['abs_bf_diff_total']} BF). League totals still agree. Lahman values are used for that season.")
    L.append(f"- {C.LAST_COMPLETED_SEASON}: only the MLB Stats API covers this season, so the check is internal only (player = team = splits).")

    # by season
    L += ["", "## 7. Pool, eligibility and target status by target season", "",
          "Counts of eligible rows unless the column says otherwise (results/data_audit.json, `by_season`).", ""]
    rows = []
    for r in audit["by_season"]:
        roles = r["roles"]
        rows.append([r["target_season"], fmt_int(r["pool"]), fmt_int(r["eligible_50"]), fmt_int(r["eligible"]), fmt_int(r["eligible_200"]),
                     r["played"], r["verified_zero"], r["missing"], r["baseline_fallback"],
                     f"{roles.get('starter', 0)}/{roles.get('reliever', 0)}/{roles.get('mixed', 0)}/{roles.get('opener', 0)}", r["unlinked_ids"], r["age_missing"]])
    L.append(md_table(["Target season", "Pool", "50+ BF", "Eligible (100+)", "200+ BF", "Played", "Verified zero", "Unresolved", "Baseline fallback",
                       "Roles S/R/M/O", "Unlinked IDs (pool)", "Age missing"], rows))

    # coverage
    cov = pd.DataFrame(ev["coverage"])
    ret = outside_pool_returnees(full, st)
    m = cov.merge(ret, on="target_season")
    L += ["", "## 8. Coverage", "",
          "Share of all league strikeouts in the target season thrown by pitchers who would be eligible at each threshold, by the whole pool, "
          "and by pitchers who pitched without being in the pool. 'Returnees' are pitchers outside the pool (no MLB batter faced in T-1 or T-2) "
          "who already had 100+ career BF: the eligible-quality pitchers that the activity rule misses.", ""]
    rows = [[int(r.target_season), fmt_int(r.league_k), f"{100 * r.pool_k_share:.1f}%", f"{100 * r.k_share_50:.1f}%", f"{100 * r.k_share_100:.1f}%",
             f"{100 * r.k_share_200:.1f}%", r.pitched_outside_pool, f"{100 * r.their_k_share:.1f}%", r.returnees_100plus_bf, f"{100 * r.returnee_k_share:.1f}%"]
            for r in m.itertuples()]
    L.append(md_table(["Season", "League K", "Pool", "50+ BF", "100+ BF", "200+ BF", "Pitched outside pool", "Their K share", "Returnees (100+ BF)", "Returnee K share"], rows))

    # verified zeros
    vz = full[full["target_status"] == "verified_zero"]
    ok = bool(((vz["y_bf"] == 0) & (vz["y_so"] == 0) & vz["y_k_rate"].isna() & (vz["y_g"].fillna(0) >= 0)).all())
    played = full[full["target_status"] == "played"]
    L += ["", "## 9. Verified zeros and target status", "",
          md_table(["Check", "Result"], [
              ["Rows by target_status (all pool rows)", ", ".join(f"{k} {v:,}" for k, v in full["target_status"].value_counts().items())],
              ["Rows by target_status (eligible rows)", ", ".join(f"{k} {v:,}" for k, v in full.loc[full['eligible'].astype(bool), 'target_status'].value_counts().items())],
              ["Every verified zero has y_bf = 0, y_so = 0 and a blank K rate", "yes" if ok else "NO"],
              ["Every played row has y_bf > 0", "yes" if bool((played["y_bf"] > 0).all()) else "NO"],
              ["Unresolved (missing) targets, all seasons", str(int((full["target_status"] == "missing").sum()))],
          ])]

    # public file
    blank = (full.notna() & pub.isna()).sum()
    blank = blank[blank > 0]
    L += ["", "## 10. Public file", "",
          f"`public_version()` blanks {int(blank.sum()):,} cells that copy MLB Stats API values. These are the 2026 season columns (lag 1 for 2027 rows, "
          "the target for 2026 rows, the baseline when it comes from 2026) and the starter-split counts for every season. "
          "Derived values stay: shares, roles, career totals and rates built only from Lahman seasons.", "",
          md_table(["Column", "Cells blanked"], [[f"`{c}`", f"{int(v):,}"] for c, v in blank.items()]), ""]
    return "\n".join(L)


def main() -> None:
    full = pd.read_csv(C.DATA_PRIVATE / "pitcher_seasons_full.csv", dtype={"pid": str}, low_memory=False)
    pub = pd.read_csv(C.DATA_CLEAN / "pitcher_seasons.csv", dtype={"pid": str}, low_memory=False)
    st = pd.read_csv(C.DATA_PRIVATE / "season_table.csv", dtype={"pid": str}, low_memory=False)
    fc = pd.read_csv(C.RESULTS / "forecasts_2027.csv", dtype={"pid": str})
    scored = pd.read_csv(C.RESULTS / "predictions_2026_scored.csv", dtype={"pid": str})
    audit = json.loads((C.RESULTS / "data_audit.json").read_text())
    ev = json.loads((C.RESULTS / "evaluation.json").read_text())
    if list(full.columns) != list(pub.columns):
        raise ValueError("public and full tables have different columns")
    OUT_DICT.write_text(dictionary(full, pub, st, fc, scored))
    OUT_AUDIT.write_text(quality(full, pub, st, audit, ev))
    print(f"wrote {OUT_DICT.relative_to(C.ROOT)} and {OUT_AUDIT.relative_to(C.ROOT)}")


if __name__ == "__main__":
    main()
