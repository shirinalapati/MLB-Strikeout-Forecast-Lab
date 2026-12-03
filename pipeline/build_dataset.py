"""Build the cleaned pitcher-season dataset from the raw snapshots.

Usage:  .venv/bin/python -m pipeline.build_dataset

Outputs
  data/private/pitcher_seasons_full.csv   every row and column (contains MLB-copied 2026 values; not committed)
  data/clean/pitcher_seasons.csv          the same rows with MLB-copied values withheld (committed)
  data/private/season_table.parquet-free  (season table kept in memory; see season_table())
  results/data_audit.json                 counts, types, missingness, duplicates, coverage, joins, reconciliation
"""
from __future__ import annotations

import json
from datetime import date

import numpy as np
import pandas as pd

from . import config as C

LAHMAN = C.raw_dir("lahman")
CHAD = C.raw_dir("chadwick")
MLB = C.raw_dir("mlb_statsapi")
MLB_SEASONS = range(C.FIRST_STAT_SEASON, C.LAST_COMPLETED_SEASON + 1)
TARGET_SEASONS = [t for t in range(C.FIRST_TARGET_SEASON, C.FORECAST_SEASON + 1) if t != C.SHORT_SEASON]
LAGS = range(1, C.HISTORY_SEASONS + 1)


# ---------------------------------------------------------------- loading


def load_lahman_pitching() -> pd.DataFrame:
    """Season totals per Lahman player: team stints are summed once (Lahman has no combined rows)."""
    p = pd.read_csv(LAHMAN / "Pitching.csv", encoding="utf-8-sig")
    if p.duplicated(["playerID", "yearID", "stint"]).any():
        raise ValueError("duplicate Lahman stint rows")
    agg = p.groupby(["playerID", "yearID"], as_index=False).agg(
        g=("G", "sum"), gs=("GS", "sum"), outs=("IPouts", "sum"), so=("SO", "sum"),
        bf=("BFP", "sum"), stints=("stint", "count"), bf_missing_stints=("BFP", lambda s: int(s.isna().sum())),
    )
    return agg.rename(columns={"yearID": "season"})


def load_people() -> pd.DataFrame:
    pe = pd.read_csv(LAHMAN / "People.csv", encoding="utf-8-sig", dtype=str)
    return pe[["playerID", "nameFirst", "nameLast", "birthYear", "birthMonth", "birthDay", "throws", "debut", "retroID", "bbrefID"]]


def load_chadwick() -> pd.DataFrame:
    cols = ["key_mlbam", "key_retro", "key_bbref", "name_first", "name_last", "birth_year", "birth_month", "birth_day", "mlb_played_first", "mlb_played_last"]
    ch = pd.concat([pd.read_csv(CHAD / f"people-{c}.csv", dtype=str, usecols=cols) for c in "0123456789abcdef"], ignore_index=True)
    ch = ch[ch["key_mlbam"].notna()].copy()
    ch["key_mlbam"] = ch["key_mlbam"].astype(int)
    return ch


def load_mlb(kind: str, season: int) -> pd.DataFrame:
    d = json.loads((MLB / f"{kind}_{season}.json").read_text())
    rows = []
    for s in d["stats"][0]["splits"]:
        st = s["stat"]
        key = {"team_id": s["team"]["id"]} if kind == "team" else {"mlbam": s["player"]["id"], "mlb_name": s["player"]["fullName"], "num_teams": s.get("numTeams", 1)}
        rows.append({**key, "season": season, "g": st.get("gamesPitched", st.get("gamesPlayed")), "gs": st.get("gamesStarted"),
                     "outs": st.get("outs"), "bf": st.get("battersFaced"), "so": st.get("strikeOuts")})
    return pd.DataFrame(rows)


def load_all_mlb() -> dict[str, pd.DataFrame]:
    return {k: pd.concat([load_mlb(k, s) for s in MLB_SEASONS], ignore_index=True) for k in ("season", "sp", "rp", "team")}


# ---------------------------------------------------------------- ids


def map_ids(people: pd.DataFrame, ch: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Lahman playerID -> MLBAM ID through the Chadwick register (Baseball-Reference ID first, Retrosheet ID second)."""
    by_bbref = ch.dropna(subset=["key_bbref"])
    by_retro = ch.dropna(subset=["key_retro"])
    dup_bbref = int(by_bbref["key_bbref"].duplicated().sum())
    dup_retro = int(by_retro["key_retro"].duplicated().sum())
    m = people.merge(by_bbref.drop_duplicates("key_bbref")[["key_bbref", "key_mlbam"]], left_on="bbrefID", right_on="key_bbref", how="left")
    m = m.merge(by_retro.drop_duplicates("key_retro")[["key_retro", "key_mlbam"]].rename(columns={"key_mlbam": "mlbam_retro"}),
                left_on="retroID", right_on="key_retro", how="left")
    m["id_route"] = np.where(m["key_mlbam"].notna(), "bbref", np.where(m["mlbam_retro"].notna(), "retro", "unmatched"))
    m["mlbam"] = m["key_mlbam"].fillna(m["mlbam_retro"])
    conflict = int(((m["key_mlbam"].notna()) & (m["mlbam_retro"].notna()) & (m["key_mlbam"] != m["mlbam_retro"])).sum())
    m = m.drop(columns=["key_bbref", "key_retro", "key_mlbam", "mlbam_retro"])
    # Some old Lahman rows share a Baseball-Reference or Retrosheet ID with another player. Keep the link only
    # for the player whose birth year agrees with the register; leave the other unlinked (counted below).
    shared = m["mlbam"].notna() & m["mlbam"].duplicated(keep=False)
    many_to_one = int(m.loc[shared, "mlbam"].nunique())
    reg_year = ch.drop_duplicates("key_mlbam").set_index("key_mlbam")["birth_year"]
    agree = m["mlbam"].map(reg_year).astype("string") == m["birthYear"].astype("string")
    drop = shared & ~agree.fillna(False)
    m.loc[drop, ["mlbam", "id_route"]] = [np.nan, "unmatched (shared ID, birth year differs)"]
    still = m["mlbam"].notna() & m["mlbam"].duplicated(keep=False)
    m.loc[still, ["mlbam", "id_route"]] = [np.nan, "unmatched (shared ID unresolved)"]
    return m, {"chadwick_duplicate_bbref_keys": dup_bbref, "chadwick_duplicate_retro_keys": dup_retro,
               "bbref_vs_retro_conflicts_kept_bbref": conflict, "register_ids_shared_by_two_lahman_players": many_to_one,
               "lahman_players_unlinked_by_shared_id_rule": int(drop.sum() + still.sum())}


# ---------------------------------------------------------------- season table


def build_season_table(lahman: pd.DataFrame, ids: pd.DataFrame, mlb: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, dict]:
    """One row per pitcher per season with batters faced, strikeouts, games, starts and outs.

    Seasons through 2025 come from Lahman (stints summed once); 2026 comes from the MLB Stats API
    (one combined row per pitcher). Pitchers are keyed by `pid`: the MLBAM ID when the register
    links one, otherwise "lahman:<playerID>".
    """
    lah = lahman.merge(ids[["playerID", "mlbam"]], on="playerID", how="left")
    lah["pid"] = np.where(lah["mlbam"].notna(), lah["mlbam"].astype("Int64").astype(str), "lahman:" + lah["playerID"])
    lah["source"] = "lahman"
    season_mlb = mlb["season"]
    mapped = set(lah.loc[lah["mlbam"].notna(), "mlbam"].astype(int))

    # MLB rows before 2026 whose pitcher has no Lahman link: kept as a fallback and counted
    early = season_mlb[season_mlb["season"] <= C.LAST_LAHMAN_SEASON]
    orphan = early[~early["mlbam"].isin(mapped)].copy()
    orphan["pid"] = orphan["mlbam"].astype(str)
    orphan["source"] = "mlb_fallback"
    orphan["playerID"] = pd.NA

    late = season_mlb[season_mlb["season"] == C.LAST_COMPLETED_SEASON].copy()
    late["pid"] = late["mlbam"].astype(str)
    late["source"] = "mlb"
    late["playerID"] = pd.NA

    cols = ["pid", "playerID", "mlbam", "season", "g", "gs", "outs", "bf", "so", "source"]
    st = pd.concat([lah[cols], orphan[cols], late[cols]], ignore_index=True)
    st["mlbam"] = st["mlbam"].astype("Int64")
    for c in ["g", "gs", "outs", "bf", "so"]:
        st[c] = st[c].fillna(0).astype(int)

    sp = mlb["sp"][["mlbam", "season", "gs", "bf", "so"]].rename(columns={"gs": "gs_sp", "bf": "bf_sp", "so": "so_sp"})
    st = st.merge(sp, on=["mlbam", "season"], how="left")
    splits_known = st["season"].between(C.FIRST_STAT_SEASON, C.LAST_COMPLETED_SEASON) & st["mlbam"].notna()
    # A pitcher with no starter row in a complete league split table made no starts: verified zero.
    for c in ["gs_sp", "bf_sp", "so_sp"]:
        st.loc[splits_known & st[c].isna(), c] = 0
    if st.duplicated(["pid", "season"]).any():
        raise ValueError("duplicate pitcher-season keys in the season table")
    info = {"mlb_rows_without_lahman_link_before_2026": int(len(orphan)),
            "mlb_pitchers_without_lahman_link_before_2026": int(orphan["mlbam"].nunique())}
    return st, info


def reconcile(lahman: pd.DataFrame, ids: pd.DataFrame, mlb: dict[str, pd.DataFrame]) -> list[dict]:
    """League totals by season from independent compilations, plus player-level agreement."""
    teams_lahman = pd.read_csv(LAHMAN / "Teams.csv", encoding="utf-8-sig")
    lah = lahman.merge(ids[["playerID", "mlbam"]], on="playerID", how="left")
    out = []
    for s in MLB_SEASONS:
        team = mlb["team"][mlb["team"]["season"] == s]
        pl = mlb["season"][mlb["season"]["season"] == s]
        sp = mlb["sp"][mlb["sp"]["season"] == s]
        rp = mlb["rp"][mlb["rp"]["season"] == s]
        row = {"season": s,
               "mlb_team_so": int(team["so"].sum()), "mlb_team_bf": int(team["bf"].sum()), "mlb_team_games": int(team["g"].sum() if team["g"].notna().any() else 0),
               "mlb_player_rows": int(len(pl)), "mlb_player_so": int(pl["so"].sum()), "mlb_player_bf": int(pl["bf"].sum()),
               "mlb_split_so": int(sp["so"].sum() + rp["so"].sum()), "mlb_split_bf": int(sp["bf"].sum() + rp["bf"].sum()),
               "mlb_starts": int(sp["gs"].sum())}
        if s <= C.LAST_LAHMAN_SEASON:
            ls = lah[lah["season"] == s]
            row.update({"lahman_pitchers": int(len(ls)), "lahman_so": int(ls["so"].sum()), "lahman_bf": int(ls["bf"].sum()),
                        "lahman_team_soa": int(teams_lahman.loc[teams_lahman["yearID"] == s, "SOA"].sum()),
                        "lahman_bf_missing_stints": int(ls["bf_missing_stints"].sum())})
            j = ls.dropna(subset=["mlbam"]).assign(mlbam=lambda d: d["mlbam"].astype(int)).merge(
                pl[["mlbam", "so", "bf"]], on="mlbam", how="outer", suffixes=("_lahman", "_mlb"), indicator=True)
            both = j[j["_merge"] == "both"]
            row.update({"player_seasons_matched": int(len(both)),
                        "lahman_only": int((j["_merge"] == "left_only").sum()), "mlb_only": int((j["_merge"] == "right_only").sum()),
                        "so_mismatch": int((both["so_lahman"] != both["so_mlb"]).sum()), "bf_mismatch": int((both["bf_lahman"] != both["bf_mlb"]).sum()),
                        "abs_so_diff_total": int((both["so_lahman"] - both["so_mlb"]).abs().sum()),
                        "abs_bf_diff_total": int((both["bf_lahman"] - both["bf_mlb"]).abs().sum())})
            row["unlinked_lahman_pitchers"] = int(ls["mlbam"].isna().sum())
        out.append(row)
    return out


# ---------------------------------------------------------------- roles, ages


def role_from(bf, gs, g, bf_sp, gs_sp) -> tuple[str | None, float | None, str | None]:
    """Role from one season's appearances. Returns (role, starter share, how the share was measured)."""
    if not bf or bf <= 0:
        return None, None, None
    if pd.notna(bf_sp):
        share, how = float(bf_sp) / float(bf), "bf_in_starts"
        if pd.notna(gs_sp) and gs_sp >= C.OPENER_MIN_STARTS and float(bf_sp) / float(gs_sp) <= C.OPENER_MAX_BF_PER_START:
            return "opener", share, how
    else:
        share, how = (float(gs) / float(g) if g else 0.0), "games_started_share"
    if share >= C.STARTER_SHARE_MIN:
        return "starter", share, how
    if share <= C.RELIEVER_SHARE_MAX:
        return "reliever", share, how
    return "mixed", share, how


def birth_dates(ids: pd.DataFrame, ch: pd.DataFrame) -> pd.DataFrame:
    """Birth date per pid: Lahman first, Chadwick register second."""
    lah = ids.assign(pid=np.where(ids["mlbam"].notna(), ids["mlbam"].astype("Int64").astype(str), "lahman:" + ids["playerID"]))
    lah = lah[["pid", "birthYear", "birthMonth", "birthDay", "nameFirst", "nameLast", "throws"]].rename(
        columns={"birthYear": "by", "birthMonth": "bm", "birthDay": "bd", "nameFirst": "first", "nameLast": "last"})
    chd = ch.assign(pid=ch["key_mlbam"].astype(str))[["pid", "birth_year", "birth_month", "birth_day", "name_first", "name_last"]].rename(
        columns={"birth_year": "by", "birth_month": "bm", "birth_day": "bd", "name_first": "first", "name_last": "last"})
    chd["throws"] = pd.NA
    both = pd.concat([lah.assign(src="lahman"), chd.assign(src="chadwick")], ignore_index=True)
    both = both.dropna(subset=["by"]).drop_duplicates("pid", keep="first")
    return both


def age_on_july1(row, season: int) -> float | None:
    try:
        y, m, d = int(row["by"]), int(row["bm"] or 7), int(row["bd"] or 1)
        return round((date(season, 7, 1) - date(y, m, d)).days / 365.25, 2)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- analytical rows


def exp_band(career_bf: float) -> str | None:
    for lo, hi, label in C.EXPERIENCE_BANDS:
        if career_bf >= lo and (hi is None or career_bf <= hi):
            return label
    return None


def build_rows(st: pd.DataFrame, career_src: pd.DataFrame, births: pd.DataFrame, names: pd.DataFrame) -> pd.DataFrame:
    """One row per pool pitcher per target season (pool and features use only seasons before the target)."""
    st_idx = st.set_index(["pid", "season"]).sort_index()
    birth = births.set_index("pid")
    name = names.set_index("pid")["name"]
    by_season = {s: g.set_index("pid") for s, g in st.groupby("season")}
    complete_seasons = set(by_season)
    rows = []
    for T in TARGET_SEASONS:
        prev = [by_season.get(T - k) for k in (1, 2)]
        pool = set()
        for df in prev:
            if df is not None:
                pool |= set(df.index[df["bf"] >= 1])
        career = career_src[career_src["season"] <= T - 1].groupby("pid")["bf"].sum()
        target_df = by_season.get(T)
        for pid in sorted(pool):
            r: dict = {"pid": pid, "target_season": T}
            mlbam = None if pid.startswith("lahman:") else int(pid)
            r["mlbam_id"] = mlbam
            r["name"] = name.get(pid)
            cb = float(career.get(pid, 0.0))
            r["career_bf_before"] = cb
            r["eligible"] = cb >= C.ELIGIBILITY_BF
            for t in C.COVERAGE_THRESHOLDS:
                r[f"eligible_{t}"] = cb >= t
            r["experience_band"] = exp_band(cb)
            r["pool_rule"] = "faced >=1 MLB regular-season batter in T-1 or T-2"
            r["pool_source"] = "MLB Stats API 2026 + Lahman 2025 release" if T - 1 == C.LAST_COMPLETED_SEASON else "Lahman 2025 release"
            r["pool_snapshot_date"] = C.RETRIEVAL_DATE
            r["forecast_cutoff"] = C.FORECAST_CUTOFF if T == C.FORECAST_SEASON else f"{T - 1}-12-02"
            last_active = None
            for k in LAGS:
                s = T - k
                key = (pid, s)
                if key in st_idx.index:
                    x = st_idx.loc[key]
                    vals = {"bf": int(x["bf"]), "so": int(x["so"]), "g": int(x["g"]), "gs": int(x["gs"]), "outs": int(x["outs"]),
                            "bf_sp": x["bf_sp"], "gs_sp": x["gs_sp"], "src": x["source"]}
                else:
                    known = s in complete_seasons
                    vals = {"bf": 0 if known else np.nan, "so": 0 if known else np.nan, "g": 0 if known else np.nan,
                            "gs": 0 if known else np.nan, "outs": 0 if known else np.nan, "bf_sp": np.nan, "gs_sp": np.nan, "src": "absent"}
                for f in ["bf", "so", "g", "gs", "outs", "bf_sp", "gs_sp"]:
                    r[f"{f}_lag{k}"] = vals[f]
                r[f"source_lag{k}"] = vals["src"]
                r[f"k_rate_lag{k}"] = (vals["so"] / vals["bf"]) if vals["bf"] and vals["bf"] > 0 else np.nan
                role, share, how = role_from(vals["bf"], vals["gs"], vals["g"], vals["bf_sp"], vals["gs_sp"])
                r[f"role_lag{k}"] = role
                r[f"starter_share_lag{k}"] = share
                if k <= C.POOL_LOOKBACK and last_active is None and vals["bf"] and vals["bf"] > 0:
                    last_active = k
            # preseason role and baseline from the last active season (T-1, else T-2)
            k = last_active
            r["last_active_lag"] = k
            r["seasons_since_active"] = k - 1
            r["role"] = r[f"role_lag{k}"]
            r["role_source"] = "T-1" if k == 1 else "T-2 (no batters faced in T-1)"
            r["starter_share"] = r[f"starter_share_lag{k}"]
            r["base_bf"], r["base_so"] = r[f"bf_lag{k}"], r[f"so_lag{k}"]
            r["base_k_rate"] = r["base_so"] / r["base_bf"]
            r["baseline_fallback"] = k != 1
            r["zero_seasons_last3"] = int(sum(1 for j in LAGS if (r[f"bf_lag{j}"] == 0)))
            b = birth.loc[pid] if pid in birth.index else None
            r["age"] = age_on_july1(b, T) if b is not None else None
            # targets
            if T <= C.LAST_COMPLETED_SEASON:
                if target_df is not None and pid in target_df.index:
                    x = target_df.loc[pid]
                    r.update({"y_bf": int(x["bf"]), "y_so": int(x["so"]), "y_g": int(x["g"]), "y_gs": int(x["gs"]), "target_source": x["source"]})
                    r["target_status"] = "played" if x["bf"] > 0 else "verified_zero"
                    ar, ash, _ = role_from(x["bf"], x["gs"], x["g"], x["bf_sp"], x["gs_sp"])
                    r["actual_role"] = ar
                elif T == C.LAST_COMPLETED_SEASON and mlbam is None:
                    r.update({"y_bf": np.nan, "y_so": np.nan, "y_g": np.nan, "y_gs": np.nan, "target_source": "unresolved",
                              "target_status": "missing", "actual_role": None})
                else:
                    r.update({"y_bf": 0, "y_so": 0, "y_g": 0, "y_gs": 0,
                              "target_source": "mlb" if T == C.LAST_COMPLETED_SEASON else "lahman",
                              "target_status": "verified_zero", "actual_role": "did not pitch"})
                r["y_k_rate"] = (r["y_so"] / r["y_bf"]) if (pd.notna(r["y_bf"]) and r["y_bf"] > 0) else np.nan
            else:
                r.update({"y_bf": np.nan, "y_so": np.nan, "y_g": np.nan, "y_gs": np.nan, "target_source": None,
                          "target_status": "future", "actual_role": None, "y_k_rate": np.nan})
            rows.append(r)
    df = pd.DataFrame(rows)
    return df


# ---------------------------------------------------------------- documentation of columns

COLUMN_DOCS: dict[str, tuple[str, str, str]] = {
    # name: (type, unit, definition)
    "pid": ("string", "id", "Pitcher key: the MLBAM ID, or 'lahman:<playerID>' when the Chadwick register links no MLBAM ID."),
    "target_season": ("integer", "season", "The season being forecast (T). 2020 is never a target."),
    "mlbam_id": ("integer", "id", "MLB Advanced Media player ID (blank if unlinked)."),
    "name": ("string", "text", "Pitcher name (Lahman, else Chadwick register, else MLB)."),
    "career_bf_before": ("number", "batters faced", "Career MLB regular-season batters faced in every season before T (Lahman 1871-2025, plus MLB 2026 for T = 2027)."),
    "eligible": ("boolean", "flag", "Main eligibility: career_bf_before >= 100."),
    "eligible_50": ("boolean", "flag", "career_bf_before >= 50 (coverage comparison only)."),
    "eligible_100": ("boolean", "flag", "career_bf_before >= 100 (same as eligible)."),
    "eligible_200": ("boolean", "flag", "career_bf_before >= 200 (coverage comparison only)."),
    "experience_band": ("string", "category", "Career batters faced before T: 100-299, 300-999, 1,000-2,999 or 3,000+ (blank below 100)."),
    "pool_rule": ("string", "text", "How the preseason pool is defined."),
    "pool_source": ("string", "text", "Which data release supplied the pool seasons."),
    "pool_snapshot_date": ("date", "date", "Date the raw data were retrieved."),
    "forecast_cutoff": ("date", "date", "Last date whose information may be used: 2026-12-02 for 2027; the matching offseason date for earlier targets (information = complete regular-season statistics through T-1)."),
    "last_active_lag": ("integer", "seasons", "1 if the pitcher faced a batter in T-1, 2 if only in T-2."),
    "seasons_since_active": ("integer", "seasons", "last_active_lag - 1 (time away)."),
    "role": ("string", "category", "Preseason role from the last active season: starter (>=80% of batters faced in starts), reliever (<=20%), mixed, or opener (>=5 starts averaging <=9 batters faced)."),
    "role_source": ("string", "text", "Which season set the role: T-1, or T-2 when T-1 had no batters faced (documented fallback)."),
    "starter_share": ("number", "share 0-1", "Share of batters faced that came in starts, in the season that set the role."),
    "base_bf": ("number", "batters faced", "Baseline workload: batters faced in the last active season (T-1, else T-2)."),
    "base_so": ("number", "strikeouts", "Baseline total (forecast A): strikeouts in the last active season."),
    "base_k_rate": ("number", "K per BF", "base_so / base_bf (so base_so = base_bf x base_k_rate exactly)."),
    "baseline_fallback": ("boolean", "flag", "True when T-1 had no batters faced and the baseline used T-2."),
    "zero_seasons_last3": ("integer", "seasons", "How many of T-1..T-3 had zero MLB batters faced."),
    "age": ("number", "years", "Age on July 1 of T, from the birth date (Lahman, else Chadwick)."),
    "y_bf": ("number", "batters faced", "Target-season batters faced (0 for a verified non-participant; blank if unresolved or future)."),
    "y_so": ("number", "strikeouts", "TARGET: target-season MLB regular-season strikeouts (0 for a verified non-participant)."),
    "y_g": ("number", "games", "Target-season games pitched."),
    "y_gs": ("number", "games", "Target-season games started."),
    "y_k_rate": ("number", "K per BF", "Target-season strikeouts per batter faced; undefined (blank) at zero batters faced."),
    "target_source": ("string", "text", "Where the target came from: lahman, mlb, mlb_fallback, unresolved."),
    "target_status": ("string", "category", "played, verified_zero (eligible but faced no MLB batters in T), missing (unresolved ID; counted, never set to zero), or future."),
    "actual_role": ("string", "category", "Role actually played in T, for retrospective description only; never a predictor."),
}
for k in LAGS:
    COLUMN_DOCS.update({
        f"bf_lag{k}": ("number", "batters faced", f"Batters faced in season T-{k} (0 if the pitcher did not pitch that season)."),
        f"so_lag{k}": ("number", "strikeouts", f"Strikeouts in season T-{k}."),
        f"g_lag{k}": ("number", "games", f"Games pitched in season T-{k}."),
        f"gs_lag{k}": ("number", "games", f"Games started in season T-{k}."),
        f"outs_lag{k}": ("number", "outs", f"Outs recorded in season T-{k} (innings x 3; never decimal innings)."),
        f"bf_sp_lag{k}": ("number", "batters faced", f"Batters faced in starts in season T-{k} (MLB starter split)."),
        f"gs_sp_lag{k}": ("number", "games", f"Starts in season T-{k} according to the MLB starter split."),
        f"source_lag{k}": ("string", "text", f"Source of season T-{k}: lahman, mlb, mlb_fallback, or absent."),
        f"k_rate_lag{k}": ("number", "K per BF", f"Strikeouts per batter faced in season T-{k}; blank at zero batters faced."),
        f"role_lag{k}": ("string", "category", f"Role in season T-{k} by the same rules as `role`."),
        f"starter_share_lag{k}": ("number", "share 0-1", f"Share of batters faced in starts in season T-{k}."),
    })

# Columns whose values are copied from the MLB Stats API for some rows (withheld in the public CSV for those rows)
MLB_COPIED = ["bf", "so", "g", "gs", "outs", "bf_sp", "gs_sp", "k_rate"]


def public_version(full: pd.DataFrame) -> pd.DataFrame:
    """Blank every cell that copies an MLB Stats API value; derived labels, shares and career sums stay."""
    pub = full.copy()
    for k in LAGS:
        mlb_rows = pub[f"source_lag{k}"].isin(["mlb", "mlb_fallback"])
        for f in MLB_COPIED:
            pub.loc[mlb_rows, f"{f}_lag{k}"] = np.nan
        for f in ["bf_sp", "gs_sp"]:  # split counts are MLB values for every season
            pub[f"{f}_lag{k}"] = np.nan
    mlb_target = pub["target_source"].isin(["mlb", "mlb_fallback"])
    for f in ["y_bf", "y_so", "y_g", "y_gs", "y_k_rate"]:
        pub.loc[mlb_target, f] = np.nan
    base_mlb = pd.Series(False, index=pub.index)
    for k in (1, 2):
        base_mlb |= (pub["last_active_lag"] == k) & pub[f"source_lag{k}"].isin(["mlb", "mlb_fallback"])
    for f in ["base_bf", "base_so", "base_k_rate"]:
        pub.loc[base_mlb, f] = np.nan
    return pub


# ---------------------------------------------------------------- audit


def audit(df: pd.DataFrame, extra: dict) -> dict:
    a = {"rows": int(len(df)), "columns": int(df.shape[1]),
         "dtypes": {c: str(t) for c, t in df.dtypes.items()},
         "missing": {c: int(n) for c, n in df.isna().sum().items() if n},
         "duplicate_keys": int(df.duplicated(["pid", "target_season"]).sum()),
         "by_season": []}
    for T, g in df.groupby("target_season"):
        e = g[g["eligible"]]
        a["by_season"].append({
            "target_season": int(T), "pool": int(len(g)), "eligible": int(len(e)),
            "eligible_50": int(g["eligible_50"].sum()), "eligible_200": int(g["eligible_200"].sum()),
            "played": int((e["target_status"] == "played").sum()), "verified_zero": int((e["target_status"] == "verified_zero").sum()),
            "missing": int((e["target_status"] == "missing").sum()), "baseline_fallback": int(e["baseline_fallback"].sum()),
            "roles": {k: int(v) for k, v in e["role"].value_counts().items()},
            "unlinked_ids": int(g["pid"].str.startswith("lahman:").sum()),
            "age_missing": int(e["age"].isna().sum()),
        })
    a.update(extra)
    return a


def tidy(df: pd.DataFrame) -> pd.DataFrame:
    """Write whole-number columns without a decimal point and round shares and rates."""
    out = df.copy()
    for c in out.columns:
        kind = COLUMN_DOCS.get(c, ("", "", ""))[1]
        if kind in {"batters faced", "strikeouts", "games", "outs", "seasons", "id"} and out[c].dtype.kind in "fi":
            out[c] = out[c].round().astype("Int64")
        elif kind in {"K per BF", "share 0-1"}:
            out[c] = out[c].astype(float).round(4)
    return out


def league_totals(st: pd.DataFrame) -> pd.DataFrame:
    """League strikeouts and batters faced by season from every pitcher (for coverage shares)."""
    return st.groupby("season", as_index=False).agg(league_so=("so", "sum"), league_bf=("bf", "sum"), pitchers=("pid", "nunique"))


def main() -> None:
    C.DATA_CLEAN.mkdir(parents=True, exist_ok=True)
    C.DATA_PRIVATE.mkdir(parents=True, exist_ok=True)
    C.RESULTS.mkdir(parents=True, exist_ok=True)
    lahman = load_lahman_pitching()
    people = load_people()
    ch = load_chadwick()
    ids, id_info = map_ids(people, ch)
    mlb = load_all_mlb()
    st, st_info = build_season_table(lahman, ids, mlb)
    recon = reconcile(lahman, ids, mlb)

    # career totals: every Lahman season (1871-2025) plus MLB fallback rows and 2026
    lah_all = lahman.merge(ids[["playerID", "mlbam"]], on="playerID", how="left")
    lah_all["pid"] = np.where(lah_all["mlbam"].notna(), lah_all["mlbam"].astype("Int64").astype(str), "lahman:" + lah_all["playerID"])
    career_src = pd.concat([lah_all[["pid", "season", "bf"]], st.loc[st["source"] != "lahman", ["pid", "season", "bf"]]], ignore_index=True)

    births = birth_dates(ids, ch)
    nm = births.assign(name=(births["first"].fillna("") + " " + births["last"].fillna("")).str.strip())[["pid", "name"]]
    mlb_names = mlb["season"].drop_duplicates("mlbam", keep="last").assign(pid=lambda d: d["mlbam"].astype(str))[["pid", "mlb_name"]].rename(columns={"mlb_name": "name"})
    names = pd.concat([nm, mlb_names], ignore_index=True).drop_duplicates("pid", keep="first")

    df = build_rows(st, career_src, births, names)
    undocumented = [c for c in df.columns if c not in COLUMN_DOCS]
    if undocumented:
        raise ValueError(f"columns without documentation: {undocumented}")
    df = df[[c for c in COLUMN_DOCS if c in df.columns]]
    tidy(df).to_csv(C.DATA_PRIVATE / "pitcher_seasons_full.csv", index=False)
    tidy(public_version(df)).to_csv(C.DATA_CLEAN / "pitcher_seasons.csv", index=False)
    st.to_csv(C.DATA_PRIVATE / "season_table.csv", index=False)
    league_totals(st).to_csv(C.RESULTS / "league_totals_by_season.csv", index=False)

    unlinked_active = ids.merge(lahman[lahman["season"] >= C.FIRST_STAT_SEASON][["playerID"]].drop_duplicates(), on="playerID")
    extra = {"id_mapping": {**id_info, **st_info,
                            "lahman_pitchers_active_since_2002": int(len(unlinked_active)),
                            "of_which_unlinked": int((unlinked_active["id_route"] == "unmatched").sum()),
                            "linked_via_bbref": int((unlinked_active["id_route"] == "bbref").sum()),
                            "linked_via_retro": int((unlinked_active["id_route"] == "retro").sum())},
             "reconciliation": recon,
             "season_table": {"rows": int(len(st)), "by_source": {k: int(v) for k, v in st["source"].value_counts().items()}}}
    a = audit(df, extra)
    (C.RESULTS / "data_audit.json").write_text(json.dumps(a, indent=1, default=str))
    print(f"rows {len(df)}  columns {df.shape[1]}  duplicate keys {a['duplicate_keys']}")


if __name__ == "__main__":
    main()
