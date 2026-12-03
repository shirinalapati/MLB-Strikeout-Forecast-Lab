<div class="titleblock">
<h1>Forecasting 2027 MLB Pitcher Strikeouts</h1>
<p class="byline">Shirin Alapati · CS 133 Introduction to Data Visualization, San José State University · 2026-12-02</p>
<p class="links">Live app: <a href="https://mlb-strikeout-forecast-lab.vercel.app/">mlb-strikeout-forecast-lab.vercel.app/</a> · Code and data pipeline: <a href="https://github.com/shirinalapati/MLB-Strikeout-Forecast-Lab">github.com/shirinalapati/MLB-Strikeout-Forecast-Lab</a> · Forecast cutoff: 2026-12-02</p>
</div>

## Executive summary

**Question.** Does forecasting a pitcher's playing time (batters faced, BF) and strikeout ability (strikeouts per batter faced,
K rate) separately predict his season strikeout total better than simply repeating last season's total?

**Answer.** Yes, by a modest margin that held up on unseen seasons. The method was frozen before the 2026 season was scored. On that untouched season
(n = 875 eligible pitchers: 576 pitched and 299 did not), the model's mean absolute error was **25.2 strikeouts**, against
**30.8** for the baseline. That is an average improvement of **5.6 strikeouts per pitcher** (95% bootstrap interval 4.3 to 7.0).
The model was closer for 571 pitchers and the baseline for 296, with 8 ties. The gain comes from forecasting
workload: a version that forecasts batters faced but keeps last season's K rate (variant B, error 24.9) did as well as the full model,
or slightly better. Most of it comes from the 299 pitchers who did not pitch in 2026: repeating last season missed them by
26.9 strikeouts on average, the model's lower workload forecasts by 12.4. For the
576 who pitched, the model was only 1.0 strikeouts closer (95% interval
-0.5 to 2.5), which is not clearly better.

**Recommendation.** For season strikeout totals, use a workload forecast rather than last season's total, and show every
forecast with its range: the empirical 80% ranges covered 80.5% of 2026 outcomes. The 2027 forecasts for 867 eligible
pitchers use the frozen method and are published in the app and as a CSV.

## 1. Data preparation

**Sources and terms.** Three public sources are combined on stable player IDs. Their terms were checked before download, and
all 121 raw files are listed in `data/raw/MANIFEST.csv` with URL, retrieval date, version and SHA-256 checksum.

- *Lahman Baseball Database*, CC BY-SA 3.0: Version 2025 (seasons 1871-2025), released January 2, 2026. Season pitching totals (trade stints summed once per pitcher-season),
  career batters faced, names and birth dates.
- *MLB Stats API* (MLB Advanced Media). 100 complete league tables, fetched one second apart, of regular-season pitching:
  season totals, starter and reliever splits, and team totals for 2002–2026. The API supplies 2026, which no Lahman release contains
  yet, and the starter/reliever splits used for roles. The MLBAM notice allows only individual, non-commercial, non-bulk use.
  The public dataset (`data/clean/pitcher_seasons.csv`) therefore blanks values copied from the API, and the full table is rebuilt
  locally by the pipeline. The published evaluation shows only the two 2026 values needed to check each forecast (strikeouts and
  batters faced), with attribution.
- *Chadwick Baseball Bureau register* (ODC-By 1.0, pinned commit). It links Lahman's Baseball-Reference and Retrosheet IDs to
  MLB IDs, and provides birth dates for players newer than the Lahman release.

**Who is forecast.** The *pool* for season T is every pitcher who faced at least one MLB batter in the previous 2 seasons.
Unsigned players are not removed. A pitcher is *eligible* with at least 100 career batters faced before T, counted from the
complete records rather than the model's three-season window. There is no minimum on starts or innings, so relievers, openers
and swingmen are all included. Dated 40-man roster snapshots could not be verified for every evaluation year, so rosters are
not used. The activity rule misses debuts and pitchers returning after two or more seasons away. For 2026 the pool held 1,113
pitchers, of whom 875 were eligible. For 2027 the pool holds 1,130, of whom 867 are eligible. In 2026, eligible pitchers threw
84.7% of all league strikeouts and the whole pool threw 89.8%. A 50-BF rule would have covered 88.2%, a 200-BF rule 76.6%.

**Cleaning decisions.** Only regular-season games are used. Innings are never treated as decimals: workload is batters faced,
with outs recorded where needed. An eligible pitcher who did not appear gets a *verified zero* (0 BF and 0 K, confirmed against a
complete league table), and his K rate is left undefined. In 2026 there were 299 such pitchers and 0 unresolved
records. Roles come only from past appearances, in the last active season: T−1, or T−2 if T−1 had no batters faced, which was the
fallback for 173 pitchers in 2026. A *starter* has a starter share of at least 0.80 of batters faced, and a *reliever* at
most 0.20. An *opener* has at least 5 starts averaging 9 or fewer batters per start. Everyone else is
*mixed*. The shortened 2020 season is never a target.

**Audit.** The modelling table has 19,749 pitcher × target-season rows and 66 columns, with 0 duplicate keys. It is built
from a season table of 53,821 pitcher-seasons (52,953 from Lahman, 868 from the MLB Stats API). All 4,154 Lahman pitchers
active since 2002 are linked to MLB IDs (0 unlinked). 19 register IDs are each shared by two historical Lahman players,
and a birth-year rule leaves 24 of those players unlinked rather than merged. Lahman and the MLB Stats API agree exactly
on every pitcher-season from 2002 to 2025, except 2008, where 2 pitcher-seasons differ by 2 strikeouts and 2
batters faced in total. Full counts, types and missingness are in `docs/quality_audit.md`, and the cleaning steps in
`docs/cleaning_log.md`.

**Single-source limitation.** 2026 comes only from the MLB Stats API. Its player totals equal its team totals and its
starter-plus-reliever splits (40,700 strikeouts, 183,849 batters faced), but no independent second source exists yet for 2026
player rows.

## 2. Exploratory analysis

Table 1 describes the 2026 outcomes of the 875 eligible pitchers by preseason role. It includes the pitchers
who did not pitch (0 strikeouts), which pulls the medians below the means. K rate is shown per 100 batters faced (%), only for
pitchers who faced at least one batter.

<p class="tcap"><b>Table 1.</b> 2026 outcomes of eligible pitchers by preseason role (K = strikeouts, BF = batters faced, IQR = middle half).</p>

| Preseason role | n | K mean | K median | K SD | K max | BF mean | BF median | n with BF > 0 | K rate median | K rate IQR |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| starter | 258 | 73.1 | 67.5 | 66.5 | 252 | 336 | 325 | 201 | 20.3 | 17.1–24.7 |
| reliever | 541 | 23.2 | 7.0 | 30.2 | 211 | 101 | 43 | 323 | 21.5 | 17.4–26.0 |
| mixed | 72 | 40.2 | 17.0 | 49.9 | 185 | 180 | 81 | 49 | 21.6 | 17.1–24.9 |
| opener | 4 | 33.0 | 29.5 | 36.6 | 73 | 148 | 146 | 3 | 18.3 | 15.4–23.1 |
| all | 875 | 39.4 | 17.0 | 50.7 | 252 | 177 | 93 | 576 | 21.2 | 17.1–25.6 |

Across the seasons since 2002, three patterns shape the forecasting problem:

- The league K rate rose from 16.8% in 2002 to 22.1% in 2026 (Figure 2b).
- The number of pitchers who appeared grew from 609 to 868.
- Workload was spread thinner. The average starter faced 544 batters in 2002 and 467 in 2026; the average reliever faced
  162 and 117.

With so many more short stints, playing time became harder to predict. Figure 3 shows why that matters: strikeouts are batters
faced multiplied by K rate, and batters faced varies far more between pitchers than K rate does.

<figure class="fig"><img src="../../figures/fig1_eligibility_coverage.png" alt="Two panels. Left: stacked bars of pool pitchers per target season from 2006 to 2027, split into eligible (dark blue) and under 100 career batters faced (light blue); about 909 pitchers per season, 867 eligible for 2027. Right: lines showing the share of league strikeouts thrown by pitchers eligible under thresholds of 50, 100 and 200 batters faced, steady between about 75% and 90% from 2006 to 2026; the 100 rule line ends at 84.7%."><figcaption><b>Figure 1. Who gets a forecast?</b> For 2027, 867 of 1130 pool pitchers are eligible. In 2026, the 875 eligible pitchers threw 84.7% of all 40,700 strikeouts; the whole pool threw 89.8%. A 50-BF rule would have covered 88.2%, a 200-BF rule 76.6%.</figcaption></figure>

<figure class="fig"><img src="../../figures/fig2_rate_by_role.png" alt="Left: dot strip plot of 2026 strikeout rates for pitchers with at least 50 batters faced, one row per role, with the median and middle half marked; relievers have the highest median at 22.5%, starters 21.4%. Right: two lines of league strikeout rate by season for relievers and starters from 2002 to 2026, both rising, relievers above starters."><figcaption><b>Figure 2. How often do different kinds of pitchers strike batters out?</b> In 2026, the median reliever (n = 366) struck out 22.5% of batters faced (middle half 18.5–26.5%), the median starter (n = 187) 21.4% (17.9–25.2%). League rates rose from 16.1% (starters) and 18.9% (relievers) in 2002 to 22.2% and 22.8% in 2026. This is why the rate model shrinks toward a role-specific league average from the previous season.</figcaption></figure>

<figure class="fig"><img src="../../figures/fig3_workload_vs_k.png" alt="Scatter plot of 868 pitchers: batters faced in 2026 on the horizontal axis and strikeouts on the vertical axis, with dashed lines from the origin for constant strikeout rates of 10, 20, 30 and 40 percent. Points fan out mostly along the horizontal axis. Two labelled points mark the presentation cases: Stephen Kolek (starter) and Casey Legumina (reliever)."><figcaption><b>Figure 3. Strikeouts = chances × how often</b> Across the 868 pitchers who appeared in 2026, the middle half faced between 47 and 289 batters (a 6.2-fold range), while the middle half of K rates among pitchers with 50+ batters faced ran from 17.9% to 25.8% (a 1.4-fold range). The correlation between batters faced and strikeouts was 0.95. Forecasting workload well matters more for the season total than fine-tuning the rate.</figcaption></figure>

## 3. Visualization story

The story follows one multiplication that a non-fan can hold onto: **strikeouts = how many chances × how often**. "How many
chances" is batters faced (workload) and "how often" is the strikeout rate.

Figures 1–3 set up the problem: who is forecast, how rates differ by role, and how much more chances vary than rates. Figure 4
is the test, the frozen 2026 forecasts against what happened. Figures 5–6 break the result down: where the model helps, and which
half of it (workload or rate) does the work. Every chart title is a question, and each subtitle states the finding with numbers
computed from the results files, as are all numbers in this report.

**Design choices.** Direct labels are used instead of legends wherever possible, and bars have zero baselines. Predicted against
actual is drawn on equal axes with a diagonal. Paired errors use dot-and-line ("dumbbell") charts, so both errors and the gap sit
on one scale. Small groups (the four openers) are faded and labelled rather than dropped. Uncertainty is always printed with its
kind named: a 95% bootstrap interval for an average difference, an 80% prediction range for one pitcher's season.

**Colour rule.** Colour identifies only a forecast variant: the full model D is blue, the baseline A orange, variant B aqua and
variant C yellow. These are the first four slots of a validated categorical palette, checked with a colour-vision-deficiency
validator. Roles are never colour-coded; they are shown by position and text.

**Accessibility.** Three of the colours are below 3:1 contrast on white, so every coloured mark also has a text label or a table
equivalent. Every figure has alt text (`docs/figures.md`). In the app, every chart has direct value labels or sits beside a sortable table with the same numbers;
the controls work from the keyboard, and text stays readable on a projector and a phone.

## 4. Dashboard

The dashboard is a static React/TypeScript site. Its versioned JSON files are written by the same pipeline that produced this
report's tables, so there are no API calls, keys or logins, and the site, report and slides cannot disagree. It is deployed at <https://mlb-strikeout-forecast-lab.vercel.app/>. The same build
runs offline with `npm run build && npm run demo` in `web/`.

- **Overview** (`#/`): the question, the one-sentence answer, and links to the views and the presentation.
- **View 1: 2026 accuracy** (`#/accuracy`). Headline tiles give the model's and the baseline's mean absolute error, their
  difference with its 95% interval, and n, with the held-out test kept apart from the earlier held-out and development figures.
  Linked filters for role, experience, whether the pitcher pitched, and name update a filtered error summary, the two
  predicted-versus-actual charts and a sortable, accessible table together; the charts by role and by experience always show all
  pitchers. A "Where did the model miss most?" panel splits the result by whether the pitcher pitched in 2026 and lists the largest
  misses with each pitcher's preseason and 2026 role: of the 50 largest, 12
  involved a role change and 7 were pitchers who did not pitch. A comparison of variants A–D
  by period follows. Selecting a pitcher opens a drill-down with his preseason inputs, the frozen forecast, the baseline, the
  actual result, and the miss split into workload and rate parts.
- **View 2: 2027 forecasts** (`#/forecasts`). A searchable, sortable, role-filterable list of all 867 eligible pitchers, with
  projected strikeouts, batters faced, K rate, the 80% range and the forecast cutoff. Searching for a name with no forecast
  explains why: under the batters-faced threshold, outside the pool, or not found. The table downloads as CSV. Each pitcher page
  explains the forecast with his recent history, and a clearly labelled hypothetical workload control leaves the issued forecast
  visible.
- **Methods** (`#/methods`): definitions, sources and terms, cutoff, limitations, downloads, this report and the source code.
- **Presentation mode** (`#/present/1`–`6`). Six projector screens: question, data and eligibility, rate/workload model and
  baseline, held-out 2026 results, 2027 forecasts, and limitations with a recommendation. Arrow keys and buttons move between
  screens, with a progress bar and an exit. Every screen has a direct link that survives a refresh, N toggles the speaker
  notes and F toggles full screen. No audience interaction is required. Printable speaker notes (`#/notes`) and a PDF of the six
  slides are the offline fallback.

**What the interaction adds.** The static figures answer fixed questions about groups. The app answers a reader's own question
about one pitcher: search any eligible name (or learn why a name has no forecast), see how his forecast is built from workload and
rate, and compare his frozen 2026 forecast with the verified result. The filters recompute the errors for any role, experience band
or outcome group, the largest-misses list links each miss to its breakdown, and the hypothetical control shows how a total moves
with workload while the issued forecast stays fixed.

<div class="shots"><figure class="shot"><img src="img/accuracy.png" alt="Screenshot: View 1, 2026 accuracy: headline errors, filters, predicted-vs-actual chart and table."><figcaption>View 1, 2026 accuracy: headline errors, filters, predicted-vs-actual chart and table.</figcaption></figure><figure class="shot"><img src="img/forecasts.png" alt="Screenshot: View 2, 2027 forecasts: search, role filter and the sortable forecast list with 80% ranges."><figcaption>View 2, 2027 forecasts: search, role filter and the sortable forecast list with 80% ranges.</figcaption></figure><figure class="shot"><img src="img/pitcher.png" alt="Screenshot: Pitcher page: forecast, history trend and the labelled hypothetical workload control."><figcaption>Pitcher page: forecast, history trend and the labelled hypothetical workload control.</figcaption></figure><figure class="shot"><img src="img/present.png" alt="Screenshot: Presentation mode: one of six screens, with progress and controls."><figcaption>Presentation mode: one of six screens, with progress and controls.</figcaption></figure></div>

## 5. Evaluation

**Protocol.** The question, target, eligibility rule, folds, candidate models, selection rule, metrics, tests and
presentation-case rule were written down and committed before any model was fit (`docs/evaluation_protocol.md`).

Each target season T is forecast by a model fit only on earlier target seasons (an expanding window). The development folds
(2010–2019, 2021, 2022) were the only ones used to choose settings, and the earlier held-out seasons
(2023–2025) were scored once afterwards. The 2026 forecasts were frozen before any 2026 comparison: run 02a2a13748d5, from code
commit 36af771, committed in 7f653b9. The one-standard-error rule picked the simplest adequate models:

- *Rate:* a recency-weighted K rate over the last three seasons (weights 1, 0.50, 0.25), shrunk toward the previous season's
  league rate for the pitcher's role with a prior worth 100 batters faced, plus an age adjustment.
- *Workload:* a median (absolute-loss) linear regression on the last three seasons' batters faced, games and starts, role,
  starter share, age, career length and recent missed seasons. 2020 counts are used raw (raw counts).

All errors are in strikeouts per pitcher over every eligible pitcher, with a pitcher who did not appear counted at 0.

<p class="tcap"><b>Table 2.</b> Mean absolute error (MAE, strikeouts) of the five forecast variants by period. Development numbers
come from the seasons used to choose settings, so they are optimistic. Bias = mean forecast − actual.</p>

| Variant | Development MAE (n = 8,787) | 2023–25 MAE (n = 2,625) | 2026 MAE (n = 875) | 2026 median AE | 2026 bias | 2026 RMSE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **A: previous-season strikeouts (baseline)** | 29.5 | 30.8 | 30.8 | 22.0 | +11.6 | 42.9 |
| A0: baseline, literal zero after a missed season | 26.2 | 27.0 | 27.2 | 18.0 | +6.0 | 41.1 |
| B: forecast workload × previous rate | 25.0 | 24.9 | 24.9 | 15.2 | -3.3 | 38.7 |
| C: previous workload × forecast rate | 29.9 | 31.2 | 31.2 | 23.1 | +11.8 | 43.1 |
| **D: full model (forecast workload × forecast rate)** | 25.3 | 25.1 | 25.2 | 15.6 | -3.4 | 39.0 |

In every period, the variants that use the forecast workload (B, D) beat the two that use last season's workload (A, C).
The earlier held-out seasons agree with 2026, baseline → model: 2023: 29.8 → 24.3; 2024: 31.1 → 25.5; 2025: 31.6 → 25.5.

<p class="tcap"><b>Table 3.</b> Paired comparison on 2026. The improvement for each pitcher is |A − actual| − |D − actual|, and
positive means the model was closer. The interval is a pitcher-level bootstrap (10,000 resamples, seed 20261202).</p>

| Comparison (2026, n = 875) | Mean improvement, K [95% CI] | Median | Model closer / ties / baseline closer | Wilcoxon z | Wilcoxon p |
| --- | ---: | ---: | ---: | ---: | ---: |
| D vs A (primary) | 5.6 [4.3, 7.0] | 4.6 | 571 / 8 / 296 | -9.1 | 8.6 × 10<sup>−20</sup> |
| D vs A0 (literal-zero sensitivity) | 2.0 [1.2, 2.9] | 0.7 | 461 / 79 / 335 | -5.3 | 1.1 × 10<sup>−7</sup> |

The Wilcoxon signed-rank test (zero differences dropped; the Pratt variant gives p = 7.0 × 10<sup>−20</sup>;
rank-biserial correlation 0.36) asks whether the paired differences are distributed
symmetrically around zero. **It is not a test of the mean.** The mean improvement and its bootstrap interval answer the "how many
strikeouts" question. The literal-zero baseline gives an advantage to the 173 pitchers who
missed the previous season. Against it the gain shrinks but stays positive.

<p class="tcap"><b>Table 4.</b> 2026 errors by preseason role, by career batters faced before 2026, and (*) by what happened in
2026. The last two rows use information that was not available when the forecasts were made: they explain the result, they are
not a forecasting rule.</p>

| 2026 group | n | Baseline MAE | Model MAE | Improvement, K [95% CI] | Workload MAE, BF (previous → model) |
| --- | ---: | ---: | ---: | ---: | ---: |
| starter | 258 | 49.3 | 42.4 | +6.9 [+3.5, +10.4] | 216 → 188 |
| reliever | 541 | 21.9 | 16.4 | +5.5 [+4.2, +6.8] | 93 → 69 |
| mixed | 72 | 31.6 | 29.9 | +1.7 [-2.5, +5.9] | 150 → 134 |
| opener (too few to judge) | 4 | 27.5 | 13.7 | +13.8 [-2.4, +33.5] | 122 → 62 |
| career 100–299 BF | 176 | 25.6 | 25.4 | +0.2 [-1.3, +1.7] | 110 → 105 |
| career 300–999 BF | 327 | 28.2 | 22.4 | +5.7 [+3.6, +7.9] | 124 → 98 |
| career 1,000–2,999 BF | 256 | 32.3 | 25.5 | +6.8 [+4.4, +9.4] | 136 → 109 |
| career 3,000+ BF | 116 | 42.5 | 31.7 | +10.8 [+5.9, +15.8] | 195 → 148 |
| pitched in 2026* | 576 | 32.8 | 31.8 | +1.0 [-0.5, +2.5] | 135 → 136 |
| did not pitch in 2026* | 299 | 26.9 | 12.4 | +14.5 [+12.2, +17.0] | 133 → 58 |

**Where the gain comes from.** The outcome rows show that most of the improvement comes from the
299 eligible pitchers who did not pitch in 2026. Repeating
last season predicted their usual totals, while the model's workload forecasts expected less playing time for pitchers with
recent absences, few appearances or advancing age. For the 576
pitchers who did pitch, the improvement was +1.0
strikeouts with an interval that includes zero. The model is better at expecting less playing time than at predicting how many
strikeouts an active pitcher will record.

**The largest misses.** Of the 50 largest model misses in 2026 (each at least
80.9 strikeouts), 12 involved a role change between the preseason role
and the 2026 role, 7 were pitchers who did not pitch, and 31 kept
their role. Among all 576 pitchers who pitched, 131
changed role, so role changes are only somewhat more common among the largest misses. In 48
of the 50, the workload part of the miss was larger than the rate part.
35 were under-forecasts, 24 of them for pitchers with
fewer than 1,000 career batters faced whose workload jumped; 15 were over-forecasts,
13 of them for established pitchers (1,000+ career batters faced) who pitched far less
than expected or not at all.

<p class="tcap"><b>Table 5.</b> Calibration of the 80% prediction ranges (not recalibrated) and the two halves of the forecast.
K-rate error is the BF-weighted mean absolute error (Σ actual BF·|error| ÷ Σ actual BF) on pitchers with actual BF > 0,
in strikeouts per 100 batters faced.</p>

| Period | n | 80% range coverage | Below / above | Mean width, K | Workload MAE, BF (previous → model) | K-rate error, points (previous → model) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2026 test | 875 | 80.5% | 10.7% / 8.8% | 79.9 | 134.3 → 109.3 | 3.9 → 3.2 |
| 2023–2025 held-out | 2,625 | 78.9% | 11.4% / 9.6% | 79.1 | 135.3 → 108.6 | 3.6 → 3.0 |

The model's K rate is closer than last season's rate, and its workload is much closer. Yet replacing only the rate (C) does not
improve the season totals: the workload half carries the gain.

<figure class="fig"><img src="../../figures/fig4_pred_vs_actual_2026.png" alt="Two scatter plots side by side with identical axes from 0 to 268. Each point is one of 875 pitchers; the horizontal axis is the forecast and the vertical axis the actual 2026 strikeouts, with a dashed diagonal for a perfect forecast. Left, orange: the baseline, with many points far right of the diagonal and a row of 299 pitchers at actual zero. Right, blue: the model, with points closer to the diagonal."><figcaption><b>Figure 4. How close were the frozen 2026 forecasts?</b> On 875 eligible pitchers (576 pitched, 299 did not), the baseline's mean absolute error was 30.8 strikeouts with a bias of +11.6 (it overshoots), and the model's was 25.2 with a bias of -3.4. Large misses remain in both panels, mostly pitchers whose workload changed sharply.</figcaption></figure>

<figure class="fig"><img src="../../figures/fig5_error_by_role.png" alt="Two dot-and-line charts. Each row is a group of pitchers, with an orange dot for the baseline&#x27;s mean absolute error and a blue dot for the model&#x27;s, joined by a grey line, and the average improvement with its 95% interval printed at the right. Left: by role; the model&#x27;s dot is left of the baseline&#x27;s for starters and relievers. Right: by career experience; the gap grows with experience and nearly vanishes for 100 to 299 batters faced."><figcaption><b>Figure 5. Where does the model help?</b> The model was closer on average for relievers (n = 541: 21.9 → 16.4 K, improvement 5.5 [4.2, 6.8]) and starters (n = 258: 49.3 → 42.4, 6.9 [3.5, 10.4]). For pitchers with 100–299 career batters faced (n = 176) the difference was +0.2 [-1.3, +1.7]: no evidence of a gain. Mixed-role pitchers and the four openers are too uncertain to call.</figcaption></figure>

<figure class="fig"><img src="../../figures/fig6_variants.png" alt="Grouped bar chart of mean absolute error in strikeouts for four forecast variants (A orange, B aqua, C yellow, D blue) in three periods: development, earlier held-out 2023 to 2025, and the 2026 test. In each period A and C are tallest at about 30 and B and D are lower at about 25; each bar is labelled with its value."><figcaption><b>Figure 6. Which half of the model does the work?</b> In every period, replacing last season's workload with the forecast workload (B) captures all of the improvement over the baseline; replacing only the rate (C) is no better than the baseline. In 2026, B (24.9) was slightly better than the full model D (25.2), as it was in 2023–2025, so the shrunk rate added nothing measurable to the season total even though it predicts the rate itself better.</figcaption></figure>

**Two typical cases.** These were chosen by the pre-registered rule: the 2026 starter and reliever whose model error is closest to
their role's median.

- **Stephen Kolek** (starter; his absolute error, 35.8 K, is closest to the starter median). Baseline 77 K. Forecast 396 BF × 17.6% = 69.8 K. Actual 34 K from 224 BF (15.2%). Miss -35.8 K = workload part -28.3 + rate part -7.5.
- **Casey Legumina** (reliever; his absolute error, 18.1 K, is closest to the reliever median). Baseline 55 K. Forecast 157 BF × 23.4% = 36.9 K. Actual 55 K from 305 BF (18.0%). Miss +18.1 K = workload part +30.6 + rate part -12.5.

## 6. Bias, ethics and limitations

**Who is excluded.** For 2027, 263 pool pitchers are under the 100-batter threshold. Another 988 pitchers with enough
career batters faced last pitched between 2016 and 2024. They are outside the pool because they faced no MLB batter in 2025 or 2026,
and the app explains this when someone searches for them. Debuts get no forecast at all.
Those groups are disproportionately young or fringe pitchers, so the forecasts say nothing about them.

**What the model cannot see.** It uses statistics only: no injuries, contracts, rosters, trades, prospect reports or spring news.

A pitcher who faced no MLB batter in the previous season gets a forecast near zero, because in 2010-2026,
79% of the 2,313 such cases did not pitch the next season either
(67% even among the 264 who had faced 300 or more batters
two seasons earlier). For a pitcher returning from a known injury that median is unfair, and the upper end of his range is the
more useful number. No miss is attributed to injury, and a verified zero is reported as "did not appear" without inferring a
cause. The forecasts describe statistical expectations, not judgments of players, and should not be used for decisions about
real people.

**Data terms.** Lahman (CC BY-SA 3.0) and Chadwick (ODC-By) data may be redistributed with attribution. The MLB Stats API data are
used under the MLBAM notice for individual, non-commercial, non-bulk use, so the full 2026 table is regenerated locally rather than
redistributed.

**Optimism and uncertainty.** Development-period numbers come from the seasons used to choose settings, so they are optimistic;
only the 2023–2025 and 2026 numbers are out of sample. For pitchers who did pitch in 2026, the model was not clearly better than the
baseline (Table 4), so the gain depends on how many eligible pitchers do not return. The intervals use some development residuals, so they may be slightly
narrow. One season is one draw: the 2026 test describes this method on this season, not a guarantee for 2027. And 2026 rests on a
single source.

## 7. Findings

1. **The model beats the baseline on unseen data.** In 2026 the mean absolute error fell from 30.8 to
   25.2 strikeouts, an average improvement of 5.6
   strikeouts (95% CI 4.3–7.0;
   n = 875). The earlier held-out seasons agree (30.8 →
   25.1, n = 2,625).
2. **Most of the gain comes from pitchers who did not pitch.** For the 299
   eligible pitchers who did not appear in 2026, the error fell from 26.9
   to 12.4. For the
   576 who pitched, the improvement of
   1.0 strikeouts (95% CI
   -0.5 to
   2.5) is not distinguishable from zero.
3. **Workload is the lever.** Forecast workload with last season's rate (B: 24.9) matched the full
   model, while forecast rate with last season's workload (C: 31.2) did not beat the baseline.
4. **The baseline overshoots.** Its average bias was +11.6 strikeouts, against
   -3.4 for the model. Eligible pitchers' playing time falls on average from one season to the
   next (counting those who do not return): last season's batters faced overshot 2026 by
   53.8 batters on average.
5. **Gains depend on experience.** They are clear for relievers (+5.5 K) and
   starters (+6.9 K). For pitchers with 100–299 career batters faced the
   improvement was +0.2 K, with an interval spanning zero.
6. **The ranges are honest but wide.** The 80% ranges covered
   80.5% of 2026 outcomes, with a mean width of
   79.9 strikeouts.

## 8. Recommendation

- **Use the forecast workload.** For a season strikeout total, forecast batters faced instead of carrying last season forward.
  That choice produced the whole improvement, mostly by expecting less playing time from pitchers who then did not pitch.
- **Simplify if needed.** Variant B (forecast workload × last season's K rate) matched or slightly beat the full model in every
  period: 24.9 against 25.2 in 2026, 24.9 against
  25.1 in 2023–2025, and 25.0 against
  25.3 in development. The 2027 forecasts keep the pre-registered full model D. Its shrunk K rate is the better estimate of the rate itself, but it
  added nothing measurable to the season totals.
- **Report ranges, not points.** Present each forecast as its range, and add roster and injury news by hand where it exists,
  especially for pitchers who missed the previous season.

## 9. What was learned

- **Decide the evaluation first.** Writing the protocol before fitting turned "which model looks best" into a single pre-registered
  comparison, and it meant the uncomfortable result (B ≈ D) was reported rather than tuned away.
- **Count the zeros.** Pitchers who did not appear are part of the target. Leaving them out would have flattered every method
  and hidden the baseline's main weakness.
- **Decompose before modelling.** Splitting strikeouts into chances × rate showed where the error lives, and the variant
  comparison then confirmed it.
- **Make reproducibility checkable.** Stable IDs, a raw-data manifest with checksums, a reconciliation against an independent
  source, and a report whose numbers are read from the results files (and tested) made the work checkable end to end.
- **One small bug, recorded.** A key read as a number instead of text produced a wrong lookup. It was caught by a named-pitcher
  check and logged in the protocol, with no effect on any prediction.

## References and data attribution

Lahman Baseball Database, Version 2025, Society for American Baseball Research, CC BY-SA 3.0 (<https://sabr.org/lahman-database/>).
MLB Stats API, MLB Advanced Media, used under the MLBAM notice permitting individual, non-commercial, non-bulk use
(<https://statsapi.mlb.com>). Chadwick Baseball Bureau register, ODC-By 1.0 (<https://github.com/chadwickbureau/register>).
Code: MIT License, <https://github.com/shirinalapati/MLB-Strikeout-Forecast-Lab>. Also in the repository: the raw-data manifest (`data/raw/MANIFEST.csv`), the protocol
(`docs/evaluation_protocol.md`), the figure notes (`docs/figures.md`) and the deviations from the proposal (`docs/deviations.md`).
