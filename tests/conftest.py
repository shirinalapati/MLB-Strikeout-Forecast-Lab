"""Shared fixtures. Data tests need the locally regenerated tables in data/private/ (not committed);
they are skipped with a clear message on a fresh clone until `python -m pipeline.build_dataset` has run."""
from __future__ import annotations

import json
import pandas as pd
import pytest

from pipeline import config as C

from _helpers import ROOT, need as _need


def pytest_configure(config):
    config.addinivalue_line("markers", "slow: refits the frozen models (about 10 seconds each)")


@pytest.fixture(scope="session")
def full() -> pd.DataFrame:
    return pd.read_csv(_need(C.DATA_PRIVATE / "pitcher_seasons_full.csv"), dtype={"pid": str}, low_memory=False)


@pytest.fixture(scope="session")
def public() -> pd.DataFrame:
    return pd.read_csv(_need(C.DATA_CLEAN / "pitcher_seasons.csv"), dtype={"pid": str}, low_memory=False)


@pytest.fixture(scope="session")
def season_table() -> pd.DataFrame:
    return pd.read_csv(_need(C.DATA_PRIVATE / "season_table.csv"), dtype={"pid": str}, low_memory=False)


@pytest.fixture(scope="session")
def scored() -> pd.DataFrame:
    return pd.read_csv(_need(C.RESULTS / "predictions_2026_scored.csv"), dtype={"pid": str})


@pytest.fixture(scope="session")
def frozen() -> pd.DataFrame:
    return pd.read_csv(_need(C.RESULTS / "frozen" / str(C.TEST_YEAR) / "predictions_2026.csv"), dtype={"pid": str})


@pytest.fixture(scope="session")
def frozen_config() -> dict:
    return json.loads(_need(C.RESULTS / "frozen" / str(C.TEST_YEAR) / "config.json").read_text())


@pytest.fixture(scope="session")
def forecasts_public() -> pd.DataFrame:
    return pd.read_csv(_need(C.RESULTS / "forecasts_2027.csv"), dtype={"pid": str})


@pytest.fixture(scope="session")
def forecasts_full() -> pd.DataFrame:
    return pd.read_csv(_need(C.DATA_PRIVATE / "forecasts_2027_full.csv"), dtype={"pid": str})


@pytest.fixture(scope="session")
def backtest_hist() -> pd.DataFrame:
    return pd.read_csv(_need(C.RESULTS / "backtest_dev_heldout.csv"), dtype={"pid": str})


@pytest.fixture(scope="session")
def evaluation() -> dict:
    return json.loads(_need(C.RESULTS / "evaluation.json").read_text())


@pytest.fixture(scope="session")
def cases() -> dict:
    return json.loads(_need(C.RESULTS / "cases.json").read_text())


@pytest.fixture(scope="session")
def audit() -> dict:
    return json.loads(_need(C.RESULTS / "data_audit.json").read_text())


@pytest.fixture(scope="session")
def raw_pitching() -> pd.DataFrame:
    return pd.read_csv(_need(C.raw_dir("lahman") / "Pitching.csv"), encoding="utf-8-sig")

