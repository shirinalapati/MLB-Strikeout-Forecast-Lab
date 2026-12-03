"""Forecasts: bounds, non-negativity, interval order, the frozen file, and leakage (outcomes never reach a prediction)."""
from __future__ import annotations

import hashlib
import json

import numpy as np
import pandas as pd
import pytest

from pipeline import config as C
from pipeline.backtest import TARGET_COLS, load, predict_fold
from pipeline.build_dataset import role_from
from pipeline.models import RATE_MAX, RATE_MIN, RateR1, add_features

ROUND_TOL = 0.051  # forecasts and interval ends are rounded to 0.1 or 0.01 in the files


# ---------------------------------------------------------------------------- unit checks


def test_role_from_rules():
    assert role_from(0, 0, 0, np.nan, np.nan) == (None, None, None)
    assert role_from(600, 30, 30, 600, 30)[0] == "starter"
    assert role_from(250, 0, 60, 0, 0)[0] == "reliever"
    assert role_from(300, 5, 30, 150, 5)[0] == "mixed"
    assert role_from(200, 20, 40, 120, 20)[0] == "opener"          # 20 starts, 6 BF per start
    assert role_from(200, 4, 40, 30, 4)[0] == "reliever"           # 4 short starts: too few to be an opener
    assert role_from(300, 10, 10, np.nan, np.nan)[2] == "games_started_share"  # pre-2002 fallback


def test_rate_r1_formula_and_shrinkage():
    X = pd.DataFrame({"so_lag1": [30.0, 0.0], "bf_lag1": [100.0, 0.0], "so_lag2": [20.0, 0.0], "bf_lag2": [100.0, 0.0],
                      "so_lag3": [0.0, 0.0], "bf_lag3": [0.0, 0.0], "mu": [0.22, 0.22], "age_c": [0.0, 0.0]})
    m = RateR1(w2=0.5, w3=0.25, m=100.0)
    expected = (30 + 0.5 * 20 + 100 * 0.22) / (100 + 0.5 * 100 + 100)
    assert m.predict(X).iloc[0] == pytest.approx(expected)
    assert m.predict(X).iloc[1] == pytest.approx(0.22), "no history means the role prior"
    assert RateR1(w2=0.5, w3=0.25, m=1e9).predict(X).iloc[0] == pytest.approx(0.22, abs=1e-6)


def test_add_features_ignores_outcomes(full):
    from pipeline.models import league_rates  # noqa: F401  (import check only)
    sample = full[full["eligible"] & (full["target_season"] == C.TEST_YEAR)].head(200)
    mu = {(s, rg): 0.22 for s in range(2000, 2030) for rg in ("starter", "reliever", "mixed", "all")}
    a = add_features(sample, mu, scale2020=False)
    b = sample.copy()
    b[["y_bf", "y_so", "y_k_rate"]] = 999
    b2 = add_features(b, mu, scale2020=False)
    feats = [c for c in a.columns if c not in TARGET_COLS]
    pd.testing.assert_frame_equal(a[feats], b2[feats])


# ---------------------------------------------------------------------------- frozen 2026 file


def test_frozen_file_matches_its_run_id(frozen_config):
    d = C.RESULTS / "frozen" / str(C.TEST_YEAR)
    cfg = dict(frozen_config)
    rid = cfg.pop("run_id")
    h = hashlib.sha256(json.dumps(cfg, sort_keys=True).encode() + (d / "predictions_2026.csv").read_bytes()).hexdigest()[:12]
    assert h == rid, "the frozen 2026 file is not byte-identical to the file that was frozen"


def test_frozen_file_has_no_outcomes(frozen):
    assert not set(frozen.columns) & {"y_bf", "y_so", "y_k_rate", "y_g", "y_gs", "target_status", "actual_role"}
    assert len(frozen) == frozen["pid"].nunique()


def test_scored_file_carries_frozen_forecasts_unchanged(frozen, scored):
    m = frozen.merge(scored, on="pid", suffixes=("_f", "_s"))
    assert len(m) == len(scored) == len(frozen)
    for c in ("rate_hat", "bf_hat", "A", "A0", "B", "C", "D", "pi80_lo", "pi80_hi"):
        assert (m[f"{c}_f"] == m[f"{c}_s"]).all(), c


# ---------------------------------------------------------------------------- bounds and order


def _check_forecasts(df: pd.DataFrame, k: str, rate: str, bf: str, lo: str = "pi80_lo", hi: str = "pi80_hi") -> None:
    assert df[rate].between(RATE_MIN, RATE_MAX).all()
    assert (df[bf] >= 0).all() and (df[k] >= 0).all()
    assert (df[lo] >= 0).all()
    assert (df[lo] <= df[k] + ROUND_TOL).all() and (df[k] <= df[hi] + ROUND_TOL).all()
    assert (df[lo] <= df[hi]).all()


def test_2026_forecasts_bounded_nonnegative_and_ordered(scored):
    _check_forecasts(scored, "D", "rate_hat", "bf_hat")
    assert (scored[["A", "A0", "B", "C", "D"]] >= 0).all().all()
    assert np.allclose(scored["D"], (scored["bf_hat"] * scored["rate_hat"]).round(2), atol=0.006)
    assert np.allclose(scored["B"], (scored["bf_hat"] * scored["base_k_rate"]), atol=0.01)
    assert np.allclose(scored["C"], (scored["base_bf"] * scored["rate_hat"]), atol=0.01)
    assert (scored["A"] == scored["base_so"]).all()


def test_2027_forecasts_bounded_nonnegative_and_ordered(forecasts_public, forecasts_full):
    _check_forecasts(forecasts_public, "projected_k", "projected_k_rate", "projected_bf")
    _check_forecasts(forecasts_full, "D", "rate_hat", "bf_hat")
    assert set(forecasts_public["forecast_cutoff"]) == {C.FORECAST_CUTOFF}
    assert forecasts_public["pid"].is_unique


def test_2027_covers_exactly_the_eligible_pool(full, forecasts_public):
    e27 = full[(full["target_season"] == C.FORECAST_SEASON) & full["eligible"]]
    assert set(forecasts_public["pid"]) == set(e27["pid"])


# ---------------------------------------------------------------------------- leakage (refits the frozen models)


@pytest.fixture(scope="module")
def refit_2026(frozen_config):
    df, mu = load()
    X = add_features(df, mu, scale2020=frozen_config["treatment_2020"].startswith("scaled"))
    normal = predict_fold(X, C.TEST_YEAR, frozen_config["rate_model"], frozen_config["workload_model"])
    return X, normal


@pytest.mark.slow
def test_leakage_outcomes_of_the_forecast_season_are_never_used(refit_2026, frozen_config):
    X, normal = refit_2026
    tampered = X.copy()
    t = tampered["target_season"] == C.TEST_YEAR
    tampered.loc[t, "y_bf"] = 9999.0
    tampered.loc[t, "y_so"] = 9999.0
    tampered.loc[t, "y_k_rate"] = 0.99
    tampered.loc[t, "y_g"] = 99.0
    tampered.loc[t, "y_gs"] = 99.0
    tampered.loc[t, "actual_role"] = "starter"
    other = predict_fold(tampered, C.TEST_YEAR, frozen_config["rate_model"], frozen_config["workload_model"])
    pd.testing.assert_frame_equal(normal.reset_index(drop=True), other.reset_index(drop=True))


@pytest.mark.slow
def test_refit_reproduces_the_frozen_2026_file(refit_2026, frozen):
    _, normal = refit_2026
    m = frozen.merge(normal, on="pid", suffixes=("_f", "_n"))
    assert len(m) == len(frozen) == len(normal)
    for c in ("rate_hat", "bf_hat", "A", "A0", "B", "C", "D"):
        assert float((m[f"{c}_f"] - m[f"{c}_n"]).abs().max()) <= 1e-6, c


@pytest.mark.slow
def test_2027_forecasts_reproduce(frozen_config, forecasts_full):
    """The issued 2027 numbers come from the frozen method refit through 2026."""
    df, mu = load()
    X = add_features(df, mu, scale2020=frozen_config["treatment_2020"].startswith("scaled"))
    p = predict_fold(X, C.FORECAST_SEASON, frozen_config["rate_model"], frozen_config["workload_model"])
    m = forecasts_full.merge(p, on="pid", suffixes=("_f", "_n"))
    assert len(m) == len(forecasts_full) == len(p)
    for c in ("rate_hat", "bf_hat", "D"):
        assert float((m[f"{c}_f"] - m[f"{c}_n"]).abs().max()) <= 1e-6, c
