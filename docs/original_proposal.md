# Original proposal (as pushed on 2026-12-02, commit 560ead3)

> Preserved unchanged below. Deviations made while building the project are listed in [deviations.md](deviations.md).

---

# Forecasting 2027 MLB Pitcher Strikeouts

## Authors

- **Shirin Alapati** (sole author)
- Course: CS 133 — Introduction to Data Visualization, San José State University
- Original project repository: [shirinalapati/Music_Explorer_Lab](https://github.com/shirinalapati/Music_Explorer_Lab)

## Project Description

This project will forecast 2027 regular-season strikeout totals for MLB pitchers across all pitching roles, including starters, relievers, and pitchers who do both. The preseason forecast pool will use a minimum of 100 career MLB regular-season batters faced, with no minimum number of starts or innings in the previous season. Using public historical data, I will model how often each pitcher strikes out a batter and how many batters he is likely to face. I will test the model on completed seasons against a baseline that uses the pitcher’s previous-season strikeout total and report the average error in strikeouts per pitcher. An interactive dashboard will let readers explore the 2027 projections, inspect historical forecast errors, and compare performance across pitching roles.

## Project Outline / Plan

- **Source selection and audit:** confirm the public sources and their terms, match pitcher IDs across them, and audit every column (Milestone 0).
- **Cleaning:** build one row per pitcher per target season from regular-season totals and log every cleaning decision (Milestone 1).
- **Statistical analysis:** describe strikeout rate and workload by role and experience, and run a paired test of model versus baseline errors (Milestone 1).
- **Visualization:** export at least five static figures, each with a design rationale, an accessibility check and a bias critique (Milestone 2).
- **Forecasting and backtesting:** forecast strikeout rate and batters faced separately, choose modeling rules on earlier seasons, test on later completed seasons ending with 2026, then forecast 2027.
- **Dashboard testing:** check keyboard use and contrast, then run usability sessions with real peers and document the revision (Milestone 3).
- **Final communication:** write a 5–10 page report and give a seven-minute solo presentation using the dashboard's presentation mode (Final).

### Interface Plan

The dashboard has two views and a presentation mode. Every number carries its unit, and historical results and 2027 forecasts are labeled differently throughout.

**1. "How accurate was the model?"**

- Shows historical forecasts against actual totals, the model's error compared with the previous-season baseline, and where the model missed most (by role and experience, plus a list of its largest misses).
- Readers can filter by pitching role and select a pitcher to inspect one result: his preseason inputs, the model forecast, the baseline, the actual total, and whether the miss came mostly from strikeout rate or from workload.
- Only test seasons appear here: completed seasons the model did not use for training or tuning (see the backtesting plan below). Actual totals are labeled as verified results with their season and source.

**2. "2027 projections."**

- A searchable table of all eligible pitchers, filterable by role, with projected strikeouts, projected strikeout rate (strikeouts per batter faced), expected batters faced and an uncertainty range (planned: an 80% prediction interval).
- Selecting a pitcher explains how his total is built: projected strikeout rate × expected batters faced, and what each part is based on (recent seasons, role, age, and how far it was pulled toward the role average).
- Every number in this view is labeled as a forecast, not a result. Searching for a pitcher who is not eligible explains why (for example, fewer than 100 career batters faced at the cutoff).

**Presentation mode.** A simple projector view with six screens in this order: research question → data and eligibility → model and baseline → historical accuracy → 2027 forecasts → limitations. It uses large type, moves with the arrow keys, and draws on the same data and labels as the two views, so the professor can see what was built, how it was evaluated and what the results mean. It needs no audience participation.

**Accessibility and delivery.** Every control works from the keyboard with a visible focus. Text and marks meet WCAG AA contrast, color is never the only cue, and each chart has a text alternative or a table. The deliverable is an HTML page or a locally runnable demo; public deployment is an additional goal.

**Testing.** Keyboard-only and contrast checks come first, then usability sessions with real peers (Milestone 3). Feedback is recorded only from sessions that actually happen.

### Data Collection and Storage Plan — Shirin Alapati

**Candidate sources.** Nothing is selected until the Milestone 0 audit confirms it. Each link below was checked on 2026-12-02.

| Source | What it would contribute | Terms |
|---|---|---|
| [MLB.com pitching statistics](https://www.mlb.com/stats/pitching) and the MLB Stats API behind it | Official regular-season pitching totals, including the completed 2026 season, and MLBAM player IDs. A possible roster source for the preseason pool. | [MLBAM notice](http://gdx.mlb.com/components/copyright.txt): "Only individual, non-commercial, non-bulk use" |
| [Baseball Savant Statcast Search](https://baseballsavant.mlb.com/statcast_search) ([CSV field guide](https://baseballsavant.mlb.com/csv-docs), [custom leaderboard](https://baseballsavant.mlb.com/leaderboard/custom)) | Plate-appearance outcomes to cross-check strikeouts and batters faced. `game_type` separates the regular season (`R`) from postseason rounds (`F`, `D`, `L`, `W`), spring training (`S`) and exhibitions (`E`); `pitcher` is the MLBAM ID. Pitch-level predictors (such as swinging-strike rate) are optional and kept only if they help on development seasons. | MLBAM notice, as above |
| [Lahman Baseball Database](https://sabr.org/lahman-database/) (SABR) | Season pitching lines for 1871–2025 (Version 2025, released January 2, 2026): batters faced (`BFP`), strikeouts (`SO`), games and starts, one row per team stint, with the postseason in a separate table (`PitchingPost`). The planned source of career batters faced. Its `People` file carries Baseball-Reference and Retrosheet IDs. | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/), per the release readme |
| [Retrosheet](https://www.retrosheet.org/game.htm) | Game-by-game records (who started and how long each pitcher pitched) for role rules, such as telling short "opener" starts from conventional starts, and an independent check of season totals | Free use with the required [notice](https://www.retrosheet.org/notice.txt) |
| [Chadwick Baseball Bureau register](https://github.com/chadwickbureau/register) | ID crosswalk linking MLBAM (`key_mlbam`), Retrosheet (`key_retro`) and Baseball-Reference (`key_bbref`) IDs | Open Data Commons Attribution License |

Because MLB's notice allows only non-bulk use, the plan relies on season-level downloads and treats pitch-level Savant data as optional.

**Matching pitcher IDs.** The MLBAM ID is the primary key. Lahman rows join to the Chadwick register on the Baseball-Reference ID, and the register supplies the MLBAM ID; Retrosheet rows join through `key_retro`. Unmatched IDs, one-to-many matches and name conflicts are listed in the quality audit and settled by hand, with a note in the cleaning log. No pitcher is matched on name alone without review.

**Career totals.** Career batters faced at a cutoff is the sum of a pitcher's MLB regular-season batters faced in every season before the target season, taken from complete season-by-season history: Lahman through 2025, plus MLB's official 2026 totals until a Lahman release covers 2026. A sample is checked against an independent source. Career totals are never inferred from the shorter window used to estimate strikeout rates.

**One analytical row per pitcher per target season.** The key is (`mlbam_id`, `target_season`). Predictors come only from earlier seasons; the targets are that season's regular-season batters faced, strikeouts and strikeout rate.

- **Traded pitchers:** a season total adds up every team stint. When a source returns both per-team rows and a combined row (a "TOT" or "2 teams" line), the dataset keeps one or the other, never both, and a check confirms that the stints sum to the official season total.
- **Regular season only:** postseason, spring training and exhibition games are excluded from predictors and targets (Savant `game_type = R`; Lahman's `Pitching` table, not `PitchingPost`).
- **Missing is not zero:** a pool pitcher with no MLB regular-season game in the target season gets a verified zero (0 batters faced, 0 strikeouts) only when his ID is matched and the season source is complete. Otherwise the value stays missing with a reason code (`target_status`: `played`, `verified_zero` or `missing`).

**Preseason pool, cutoff and eligibility.** These are defined separately and recorded on every row (`pool_source`, `pool_snapshot_date`, `forecast_cutoff`, `career_bf_at_cutoff`, `eligible_100`).

- **Forecast cutoff:** the last date whose information may be used. The 2027 forecast freezes its inputs on a recorded date after the 2026 season, and each backtest season uses the same point in its own offseason.
- **Pool (who is considered):** for a target season, every pitcher who faced at least one MLB regular-season batter in either of the two previous seasons, plus pitchers on a 40-man roster at the snapshot date if dated roster snapshots can be verified for every backtest season. Unsigned free agents stay in the pool. Rosters compiled after a season list only pitchers who appeared, so they would leak the outcome and are never used. Pitchers outside the pool who pitch in the target season are counted in the coverage table rather than ignored.
- **Eligibility (who gets a forecast):** a pool pitcher is eligible when `career_bf_at_cutoff` is at least 100, computed only from information available at the cutoff, for 2027 and every backtest season alike. There is no minimum number of starts or prior-season innings.
- **No silent drops:** eligible pitchers stay in the evaluation even if they record zero strikeouts or never pitch in the target season. They are also reported as their own group, so injuries and retirements stay visible instead of being averaged away.

**Storage and documentation (all planned).**

- `data/raw/<source>/<retrieval date>/`: untouched snapshots, kept out of Git. `data/raw/MANIFEST.csv` (tracked) lists each file's URL, retrieval date, size and checksum.
- `scripts/`: reproducible download, cleaning and modeling scripts that record source URLs and retrieval dates.
- `data/clean/pitcher_seasons.csv`: the cleaned analytical CSV, tracked in Git and published with attribution if every source's terms allow (the decision is logged).
- `docs/data_dictionary.md` (every column: name, type, unit, source and definition), `docs/quality_audit.md` (rows, columns, types, missingness, duplicates, ID-match rates and other issues) and `docs/cleaning_log.md` (every decision and the reason for it).

### Data Analysis and Visualization Plan — Shirin Alapati

**Main research question.** Does estimating strikeout rate and workload separately forecast season strikeout totals more accurately than using the pitcher's previous-season total?

- **Baseline:** the pitcher's regular-season strikeouts in the previous season. **Documented fallback** when he faced no MLB batters that season (for example, after a season lost to injury): his total from his most recent earlier MLB season, flagged in the data. A sensitivity check uses the literal previous-season total of zero instead.
- **Model:** forecast strikeouts = forecast strikeout rate × forecast batters faced.
  - *Strikeout rate:* strikeouts per batter faced over the previous three seasons, weighted toward recent seasons and shrunk toward the average for the pitcher's preseason role, more strongly when he has faced fewer batters.
  - *Workload:* expected batters faced from previous workloads, preseason role and age, shrunk toward role averages.
  - *Uncertainty:* prediction intervals built from errors in earlier seasons, by role and experience, with their coverage checked on the test seasons.
- **Roles:** starter, reliever, or both, assigned from the previous season only (the share of appearances that were starts). Pitchers who open games for an inning or two are identified by the length of their starts, so they are not treated as conventional starters. The exact rules are chosen on development seasons and logged.
- **Accuracy measure:** the average (mean absolute) error in strikeouts per pitcher for the model and the baseline, by test season, role and experience band, alongside the median absolute error and the average signed error (bias).

**Eligibility is not precision.** The 100-career-batters-faced rule decides who gets a forecast; it does not make the forecast precise. The analysis compares coverage at 50, 100 and 200 career batters faced (how many pool pitchers qualify, and what share of the next season's strikeouts they recorded) and reports forecast error by experience band and by role.

**Descriptive statistics.** Counts, medians, interquartile ranges, means and standard deviations of strikeout rate, batters faced and strikeouts by season, role and experience band, with missingness and coverage tables.

**Inferential test (pre-specified).** For the same eligible pitchers in 2026, the final test season, each pitcher's error difference is d = |baseline − actual| − |model − actual|, so a positive d means the model was closer. The report gives the mean of d in strikeouts per pitcher (the baseline's average error minus the model's) with a bootstrap 95% confidence interval (resampling pitchers) and a two-sided Wilcoxon signed-rank test. The test is paired because both forecasts describe the same pitchers, and rank-based because injuries make the differences heavy-tailed. The report also gives the median difference, the share of pitchers for whom the model was closer and a plain-English interpretation, whichever way the result goes. Earlier test seasons and results by role and experience are reported with the same measures and intervals, not as extra significance tests.

**Chronological backtesting.** Each target season uses only information available at its cutoff. Modeling rules (season weights, shrinkage, the workload model, role rules and the interval method) are chosen on a block of earlier development seasons and then frozen. The test seasons are the most recent completed seasons, ending with 2026. They are never used for tuning, and each one is forecast by refitting the frozen rules on seasons before it. The split between development and test seasons is recorded before any test season is scored, and 2026 is scored last. After testing, the frozen rules are refit on all data through 2026 to forecast 2027. The shortened 2020 season is not used as a target, and how its workloads enter as predictors is decided on development seasons and logged. The target season's actual playing time, final role and strikeout rate are never preseason predictors; the role a pitcher actually played is used only to describe errors afterward.

**Static figures.** At least five, exported as PNG and PDF. Each gets a written design rationale, accessibility review and critique in `docs/figures.md`.

1. **Eligibility and coverage.** *Question:* how many pitchers, and what share of next-season strikeouts, does each threshold (50, 100, 200 career batters faced) cover? *Design:* a step line of coverage against the threshold with the three cutoffs marked, so the trade-off reads as a curve rather than three disconnected bars. *Accessibility:* direct labels at the cutoffs, no color-only cues, alt text. *Could mislead:* counting pitchers and counting strikeouts tell different stories, so both are shown and labeled.
2. **Strikeout rate by role.** *Question:* how do strikeout rates differ for starters, relievers and pitchers who do both? *Design:* box plots over jittered points, one row per role with its sample size, to show spread and not just averages. *Accessibility:* roles named on the axis, palette checked with a color-vision-deficiency simulator. *Could mislead:* rates from few batters faced are noisy, and a small group can look more certain than it is.
3. **Workload versus season strikeouts.** *Question:* how much of a season total comes from workload rather than strikeout rate? *Design:* a scatter of batters faced against strikeouts with labeled lines of equal strikeout rate, which show how rate and workload combine into a total. *Accessibility:* shape as well as color for role, transparency for overlapping points, labeled reference lines. *Could mislead:* the strong relationship is partly mechanical (more batters means more chances) and says little about skill.
4. **Predicted versus actual totals (test seasons).** *Question:* how close were the preseason forecasts? *Design:* a scatter on equal axes with a y = x line, so the distance from the line is the error. *Accessibility:* high-contrast marks, notable misses labeled in text, a table view. *Could mislead:* pitchers who never pitched pile up at zero, and the wide spread of workloads can make the fit look better than it is.
5. **Model versus baseline error by role.** *Question:* where does the model beat the previous-season baseline, and by how much? *Design:* a dot plot of the mean error difference per role with 95% intervals and a zero line. *Accessibility:* intervals and values also printed as text, no color-only cues. *Could mislead:* small groups have wide intervals and a few injured pitchers can dominate an average, so medians and sample sizes are shown too.

**Interpretation, bias and limits.**

- **Workload and role changes:** a reliever moved into the rotation, or a starter moved to the bullpen, changes batters faced more than any rate estimate can capture. The projections view shows how much of each total depends on workload, and the accuracy view shows how many of the largest misses involved a role change.
- **Missed playing time:** injuries, demotions and retirements are expected to cause the largest errors. They stay in the evaluation and are reported as their own group.
- **Rookies excluded by the threshold:** pitchers below 100 career batters faced get no forecast. Figure 1 shows how many strikeouts they account for, and the projections view explains why a pitcher is missing.
- **Survivor bias:** reaching 100 career batters faced already selects pitchers who stayed in the majors, and evaluating only pitchers who pitched in the target season would flatter the model. Fixing the pool at the cutoff avoids the second problem; the first is reported as a limit.
- **Not a ranking of pitching skill:** a projected total mixes skill (strikeout rate) with opportunity (batters faced), team decisions and health, so an elite reliever can project fewer strikeouts than an average starter. The projections table shows rate and workload in separate columns.
- **Ethics:** forecasts are uncertain projections from public data, made for education. They are not betting advice or a judgment of any player's worth.

## Status and milestones

As of 2026-12-02 this repository holds the proposal only. No data has been downloaded, cleaned or analyzed, and no dashboard, figures, forecasts or results exist yet. The milestone checklist is in [PROJECT_PLAN.md](PROJECT_PLAN.md); every milestone after the proposal is planned.

## License and data terms

Original code and documentation in this repository are released under the [MIT License](LICENSE), copyright 2026 Shirin Alapati. Third-party data is not covered by the MIT License and keeps its own terms: MLB and Baseball Savant data under MLBAM's notice, the Lahman database under CC BY-SA 3.0, the Chadwick register under the Open Data Commons Attribution License, and Retrosheet data under Retrosheet's notice. If Retrosheet data is used, this statement will appear with it:

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".
