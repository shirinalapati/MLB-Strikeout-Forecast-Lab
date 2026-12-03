"""The cleaned dataset: keys, pool and eligibility arithmetic, stints, verified zeros, roles, bounds, public blanking."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from pipeline import config as C
from pipeline.build_dataset import COLUMN_DOCS, role_from

from _helpers import need


# ---------------------------------------------------------------------------- keys and shape


def test_unique_keys(full, public):
    assert not full.duplicated(["pid", "target_season"]).any()
    assert not public.duplicated(["pid", "target_season"]).any()


def test_season_table_unique_keys(season_table):
    assert not season_table.duplicated(["pid", "season"]).any()


def test_public_and_full_have_same_rows_and_documented_columns(full, public):
    assert list(full.columns) == list(public.columns)
    assert len(full) == len(public)
    assert (full[["pid", "target_season"]].to_numpy() == public[["pid", "target_season"]].to_numpy()).all()
    assert set(full.columns) <= set(COLUMN_DOCS), "every column must be documented"


def test_2020_is_never_a_target(full):
    assert C.SHORT_SEASON not in set(full["target_season"])
    assert full["target_season"].min() == C.FIRST_TARGET_SEASON
    assert full["target_season"].max() == C.FORECAST_SEASON


# ---------------------------------------------------------------------------- pool and eligibility


def test_pool_rule_recomputed_from_season_table(full, season_table):
    """Pool(T) = every pid with >= 1 batter faced in T-1 or T-2, nothing more and nothing less."""
    active = season_table[season_table["bf"] >= 1]
    for T, rows in full.groupby("target_season"):
        expected = set(active.loc[active["season"].isin([T - 1, T - 2]), "pid"])
        assert set(rows["pid"]) == expected, f"pool mismatch for {T}"


def test_eligibility_arithmetic(full):
    assert (full["eligible"] == (full["career_bf_before"] >= C.ELIGIBILITY_BF)).all()
    for t in C.COVERAGE_THRESHOLDS:
        assert (full[f"eligible_{t}"] == (full["career_bf_before"] >= t)).all()
    assert (full["eligible"] == full["eligible_100"]).all()
    # experience bands follow the documented cut points exactly; blank below 100
    for lo, hi, label in C.EXPERIENCE_BANDS:
        inside = (full["career_bf_before"] >= lo) & ((full["career_bf_before"] <= hi) if hi is not None else True)
        assert (full.loc[inside, "experience_band"] == label).all()
    assert full.loc[~full["eligible"], "experience_band"].isna().all()


def test_career_bf_is_complete_history_not_lookback(full, season_table):
    """career_bf_before = all batters faced in every season before T (from 1871), recomputed independently."""
    st = season_table[["pid", "season", "bf"]]
    for T, rows in full.groupby("target_season"):
        career = st[st["season"] < T].groupby("pid")["bf"].sum()
        got = rows.set_index("pid")["career_bf_before"]
        assert (got == career.reindex(got.index).fillna(0)).all(), f"career totals differ for {T}"
    # the lookback alone would understate long careers: check there are pitchers where it matters
    lookback = full[["bf_lag1", "bf_lag2", "bf_lag3"]].fillna(0).sum(axis=1)
    assert (full["career_bf_before"] > lookback).any()
    assert (full["career_bf_before"] >= lookback).all()


def test_threshold_boundary(full, cases):
    """The documented boundary pitchers sit exactly on either side of 100 career BF."""
    inc, exc = cases["data_checks"]["boundary_included"], cases["data_checks"]["boundary_excluded"]
    r_in = full[(full["pid"] == inc["pid"]) & (full["target_season"] == inc["target_season"])].iloc[0]
    r_ex = full[(full["pid"] == exc["pid"]) & (full["target_season"] == exc["target_season"])].iloc[0]
    assert r_in["career_bf_before"] == 100 and bool(r_in["eligible"])
    assert r_ex["career_bf_before"] == 99 and not bool(r_ex["eligible"])


# ---------------------------------------------------------------------------- traded pitchers and sources


def test_traded_pitcher_season_summed_exactly_once(raw_pitching, season_table):
    """Pick (by rule, not by name) the 2025 multi-stint pitcher with the most batters faced and check one summed row."""
    r25 = raw_pitching[raw_pitching["yearID"] == C.LAST_LAHMAN_SEASON]
    stints = r25.groupby("playerID").agg(n=("stint", "count"), bf=("BFP", "sum"), so=("SO", "sum"), g=("G", "sum"),
                                         gs=("GS", "sum"), outs=("IPouts", "sum"))
    pick = stints[stints["n"] >= 2].sort_values("bf", ascending=False).iloc[0]
    pid_rows = season_table[(season_table["playerID"] == pick.name) & (season_table["season"] == C.LAST_LAHMAN_SEASON)]
    assert len(pid_rows) == 1, "a traded pitcher must have exactly one season row"
    row = pid_rows.iloc[0]
    for col in ("bf", "so", "g", "gs", "outs"):
        assert row[col] == pick[col], col
    # independent source: MLB's combined row for the same pitcher-season agrees
    p = C.raw_dir("mlb_statsapi") / f"season_{C.LAST_LAHMAN_SEASON}.json"
    if p.exists():
        splits = json.loads(p.read_text())["stats"][0]["splits"]
        mlb = [s for s in splits if s["player"]["id"] == int(row["mlbam"])]
        assert len(mlb) == 1 and mlb[0].get("numTeams", 1) >= 2
        assert mlb[0]["stat"]["battersFaced"] == row["bf"] and mlb[0]["stat"]["strikeOuts"] == row["so"]


def test_multi_stint_seasons_never_duplicate_rows(raw_pitching, season_table):
    multi = raw_pitching.groupby(["playerID", "yearID"]).size()
    multi = multi[multi > 1].reset_index()[["playerID", "yearID"]].rename(columns={"yearID": "season"})
    m = multi.merge(season_table[["playerID", "season", "pid"]], on=["playerID", "season"], how="left")
    assert m["pid"].notna().all()
    assert not m.duplicated(["playerID", "season"]).any()
    # season-table totals equal the stint sums for every multi-stint season
    sums = raw_pitching.groupby(["playerID", "yearID"]).agg(so=("SO", "sum")).reset_index().rename(columns={"yearID": "season"})
    j = multi.merge(sums, on=["playerID", "season"]).merge(season_table[["playerID", "season", "so"]], on=["playerID", "season"], suffixes=("_raw", "_st"))
    assert (j["so_raw"] == j["so_st"]).all()


def test_mlb_2026_one_combined_row_per_pitcher(season_table, audit):
    p = need(C.raw_dir("mlb_statsapi") / f"season_{C.LAST_COMPLETED_SEASON}.json")
    d = json.loads(p.read_text())["stats"][0]
    ids = [s["player"]["id"] for s in d["splits"]]
    assert len(ids) == len(set(ids)) == d["totalSplits"]
    st26 = season_table[season_table["season"] == C.LAST_COMPLETED_SEASON]
    assert len(st26) == len(ids) and (st26["source"] == "mlb").all()
    rec = next(r for r in audit["reconciliation"] if r["season"] == C.LAST_COMPLETED_SEASON)
    assert int(st26["so"].sum()) == rec["mlb_team_so"] == rec["mlb_split_so"]
    assert int(st26["bf"].sum()) == rec["mlb_team_bf"] == rec["mlb_split_bf"]


def test_reconciliation_2002_2025(audit):
    for r in audit["reconciliation"]:
        assert r["mlb_player_so"] == r["mlb_team_so"] == r["mlb_split_so"], r["season"]
        assert r["mlb_player_bf"] == r["mlb_team_bf"] == r["mlb_split_bf"], r["season"]
        if r["season"] <= C.LAST_LAHMAN_SEASON:
            assert r["lahman_so"] == r["mlb_player_so"] == r["lahman_team_soa"], r["season"]
            assert r["lahman_bf"] == r["mlb_player_bf"], r["season"]
            assert r["lahman_only"] == 0 and r["mlb_only"] == 0
            assert r["so_mismatch"] <= 2 and r["bf_mismatch"] <= 2


def test_regular_season_only():
    """Postseason is never read and every MLB request asks for the regular season."""
    src = (C.ROOT / "pipeline" / "build_dataset.py").read_text()
    assert "PitchingPost" not in src
    for url in C.mlb_urls(2026).values():
        assert "gameType=R" in url


# ---------------------------------------------------------------------------- targets


def test_verified_zeros(full, season_table):
    vz = full[full["target_status"] == "verified_zero"]
    assert len(vz) > 0
    assert (vz["y_bf"] == 0).all() and (vz["y_so"] == 0).all()
    assert vz["y_k_rate"].isna().all(), "K rate is undefined at zero batters faced"
    played_keys = set(map(tuple, season_table.loc[season_table["bf"] > 0, ["pid", "season"]].to_numpy()))
    assert not any((p, t) in played_keys for p, t in vz[["pid", "target_season"]].to_numpy())


def test_played_targets_match_season_table(full, season_table):
    pl = full[full["target_status"] == "played"].merge(season_table, left_on=["pid", "target_season"], right_on=["pid", "season"])
    assert len(pl) == (full["target_status"] == "played").sum()
    assert (pl["y_bf"] == pl["bf"]).all() and (pl["y_so"] == pl["so"]).all() and (pl["y_bf"] > 0).all()
    assert np.allclose(pl["y_k_rate"], (pl["so"] / pl["bf"]).round(4), atol=1e-4)


def test_unresolved_and_future_targets_stay_missing(full):
    for status in ("missing", "future"):
        rows = full[full["target_status"] == status]
        assert rows[["y_bf", "y_so", "y_k_rate"]].isna().all().all()
    assert set(full.loc[full["target_season"] == C.FORECAST_SEASON, "target_status"]) == {"future"}


# ---------------------------------------------------------------------------- roles and the fallback


def test_role_fallback_consistency(full):
    t1 = full["role_source"] == "T-1"
    assert (t1 == (full["bf_lag1"] > 0)).all(), "T-1 sets the role exactly when T-1 had batters faced"
    fb = ~t1
    assert (full.loc[fb, "bf_lag1"] == 0).all() and (full.loc[fb, "bf_lag2"] > 0).all()
    assert (full["baseline_fallback"] == fb).all()
    assert (full["last_active_lag"] == np.where(t1, 1, 2)).all()
    for k in (1, 2):
        rows = full[full["last_active_lag"] == k]
        assert (rows["base_bf"] == rows[f"bf_lag{k}"]).all() and (rows["base_so"] == rows[f"so_lag{k}"]).all()
        assert (rows["role"] == rows[f"role_lag{k}"]).all()


def test_role_rule_matches_definition(full):
    """Recompute the preseason role from the last active season with role_from()."""
    for k in (1, 2):
        rows = full[full["last_active_lag"] == k]
        recomputed = [role_from(r[f"bf_lag{k}"], r[f"gs_lag{k}"], r[f"g_lag{k}"], r[f"bf_sp_lag{k}"], r[f"gs_sp_lag{k}"])[0]
                      for _, r in rows.iterrows()]
        assert (rows["role"].to_numpy() == np.array(recomputed, dtype=object)).all()
    st, rl, mx = full["role"] == "starter", full["role"] == "reliever", full["role"] == "mixed"
    assert (full.loc[st, "starter_share"] >= C.STARTER_SHARE_MIN - 1e-9).all()
    assert (full.loc[rl, "starter_share"] <= C.RELIEVER_SHARE_MAX + 1e-9).all()
    assert full.loc[mx, "starter_share"].between(C.RELIEVER_SHARE_MAX, C.STARTER_SHARE_MIN).all()


def test_openers_only_when_split_data_support_it(full):
    op = full[full["role"] == "opener"]
    assert len(op) > 0
    for _, r in op.iterrows():
        k = int(r["last_active_lag"])
        assert r[f"gs_sp_lag{k}"] >= C.OPENER_MIN_STARTS
        assert r[f"bf_sp_lag{k}"] / r[f"gs_sp_lag{k}"] <= C.OPENER_MAX_BF_PER_START + 1e-9


def test_role_fallback_cases(cases, full):
    """The missed-season and pure-reliever checks really use the T-2 fallback."""
    for key in ("missed_previous_season", "pure_reliever"):
        c = cases["data_checks"][key]
        r = full[(full["pid"] == c["pid"]) & (full["target_season"] == c["target_season"])].iloc[0]
        assert r["bf_lag1"] == 0 and r["role_source"].startswith("T-2") and bool(r["baseline_fallback"])


# ---------------------------------------------------------------------------- bounds


def test_rates_and_counts_bounded(full, season_table):
    for col in ["y_k_rate", "base_k_rate", "k_rate_lag1", "k_rate_lag2", "k_rate_lag3", "starter_share",
                "starter_share_lag1", "starter_share_lag2", "starter_share_lag3"]:
        v = full[col].dropna()
        assert ((v >= 0) & (v <= 1)).all(), col
    modern = season_table[season_table["season"] >= C.FIRST_STAT_SEASON]
    assert (modern["so"] <= modern["bf"]).all()
    assert (season_table[["g", "gs", "outs", "bf", "so"]] >= 0).all().all()
    assert (season_table["gs"] <= season_table["g"]).all()


def test_old_missing_bfp_artifact_does_not_reach_analysis(full, season_table):
    """Known audit finding: blank Lahman BFP (1914-1925) is stored as 0, so K > BF there. No pool pitcher is affected."""
    bad = season_table[season_table["so"] > season_table["bf"]]
    assert bad["season"].max() <= 1925
    assert not bad["pid"].isin(set(full["pid"])).any()


# ---------------------------------------------------------------------------- public file


def test_public_file_blanks_mlb_values_only(full, public):
    for k in (1, 2, 3):
        mlb = full[f"source_lag{k}"].isin(["mlb", "mlb_fallback"])
        assert public.loc[mlb, [f"bf_lag{k}", f"so_lag{k}", f"k_rate_lag{k}"]].isna().all().all()
        assert public[f"bf_sp_lag{k}"].isna().all() and public[f"gs_sp_lag{k}"].isna().all()
        lah = full[f"source_lag{k}"] == "lahman"
        assert (public.loc[lah, f"so_lag{k}"] == full.loc[lah, f"so_lag{k}"]).all(), "Lahman values must stay"
    mlb_t = full["target_source"].isin(["mlb", "mlb_fallback"])
    assert public.loc[mlb_t, ["y_bf", "y_so", "y_k_rate"]].isna().all().all()
    lah_t = full["target_source"] == "lahman"
    assert (public.loc[lah_t, "y_so"] == full.loc[lah_t, "y_so"]).all()
    # derived values are kept
    for col in ("career_bf_before", "role", "starter_share", "eligible", "age"):
        assert public[col].isna().sum() == full[col].isna().sum(), col
