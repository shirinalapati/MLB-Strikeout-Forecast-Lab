# Project plan and milestone checklist

**Forecasting 2027 MLB Pitcher Strikeouts** · Shirin Alapati (sole author) · CS 133 — Introduction to Data Visualization, San José State University

Key: [x] done and in this repository · [ ] not done yet. Last updated 2026-12-02.

Live app: <https://mlb-strikeout-forecast-lab.vercel.app/> · Report: <https://mlb-strikeout-forecast-lab.vercel.app/report.pdf>

## Proposal

- [x] Public repository with a README, the MIT license and a .gitignore
- [x] Project description, outline, interface plan and both named planning sections in the [README](README.md) (commit `560ead3`)
- [x] Evaluation protocol written and committed before any model was fit ([`docs/evaluation_protocol.md`](docs/evaluation_protocol.md), commit `c12785c`)

## Milestone 0: data source and audit

- [x] Dataset names, source URLs, versions, terms and a checksummed manifest of every raw file ([`docs/data_sources.md`](docs/data_sources.md), [`data/raw/MANIFEST.csv`](data/raw/MANIFEST.csv))
- [x] Dictionary for all columns: name, type, unit, source, definition ([`docs/data_dictionary.md`](docs/data_dictionary.md))
- [x] Row and column counts, data types, missingness, duplicates, ID-match rates, reconciliation and other quality issues ([`docs/quality_audit.md`](docs/quality_audit.md))

## Milestone 1: cleaning and statistics

- [x] Cleaned CSV ([`data/clean/pitcher_seasons.csv`](data/clean/pitcher_seasons.csv); MLB-copied cells blank, see the data terms in the README)
- [x] Cleaning log that justifies every decision ([`docs/cleaning_log.md`](docs/cleaning_log.md))
- [x] Descriptive statistics ([`results/tables/`](results/tables/), report section 2)
- [x] Interpreted statistical test: the pre-specified paired model-versus-baseline test on 2026, with a bootstrap interval and a Wilcoxon signed-rank test (report section 5)

## Milestone 2: static charts

- [x] Six exported static charts, PNG and PDF ([`figures/`](figures/))
- [x] Design rationale, accessibility review and bias critique for each chart ([`docs/figures.md`](docs/figures.md))

## Milestone 3: interactive dashboard

- [x] Interactive web app: the 2026 accuracy view, the 2027 projections view and the presentation mode ([live](https://mlb-strikeout-forecast-lab.vercel.app/), [`web/`](web/))
- [x] Explanation of what the interaction adds beyond the static charts (report section 4)
- [x] Automated checks: unit tests (`web/tests/unit`) and browser tests of search, filters, drill-down, presentation keys, phone layout and downloads (`web/tests/e2e`)
- [ ] Genuine peer usability feedback, recorded only from real sessions. The script, tasks and form are ready in [`docs/usability/`](docs/usability/); no session has been run.
- [ ] Revision plan documenting what changed in response (waits for the sessions; [`docs/usability/revision_log.md`](docs/usability/revision_log.md))

## Final: report and presentation

- [x] Report of 5–10 pages: executive summary, data preparation, exploratory findings, visualization story, dashboard, evaluation, bias and ethics, findings, recommendation and what was learned ([PDF](https://mlb-strikeout-forecast-lab.vercel.app/report.pdf), source [`docs/report/report.md`](docs/report/report.md))
- [x] Presentation materials: six-screen presentation mode, speaker notes timed to seven minutes, and a slide PDF as an offline fallback ([`docs/presentation/`](docs/presentation/))
- [ ] The seven-minute solo presentation itself (not given yet)

## Additional goals (optional)

- [x] Public deployment: <https://mlb-strikeout-forecast-lab.vercel.app/>
- [ ] Interpretable machine-learning comparison using the same predictors and backtests (not attempted)
- [ ] Advanced interactive visuals beyond the two views (not attempted)
- [ ] A further public data source (not needed: the three sources in [`docs/data_sources.md`](docs/data_sources.md) cover the question)
