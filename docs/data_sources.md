# Data sources

Every input comes from three public sources. No source was scraped page by page, and no pitch-level or game-level
data was used. The exact files, URLs, retrieval times, sizes and SHA-256 checksums are in
[`data/raw/MANIFEST.csv`](../data/raw/MANIFEST.csv): 121 files, 145.0 MB. Counts below come from the manifest,
`results/data_audit.json` and [quality_audit.md](quality_audit.md).

| Source | Version used | Terms | Files and requests | What it contributes |
|---|---|---|---|---|
| [Lahman Baseball Database](https://sabr.org/lahman-database/) (SABR) | Seasons 1871–2025, 2025 release ([note on the date](#lahman-release-date)) | [CC BY-SA 3.0 Unported](https://creativecommons.org/licenses/by-sa/3.0/), stated in the release readme | 5 files from SABR's shared download folder: `Pitching.csv`, `People.csv`, `Teams.csv`, `PitchingPost.csv`, `readme2025.txt` (9.7 MB) | Season pitching lines by team stint: games, starts, outs (`IPouts`), batters faced (`BFP`), strikeouts. It supplies career batters faced, the history behind every feature, and the 2006–2025 outcomes. `People` gives names, birth dates, and Baseball-Reference and Retrosheet IDs. `Teams` (team strikeouts, `SOA`) is used only to reconcile. `PitchingPost` was downloaded but is not used, because postseason games are excluded. |
| [MLB Stats API](https://statsapi.mlb.com) (MLB Advanced Media) | Regular-season (`gameType=R`) league tables, 2002–2026 | [MLBAM notice](http://gdx.mlb.com/components/copyright.txt): "Only individual, non-commercial, non-bulk use"; each response carries "Copyright 2026 MLB Advanced Media, L.P." | 100 requests: 25 seasons × 4 league-wide tables (66.9 MB) | The 2026 season totals: the 2026 test outcomes and the newest inputs for the 2027 forecasts. Starter splits for 2002–2026 (batters faced and starts in starts) for the role and opener rules. Reliever splits and team totals are used only to reconcile. |
| [Chadwick Baseball Bureau register](https://github.com/chadwickbureau/register) | Git commit `836c6e8ad3904d175a6efa858eccc54a59bb8b53` (pinned) | Open Data Commons Attribution License (ODC-By 1.0) | 16 files, `data/people-0.csv` … `people-f.csv` (68.4 MB) | The crosswalk between MLBAM, Baseball-Reference and Retrosheet IDs. It also supplies names and birth dates for pitchers newer than the Lahman release. |

Retrieval: the MLB tables were downloaded between 01:52 and 02:22 UTC on 2026-12-03, which is 17:52–18:22 Pacific
on 2026-12-02. The Lahman and Chadwick files were downloaded on 2026-12-02. The manifest records their date
without a time, because no time-stamp file exists for them. The forecast cutoff is 2026-12-02.

## How each source was accessed

- **Lahman:** five direct file downloads from the shared folder linked on SABR's Lahman page (URLs in the manifest).
- **Chadwick:** sixteen raw CSV downloads from GitHub, all at the pinned commit, so a rebuild gets identical files. The commit is
  also written to `data/raw/chadwick/2026-12-02/COMMIT`.
- **MLB Stats API:** for each season 2002–2026, four league-wide requests:
  - `stats?stats=season&group=pitching&gameType=R&playerPool=ALL&limit=5000` (one row per pitcher)
  - the same with `stats=statSplits&sitCodes=sp` (starter split)
  - the same with `stats=statSplits&sitCodes=rp` (reliever split)
  - `teams/stats?stats=season&group=pitching` (30 team rows)

  That is 100 requests in total, one at a time, with a one-second pause after each and a User-Agent naming the client as
  educational and non-commercial. There are no per-player, per-game or per-pitch requests. A file already on disk is never
  downloaded again unless `--force` is given (`pipeline/fetch_sources.py`).

**Guards against partial exports.** `check_mlb_file()` stops the download if any pitcher table returns fewer rows
than its own `totalSplits` count, if a table reaches the 5,000-row request limit, or if a team table does not have
exactly 30 teams. `playerPool=ALL` returns every pitcher, not only qualified ones. The largest table has 909 pitchers
(2021), so no table is a first page or a qualified-only leaderboard. The independent aggregates below confirm this:
a truncated table could not match the team totals.

## Reconciliation against independent aggregates

Full tables are in [quality_audit.md §6](quality_audit.md#6-reconciliation-of-season-totals-resultsdata_auditjson).

- **Lahman vs MLB, 2002–2025.** League strikeouts and batters faced agree exactly in every season. So do the Lahman team table
  (`SOA`) and the MLB team totals. Every pitcher-season matched on MLBAM ID (no Lahman-only or MLB-only pitchers), with
  identical values except two player-seasons in 2008. Each of those differs by one strikeout and one batter faced, and the
  differences cancel in the league total. Lahman values are used for 2008.
- **Inside the MLB data, 2002–2026.** In every season, the sum of the per-pitcher rows equals the sum of the 30 team rows
  and the sum of the starter plus reliever splits, for both strikeouts and batters faced. In 2026, 121 pitchers pitched for
  two or more teams. The API returns one combined row for each of them (no duplicate player IDs), which is why player and
  team totals agree.
- **Traded pitchers in Lahman.** Lahman stores one row per team stint and no combined row. `load_lahman_pitching()` sums
  the stints once per pitcher-season: 4,406 such seasons in all years, 1,637 since 2002 and 120 in 2025. The reconciliation
  above shows the sums equal MLB's combined rows.

## Limitation: 2026 has a single source

Lahman's 2025 release ends with the 2025 season, so the 2026 outcomes (and the 2026 inputs to the 2027 forecasts)
come only from the MLB Stats API. For 2026 the checks are internal only: player rows equal team totals equal splits,
with one row per pitcher. No outside second source was compared. Retrosheet was not used in this build, and whether it
has published 2026 data was not checked. A cross-check against the 2026 Lahman release or Retrosheet, once available,
is an open item.

## Rosters were not used; who the activity rule misses

The proposal allowed adding pitchers on a 40-man roster at the cutoff, but only if dated roster snapshots could be
verified for every backtest season. They could not, so the pool is defined by activity alone: every pitcher who
faced at least one MLB regular-season batter in either of the two seasons before the target. Rosters published after a
season would leak who pitched, so none are used. Unsigned, released and retired pitchers are not removed.

The rule misses pitchers who already had 100+ career batters faced but faced no MLB batter in the two previous
seasons: long injury absences, and pitchers returning from other leagues. In 2026, 15 such returnees pitched and threw
1.2% of all MLB strikeouts. Across 2006–2026 the count ranged from 7 to 22 a season (0.4%–1.5% of strikeouts;
[quality_audit.md §8](quality_audit.md#8-coverage)). Debut pitchers are also outside the pool, but they would fail the
100-batters-faced rule anyway. Keeping unsigned pitchers in the pool has the opposite effect: many eligible pitchers do
not pitch at all in the target season (299 of 875 in 2026). They are scored as verified zeros, not dropped.

## Redistribution decision

- **Public dataset.** `data/clean/pitcher_seasons.csv` is committed. `public_version()` blanks every cell copied from the MLB
  Stats API (98,413 cells): the 2026 season columns and the starter-split counts for every season. Lahman values (CC BY-SA)
  and derived values remain (roles, shares, career totals, ages). The full table, `data/private/pitcher_seasons_full.csv`,
  and the season table are regenerated locally for class use and kept out of Git (`data/private/` is ignored).
- **Evaluation outputs.** `results/predictions_2026_scored.csv` and the website's 2026 accuracy data (`accuracy_2026.json`)
  include, for each of the 875 evaluated pitchers, his 2026 strikeouts and batters faced. The site's accuracy CSV includes the
  forecasts and misses, from which the totals follow. The forecast cannot be checked without
  them. They are factual season totals, used for a non-commercial class project with attribution. No other MLB-copied
  field is published: no games, starts, outs, splits or team rows. If a reviewer prefers, the site can drop these two
  columns and the class bundle keeps them.
- **2027 forecasts.** `results/forecasts_2027.csv` contains this project's own forecasts and derived inputs (career totals,
  ages, roles). It copies no MLB value.

## Regenerating the data

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # pinned versions
.venv/bin/python -m pipeline.fetch_sources     # raw files into data/raw/<source>/2026-12-02/ and MANIFEST.csv (skips files present)
.venv/bin/python -m pipeline.build_dataset     # season table, full + public pitcher-season tables, results/data_audit.json
.venv/bin/python -m pipeline.backtest          # model selection, 2010-2025 backtest, 2026 forecasts (see note)
.venv/bin/python -m pipeline.score             # evaluation.json, scored 2026 predictions, cases.json
.venv/bin/python -m pipeline.forecast_2027     # 2027 forecasts and exclusion list
.venv/bin/python -m pipeline.analysis          # results/tables/*.csv
.venv/bin/python -m pipeline.figures           # figures/*.png|pdf and docs/figures.md
.venv/bin/python -m pipeline.export_web        # web/public/data/*.json
.venv/bin/python -m pipeline.write_docs        # docs/data_dictionary.md and docs/quality_audit.md
.venv/bin/python -m pytest -q tests            # checks, including that a fresh fit reproduces the frozen 2026 file
```

**Notes on rebuilding.**

- Compare file checksums with the manifest to confirm a rebuild used the same snapshot. Downloading with `--force` fetches
  MLB's current tables, which may include later stat corrections.
- `pipeline.backtest` rewrites `results/frozen/2026/`. The predictions are deterministic (the leakage test refits them and
  matches the committed file exactly), but the run ID changes, because the configuration it hashes includes the run time. The
  copy that was scored is the one committed in 7f653b9.

## Attribution

Text to show with the data (website, report, slides):

> Season pitching data 1871–2025: The SABR Lahman Baseball Database, copyright 1996–2025 by SABR, via generous donation from
> Sean Lahman, licensed under [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). Changes: team stints summed into
> season totals, joined to MLBAM IDs, reshaped into one row per pitcher per target season. The derived public dataset
> `data/clean/pitcher_seasons.csv` is shared under the same license.
>
> 2026 season totals and 2002–2026 starter/reliever splits: MLB Stats API, copyright MLB Advanced Media, L.P., used under its
> notice for individual, non-commercial, non-bulk use (http://gdx.mlb.com/components/copyright.txt). Not redistributed in bulk.
>
> Player ID crosswalk: Chadwick Baseball Bureau register (https://github.com/chadwickbureau/register), made available under the
> Open Data Commons Attribution License (ODC-By 1.0).

The project's code and documentation are under the MIT License (see `LICENSE`). That license does not cover the data above,
which keeps its own terms.

## Lahman release date

The readme in the downloaded files (`readme2025.txt`) is headed "The SABR Lahman Baseball Database 1871-2025, Release
Date: Dec 10, 2025". The proposal and the manifest's version string (`LAHMAN_VERSION` in `pipeline/config.py`) say
"released January 2, 2026", the date recorded from SABR's page. Both describe the same 1871–2025 data. The readme
date is the one printed in the files themselves.
