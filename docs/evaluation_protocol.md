# Evaluation protocol

Written and committed on 2026-12-02 **before any model was fit and before any forecast error was computed.** By then the
dataset had been built and its league totals reconciled (`results/data_audit.json`). No per-pitcher 2026 comparison of
forecast and outcome had been made. Any later change to this protocol is listed at the bottom with its reason.

## Question and target

Does forecasting playing time and strikeout ability separately improve season strikeout totals compared with carrying
forward the previous season?

- **Target:** a pitcher's total MLB regular-season strikeouts in target season *T*. A pitcher who does not appear counts as 0. This is not
  strikeouts per start, and not strikeouts given that he pitched.
- **Workload** = batters faced (BF). **Ability** = strikeouts per batter faced (K rate).
- **Forecast** = expected BF × estimated K rate. The actual BF of the season being forecast is never used as an input.

## Information cutoff, pool and eligibility

- **Information available for target season T:** complete regular-season statistics through season T−1, plus birth dates. Nothing
  from season T is used: no rosters, transactions, spring training or injury news. The 2027 inputs freeze on
  **2026-12-02**. Historical tests use the same information set one offseason earlier. Roster snapshots are not used,
  because equivalent dated 40-man snapshots could not be verified for every evaluation year.
- **Pool(T):** every pitcher who faced at least one MLB regular-season batter in T−1 or T−2. Unsigned players are not removed.
- **Eligible(T):** in the pool, with ≥ 100 career MLB regular-season BF in all seasons before T. Career totals come from Lahman
  (1871–2025), plus the MLB Stats API for 2026, never from the model's three-season lookback. There is no minimum on
  starts or prior-season innings. Coverage is also reported at 50 and 200 BF. 100 is the main rule.
- **Eligible pitchers who do not pitch in T** are kept, at a verified zero (0 BF, 0 K). Their K rate is undefined. An unresolved
  record stays missing and is counted, never set to zero.

## Seasons

| Use | Target seasons |
|---|---|
| Rows built (training history) | 2006–2026, with 2020 never a target |
| Development folds (all model selection) | 2010–2019, 2021, 2022 |
| Earlier held-out folds (scored once, after selection; not used for selection) | 2023, 2024, 2025 |
| Final untouched test | 2026 |
| Forecast | 2027 (frozen method refit on target seasons 2006–2026) |

Each fold *T* is fit only on target seasons before *T*. This is an expanding window, so a pitcher's season T outcome
can be a training label only for later folds.

**Shortened 2020 season.** It is never a target. As a predictor season, two treatments are compared on the development folds where 2020 is
in the history (2021, 2022): (i) raw counts, (ii) counts (BF, games, starts) multiplied by 162/60. Rates are
unaffected either way. The lower development workload MAE wins; if the two are within one standard error, raw counts win.

## Preseason roles

Roles come from the **last active season**: T−1, or T−2 if T−1 had no BF (flagged as the role fallback).

- **Starter share** = BF in starts ÷ all BF, from the MLB starter split.
- **Opener:** ≥ 5 starts averaging ≤ 9 BF per start. This label is used only when split data support it.
- **Starter:** share ≥ 0.80. **Reliever:** ≤ 0.20. **Mixed:** everything in between.

The role actually played in T is used only to describe errors afterwards.

## Forecast variants (evaluated on exactly the same eligible rows)

| | Workload | Rate |
|---|---|---|
| **A** baseline | prior BF | prior K rate (A = prior strikeouts exactly) |
| **B** | updated workload model | prior K rate |
| **C** | prior BF | updated rate model |
| **D** full model | updated workload model | updated rate model |

"Prior" means the last active season. If T−1 had zero BF, every prior component uses T−2, so A still equals prior BF × prior rate.
These rows are flagged, and A is repeated with a literal zero for sensitivity.

## Model candidates

**Rate (K per BF)**
- **R1, shrunk recency-weighted rate:** (Σ w_k K_k + m·μ) / (Σ w_k BF_k + m) over T−1…T−3, with w₁ = 1.
  - w₂ ∈ {0.5, 0.67, 0.8, 1.0} and w₃ ∈ {0, 0.25, 0.5, 0.8}.
  - The prior strength m ∈ {25, 50, 100, 200, 300, 500, 800} is in batters faced.
  - μ is the BF-weighted league K rate in T−1 for pitchers of the same role.
  - An optional age term (one slope fit on training rows) is a separate grid option.
- **R2, ridge regression** on K rate, weighted by actual BF.
  - Features: lagged rates (imputed with μ when that season had 0 BF), log BF lags, role, starter share, age, age², μ.
  - α ∈ {0.1, 1, 10, 100}.

**Workload (BF)**
- **W1, role-specific linear rule:** BF ~ BF lags (OLS per role).
- **W2, ridge regression.**
  - Features: BF, games and starts lags; starter share; seasons since active; zero seasons in the last three; age, age²; role;
    log career BF.
  - α ∈ {0.1, 1, 10, 100}.
- **W3, two stages:** probability of pitching (L2 logistic, C ∈ {0.1, 1, 10}) × expected BF if active (ridge on rows with BF > 0).
- **W4, median (absolute-loss) linear regression** on the W2 features, α ∈ {0, 0.1, 1}. It targets the MAE metric directly.

Features are standardized using training rows only. Missing history is encoded as zeros plus indicators, never as invented values.

## Selection rule (development folds only)

1. **Rate:** the criterion is BF-weighted mean absolute K-rate error over development rows with actual BF > 0. Hyperparameters are tuned per
   candidate, then the candidate is chosen with the one-standard-error rule.
2. **Workload:** the criterion is MAE of BF over all eligible development rows, zeros included. The same procedure applies.
3. **One-standard-error rule:** compute each candidate's MAE in each of the 12 folds and the standard error of its
   per-fold difference from the best candidate. Pick the simplest candidate within one standard error of the best. The order from simplest is
   R1 < R2 and W1 < W2 < W4 < W3.
4. D = selected workload × selected rate. Nothing about 2023–2026 results changes any choice.

## Metrics

- **Primary:** mean absolute error (MAE) of season strikeouts per pitcher, over all eligible rows with a resolved target (zeros
  included).
- **Also:** n, median absolute error, signed bias (mean forecast − actual), workload MAE (BF), and K-rate error on rows with actual
  BF > 0. Rate error is reported two ways: BF-weighted mean absolute error (Σ BF·|error| ÷ Σ BF) and unweighted median.
- **Breakdowns:** by preseason role and by career experience (100–299, 300–999, 1,000–2,999, 3,000+ BF).
- **Coverage at 50/100/200 BF:** pitchers covered and the share of all actual league strikeouts in T recorded by eligible pitchers.

## Inference (2026 only)

- d = |A − actual| − |D − actual| per pitcher. A positive d means the model was closer.
- **Report:**
  - mean d with a pitcher-level bootstrap 95% CI (10,000 resamples, seed 20261202)
  - median d
  - wins, ties and losses
  - two-sided Wilcoxon signed-rank test
- **Wilcoxon handling:** zero differences are dropped (`zero_method="wilcox"`), with `"pratt"` as a sensitivity check. Tied ranks are averaged,
  with the normal approximation and tie correction.
- **What it tests:** whether the differences are symmetric around zero. It is not a test of the mean. If it is degenerate (for example,
  almost all ties), a paired sign test is used instead and the reason given.
- **Sensitivity:** the literal-zero baseline.

## Prediction intervals

- **Construction:** empirical 80% intervals for season strikeouts, [max(0, ŷ + q₁₀), ŷ + q₉₀]. The quantiles are out-of-sample residuals (actual −
  forecast) from all earlier target seasons, grouped by role × forecast bin (0–25, 25–50, 50–100, 100–150, 150+).
- **Sparse groups:** fewer than 100 residuals falls back to the bin alone, then to all residuals.
- **2026:** uses residuals from 2010–2025. Its empirical coverage and mean width are reported without recalibration.
- **2027:** uses residuals from 2010–2026.
- **Caveat:** development residuals come from folds used for selection, so the intervals may be slightly narrow.
- **Naming:** these are prediction intervals for one pitcher's season, not confidence intervals.

## Freezing and reproducibility

- **Before scoring:** 2026 predictions are written to `results/frozen/2026/` with the configuration and a run ID, and committed.
- **Afterwards:** the frozen method is refit through 2026 for the 2027 forecasts.
- **Determinism:** bootstrap seed 20261202, with no other randomness (deterministic solvers). Package versions are pinned in `requirements.txt`.

## Explaining misses

- **Actual BF > 0:** a symmetric decomposition that adds up exactly to the miss.
  - Workload part = (BF − B̂F)·(r + r̂)/2.
  - Rate part = (r − r̂)·(BF + B̂F)/2.
- **BF = 0:** "did not appear". The K rate is undefined and the whole miss is −ŷ. No cause is inferred.

## Presentation cases (rule fixed now)

- Use the 2026 starter and reliever (by preseason role, actual BF > 0) whose absolute error under D is closest to their role's median
  absolute error. Ties go to more actual BF.

## Changes after this commit

1. **2026-12-02, after the 2026 predictions were frozen (commit 7f653b9), before any reporting:**
   `pipeline/backtest.py` and `pipeline/score.py` now read the player key `pid` as text
   (`dtype={"pid": str}`). Without it, pandas read the numeric MLBAM keys as integers, and the
   scoring script's name lookups (which use text keys) reported Justin Steele as outside the pool.
   This changed no prediction, metric or row: the frozen file `results/frozen/2026/predictions_2026.csv`
   is byte-identical to the committed version, and the models never use `pid` as a feature.
