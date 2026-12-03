"""Helpers shared by the tests (kept out of conftest so test modules can import them)."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from pipeline import config as C

ROOT = Path(__file__).resolve().parents[1]
WEB_DATA = ROOT / "web" / "public" / "data"


def need(path: Path) -> Path:
    """Skip (not fail) when a generated file is absent, e.g. on a fresh clone before the pipeline has run."""
    if not path.exists():
        pytest.skip(f"{path.relative_to(ROOT)} not found: run the pipeline first (see docs/data_sources.md)")
    return path


def web_json(name: str):
    return json.loads(need(WEB_DATA / name).read_text())


def table(name: str) -> pd.DataFrame:
    return pd.read_csv(need(C.RESULTS / "tables" / f"{name}.csv"))


def close(a, b, tol: float = 1e-9) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return abs(float(a) - float(b)) <= tol
