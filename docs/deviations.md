# Deviations from the proposal

This file compares the original proposal ([original_proposal.md](original_proposal.md), commit `560ead3`) with what was
built. It covers data, cleaning, modeling, evaluation and figures. The pre-registered
[evaluation protocol](evaluation_protocol.md) was committed in `c12785c`, before any model was fit. Most modeling choices
were settled there, so each entry says whether it was decided **before fitting** (in the protocol) or **while building**
(after the protocol, with the reason).

Dashboard and presentation deviations are in the last section of this file.

## What did not change

- **Target:** total MLB regular-season strikeouts in the target season. All roles are counted, and a pitcher who does not appear counts as 0.
- **Cutoff:** information through the previous completed season. The 2027 inputs froze on 2026-12-02, and each backtest season uses
  its own equivalent offseason.
- **Pool:** at least one batter faced in either of the two previous seasons, with unsigned pitchers kept.
- **Eligibility:** at least 100 career regular-season batters faced before the target season, from complete records. There is no minimum
  on starts or innings.
- **Verified zeros:** eligible pitchers who do not pitch get 0 batters faced and 0 strikeouts, with the rate undefined. Unresolved records stay
  missing and are counted; none occurred.
- **Baseline:** previous-season strikeouts, with the documented fallback to the most recent earlier season and a literal-zero
  sensitivity check (variant A0).
- **Model structure:** forecast strikeouts = forecast K rate × forecast batters faced. The rate is a recency-weighted average over three seasons,
  shrunk toward the role average more strongly for small samples.
- **Evaluation:** primary metric MAE in strikeouts per pitcher, with median absolute error and bias. Breakdowns by role and experience band
  (100–299, 300–999, 1,000–2,999, 3,000+), and coverage at 50/100/200 career batters faced.
- **Pre-specified 2026 test:** the paired difference d = |baseline − actual| − |model − actual| per pitcher, its mean with a pitcher-level
  bootstrap 95% CI, the median difference, the share of pitchers where the model was closer, and a two-sided Wilcoxon signed-rank test.
- **Chronological backtest:** expanding window, development seasons for every choice, test seasons ending with 2026, the 2026 forecasts
  frozen before scoring, then a refit through 2026 for 2027. 2020 is never a target.
- **Output files:** the cleaned CSV `data/clean/pitcher_seasons.csv`, `docs/data_dictionary.md`, `docs/quality_audit.md`,
  `docs/cleaning_log.md`, and an 80% prediction interval with coverage checked on the test seasons.

## Data sources

| Proposal | Built | Why | When |
|---|---|---|---|
| Baseball Savant Statcast as a cross-check of strikeouts and batters faced, plus optional pitch-level predictors | Not used | Season totals were cross-checked against independent aggregates instead (Lahman vs MLB player rows, team totals, starter + reliever splits, all exact for 2002–2025). Pitch-level data would have needed many requests under MLBAM's non-bulk notice, and the proposal marked it optional. | While building |
| Retrosheet game logs for role rules (openers) and an independent check of totals | Not used | The MLB starter split provides batters faced in starts and the number of starts for 2002–2026, which is all the role and opener rules need. 2026 therefore has a single source (see data_sources.md). | Before fitting (the protocol defines roles from the starter split) |
| 40-man rosters at the snapshot date added to the pool, if dated snapshots could be verified for every season | Not used; activity rule only | Equivalent dated snapshots could not be verified for every evaluation year (protocol). The proposal made this conditional, so it is the documented outcome of that condition. data_sources.md says who the rule misses (2026: 15 returnees, 1.2% of strikeouts). | Before fitting |
| MLB Stats API: official totals including 2026, MLBAM IDs | Used: 100 league-wide requests (season, starter split, reliever split, team tables for 2002–2026) | As planned, at season level only | — |
| Lahman 2025 release; Chadwick register | Used as planned | — | — |

## Cleaning and data structure

| Proposal | Built | Why | When |
|---|---|---|---|
| Key (`mlbam_id`, `target_season`) | Key (`pid`, `target_season`). `pid` is the MLBAM ID as text, or `lahman:<playerID>` when no MLBAM link exists. | Keeps unlinked historical Lahman players in the season table without inventing IDs. Every pool row (2006–2027) has an MLBAM ID, so in the analytical table `pid` always equals `mlbam_id`. | While building |
| Column names `career_bf_at_cutoff`, `eligible_100` | `career_bf_before`, `eligible` (plus `eligible_50`, `eligible_100`, `eligible_200`) | Naming only. The definition is unchanged: career batters faced in every season before T. | While building |
| Unmatched IDs and one-to-many matches settled by hand | Settled by a rule: a shared register ID stays with the Lahman player whose birth year matches. 24 players were left unlinked. | Every affected row is from 1948 or earlier and cannot enter a pool, so hand review would not change any analysis row. Counts are in quality_audit.md §5. | While building |
| A sample of career totals checked against an independent source | Every 2002–2025 pitcher-season was reconciled against the MLB Stats API (exact except two 2008 player-seasons, ±1 each). Seasons before 2002 rest on Lahman alone. | The MLB season tables were fetched from 2002. Earlier seasons matter only for long careers, which are far above the 100-BF threshold. | While building |
| Reproducible scripts in `scripts/` | A Python package in `pipeline/` (`python -m pipeline.<step>`) | Organization only | While building |
| Cleaned CSV published if every source's terms allow, with the decision logged | Published with MLB-copied cells blank. The full table is regenerated locally (`data/private/`, not committed). | MLBAM's notice allows only individual, non-commercial, non-bulk use (data_sources.md, "Redistribution decision") | While building |

## Modeling

| Proposal | Built | Why | When |
|---|---|---|---|
| Roles from the previous season only, using the share of appearances that were starts. Exact rules chosen on development seasons. | Roles from the **last active season** (T−1, else T−2). The share is batters faced in starts. Fixed thresholds: starter ≥ 0.80, reliever ≤ 0.20, opener ≥ 5 starts averaging ≤ 9 batters faced. | The fallback gives pitchers who missed T−1 a role from the same season as their baseline. The batters-faced share weights long and short outings correctly. Thresholds were fixed in advance rather than tuned, which removes one tuning step. | Before fitting |
| Workload from previous workloads, preseason role and age, "shrunk toward role averages" | Four candidates compared under the one-standard-error rule. The selected **W4 is a median (absolute-loss) linear regression**: batters faced, games and starts over three seasons, starter share, time away, zero seasons, age, age², log career BF, role indicators. It has no penalty (α = 0) and no explicit shrinkage toward role averages; role enters as indicator variables. | W4 had the lowest development workload MAE (117.3 BF vs 121.3–125.0 for the others; selection.json), and none of the simpler candidates came within one standard error. | Before fitting (candidates and rule); the choice followed the rule |
| Rate: recency-weighted, shrunk toward the role average | As proposed (R1: w₂ = 0.5, w₃ = 0.25, prior strength m = 100 batters faced, μ = previous season's league rate for the role group), **plus an age slope**. Openers share the "mixed" prior. | The age term was a grid option in the protocol and was selected on development seasons. | Before fitting (option); selected by the rule |
| 2020 workloads: treatment decided on development seasons | Raw counts (not scaled by 162/60) | Scaling cut workload MAE in the 2021 fold (151.0 → 108.8) but not in 2022 (108.2 both). The mean gain of 21.1 fell inside one standard error of 21.1, so the pre-registered tie-break chose raw counts. This was a near tie. | Before fitting (rule); outcome while running |
| Prediction intervals from earlier errors, grouped **by role and experience** | Empirical 80% intervals grouped by **role × forecast size** (0–25, 25–50, 50–100, 100–150, 150+ strikeouts), falling back to pooled roles and then to all residuals when a group has under 100 residuals | Misses grow with the size of the forecast. Grouping by forecast size keeps a reliever's range from being set by starters' misses, and vice versa. Experience is not used for grouping. | Before fitting |
| Two forecasts compared (model vs baseline) | Four variants on the same rows: A (baseline), B (new workload × previous rate), C (previous workload × new rate), D (full model), plus A0 (literal zero) | B and C show which half of the model produces the gain. The primary comparison is still D vs A. | Before fitting |

## Evaluation and inference

| Proposal | Built | Why | When |
|---|---|---|---|
| Wilcoxon signed-rank test, bootstrap CI, median difference, share closer | All of these, plus Pratt zero handling as a sensitivity check, the matched-pairs rank-biserial correlation, a sign test, and wins/ties/losses | The protocol fixed the zero handling and asked for a fallback test if the Wilcoxon test were degenerate. It was not degenerate. | Before fitting |
| Earlier test seasons reported "with the same measures and intervals, not as extra significance tests" | Reported that way in the tables and figures. Note: `results/evaluation.json` also stores a paired comparison for 2023–2025 pooled (`paired_vs_A_pooled`), and it includes Wilcoxon p-values. | Context only. The pre-specified test is the 2026 one; the 2023–2025 p-values should not be cited as a second test. | While building (flagged here) |
| Test seasons: most recent completed seasons ending with 2026 | Development 2010–2019, 2021, 2022. Earlier held-out 2023–2025, scored once after selection. Final test 2026. | As planned, with the split recorded in the protocol before any test season was scored | Before fitting |

## Figures

Five figures were planned; six were made (figures.md). The questions are as planned. The changes are in form:

| Figure | Proposal | Built | Why |
|---|---|---|---|
| 1 Eligibility and coverage | Step line of coverage against the threshold, with 50/100/200 marked; pitchers and strikeouts both shown | Two panels: pool pitchers by target season, split into eligible and under 100 BF; and the share of league strikeouts covered at 50/100/200 by season | Shows how coverage holds up across seasons, not just in one year. Both counts and strikeouts are still shown. |
| 2 Rate by role | Box plots over jittered points | Jittered points with median and middle-half bars, plus a second panel of league K rate by role, 2002–2026 | Adds the rising league environment that motivates shrinking toward the previous season's role average |
| 3 Workload vs strikeouts | Shape and color for role | One neutral color, equal-rate guide lines, and the two presentation cases labeled | Color is reserved for forecast variants across the project, and roles are never color-coded |
| 4 Predicted vs actual | Equal axes, y = x line, notable misses labeled in text, table view | Equal axes and diagonal, baseline and model side by side, the 299 non-pitchers annotated. Individual misses are not labeled. | The per-pitcher table is in the web app. Labeling a few pitchers in a dense scatter was judged less useful than the mean error printed on each panel. |
| 5 Error by role | Dot plot of the mean error difference with 95% intervals and a zero line; medians and sample sizes shown | Dumbbell of both MAEs per group, with the mean improvement and its 95% interval printed. Sample sizes on the axis. A second panel by experience. | Shows both errors and the gap on one scale. Medians are in `results/tables/by_role_2026.csv`, not in the figure. |
| 6 (added) | — | MAE of variants A–D by period | Answers which half of the model produces the gain (it is workload) |

## Changes after the protocol was committed

1. **2026-12-02, `pid` read as text** (`dtype={"pid": str}` in `backtest.py` and `score.py`). This was added after the 2026 forecasts were
   frozen (`7f653b9`) and fixed name lookups in the scoring report. No prediction, metric or row changed. The committed frozen file still
   hashes to its run ID `02a2a13748d5`, and a fresh refit reproduces it exactly (tests). It is recorded in the protocol's "Changes after this
   commit" section.

## Dashboard and presentation

Checked against the finished app (<https://mlb-strikeout-forecast-lab.vercel.app/>) on 2026-12-02.

| Proposal | Built | Note |
|---|---|---|
| View 1 shows where the model missed most, by role and experience, plus a list of its largest misses | Built: charts by role and by experience, and a "Where did the model miss most?" panel that lists the 15 largest misses and summarizes the 50 largest | The panel also splits the 2026 result by whether the pitcher pitched. That split uses the outcome, so it is labelled as an explanation, not a forecasting rule. |
| The accuracy view shows how many of the largest misses involved a role change | Built: 12 of the 50 largest misses involved a role change, 7 were pitchers who did not pitch (computed in `pipeline/export_web.py` and checked against the app by a unit test) | A role change means the 2026 role, from the same rule, differs from the preseason role. |
| Only test seasons appear in View 1 | Mostly: the headline, charts and table are 2026 only. The variant comparison also shows the 2023–2025 held-out seasons and the development seasons | Development numbers are labelled "used to choose settings (optimistic)". |
| Actual totals labelled as verified results with season and source; forecasts labelled differently | Built: "Verified 2026 result … MLB Stats API" on each pitcher page; the 2027 view says "Projected" in every column and carries a cutoff banner ("these are forecasts, not results") | — |
| Searching for an ineligible pitcher explains why | Built: below the 100-batters-faced threshold, outside the pool (with the last season pitched), or not found | Covered by unit and browser tests. |
| Keyboard use and contrast checked | Every control is a native button, link, select or input with a visible focus; presentation keys are tested in the browser tests. Text uses ink colours that meet WCAG AA; three of the four variant colours are below 3:1 on white, so every coloured mark also has a text label or a table | — |
| Presentation mode: six screens, large type, arrow keys | Built as planned, with a progress bar, direct links that survive a refresh, speaker notes (N), full screen (F), exit (Esc), a printable notes page and a slide PDF | — |
| Peer usability sessions, recorded only if they happen | Not run yet. The script, tasks and form are in `docs/usability/`; the revision log says "pending" | — |
