"""Download every raw input and write data/raw/MANIFEST.csv.

Usage:  .venv/bin/python -m pipeline.fetch_sources [--force]

Raw files are stored under data/raw/<source>/<retrieval date>/ and are not committed.
The manifest (committed) records each file's URL, retrieval time, size and SHA-256 so a
rebuild can be compared with this one. Existing files are kept unless --force is given.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

from . import config as C

SESSION = requests.Session()
SESSION.headers["User-Agent"] = C.USER_AGENT


def _get(url: str, dest: Path, force: bool) -> bool:
    """Download url to dest. Returns True if a request was made."""
    if dest.exists() and dest.stat().st_size > 0 and not force:
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(3):
        try:
            r = SESSION.get(url, timeout=120)
            r.raise_for_status()
            tmp = dest.with_suffix(dest.suffix + ".part")
            tmp.write_bytes(r.content)
            tmp.replace(dest)
            stamp = dest.with_name(dest.name + ".retrieved")
            stamp.write_text(datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
            return True
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))
    return True


def fetch_lahman(force: bool) -> list[dict]:
    rows = []
    for name, file_id in C.LAHMAN_FILES.items():
        url = C.lahman_url(file_id)
        dest = C.raw_dir("lahman") / name
        _get(url, dest, force)
        rows.append({"source": "Lahman Baseball Database (SABR)", "file": dest, "url": url,
                     "version": C.LAHMAN_VERSION, "terms": "CC BY-SA 3.0"})
    return rows


def fetch_chadwick(force: bool) -> list[dict]:
    rows = []
    for c in "0123456789abcdef":
        url = f"https://raw.githubusercontent.com/{C.CHADWICK_REPO}/{C.CHADWICK_COMMIT}/data/people-{c}.csv"
        dest = C.raw_dir("chadwick") / f"people-{c}.csv"
        _get(url, dest, force)
        rows.append({"source": "Chadwick Baseball Bureau register", "file": dest, "url": url,
                     "version": f"git commit {C.CHADWICK_COMMIT}", "terms": "ODC-By 1.0"})
    return rows


def fetch_mlb(force: bool) -> list[dict]:
    rows = []
    for season in range(C.FIRST_STAT_SEASON, C.LAST_COMPLETED_SEASON + 1):
        for kind, url in C.mlb_urls(season).items():
            dest = C.raw_dir("mlb_statsapi") / f"{kind}_{season}.json"
            if _get(url, dest, force):
                time.sleep(1.0)  # one aggregate request at a time
            check_mlb_file(dest, kind)
            rows.append({"source": "MLB Stats API (MLBAM)", "file": dest, "url": url,
                         "version": f"{kind} table, {season} regular season",
                         "terms": "MLBAM: individual, non-commercial, non-bulk use"})
    return rows


def check_mlb_file(path: Path, kind: str) -> None:
    """Fail loudly if a league table came back truncated (a first page or a qualified-only list)."""
    d = json.loads(path.read_text())
    st = d["stats"][0]
    splits = st.get("splits", [])
    if kind != "team":
        total = st.get("totalSplits")
        if total is not None and total != len(splits):
            raise RuntimeError(f"{path.name}: {len(splits)} rows returned but totalSplits={total}")
        if len(splits) >= 5000:
            raise RuntimeError(f"{path.name}: hit the request limit; results may be truncated")
    elif len(splits) != 30:
        raise RuntimeError(f"{path.name}: expected 30 teams, got {len(splits)}")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_manifest(rows: list[dict]) -> Path:
    out = C.DATA_RAW / "MANIFEST.csv"
    with out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["source", "path", "url", "retrieved_utc", "bytes", "sha256", "version", "terms"])
        for r in rows:
            p: Path = r["file"]
            stamp = p.with_name(p.name + ".retrieved")
            retrieved = stamp.read_text().strip() if stamp.exists() else f"{C.RETRIEVAL_DATE} (time not recorded)"
            w.writerow([r["source"], p.relative_to(C.ROOT).as_posix(), r["url"], retrieved,
                        p.stat().st_size, sha256(p), r["version"], r["terms"]])
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--force", action="store_true", help="download again even if files exist")
    args = ap.parse_args()
    rows = fetch_lahman(args.force) + fetch_chadwick(args.force) + fetch_mlb(args.force)
    out = write_manifest(rows)
    print(f"wrote {out.relative_to(C.ROOT)} ({len(rows)} files)")


if __name__ == "__main__":
    main()
