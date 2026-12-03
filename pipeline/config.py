"""Shared settings for the strikeout forecast pipeline.

Every season range, threshold and seed used anywhere in the analysis lives here, so the
evaluation protocol (docs/evaluation_protocol.md) can be checked against one file.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_RAW = ROOT / "data" / "raw"
DATA_CLEAN = ROOT / "data" / "clean"
DATA_PRIVATE = ROOT / "data" / "private"  # full tables that contain MLB-copied values; never committed
RESULTS = ROOT / "results"
FIGURES = ROOT / "figures"
DOCS = ROOT / "docs"
WEB_PUBLIC = ROOT / "web" / "public"

# Raw snapshots are stored under data/raw/<source>/<RETRIEVAL_DATE>/.
RETRIEVAL_DATE = "2026-12-02"
# Published freeze date for the 2027 forecast inputs (2026-27 offseason).
FORECAST_CUTOFF = "2026-12-02"

FIRST_STAT_SEASON = 2002  # first season with MLB starter/reliever splits fetched
LAST_LAHMAN_SEASON = 2025
LAST_COMPLETED_SEASON = 2026
FORECAST_SEASON = 2027
FIRST_TARGET_SEASON = 2006  # earliest target season built (training rows for the first folds)
SHORT_SEASON = 2020  # 60-game season: never a target
SHORT_SEASON_GAMES = 60
FULL_SEASON_GAMES = 162

DEV_YEARS = [2010, 2011, 2012, 2013, 2014, 2015, 2016, 2017, 2018, 2019, 2021, 2022]
HELDOUT_YEARS = [2023, 2024, 2025]
TEST_YEAR = 2026

ELIGIBILITY_BF = 100
COVERAGE_THRESHOLDS = (50, 100, 200)
POOL_LOOKBACK = 2  # pool = at least one batter faced in either of the two previous seasons
HISTORY_SEASONS = 3  # seasons of history used as features
EXPERIENCE_BANDS = [(100, 299, "100-299 BF"), (300, 999, "300-999 BF"), (1000, 2999, "1,000-2,999 BF"), (3000, None, "3,000+ BF")]

# Preseason roles, from the last active season (T-1, or T-2 when T-1 had no batters faced).
STARTER_SHARE_MIN = 0.80  # share of batters faced that came in starts
RELIEVER_SHARE_MAX = 0.20
OPENER_MIN_STARTS = 5
OPENER_MAX_BF_PER_START = 9.0  # about two innings

INTERVAL_LEVEL = 0.80
INTERVAL_FORECAST_BINS = [0, 25, 50, 100, 150, float("inf")]
INTERVAL_MIN_GROUP = 100
BOOTSTRAP_SEED = 20261202
BOOTSTRAP_RESAMPLES = 10_000

# Sources
LAHMAN_SHARED_NAME = "y1prhc795jk8zvmelfd3jq7tl389y6cd"
LAHMAN_FILES = {
    "Pitching.csv": "f_2084261668691",
    "People.csv": "f_2084263017537",
    "Teams.csv": "f_2084266946255",
    "PitchingPost.csv": "f_2084272333397",
    "readme2025.txt": "f_2084259918153",
}
LAHMAN_PAGE = "https://sabr.org/lahman-database/"
LAHMAN_VERSION = "Version 2025 (seasons 1871-2025), released January 2, 2026"
CHADWICK_REPO = "chadwickbureau/register"
CHADWICK_COMMIT = "836c6e8ad3904d175a6efa858eccc54a59bb8b53"
MLB_API = "https://statsapi.mlb.com/api/v1"
USER_AGENT = "strikeout-forecast-pipeline/1.0 (educational, non-commercial)"


def lahman_url(file_id: str) -> str:
    return (
        "https://sabr.app.box.com/index.php?rm=box_download_shared_file"
        f"&shared_name={LAHMAN_SHARED_NAME}&file_id={file_id}"
    )


def mlb_urls(season: int) -> dict[str, str]:
    base = f"{MLB_API}/stats?group=pitching&season={season}&sportId=1&gameType=R&playerPool=ALL&limit=5000"
    return {
        "season": f"{base}&stats=season",
        "sp": f"{base}&stats=statSplits&sitCodes=sp",
        "rp": f"{base}&stats=statSplits&sitCodes=rp",
        "team": f"{MLB_API}/teams/stats?stats=season&group=pitching&season={season}&sportIds=1&gameType=R",
    }


def raw_dir(source: str) -> Path:
    return DATA_RAW / source / RETRIEVAL_DATE
