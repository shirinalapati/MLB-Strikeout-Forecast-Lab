# Cleaning log

Every decision that changes or interprets the raw data, in the order the pipeline applies it, with the reason and the
number of rows affected. All entries are dated 2026-12-02 (Pacific). Code: `pipeline/build_dataset.py` unless noted.
Counts come from `results/data_audit.json`, the raw snapshots and the generated [quality_audit.md](quality_audit.md).
The data pipeline was committed in `773555e` and the frozen 2026 forecasts in `7f653b9`.

## 1. Raw snapshot

- **Done:** 121 files were downloaded into `data/raw/<source>/2026-12-02/`, and each one's URL, time, size and SHA-256 was recorded
  in `data/raw/MANIFEST.csv` (`pipeline/fetch_sources.py`).
- **Why:** a rebuild can be checked byte for byte, and the raw files stay out of Git.

## 2. Team stints summed once (traded pitchers)

- **Done:** Lahman `Pitching.csv` has one row per team stint and no combined row. Rows are grouped by (`playerID`, `yearID`)
  and games, starts, outs, batters faced and strikeouts are summed (`load_lahman_pitching`). The build stops if any
  (`playerID`, `yearID`, `stint`) appears twice; none does.
- **Affected:** 4,406 pitcher-seasons had two or more stints (1,637 since 2002; 120 in 2025; at most 5 in one season).
  Example: Zack Littell in 2025 had 537 batters faced and 89 strikeouts for TBA plus 222 and 41 for CIN, which become one
  row with 759 and 130. MLB's combined 2025 row for him (MLBAM 641793, two teams) shows the same 759 and 130.
- **MLB side:** the 2026 table has one combined row per pitcher, including the 121 pitchers who played for two or more teams.
  No per-team rows are added on top, so nothing is counted twice. Player rows add up exactly to team totals.

## 3. Regular season only

- **Done:** only Lahman `Pitching` (regular season) is used; `PitchingPost` is downloaded but never read. Every MLB request
  sets `gameType=R`.
- **Why:** postseason, spring training and exhibition games are neither predictors nor targets.

## 4. Outs, never decimal innings

- **Done:** workload is counted in batters faced; innings are stored only as outs (Lahman `IPouts`, MLB `outs`). Innings
  written as 5.1 or 5.2 are never parsed as decimals.
- **Why:** in innings notation, 5.1 means five and one-third innings, so treating it as a decimal is wrong. The models use
  batters faced, games and starts. Outs are kept for reference only.

## 5. Player IDs: Baseball-Reference first, Retrosheet second

- **Done:** each Lahman player is linked to an MLBAM ID through the Chadwick register (pinned commit `836c6e8`): first on
  `bbrefID` → `key_bbref`, then on `retroID` → `key_retro` (`map_ids`). The key `pid` is the MLBAM ID as text, or
  `lahman:<playerID>` when no link exists. Names are never used to match.
- **Conflicts:** 4 players got different MLBAM IDs from the two routes. The Baseball-Reference route was kept.
- **Shared IDs:** 19 register IDs would have been given to two different Lahman players. A link was kept only where the
  Lahman birth year matches the register's, and 24 players were left unlinked.
- **Not settled by hand:** the proposal planned to settle such conflicts by hand. A rule was used instead, because every
  affected season-table row is from 1948 or earlier and none can enter a pool.
- **Coverage:** all 4,154 Lahman pitchers with a season in 2002–2025 are linked, all through Baseball-Reference IDs. No pool row
  uses an unlinked key.

## 6. MLB rows without a Lahman partner

- **Done:** before 2026, an MLB row whose pitcher had no Lahman link would be kept as `source = mlb_fallback` and counted.
- **Affected:** none (0 rows). 2026 rows come only from the MLB Stats API (868 pitchers, `source = mlb`), keyed by MLBAM ID.

## 7. Starter-split zeros

- **Done:** in 2002–2026, a linked pitcher who is absent from that season's starter-split table gets `gs_sp = bf_sp = so_sp = 0`.
- **Why:** the split tables are complete league tables (`totalSplits` checked; splits sum to team totals), so absence means
  he made no starts. Before 2002 the split columns stay blank, and roles there would use the games-started share. No pool row
  needs it, because every lag season of every target (2003 onward) has split data.

## 8. Missing BFP in old Lahman rows (found by the quality audit; not changed)

- **Done:** `build_season_table` fills a blank count with 0. Lahman leaves `BFP` blank for 156 stint rows in 1922–1925, so those
  seasons show 0 batters faced. 167 season-table rows from 1914–1925 have more strikeouts than batters faced.
- **Effect:** none on this project. No such pitcher is in any pool (2006–2027), so no career total, feature or target changes.
- **Why it is listed:** it breaks the "missing is not zero" rule for those old rows. A future fix would keep a blank `BFP` missing.

## 9. Pool, career totals and eligibility

- **Done:** for each target season T (2006–2027, except 2020), the pool is every `pid` with at least 1 batter faced in T−1 or T−2.
  `career_bf_before` sums batters faced over every season before T (Lahman 1871–2025, plus MLB 2026 for T = 2027), never over the
  three-season lookback. Eligible means `career_bf_before` ≥ 100, with no minimum on starts or innings.
- **Rows:** 19,749 pool rows, of which 15,879 are eligible. For 2027: 1,130 in the pool, 867 eligible.

## 10. Targets: verified zero or missing, never a silent zero

- **Done:** an eligible pool pitcher who does not appear in a complete season table for T gets `y_bf = y_so = 0`, with `target_status = verified_zero`
  and a blank `y_k_rate` (the rate is undefined at zero batters faced). A 2026 row whose key cannot be matched to MLBAM would be `missing`
  (counted, never zero).
- **Pool rows:** 11,507 played, 7,112 verified zeros, 0 missing, 1,130 future (2027).
- **Eligible rows:** 9,963 played, 5,049 verified zeros, 867 future.

## 11. Preseason role and the T−1 → T−2 fallback

- **Done:** the role comes from the last active season (T−1, or T−2 if T−1 had no batters faced). Starter share is batters faced in starts ÷ all
  batters faced, from the MLB starter split.
  - Opener: at least 5 starts averaging 9 or fewer batters faced per start.
  - Starter: share ≥ 0.80. Reliever: share ≤ 0.20. Mixed: everything between.
  - The thresholds were fixed in the evaluation protocol before any model was fit (`role_from`).
- **Same season for role and baseline:** when T−1 had no batters faced, the role, baseline workload, baseline strikeouts and baseline rate
  all come from T−2 (`role_source`, `baseline_fallback`).
- **Counts:** 2,991 eligible rows use the fallback (173 for 2026, 174 for 2027). 48 eligible rows are openers (4 for 2026, 12 for 2027).
- **Retrospective only:** `actual_role` describes the role played in T and is never a predictor.

## 12. The 2020 season

- **Never a target.** It was a 60-game season.
- **As a predictor season** (`pipeline/backtest.py`): raw counts were compared with counts scaled by 162/60 on the two
  development folds whose history includes 2020.
  - Workload MAE, raw: 151.0 batters faced (2021 fold), 108.2 (2022 fold).
  - Workload MAE, scaled: 108.8 and 108.2.
  - Mean difference −21.1 against a standard error of 21.1.
- **Result:** this falls within one standard error, so the pre-registered tie-break chose raw counts. It was a near tie, driven by
  the 2021 fold.

## 13. Ages

- **Done:** age on July 1 of the target season, from the Lahman birth date, or the Chadwick register's for pitchers newer than the
  Lahman release.
- **Missing:** 0 pool rows. A pitcher without a usable birth date would get a blank age, and the models would treat him as 28
  (`add_features`). That never happens in this data.

## 14. Public version of the dataset

- **Done:** `public_version()` blanks every cell copied from the MLB Stats API: the 2026 lags, the 2026 targets, baselines taken from
  2026, and starter-split counts in every season. 98,413 cells in all; see quality_audit.md §10.
- **Kept:** roles, starter shares, career totals and ages, which are derived values.
- **Why:** the MLBAM notice allows only individual, non-commercial, non-bulk use (see data_sources.md). The full table is regenerated
  locally in `data/private/`, which is ignored by Git.

## 15. Number formatting (`tidy()`)

- **Done:** before writing, whole-number columns (batters faced, strikeouts, games, outs, seasons, IDs) are cast to integers, and rates
  and shares are rounded to 4 decimals.
- **Why:** the first build wrote integers as floats (`12.0`). That made the public file larger than the full one and harder to read.
  No value changed.

## 16. Reading the key as text (`pid` dtype)

- **Done:** in `pipeline/backtest.py` and `pipeline/score.py`, `pd.read_csv(..., dtype={"pid": str})`. This was added after the 2026
  forecasts were frozen (7f653b9) and committed with the scoring step (b4bfd13).
- **Why:** without it, pandas read numeric MLBAM keys as integers, and text-key lookups failed. The scoring script reported Justin
  Steele as outside the pool, although he is in it.
- **Effect:** no prediction, metric or row changed. A fresh refit with the frozen configuration reproduces the committed
  `results/frozen/2026/predictions_2026.csv` exactly (`tests/test_models.py`). The file still hashes to its recorded run ID,
  `02a2a13748d5`. The change is listed under "Changes after this commit" in
  [evaluation_protocol.md](evaluation_protocol.md).
