"""Render the written report (Markdown -> HTML -> PDF) and the usability-test materials.

Usage:
    .venv/bin/python -m pipeline.report                 # report.md, report.html, PDF, numbers.json, usability docs
    .venv/bin/python -m pipeline.report --no-pdf        # skip printing
    .venv/bin/python -m pipeline.report --screenshots DIR --pdf OUT.pdf   # e.g. a layout check with other images

Every number in the prose and tables is read from a results file through `N(...)`, which
records the value, its source and the exact printed text in docs/report/numbers.json.
tests/test_report_consistency.py re-reads each source and checks the report still matches.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
from functools import lru_cache
from pathlib import Path

import markdown
import pandas as pd

from . import config as C

ROOT = C.ROOT
REPORT_DIR = C.DOCS / "report"
USABILITY_DIR = C.DOCS / "usability"
PDF_NAME = "strikeout_forecast_report.pdf"
REPO_URL = "https://github.com/shirinalapati/MLB-Strikeout-Forecast-Lab"

E = "results/evaluation.json#"
T26 = E + "test_2026/"
HO = E + "earlier_heldout/"
DEV = E + "development/"
SUM = "web/public/data/summary.json#"
META = "web/public/data/meta.json#"
AUD = "results/data_audit.json#"
CASES = "results/cases.json#"
SEL = "results/selection.json#"
FROZEN = "results/frozen/2026/config.json#"
PRED = "results/predictions_2026_scored.csv#"
FC27 = "results/forecasts_2027.csv#"
TAB = "results/tables/"


# ----------------------------------------------------------------------------- sources


@lru_cache(maxsize=None)
def _json(rel: str):
    return json.loads((ROOT / rel).read_text())


@lru_cache(maxsize=None)
def _csv(rel: str) -> pd.DataFrame:
    return pd.read_csv(ROOT / rel, dtype=str, keep_default_na=False)


def _num(x):
    """Turn a CSV string into int or float when it is numeric; leave text alone."""
    if isinstance(x, str):
        s = x.strip()
        if re.fullmatch(r"-?\d+", s):
            return int(s)
        try:
            return float(s)
        except ValueError:
            return s
    return x


def _filter(df: pd.DataFrame, conds: str) -> pd.DataFrame:
    for c in [c for c in conds.split("&") if c]:
        k, _, v = c.partition("=")
        df = df[df[k] == v]
    return df


def resolve(source: str):
    """Read one value. Grammar: '<file>#<path>'.
    JSON path: parts split by '/'; a part is a key, a list index, or '[field=value]' (first list item whose field equals value).
    CSV path:  'field=value&field2=value2/column' (exactly one matching row), 'count', or 'count:field=value'.
    'config#NAME' or 'config#NAME/i' reads pipeline/config.py."""
    rel, _, path = source.partition("#")
    if rel == "config":
        name, _, idx = path.partition("/")
        v = getattr(C, name)
        return v[int(idx)] if idx else v
    if rel.endswith(".json"):
        obj = _json(rel)
        for part in [p for p in path.split("/") if p]:
            m = re.fullmatch(r"\[(\w+)=(.+)\]", part)
            if m:
                obj = next(o for o in obj if str(o[m.group(1)]) == m.group(2))
            elif isinstance(obj, list):
                obj = obj[int(part)]
            else:
                obj = obj[part]
        return obj
    if rel.endswith(".csv"):
        df = _csv(rel)
        if path.startswith("count"):
            _, _, conds = path.partition(":")
            return int(len(_filter(df, conds)))
        conds, _, col = path.rpartition("/")
        rows = _filter(df, conds)
        if len(rows) != 1:
            raise ValueError(f"{source}: {len(rows)} matching rows")
        return _num(rows.iloc[0][col])
    raise ValueError(f"unknown source {source}")


def fmt(kind: str, v) -> str:
    """Formatting rules shared with the consistency test."""
    if kind == "s":
        return str(v)
    if kind == "sha7":
        return str(v)[:7]
    if kind == "i":
        return f"{int(round(float(v))):,}"
    if kind.startswith("f"):
        return f"{float(v):.{int(kind[1:])}f}"
    if kind.startswith("+f"):
        return f"{float(v):+.{int(kind[2:])}f}"
    if kind.startswith("p"):  # proportion -> percent
        return f"{100 * float(v):.{int(kind[1:])}f}%"
    if kind.startswith("r"):  # rate -> per-100-batters, no % sign
        return f"{100 * float(v):.{int(kind[1:])}f}"
    if kind == "sci":
        v = float(v)
        if v == 0:
            return "0"
        exp = int(f"{v:e}".split("e")[1])
        mant = v / 10 ** exp
        return f"{mant:.1f} × 10<sup>−{-exp}</sup>" if exp < 0 else f"{v:.3f}"
    raise ValueError(kind)


class Numbers:
    """Registry of every number printed. `doc` is the file currently being written; each entry lists the files it appears in."""

    def __init__(self) -> None:
        self.d: dict[str, dict] = {}
        self.doc = "docs/report/report.md"

    def __call__(self, key: str, source: str, kind: str = "f1") -> str:
        v = resolve(source)
        text = fmt(kind, v)
        if key in self.d:
            e = self.d[key]
            if e["source"] != source or e["kind"] != kind:
                raise ValueError(f"key {key} reused with a different source or format")
            if self.doc not in e["docs"]:
                e["docs"].append(self.doc)
        else:
            self.d[key] = {"source": source, "kind": kind, "value": v, "text": text, "docs": [self.doc]}
        return text


N = Numbers()


# ----------------------------------------------------------------------------- markdown helpers


def table(header: list[str], rows: list[list[str]], align: str | None = None) -> str:
    align = align or "l" + "r" * (len(header) - 1)
    sep = ["---" if a == "l" else "---:" for a in align]
    out = ["| " + " | ".join(header) + " |", "| " + " | ".join(sep) + " |"]
    out += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(out)


def figure(n: int, file: str) -> str:
    meta = next(m for m in _json("results/figures_meta.json") if m["file"] == file)
    N(f"fig{n}.finding", f"results/figures_meta.json#[file={file}]/finding", "s")
    return (f'<figure class="fig"><img src="../../figures/{file}.png" alt="{html.escape(meta["alt"])}">'
            f'<figcaption><b>Figure {n}. {html.escape(meta["title"], quote=False)}</b> {html.escape(meta["finding"], quote=False)}</figcaption></figure>')


def screenshots(img_dir: Path) -> str:
    shots = [("accuracy", "View 1, 2026 accuracy: headline errors, filters, predicted-vs-actual chart and table."),
             ("forecasts", "View 2, 2027 forecasts: search, role filter and the sortable forecast list with 80% ranges."),
             ("pitcher", "Pitcher page: forecast, history trend and the labelled hypothetical workload control."),
             ("present", "Presentation mode: one of six screens, with progress and controls.")]
    present = [(k, cap) for k, cap in shots if (img_dir / f"{k}.png").exists()]
    if not present:
        return "*Screenshot added at deployment.*"
    rel = Path("img") if img_dir.resolve() == (REPORT_DIR / "img").resolve() else img_dir.resolve()
    cells = [f'<figure class="shot"><img src="{rel / (k + ".png")}" alt="Screenshot: {html.escape(cap)}">'
             f'<figcaption>{html.escape(cap)}</figcaption></figure>' for k, cap in present]
    return '<div class="shots">' + "".join(cells) + "</div>"


# ----------------------------------------------------------------------------- sections


def title_block() -> str:
    meta = _json("web/public/data/meta.json")
    app = meta.get("appUrl")
    app_line = f'<a href="{app}">{app.removeprefix("https://")}</a>' if app else "link added at deployment"
    cutoff = N("meta.cutoff", META + "forecastCutoff", "s")
    return f"""<div class="titleblock">
<h1>Forecasting 2027 MLB Pitcher Strikeouts</h1>
<p class="byline">Shirin Alapati · CS 133 Introduction to Data Visualization, San José State University · 2026-12-02</p>
<p class="links">Live app: {app_line} · Code and data pipeline: <a href="{REPO_URL}">{REPO_URL.removeprefix("https://")}</a> · Forecast cutoff: {cutoff}</p>
</div>"""


def executive_summary() -> str:
    n = N("t.n", T26 + "n", "i")
    played = N("t.n_played", T26 + "n_played", "i")
    zero = N("t.n_zero", T26 + "n_verified_zero", "i")
    a = N("t.A.mae", T26 + "A/mae")
    d = N("t.D.mae", T26 + "D/mae")
    b = N("t.B.mae", T26 + "B/mae")
    imp = N("t.paired.mean", T26 + "paired_vs_A/mean_improvement_k")
    lo = N("t.paired.lo", T26 + "paired_vs_A/bootstrap95/0")
    hi = N("t.paired.hi", T26 + "paired_vs_A/bootstrap95/1")
    win = N("t.paired.win", T26 + "paired_vs_A/model_closer", "i")
    loss = N("t.paired.loss", T26 + "paired_vs_A/baseline_closer", "i")
    tie = N("t.paired.tie", T26 + "paired_vs_A/ties", "i")
    cov = N("t.cov", T26 + "interval80/coverage", "p1")
    lvl = N("cfg.level", "config#INTERVAL_LEVEL", "p0")
    n27 = N("f27.n", SUM + "forecast2027/n", "i")
    po = SUM + "byOutcome/[target_status=played]/"
    zo = SUM + "byOutcome/[target_status=verified_zero]/"
    return f"""## Executive summary

**Question.** Does forecasting a pitcher's playing time (batters faced, BF) and strikeout ability (strikeouts per batter faced,
K rate) separately predict his season strikeout total better than simply repeating last season's total?

**Answer.** Yes, by a modest margin that held up on unseen seasons. The method was frozen before the 2026 season was scored. On that untouched season
(n = {n} eligible pitchers: {played} pitched and {zero} did not), the model's mean absolute error was **{d} strikeouts**, against
**{a}** for the baseline. That is an average improvement of **{imp} strikeouts per pitcher** (95% bootstrap interval {lo} to {hi}).
The model was closer for {win} pitchers and the baseline for {loss}, with {tie} ties. The gain comes from forecasting
workload: a version that forecasts batters faced but keeps last season's K rate (variant B, error {b}) did as well as the full model,
or slightly better. Most of it comes from the {zero} pitchers who did not pitch in 2026: repeating last season missed them by
{N("out.zero.A", zo + "mae_A")} strikeouts on average, the model's lower workload forecasts by {N("out.zero.D", zo + "mae_D")}. For the
{played} who pitched, the model was only {N("out.played.imp", po + "mean_improvement")} strikeouts closer (95% interval
{N("out.played.lo", po + "improvement_ci95/0")} to {N("out.played.hi", po + "improvement_ci95/1")}), which is not clearly better.

**Recommendation.** For season strikeout totals, use a workload forecast rather than last season's total, and show every
forecast with its range: the empirical {lvl} ranges covered {cov} of 2026 outcomes. The 2027 forecasts for {n27} eligible
pitchers use the frozen method and are published in the app and as a CSV."""


def data_preparation() -> str:
    pool_lb = N("cfg.pool_lookback", "config#POOL_LOOKBACK", "i")
    elig = N("cfg.elig", "config#ELIGIBILITY_BF", "i")
    nfiles = N("manifest.n", "data/raw/MANIFEST.csv#count", "i")
    n_mlb = N("manifest.mlb", "data/raw/MANIFEST.csv#count:source=MLB Stats API (MLBAM)", "i")
    lahman_v = N("manifest.lahman_version", "data/raw/MANIFEST.csv#path=data/raw/lahman/2026-12-02/Pitching.csv/version", "s")
    rows = N("aud.rows", AUD + "rows", "i")
    cols = N("aud.cols", AUD + "columns", "i")
    dup = N("aud.dup", AUD + "duplicate_keys", "i")
    st_rows = N("aud.st_rows", AUD + "season_table/rows", "i")
    st_l = N("aud.st_lahman", AUD + "season_table/by_source/lahman", "i")
    st_m = N("aud.st_mlb", AUD + "season_table/by_source/mlb", "i")
    linked = N("aud.linked", AUD + "id_mapping/lahman_pitchers_active_since_2002", "i")
    unl = N("aud.unlinked_active", AUD + "id_mapping/of_which_unlinked", "i")
    shared = N("aud.shared", AUD + "id_mapping/register_ids_shared_by_two_lahman_players", "i")
    shared_unl = N("aud.shared_unl", AUD + "id_mapping/lahman_players_unlinked_by_shared_id_rule", "i")
    r08_so = N("aud.r08.so_mismatch", AUD + "reconciliation/[season=2008]/so_mismatch", "i")
    r08_k = N("aud.r08.k_diff", AUD + "reconciliation/[season=2008]/abs_so_diff_total", "i")
    r08_bf = N("aud.r08.bf_diff", AUD + "reconciliation/[season=2008]/abs_bf_diff_total", "i")
    r26_k = N("aud.r26.k", AUD + "reconciliation/[season=2026]/mlb_player_so", "i")
    r26_bf = N("aud.r26.bf", AUD + "reconciliation/[season=2026]/mlb_player_bf", "i")
    p26 = N("aud.pool26", AUD + "by_season/[target_season=2026]/pool", "i")
    e26 = N("aud.elig26", AUD + "by_season/[target_season=2026]/eligible", "i")
    p27 = N("aud.pool27", AUD + "by_season/[target_season=2027]/pool", "i")
    e27 = N("aud.elig27", AUD + "by_season/[target_season=2027]/eligible", "i")
    fb26 = N("aud.fb26", AUD + "by_season/[target_season=2026]/baseline_fallback", "i")
    miss26 = N("aud.missing26", AUD + "by_season/[target_season=2026]/missing", "i")
    zero26 = N("aud.zero26", AUD + "by_season/[target_season=2026]/verified_zero", "i")
    cov100 = N("cov26.k100", TAB + "coverage_by_threshold.csv#target_season=2026/k_share_100", "p1")
    cov50 = N("cov26.k50", TAB + "coverage_by_threshold.csv#target_season=2026/k_share_50", "p1")
    cov200 = N("cov26.k200", TAB + "coverage_by_threshold.csv#target_season=2026/k_share_200", "p1")
    covpool = N("cov26.pool", TAB + "coverage_by_threshold.csv#target_season=2026/pool_k_share", "p1")
    t50 = N("cfg.thr50", "config#COVERAGE_THRESHOLDS/0", "i")
    t200 = N("cfg.thr200", "config#COVERAGE_THRESHOLDS/2", "i")
    s_share = N("cfg.starter_share", "config#STARTER_SHARE_MIN", "f2")
    r_share = N("cfg.reliever_share", "config#RELIEVER_SHARE_MAX", "f2")
    op_starts = N("cfg.opener_starts", "config#OPENER_MIN_STARTS", "i")
    op_bf = N("cfg.opener_bf", "config#OPENER_MAX_BF_PER_START", "i")
    return f"""## 1. Data preparation

**Sources and terms.** Three public sources are combined on stable player IDs. Their terms were checked before download, and
all {nfiles} raw files are listed in `data/raw/MANIFEST.csv` with URL, retrieval date, version and SHA-256 checksum.

- *Lahman Baseball Database*, CC BY-SA 3.0: {lahman_v}. Season pitching totals (trade stints summed once per pitcher-season),
  career batters faced, names and birth dates.
- *MLB Stats API* (MLB Advanced Media). {n_mlb} complete league tables, fetched one second apart, of regular-season pitching:
  season totals, starter and reliever splits, and team totals for 2002–2026. The API supplies 2026, which no Lahman release contains
  yet, and the starter/reliever splits used for roles. The MLBAM notice allows only individual, non-commercial, non-bulk use.
  The public dataset (`data/clean/pitcher_seasons.csv`) therefore blanks values copied from the API, and the full table is rebuilt
  locally by the pipeline. The published evaluation shows only the two 2026 values needed to check each forecast (strikeouts and
  batters faced), with attribution.
- *Chadwick Baseball Bureau register* (ODC-By 1.0, pinned commit). It links Lahman's Baseball-Reference and Retrosheet IDs to
  MLB IDs, and provides birth dates for players newer than the Lahman release.

**Who is forecast.** The *pool* for season T is every pitcher who faced at least one MLB batter in the previous {pool_lb} seasons.
Unsigned players are not removed. A pitcher is *eligible* with at least {elig} career batters faced before T, counted from the
complete records rather than the model's three-season window. There is no minimum on starts or innings, so relievers, openers
and swingmen are all included. Dated 40-man roster snapshots could not be verified for every evaluation year, so rosters are
not used. The activity rule misses debuts and pitchers returning after two or more seasons away. For 2026 the pool held {p26}
pitchers, of whom {e26} were eligible. For 2027 the pool holds {p27}, of whom {e27} are eligible. In 2026, eligible pitchers threw
{cov100} of all league strikeouts and the whole pool threw {covpool}. A {t50}-BF rule would have covered {cov50}, a {t200}-BF rule {cov200}.

**Cleaning decisions.** Only regular-season games are used. Innings are never treated as decimals: workload is batters faced,
with outs recorded where needed. An eligible pitcher who did not appear gets a *verified zero* (0 BF and 0 K, confirmed against a
complete league table), and his K rate is left undefined. In 2026 there were {zero26} such pitchers and {miss26} unresolved
records. Roles come only from past appearances, in the last active season: T−1, or T−2 if T−1 had no batters faced, which was the
fallback for {fb26} pitchers in 2026. A *starter* has a starter share of at least {s_share} of batters faced, and a *reliever* at
most {r_share}. An *opener* has at least {op_starts} starts averaging {op_bf} or fewer batters per start. Everyone else is
*mixed*. The shortened 2020 season is never a target.

**Audit.** The modelling table has {rows} pitcher × target-season rows and {cols} columns, with {dup} duplicate keys. It is built
from a season table of {st_rows} pitcher-seasons ({st_l} from Lahman, {st_m} from the MLB Stats API). All {linked} Lahman pitchers
active since 2002 are linked to MLB IDs ({unl} unlinked). {shared} register IDs are each shared by two historical Lahman players,
and a birth-year rule leaves {shared_unl} of those players unlinked rather than merged. Lahman and the MLB Stats API agree exactly
on every pitcher-season from 2002 to 2025, except 2008, where {r08_so} pitcher-seasons differ by {r08_k} strikeouts and {r08_bf}
batters faced in total. Full counts, types and missingness are in `docs/quality_audit.md`, and the cleaning steps in
`docs/cleaning_log.md`.

**Single-source limitation.** 2026 comes only from the MLB Stats API. Its player totals equal its team totals and its
starter-plus-reliever splits ({r26_k} strikeouts, {r26_bf} batters faced), but no independent second source exists yet for 2026
player rows."""


def eda() -> str:
    roles = ["starter", "reliever", "mixed", "opener", "all"]
    f = TAB + "descriptive_2026_by_role.csv#"
    rows = []
    for r in roles:
        k = lambda col, var, kind="f1": N(f"d26.{r}.{var}.{col}", f + f"role={r}&variable={var}/{col}", kind)
        rows.append([r, k("count", "actual K", "i"), k("mean", "actual K"), k("median", "actual K"), k("sd", "actual K"),
                     k("max", "actual K", "i"), k("mean", "actual BF", "i"), k("median", "actual BF", "i"),
                     k("count", "actual K rate (BF > 0)", "i"), k("median", "actual K rate (BF > 0)", "r1"),
                     k("q25", "actual K rate (BF > 0)", "r1") + "–" + k("q75", "actual K rate (BF > 0)", "r1")])
    tab = table(["Preseason role", "n", "K mean", "K median", "K SD", "K max", "BF mean", "BF median", "n with BF > 0",
                 "K rate median", "K rate IQR"], rows)
    g = TAB + "descriptive_by_season_role.csv#"
    lk02 = N("dsr.lk.2002", g + "season=2002&role=all&variable=league K rate (BF-weighted)/mean", "p1")
    lk26 = N("dsr.lk.2026", g + "season=2026&role=all&variable=league K rate (BF-weighted)/mean", "p1")
    n02 = N("dsr.n.2002", g + "season=2002&role=all&variable=BF/count", "i")
    n26 = N("dsr.n.2026", g + "season=2026&role=all&variable=BF/count", "i")
    sbf02 = N("dsr.sbf.2002", g + "season=2002&role=starter&variable=BF/mean", "i")
    sbf26 = N("dsr.sbf.2026", g + "season=2026&role=starter&variable=BF/mean", "i")
    rbf02 = N("dsr.rbf.2002", g + "season=2002&role=reliever&variable=BF/mean", "i")
    rbf26 = N("dsr.rbf.2026", g + "season=2026&role=reliever&variable=BF/mean", "i")
    return f"""## 2. Exploratory analysis

Table 1 describes the 2026 outcomes of the {N("t.n", T26 + "n", "i")} eligible pitchers by preseason role. It includes the pitchers
who did not pitch (0 strikeouts), which pulls the medians below the means. K rate is shown per 100 batters faced (%), only for
pitchers who faced at least one batter.

<p class="tcap"><b>Table 1.</b> 2026 outcomes of eligible pitchers by preseason role (K = strikeouts, BF = batters faced, IQR = middle half).</p>

{tab}

Across the seasons since 2002, three patterns shape the forecasting problem:

- The league K rate rose from {lk02} in 2002 to {lk26} in 2026 (Figure 2b).
- The number of pitchers who appeared grew from {n02} to {n26}.
- Workload was spread thinner. The average starter faced {sbf02} batters in 2002 and {sbf26} in 2026; the average reliever faced
  {rbf02} and {rbf26}.

With so many more short stints, playing time became harder to predict. Figure 3 shows why that matters: strikeouts are batters
faced multiplied by K rate, and batters faced varies far more between pitchers than K rate does.

{figure(1, "fig1_eligibility_coverage")}

{figure(2, "fig2_rate_by_role")}

{figure(3, "fig3_workload_vs_k")}"""


def viz_story() -> str:
    return """## 3. Visualization story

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
the controls work from the keyboard, and text stays readable on a projector and a phone."""


def dashboard(img_dir: Path) -> str:
    n27 = N("f27.n", SUM + "forecast2027/n", "i")
    lvl = N("cfg.level", "config#INTERVAL_LEVEL", "p0")
    lm = SUM + "largestMisses/"
    app = _json("web/public/data/meta.json").get("appUrl")
    live = f" It is deployed at <{app}>." if app else ""
    return f"""## 4. Dashboard

The dashboard is a static React/TypeScript site. Its versioned JSON files are written by the same pipeline that produced this
report's tables, so there are no API calls, keys or logins, and the site, report and slides cannot disagree.{live} The same build
runs offline with `npm run build && npm run demo` in `web/`.

- **Overview** (`#/`): the question, the one-sentence answer, and links to the views and the presentation.
- **View 1: 2026 accuracy** (`#/accuracy`). Headline tiles give the model's and the baseline's mean absolute error, their
  difference with its 95% interval, and n, with the held-out test kept apart from the earlier held-out and development figures.
  Linked filters for role, experience, whether the pitcher pitched, and name update a filtered error summary, the two
  predicted-versus-actual charts and a sortable, accessible table together; the charts by role and by experience always show all
  pitchers. A "Where did the model miss most?" panel splits the result by whether the pitcher pitched in 2026 and lists the largest
  misses with each pitcher's preseason and 2026 role: of the {N("lm.n", lm + "n", "i")} largest, {N("lm.change", lm + "roleChange", "i")}
  involved a role change and {N("lm.dnp", lm + "didNotPitch", "i")} were pitchers who did not pitch. A comparison of variants A–D
  by period follows. Selecting a pitcher opens a drill-down with his preseason inputs, the frozen forecast, the baseline, the
  actual result, and the miss split into workload and rate parts.
- **View 2: 2027 forecasts** (`#/forecasts`). A searchable, sortable, role-filterable list of all {n27} eligible pitchers, with
  projected strikeouts, batters faced, K rate, the {lvl} range and the forecast cutoff. Searching for a name with no forecast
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

{screenshots(img_dir)}"""


def evaluation() -> str:
    dev_years = C.DEV_YEARS
    ho = C.HELDOUT_YEARS
    run = N("frozen.run", FROZEN + "run_id", "s")
    code = N("frozen.code", FROZEN + "code_commit_at_run", "sha7")
    frozen_commit = N("meta.frozen_commit", META + "frozenCommit", "s")
    m = N("sel.rate.m", SEL + "rate/chosen_spec/m", "i")
    w2 = N("sel.rate.w2", SEL + "rate/chosen_spec/w2", "f2")
    w3 = N("sel.rate.w3", SEL + "rate/chosen_spec/w3", "f2")
    t2020 = N("sel.2020", SEL + "treatment_2020/chosen", "s")
    seed = N("cfg.seed", "config#BOOTSTRAP_SEED", "s")
    nboot = N("cfg.nboot", "config#BOOTSTRAP_RESAMPLES", "i")
    lvl = N("cfg.level", "config#INTERVAL_LEVEL", "p0")

    # Table 2: variants by period
    vb = TAB + "variants_by_period.csv#"
    labels = {"A": "A: previous-season strikeouts (baseline)", "A0": "A0: baseline, literal zero after a missed season",
              "B": "B: forecast workload × previous rate", "C": "C: previous workload × forecast rate",
              "D": "D: full model (forecast workload × forecast rate)"}
    per = {"dev": "development (2010-2019, 2021-2022)", "ho": "2023-2025 earlier held-out", "t": "2026 test"}
    rows = []
    for v in ["A", "A0", "B", "C", "D"]:
        cell = lambda p, col, kind="f1": N(f"vb.{p}.{v}.{col}", vb + f"period={per[p]}&variant={v}/{col}", kind)
        name = f"**{labels[v]}**" if v in ("A", "D") else labels[v]
        rows.append([name, cell("dev", "mae"), cell("ho", "mae"), cell("t", "mae"), cell("t", "median_ae"), cell("t", "bias", "+f1"),
                     cell("t", "rmse")])
    nd = N("vb.dev.n", vb + f"period={per['dev']}&variant=A/n", "i")
    nh = N("vb.ho.n", vb + f"period={per['ho']}&variant=A/n", "i")
    nt = N("vb.t.n", vb + f"period={per['t']}&variant=A/n", "i")
    tab2 = table(["Variant", f"Development MAE (n = {nd})", f"2023–25 MAE (n = {nh})", f"2026 MAE (n = {nt})", "2026 median AE",
                  "2026 bias", "2026 RMSE"], rows)

    # Table 3: paired tests
    pt = T26 + "paired_vs_A/"
    pz = T26 + "paired_vs_A0_literal_zero/"
    tab3 = table(["Comparison (2026, n = " + N("t.n", T26 + "n", "i") + ")", "Mean improvement, K [95% CI]", "Median", "Model closer / ties / baseline closer",
                  "Wilcoxon z", "Wilcoxon p"],
                 [["D vs A (primary)",
                   f'{N("t.paired.mean", pt + "mean_improvement_k")} [{N("t.paired.lo", pt + "bootstrap95/0")}, {N("t.paired.hi", pt + "bootstrap95/1")}]',
                   N("t.paired.median", pt + "median_difference_k"),
                   f'{N("t.paired.win", pt + "model_closer", "i")} / {N("t.paired.tie", pt + "ties", "i")} / {N("t.paired.loss", pt + "baseline_closer", "i")}',
                   N("t.paired.z", pt + "wilcoxon_wilcox/z", "f1"), N("t.paired.p", pt + "wilcoxon_wilcox/p_value", "sci")],
                  ["D vs A0 (literal-zero sensitivity)",
                   f'{N("t.pz.mean", pz + "mean_improvement_k")} [{N("t.pz.lo", pz + "bootstrap95/0")}, {N("t.pz.hi", pz + "bootstrap95/1")}]',
                   N("t.pz.median", pz + "median_difference_k"),
                   f'{N("t.pz.win", pz + "model_closer", "i")} / {N("t.pz.tie", pz + "ties", "i")} / {N("t.pz.loss", pz + "baseline_closer", "i")}',
                   N("t.pz.z", pz + "wilcoxon_wilcox/z", "f1"), N("t.pz.p", pz + "wilcoxon_wilcox/p_value", "sci")]])

    # Table 4: by role and by experience
    rows4 = []
    for r in ["starter", "reliever", "mixed", "opener"]:
        s = T26 + f"by_role/[role={r}]/"
        note = " (too few to judge)" if resolve(s + "small_group") else ""
        rows4.append([f"{r}{note}", N(f"role.{r}.n", s + "n", "i"), N(f"role.{r}.A", s + "mae_A"), N(f"role.{r}.D", s + "mae_D"),
                      f'{N(f"role.{r}.imp", s + "mean_improvement", "+f1")} [{N(f"role.{r}.lo", s + "improvement_ci95/0", "+f1")}, {N(f"role.{r}.hi", s + "improvement_ci95/1", "+f1")}]',
                      N(f"role.{r}.wl_prev", s + "workload_mae_previous", "i") + " → " + N(f"role.{r}.wl_model", s + "workload_mae_model", "i")])
    for band in ["100-299 BF", "300-999 BF", "1,000-2,999 BF", "3,000+ BF"]:
        s = T26 + f"by_experience/[experience_band={band}]/"
        key = band.replace(",", "").replace(" ", "")
        rows4.append([f"career {band.replace('-', '–')}", N(f"exp.{key}.n", s + "n", "i"), N(f"exp.{key}.A", s + "mae_A"), N(f"exp.{key}.D", s + "mae_D"),
                      f'{N(f"exp.{key}.imp", s + "mean_improvement", "+f1")} [{N(f"exp.{key}.lo", s + "improvement_ci95/0", "+f1")}, {N(f"exp.{key}.hi", s + "improvement_ci95/1", "+f1")}]',
                      N(f"exp.{key}.wl_prev", s + "workload_mae_previous", "i") + " → " + N(f"exp.{key}.wl_model", s + "workload_mae_model", "i")])
    for status, lab in (("played", "pitched in 2026*"), ("verified_zero", "did not pitch in 2026*")):
        s = SUM + f"byOutcome/[target_status={status}]/"
        key = "played" if status == "played" else "zero"
        rows4.append([lab, N(f"out.{key}.n", s + "n", "i"), N(f"out.{key}.A", s + "mae_A"), N(f"out.{key}.D", s + "mae_D"),
                      f'{N(f"out.{key}.imp4", s + "mean_improvement", "+f1")} [{N(f"out.{key}.lo4", s + "improvement_ci95/0", "+f1")}, {N(f"out.{key}.hi4", s + "improvement_ci95/1", "+f1")}]',
                      N(f"out.{key}.wl_prev", s + "workload_mae_previous", "i") + " → " + N(f"out.{key}.wl_model", s + "workload_mae_model", "i")])
    tab4 = table(["2026 group", "n", "Baseline MAE", "Model MAE", "Improvement, K [95% CI]", "Workload MAE, BF (previous → model)"], rows4)
    lm = SUM + "largestMisses/"

    # Table 5: intervals, workload and rate error
    ic = TAB + "interval_coverage.csv#"
    we = TAB + "workload_and_rate_error.csv#"
    rows5 = []
    for p, lab in (("2026 test", "2026 test"), ("2023-2025 earlier held-out", "2023–2025 held-out")):
        key = "t" if p == "2026 test" else "ho"
        rows5.append([lab, N(f"ic.{key}.rows", ic + f"period={p}/rows", "i"), N(f"ic.{key}.cov", ic + f"period={p}/coverage", "p1"),
                      N(f"ic.{key}.below", ic + f"period={p}/below", "p1") + " / " + N(f"ic.{key}.above", ic + f"period={p}/above", "p1"),
                      N(f"ic.{key}.width", ic + f"period={p}/mean_width"),
                      N(f"we.{key}.wl_prev", we + f"period={p}/workload_mae_previous_bf") + " → " + N(f"we.{key}.wl_model", we + f"period={p}/workload_mae_model_bf"),
                      N(f"we.{key}.rate_prev", we + f"period={p}/rate_bf_weighted_mae_previous", "r1") + " → " + N(f"we.{key}.rate_model", we + f"period={p}/rate_bf_weighted_mae_model", "r1")])
    tab5 = table(["Period", "n", f"{lvl} range coverage", "Below / above", "Mean width, K", "Workload MAE, BF (previous → model)",
                  "K-rate error, points (previous → model)"], rows5)

    # by-season held-out
    hs = TAB + "mae_by_season_heldout_and_test.csv#"
    seasons = "; ".join(f"{y}: {N(f'hs.{y}.A', hs + f'season={y}/mae_A')} → {N(f'hs.{y}.D', hs + f'season={y}/mae_D')}" for y in ho)

    # cases
    cases = []
    for role in ("starter", "reliever"):
        pid = resolve(CASES + f"presentation/{role}/pid")
        name = N(f"case.{role}.name", CASES + f"presentation/{role}/name", "s")
        q = lambda col, kind="f1": N(f"case.{role}.{col}", PRED + f"pid={pid}/{col}", kind)
        cases.append(f"- **{name}** ({role}; his absolute error, {N(f'case.{role}.abs', CASES + f'presentation/{role}/abs_error')} K, is closest to the "
                     f"{role} median). Baseline {q('A', 'i')} K. Forecast {q('bf_hat', 'i')} BF × {q('rate_hat', 'r1')}% = {q('D')} K. "
                     f"Actual {q('y_so', 'i')} K from {q('y_bf', 'i')} BF ({q('y_k_rate', 'r1')}%). Miss {q('miss', '+f1')} K = workload part "
                     f"{q('miss_workload_part', '+f1')} + rate part {q('miss_rate_part', '+f1')}.")
    return f"""## 5. Evaluation

**Protocol.** The question, target, eligibility rule, folds, candidate models, selection rule, metrics, tests and
presentation-case rule were written down and committed before any model was fit (`docs/evaluation_protocol.md`).

Each target season T is forecast by a model fit only on earlier target seasons (an expanding window). The development folds
({dev_years[0]}–2019, 2021, {dev_years[-1]}) were the only ones used to choose settings, and the earlier held-out seasons
({ho[0]}–{ho[-1]}) were scored once afterwards. The 2026 forecasts were frozen before any 2026 comparison: run {run}, from code
commit {code}, committed in {frozen_commit}. The one-standard-error rule picked the simplest adequate models:

- *Rate:* a recency-weighted K rate over the last three seasons (weights 1, {w2}, {w3}), shrunk toward the previous season's
  league rate for the pitcher's role with a prior worth {m} batters faced, plus an age adjustment.
- *Workload:* a median (absolute-loss) linear regression on the last three seasons' batters faced, games and starts, role,
  starter share, age, career length and recent missed seasons. 2020 counts are used raw ({t2020}).

All errors are in strikeouts per pitcher over every eligible pitcher, with a pitcher who did not appear counted at 0.

<p class="tcap"><b>Table 2.</b> Mean absolute error (MAE, strikeouts) of the five forecast variants by period. Development numbers
come from the seasons used to choose settings, so they are optimistic. Bias = mean forecast − actual.</p>

{tab2}

In every period, the variants that use the forecast workload (B, D) beat the two that use last season's workload (A, C).
The earlier held-out seasons agree with 2026, baseline → model: {seasons}.

<p class="tcap"><b>Table 3.</b> Paired comparison on 2026. The improvement for each pitcher is |A − actual| − |D − actual|, and
positive means the model was closer. The interval is a pitcher-level bootstrap ({nboot} resamples, seed {seed}).</p>

{tab3}

The Wilcoxon signed-rank test (zero differences dropped; the Pratt variant gives p = {N("t.paired.p_pratt", pt + "wilcoxon_pratt/p_value", "sci")};
rank-biserial correlation {N("t.paired.rbc", pt + "rank_biserial", "f2")}) asks whether the paired differences are distributed
symmetrically around zero. **It is not a test of the mean.** The mean improvement and its bootstrap interval answer the "how many
strikeouts" question. The literal-zero baseline gives an advantage to the {N("t.fallback", T26 + "fallback_rows", "i")} pitchers who
missed the previous season. Against it the gain shrinks but stays positive.

<p class="tcap"><b>Table 4.</b> 2026 errors by preseason role, by career batters faced before 2026, and (*) by what happened in
2026. The last two rows use information that was not available when the forecasts were made: they explain the result, they are
not a forecasting rule.</p>

{tab4}

**Where the gain comes from.** The outcome rows show that most of the improvement comes from the
{N("out.zero.n", SUM + "byOutcome/[target_status=verified_zero]/n", "i")} eligible pitchers who did not pitch in 2026. Repeating
last season predicted their usual totals, while the model's workload forecasts expected less playing time for pitchers with
recent absences, few appearances or advancing age. For the {N("out.played.n", SUM + "byOutcome/[target_status=played]/n", "i")}
pitchers who did pitch, the improvement was {N("out.played.imp4", SUM + "byOutcome/[target_status=played]/mean_improvement", "+f1")}
strikeouts with an interval that includes zero. The model is better at expecting less playing time than at predicting how many
strikeouts an active pitcher will record.

**The largest misses.** Of the {N("lm.n", lm + "n", "i")} largest model misses in 2026 (each at least
{N("lm.min", lm + "minAbsMiss")} strikeouts), {N("lm.change", lm + "roleChange", "i")} involved a role change between the preseason role
and the 2026 role, {N("lm.dnp", lm + "didNotPitch", "i")} were pitchers who did not pitch, and {N("lm.same", lm + "sameRole", "i")} kept
their role. Among all {N("lm.played", lm + "played", "i")} pitchers who pitched, {N("lm.played_change", lm + "playedRoleChange", "i")}
changed role, so role changes are only somewhat more common among the largest misses. In {N("lm.workload", lm + "workloadLarger", "i")}
of the {N("lm.n", lm + "n", "i")}, the workload part of the miss was larger than the rate part.
{N("lm.under", lm + "under", "i")} were under-forecasts, {N("lm.under_young", lm + "underCareerBelow1000", "i")} of them for pitchers with
fewer than 1,000 career batters faced whose workload jumped; {N("lm.over", lm + "over", "i")} were over-forecasts,
{N("lm.over_est", lm + "overCareer1000Plus", "i")} of them for established pitchers (1,000+ career batters faced) who pitched far less
than expected or not at all.

<p class="tcap"><b>Table 5.</b> Calibration of the {lvl} prediction ranges (not recalibrated) and the two halves of the forecast.
K-rate error is the BF-weighted mean absolute error (Σ actual BF·|error| ÷ Σ actual BF) on pitchers with actual BF > 0,
in strikeouts per 100 batters faced.</p>

{tab5}

The model's K rate is closer than last season's rate, and its workload is much closer. Yet replacing only the rate (C) does not
improve the season totals: the workload half carries the gain.

{figure(4, "fig4_pred_vs_actual_2026")}

{figure(5, "fig5_error_by_role")}

{figure(6, "fig6_variants")}

**Two typical cases.** These were chosen by the pre-registered rule: the 2026 starter and reliever whose model error is closest to
their role's median.

{chr(10).join(cases)}"""


def bias_ethics() -> str:
    ms = SUM + "missedSeason/"
    below = N("excl.below", "results/exclusions_2027.csv#count:reason=below threshold", "i")
    outside = N("excl.outside", "results/exclusions_2027.csv#count:reason=outside pool", "i")
    elig = N("cfg.elig", "config#ELIGIBILITY_BF", "i")
    return f"""## 6. Bias, ethics and limitations

**Who is excluded.** For 2027, {below} pool pitchers are under the {elig}-batter threshold. Another {outside} pitchers with enough
career batters faced last pitched between 2016 and 2024. They are outside the pool because they faced no MLB batter in 2025 or 2026,
and the app explains this when someone searches for them. Debuts get no forecast at all.
Those groups are disproportionately young or fringe pitchers, so the forecasts say nothing about them.

**What the model cannot see.** It uses statistics only: no injuries, contracts, rosters, trades, prospect reports or spring news.

A pitcher who faced no MLB batter in the previous season gets a forecast near zero, because in {N("ms.seasons", ms + "seasons", "s")},
{N("ms.share", ms + "shareNoBf", "p0")} of the {N("ms.n", ms + "n", "i")} such cases did not pitch the next season either
({N("ms.share_big", ms + "shareNoBfBig", "p0")} even among the {N("ms.n_big", ms + "nBig", "i")} who had faced 300 or more batters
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
single source."""


def findings() -> str:
    rel = T26 + "by_role/[role=reliever]/"
    sta = T26 + "by_role/[role=starter]/"
    low = T26 + "by_experience/[experience_band=100-299 BF]/"
    return f"""## 7. Findings

1. **The model beats the baseline on unseen data.** In 2026 the mean absolute error fell from {N("t.A.mae", T26 + "A/mae")} to
   {N("t.D.mae", T26 + "D/mae")} strikeouts, an average improvement of {N("t.paired.mean", T26 + "paired_vs_A/mean_improvement_k")}
   strikeouts (95% CI {N("t.paired.lo", T26 + "paired_vs_A/bootstrap95/0")}–{N("t.paired.hi", T26 + "paired_vs_A/bootstrap95/1")};
   n = {N("t.n", T26 + "n", "i")}). The earlier held-out seasons agree ({N("ho.A.mae", HO + "pooled/A/mae")} →
   {N("ho.D.mae", HO + "pooled/D/mae")}, n = {N("ho.n", HO + "pooled/n", "i")}).
2. **Most of the gain comes from pitchers who did not pitch.** For the {N("out.zero.n", SUM + "byOutcome/[target_status=verified_zero]/n", "i")}
   eligible pitchers who did not appear in 2026, the error fell from {N("out.zero.A", SUM + "byOutcome/[target_status=verified_zero]/mae_A")}
   to {N("out.zero.D", SUM + "byOutcome/[target_status=verified_zero]/mae_D")}. For the
   {N("out.played.n", SUM + "byOutcome/[target_status=played]/n", "i")} who pitched, the improvement of
   {N("out.played.imp", SUM + "byOutcome/[target_status=played]/mean_improvement")} strikeouts (95% CI
   {N("out.played.lo", SUM + "byOutcome/[target_status=played]/improvement_ci95/0")} to
   {N("out.played.hi", SUM + "byOutcome/[target_status=played]/improvement_ci95/1")}) is not distinguishable from zero.
3. **Workload is the lever.** Forecast workload with last season's rate (B: {N("t.B.mae", T26 + "B/mae")}) matched the full
   model, while forecast rate with last season's workload (C: {N("t.C.mae", T26 + "C/mae")}) did not beat the baseline.
4. **The baseline overshoots.** Its average bias was {N("t.A.bias", T26 + "A/bias", "+f1")} strikeouts, against
   {N("t.D.bias", T26 + "D/bias", "+f1")} for the model. Eligible pitchers' playing time falls on average from one season to the
   next (counting those who do not return): last season's batters faced overshot 2026 by
   {N("t.wl.prev_bias", T26 + "workload_mae_bf/previous_bias")} batters on average.
5. **Gains depend on experience.** They are clear for relievers ({N("role.reliever.imp", rel + "mean_improvement", "+f1")} K) and
   starters ({N("role.starter.imp", sta + "mean_improvement", "+f1")} K). For pitchers with 100–299 career batters faced the
   improvement was {N("exp.100-299BF.imp", low + "mean_improvement", "+f1")} K, with an interval spanning zero.
6. **The ranges are honest but wide.** The {N("cfg.level", "config#INTERVAL_LEVEL", "p0")} ranges covered
   {N("t.cov", T26 + "interval80/coverage", "p1")} of 2026 outcomes, with a mean width of
   {N("t.width", T26 + "interval80/mean_width")} strikeouts."""


def recommendation() -> str:
    return f"""## 8. Recommendation

- **Use the forecast workload.** For a season strikeout total, forecast batters faced instead of carrying last season forward.
  That choice produced the whole improvement, mostly by expecting less playing time from pitchers who then did not pitch.
- **Simplify if needed.** Variant B (forecast workload × last season's K rate) matched or slightly beat the full model in every
  period: {N("t.B.mae", T26 + "B/mae")} against {N("t.D.mae", T26 + "D/mae")} in 2026, {N("ho.B.mae", HO + "pooled/B/mae")} against
  {N("ho.D.mae", HO + "pooled/D/mae")} in 2023–2025, and {N("dev.B.mae", DEV + "pooled/B/mae")} against
  {N("dev.D.mae", DEV + "pooled/D/mae")} in development. The 2027 forecasts keep the pre-registered full model D. Its shrunk K rate is the better estimate of the rate itself, but it
  added nothing measurable to the season totals.
- **Report ranges, not points.** Present each forecast as its range, and add roster and injury news by hand where it exists,
  especially for pitchers who missed the previous season."""


def learned() -> str:
    return """## 9. What was learned

- **Decide the evaluation first.** Writing the protocol before fitting turned "which model looks best" into a single pre-registered
  comparison, and it meant the uncomfortable result (B ≈ D) was reported rather than tuned away.
- **Count the zeros.** Pitchers who did not appear are part of the target. Leaving them out would have flattered every method
  and hidden the baseline's main weakness.
- **Decompose before modelling.** Splitting strikeouts into chances × rate showed where the error lives, and the variant
  comparison then confirmed it.
- **Make reproducibility checkable.** Stable IDs, a raw-data manifest with checksums, a reconciliation against an independent
  source, and a report whose numbers are read from the results files (and tested) made the work checkable end to end.
- **One small bug, recorded.** A key read as a number instead of text produced a wrong lookup. It was caught by a named-pitcher
  check and logged in the protocol, with no effect on any prediction."""


def references() -> str:
    return f"""## References and data attribution

Lahman Baseball Database, Version 2025, Society for American Baseball Research, CC BY-SA 3.0 (<https://sabr.org/lahman-database/>).
MLB Stats API, MLB Advanced Media, used under the MLBAM notice permitting individual, non-commercial, non-bulk use
(<https://statsapi.mlb.com>). Chadwick Baseball Bureau register, ODC-By 1.0 (<https://github.com/chadwickbureau/register>).
Code: MIT License, <{REPO_URL}>. Also in the repository: the raw-data manifest (`data/raw/MANIFEST.csv`), the protocol
(`docs/evaluation_protocol.md`), the figure notes (`docs/figures.md`) and the deviations from the proposal (`docs/deviations.md`)."""


# ----------------------------------------------------------------------------- HTML / PDF

CSS = """
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { font-family: -apple-system, "Helvetica Neue", Helvetica, Arial, sans-serif; font-size: 10pt; line-height: 1.28;
       color: #191919; max-width: 7in; margin: 0 auto; }
.titleblock { border-bottom: 2px solid #191919; padding-bottom: 6pt; margin-bottom: 8pt; }
h1 { font-size: 20pt; margin: 0 0 3pt; letter-spacing: -0.2pt; }
.byline { margin: 0; font-size: 10pt; color: #444; }
.links { margin: 2pt 0 0; font-size: 8.8pt; color: #444; }
h2 { font-size: 12.5pt; margin: 12pt 0 4pt; padding-bottom: 2pt; border-bottom: 1px solid #d9d9d9; break-after: avoid; page-break-after: avoid; }
p { margin: 4pt 0 6pt; }
ul, ol { margin: 3pt 0 6pt; padding-left: 16pt; }
li { margin: 1.5pt 0; }
a { color: #1757ac; text-decoration: none; }
code { font-family: "SF Mono", Menlo, Consolas, monospace; font-size: 8.8pt; background: #f4f4f4; padding: 0 2pt; border-radius: 2px; }
table { border-collapse: collapse; width: 100%; font-size: 8.2pt; line-height: 1.22; margin: 2pt 0 8pt; break-inside: avoid;
        page-break-inside: avoid; font-variant-numeric: tabular-nums; }
th, td { border-bottom: 1px solid #e7e7e7; padding: 2.2pt 4pt; vertical-align: top; }
th { border-bottom: 1.2px solid #9c9c9c; font-weight: 600; text-align: right; }
th:first-child { text-align: left; }
.tcap { font-size: 8.8pt; color: #333; margin: 8pt 0 2pt; break-after: avoid; page-break-after: avoid; }
figure { margin: 6pt 0 8pt; break-inside: avoid; page-break-inside: avoid; }
figure.fig img { max-width: 100%; max-height: 2.55in; width: auto; display: block; margin: 0 auto; }
figcaption { font-size: 8.3pt; color: #333; line-height: 1.25; margin-top: 2pt; }
.shots { display: grid; grid-template-columns: 1fr 1fr; gap: 8pt; break-inside: avoid; page-break-inside: avoid; }
.shots figure { margin: 0; }
.shots img { width: 100%; box-sizing: border-box; border: 1px solid #d9d9d9; display: block; }
sup { font-size: 70%; line-height: 0; }
"""


def build_markdown(img_dir: Path) -> str:
    parts = [title_block(), executive_summary(), data_preparation(), eda(), viz_story(), dashboard(img_dir), evaluation(),
             bias_ethics(), findings(), recommendation(), learned(), references()]
    return "\n\n".join(parts) + "\n"


def to_html(md: str) -> str:
    body = markdown.markdown(md, extensions=["tables", "attr_list", "md_in_html", "sane_lists"])
    return (f'<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><title>Forecasting 2027 MLB Pitcher Strikeouts — report</title>'
            f"<style>{CSS}</style></head><body>\n{body}\n</body></html>\n")


def print_pdf(html_path: Path, pdf_path: Path) -> None:
    subprocess.run(["node", "scripts/print-pdf.mjs", html_path.resolve().as_uri(), str(pdf_path.resolve()), "letter"],
                   cwd=C.ROOT / "web", check=True)


def page_count(pdf: Path) -> int:
    out = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True, check=True).stdout
    return int(re.search(r"Pages:\s+(\d+)", out).group(1))


OVERFLOW_JS = """
import { chromium } from "@playwright/test";
const browser = await chromium.launch({ channel: "chrome" });
const page = await browser.newPage({ viewport: { width: 672, height: 1000 } });
await page.goto(process.argv[1], { waitUntil: "networkidle" });
await page.emulateMedia({ media: "print" });
const bad = await page.evaluate(() => {
  const out = [];
  const W = document.body.getBoundingClientRect().right + 0.5;
  for (const el of document.querySelectorAll("body *")) {
    const r = el.getBoundingClientRect();
    if (r.width === 0) continue;
    if (r.right > W || el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).overflowX !== "visible") {
      out.push(`${el.tagName.toLowerCase()} right=${Math.round(r.right)} scrollW=${el.scrollWidth} clientW=${el.clientWidth}: ${(el.textContent || "").slice(0, 60)}`);
    }
  }
  const imgs = [...document.images].filter((i) => !i.complete || i.naturalWidth === 0).map((i) => "broken image: " + i.getAttribute("src"));
  return out.concat(imgs);
});
await browser.close();
console.log(JSON.stringify(bad));
"""


def overflow_check(html_path: Path) -> list[str]:
    """Load the HTML at the printable width (7 in = 672 CSS px) and list elements that overflow it, plus broken images."""
    r = subprocess.run(["node", "--input-type=module", "-e", OVERFLOW_JS, html_path.resolve().as_uri()], cwd=C.ROOT / "web",
                       capture_output=True, text=True, check=True)
    return json.loads(r.stdout.strip().splitlines()[-1])


# ----------------------------------------------------------------------------- usability materials


def usability() -> None:
    USABILITY_DIR.mkdir(parents=True, exist_ok=True)
    N.doc = "docs/usability/test_script.md"
    f = pd.read_csv(ROOT / "results/forecasts_2027.csv", dtype={"pid": str})
    pick = f[f["role"] == "reliever"].sort_values(["projected_k", "pid"], ascending=[False, True]).iloc[0]
    pid = pick["pid"]
    q = lambda key, col, kind="f1": N(f"usab.{key}", FC27 + f"pid={pid}/{col}", kind)
    name = q("name", "name", "s")
    k, lo, hi = q("k", "projected_k"), q("lo", "pi80_lo"), q("hi", "pi80_hi")
    bf, rate = q("bf", "projected_bf", "i"), q("rate", "projected_k_rate", "r1")
    acc = pd.read_csv(ROOT / "results/predictions_2026_scored.csv", dtype={"pid": str})
    has26 = bool((acc["pid"] == pid).any())
    if has26:
        a26 = lambda key, col, kind="f1": N(f"usab.2026.{key}", PRED + f"pid={pid}/{col}", kind)
        row26 = (f"his 2026 row shows baseline {a26('A', 'A', 'i')} K, model {a26('D', 'D')} K and actual {a26('y', 'y_so', 'i')} K "
                 f"(80% range {a26('lo', 'pi80_lo')}–{a26('hi', 'pi80_hi')})")
    else:
        row26 = "he has no 2026 row (he was not eligible for 2026), so the overall comparison is the answer"
    lvl = N("cfg.level", "config#INTERVAL_LEVEL", "p0")
    d, a = N("t.D.mae", T26 + "D/mae"), N("t.A.mae", T26 + "A/mae")
    imp, lo95, hi95 = (N("t.paired.mean", T26 + "paired_vs_A/mean_improvement_k"), N("t.paired.lo", T26 + "paired_vs_A/bootstrap95/0"),
                       N("t.paired.hi", T26 + "paired_vs_A/bootstrap95/1"))
    n = N("t.n", T26 + "n", "i")
    (USABILITY_DIR / "test_script.md").write_text(f"""# Peer usability test: script

Generated by `pipeline/report.py` from the results files. Status: **not yet run.** No peer feedback has been received.

## Setup

- **Device:** the live app on a laptop (and, if possible, a phone). Start on the overview page (`#/`).
- **Length:** about 10 minutes per participant. One facilitator reads the tasks and takes notes, and does not help unless the
  participant is stuck for 2 minutes.
- **Consent:** "This tests the website, not you. You can stop at any time. I will note what you click and say, but not your name.
  May I start?" Record only a participant number.
- **Think aloud:** "Please say what you are looking for and what you expect to happen as you go."

## Test subject (chosen by a fixed rule)

The reliever is **the 2027 reliever with the highest projected strikeouts** in `results/forecasts_2027.csv`, with ties broken by
lower player ID. A typical visitor asks about a prominent pitcher, and a near-zero projection would make task 2 trivial.
Today that is **{name}**: projected {k} strikeouts, {lvl} range {lo}–{hi}, from {bf} batters faced at {rate} strikeouts per 100.

## Tasks

| # | Task (read aloud) | Success criteria | Target time |
|---|---|---|---|
| 1 | "Find {name}'s strikeout projection for 2027." | Reaches his row or page in View 2 and reads {k}. | ≤ 60 s |
| 2 | "What does the range next to it mean?" | Says, in their own words, that in about {round(C.INTERVAL_LEVEL * 10)} of 10 similar cases the actual total falls between {lo} and {hi}, and that it is not a guarantee. | ≤ 90 s |
| 3 | "How did the forecasts do against the simple baseline in 2026, overall and for this pitcher?" | Finds View 1 and states model {d} vs baseline {a} strikeouts (difference {imp}, 95% CI {lo95}–{hi95}, n = {n}). For the pitcher, {row26}. | ≤ 120 s |

## Probes after each task

- "What did you expect to find there?"
- "Was anything confusing or hard to read?"
- "How sure are you of your answer, from 1 to 5?"

## Recording

For each task, record success (yes / partial / no), time, errors (wrong page, wrong number) and quotes. Then give the participant
`feedback_form.md`. Each issue found goes into `revision_log.md` with the change made, or the reason for no change.
""")
    (USABILITY_DIR / "feedback_form.md").write_text("""# Peer usability test: feedback form

Participant number: ____  Device: laptop / phone / projector  Date: ________

Rate each statement from 1 (strongly disagree) to 5 (strongly agree).

| Statement | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| I could find a specific pitcher's 2027 projection quickly. | | | | | |
| I understood what the range (interval) next to a projection means. | | | | | |
| I could tell how the forecasts compared with the simple baseline in 2026. | | | | | |
| The words "batters faced" and "strikeout rate" were explained well enough. | | | | | |
| The charts were readable (text size, colours, labels). | | | | | |
| I would trust these numbers as a rough guide, not a guarantee. | | | | | |
| The presentation screens were easy to follow. | | | | | |

**Open questions**

1. What was the most confusing part of the site?
2. What would you change first?
3. Was anything missing that you expected to see?
4. Did any chart or number look wrong to you? Which one?
5. Any other comments?
""")
    log = USABILITY_DIR / "revision_log.md"
    log.write_text("""# Peer usability test: revision log

Each row records feedback from a usability session and what was changed in response. Entries are added only after a real
session, never invented.

| Date | Participant | Task / page | Feedback | Change made (commit) or reason for no change | Status |
|---|---|---|---|---|---|
| — | — | — | Pending: no peer feedback received yet | — | pending |
""")


# ----------------------------------------------------------------------------- main


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--screenshots", type=Path, default=REPORT_DIR / "img")
    ap.add_argument("--pdf", type=Path, default=REPORT_DIR / PDF_NAME)
    ap.add_argument("--html", type=Path, default=REPORT_DIR / "report.html")
    ap.add_argument("--no-pdf", action="store_true")
    args = ap.parse_args()

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    md = build_markdown(args.screenshots)
    html_path = args.html
    html_path.write_text(to_html(md))
    if html_path.resolve() == (REPORT_DIR / "report.html").resolve():  # the real build (a layout test elsewhere writes only HTML/PDF)
        usability()
        (REPORT_DIR / "report.md").write_text(md)
        (REPORT_DIR / "numbers.json").write_text(json.dumps(N.d, indent=1, default=str))
    problems = overflow_check(html_path)
    print(f"report.md / report.html written; {len(N.d)} numbers recorded; overflow check: {problems or 'none'}")
    if args.no_pdf:
        return
    print_pdf(html_path, args.pdf)
    pages = page_count(args.pdf)
    print(f"{args.pdf.name}: {pages} pages")
    if not 5 <= pages <= 10:
        raise SystemExit(f"page count {pages} is outside 5-10")


if __name__ == "__main__":
    main()
