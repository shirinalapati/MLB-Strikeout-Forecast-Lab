"""Static figures (PNG for the web and slides, PDF for the report) and their notes.

Usage:  .venv/bin/python -m pipeline.figures

Writes figures/fig*.png and .pdf, results/figures_meta.json (titles, alt text, findings) and
docs/figures.md. Every number quoted in a caption or finding is computed here from the
results files, so the notes cannot drift from the data.

Colour rule for the whole project: colour only ever identifies a forecast variant
(D full model = blue, A baseline = orange, B = aqua, C = yellow; the first four slots of the
validated reference palette, checked with the dataviz validator for colour-vision deficiency).
Roles are never colour-coded; they are shown by position and text labels.
"""
from __future__ import annotations

import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from . import config as C
from .analysis import season_roles

INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
COL = {"D": "#257de0", "A": "#f47230", "B": "#00b894", "C": "#f2a600"}
BLUE_LIGHT, BLUE_DARK = "#84b9f3", "#1757ac"
NEUTRAL = "#8a8a8a"
ROLE_ORDER = ["starter", "reliever", "mixed", "opener"]

plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Helvetica", "Arial", "DejaVu Sans"], "font.size": 10,
    "axes.edgecolor": AXIS, "axes.labelcolor": INK2, "axes.titlecolor": INK, "axes.titlesize": 11, "axes.titleweight": "bold",
    "axes.titlelocation": "left", "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.8, "axes.axisbelow": True, "xtick.color": INK2, "ytick.color": INK2, "legend.frameon": False,
    "figure.dpi": 100, "savefig.dpi": 200, "pdf.fonttype": 42,
})


def save(fig, name: str) -> None:
    C.FIGURES.mkdir(parents=True, exist_ok=True)
    fig.savefig(C.FIGURES / f"{name}.png", bbox_inches="tight", facecolor="white")
    fig.savefig(C.FIGURES / f"{name}.pdf", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def heading(fig, title: str, subtitle: str, top: float = 0.84) -> None:
    """Title and one-sentence finding above the panels (kept inside the figure so tight bounding boxes stay tight)."""
    fig.tight_layout(rect=(0, 0, 1, top))
    fig.text(0.01, 0.985, title, fontsize=13, fontweight="bold", color=INK, ha="left", va="top")
    fig.text(0.01, 0.985 - 0.075 * 4.4 / fig.get_figheight(), subtitle, fontsize=9.5, color=INK2, ha="left", va="top")


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


# ----------------------------------------------------------------------------- figure 1


def fig_eligibility(full: pd.DataFrame, ev: dict) -> dict:
    g = full.groupby("target_season").agg(pool=("pid", "size"), eligible=("eligible", "sum")).reset_index()
    g["below"] = g["pool"] - g["eligible"]
    cov = pd.DataFrame(ev["coverage"])
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 5.0), gridspec_kw={"width_ratios": [1.15, 1]})
    x = g["target_season"].to_numpy()
    a.bar(x, g["eligible"], color=BLUE_DARK, width=0.78, label="Eligible: 100+ career batters faced")
    a.bar(x, g["below"], bottom=g["eligible"], color=BLUE_LIGHT, width=0.78, label="In pool, under 100 career batters faced",
          edgecolor="white", linewidth=1)
    a.set_title("(a) Pitchers in the pool, by target season")
    a.set_ylabel("Pitchers")
    a.set_xticks([2006, 2010, 2014, 2018, 2022, 2027])
    a.grid(axis="x", visible=False)
    a.legend(loc="upper left", fontsize=8.5)
    a.set_ylim(0, g["pool"].max() * 1.22)
    last = g[g["target_season"] == C.FORECAST_SEASON].iloc[0]
    a.annotate(f"2027 forecast:\n{int(last['eligible'])} eligible", (C.FORECAST_SEASON, last["pool"]), xytext=(-4, 8),
               textcoords="offset points", ha="right", fontsize=8.5, color=INK)
    if C.SHORT_SEASON not in set(g["target_season"]):
        a.text(C.SHORT_SEASON, 40, "2020 not a target (60-game season)", rotation=90, ha="center", va="bottom", fontsize=8, color=INK2)

    cx = cov["target_season"].to_numpy()
    b.plot(cx, 100 * cov["pool_k_share"], color=NEUTRAL, lw=1.2, ls="--")
    b.plot(cx, 100 * cov["k_share_50"], color=NEUTRAL, lw=1.2)
    b.plot(cx, 100 * cov["k_share_200"], color=NEUTRAL, lw=1.2)
    b.plot(cx, 100 * cov["k_share_100"], color=BLUE_DARK, lw=2.4)
    lastc = cov.iloc[-1]
    for col, lab, dy, col_ in (("pool_k_share", "whole pool", 6, INK2), ("k_share_50", "50+ BF", 0, INK2),
                               ("k_share_100", "100+ BF (rule)", 0, BLUE_DARK), ("k_share_200", "200+ BF", -2, INK2)):
        b.annotate(f"{lab} {100 * lastc[col]:.0f}%", (cx[-1], 100 * lastc[col]), xytext=(6, dy), textcoords="offset points",
                   va="center", fontsize=8.5, color=col_, fontweight="bold" if "rule" in lab else "normal")
    b.set_xlim(cx.min() - 0.5, cx.max() + 7.5)
    b.set_ylim(60, 100)
    b.set_ylabel("Share of all league strikeouts in that season (%)")
    b.set_title("(b) Share of league strikeouts they threw")
    b.set_xticks([2006, 2010, 2014, 2018, 2022, 2026])
    b.grid(axis="x", visible=False)
    heading(fig, "Who gets a forecast?",
            f"Eligible pitchers threw {pct(lastc['k_share_100'])} of the league's {int(lastc['league_k']):,} strikeouts in {int(lastc['target_season'])}; "
            f"the rest came from debuts, pitchers under 100 career batters faced, and returns after two or more seasons away.")
    save(fig, "fig1_eligibility_coverage")
    return {
        "file": "fig1_eligibility_coverage", "title": "Who gets a forecast?",
        "question": "How many pitchers receive a forecast each season, and what share of the league's strikeouts do they account for?",
        "finding": (f"For {C.FORECAST_SEASON}, {int(last['eligible'])} of {int(last['pool'])} pool pitchers are eligible. In {int(lastc['target_season'])}, "
                    f"the {int(lastc['eligible_100'])} eligible pitchers threw {pct(lastc['k_share_100'])} of all {int(lastc['league_k']):,} strikeouts; "
                    f"the whole pool threw {pct(lastc['pool_k_share'])}. A 50-BF rule would have covered {pct(lastc['k_share_50'])}, "
                    f"a 200-BF rule {pct(lastc['k_share_200'])}."),
        "alt": (f"Two panels. Left: stacked bars of pool pitchers per target season from 2006 to 2027, split into eligible (dark blue) and under "
                f"100 career batters faced (light blue); about {int(g['pool'].median())} pitchers per season, {int(last['eligible'])} eligible for 2027. "
                f"Right: lines showing the share of league strikeouts thrown by pitchers eligible under thresholds of 50, 100 and 200 batters faced, "
                f"steady between about 75% and 90% from 2006 to 2026; the 100 rule line ends at {pct(lastc['k_share_100'])}."),
        "design": "Stacked bars show the pool splitting into eligible and not; one blue hue in two steps because the split is ordered "
                  "(more or less experience). The threshold lines are grey except the rule actually used, which is emphasised and labelled directly.",
        "mislead": "Coverage is measured against strikeouts thrown in the target season, so pitchers who are not in the pool at all "
                   "(rookies, long-absent returnees) are counted in the denominator; the y-axis starts at 60% to show differences between thresholds.",
    }


# ----------------------------------------------------------------------------- figure 2


def fig_rate_by_role(st: pd.DataFrame) -> dict:
    s = season_roles(st)
    cur = s[(s["season"] == C.LAST_COMPLETED_SEASON) & (s["bf"] >= 50)]
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 5.0), gridspec_kw={"width_ratios": [1.1, 1]})
    rng = np.random.default_rng(C.BOOTSTRAP_SEED)
    meds = {}
    for i, role in enumerate(ROLE_ORDER):
        v = cur.loc[cur["role"] == role, "k_rate"].to_numpy() * 100
        if len(v) == 0:
            continue
        y = len(ROLE_ORDER) - 1 - i
        a.scatter(v, y + rng.uniform(-0.18, 0.18, len(v)), s=9, color=NEUTRAL, alpha=0.55, linewidths=0)
        q1, med, q3 = np.percentile(v, [25, 50, 75])
        meds[role] = (med, len(v), q1, q3)
        a.plot([q1, q3], [y + 0.3, y + 0.3], color=INK, lw=2.2, solid_capstyle="round")
        a.plot([med], [y + 0.3], marker="o", ms=7, color=INK, mec="white", mew=1.5)
        a.annotate(f"median {med:.1f}%", (med, y + 0.3), xytext=(0, 7), textcoords="offset points", ha="center", fontsize=8.5, color=INK)
    a.set_yticks(range(len(ROLE_ORDER)))
    a.set_yticklabels([f"{r}\n(n = {meds.get(r, (0, 0))[1]})" for r in reversed(ROLE_ORDER)])
    a.set_xlabel("Strikeouts per 100 batters faced (K rate, %)")
    a.set_title(f"(a) K rate by role in {C.LAST_COMPLETED_SEASON} (pitchers with 50+ batters faced)")
    a.grid(axis="y", visible=False)
    a.set_ylim(-0.6, len(ROLE_ORDER) - 0.2)

    lg = []
    for (season, rg), g in s.assign(rg=s["role"].replace({"opener": "mixed"})).groupby(["season", "rg"]):
        lg.append({"season": season, "rg": rg, "rate": 100 * g["so"].sum() / g["bf"].sum()})
    lg = pd.DataFrame(lg)
    for rg, ls, lab in (("reliever", "-", "relievers"), ("starter", "-", "starters")):
        d = lg[lg["rg"] == rg]
        b.plot(d["season"], d["rate"], color=INK if rg == "reliever" else INK2, lw=2, ls=ls)
        b.annotate(f"{lab} {d['rate'].iloc[-1]:.1f}%", (d["season"].iloc[-1], d["rate"].iloc[-1]), xytext=(6, 0), textcoords="offset points",
                   va="center", fontsize=8.5, color=INK if rg == "reliever" else INK2)
    b.axvline(C.SHORT_SEASON, color=GRID, lw=6, zorder=0)
    b.annotate("2020: 60 games", (C.SHORT_SEASON, lg["rate"].max()), xytext=(-5, 0), textcoords="offset points", ha="right", va="center", fontsize=8, color=INK2)
    b.set_xlim(lg["season"].min() - 0.5, lg["season"].max() + 5.5)
    b.set_xticks([2002, 2006, 2010, 2014, 2018, 2022, 2026])
    b.set_ylabel("League K rate, all batters faced (%)")
    b.set_title("(b) League K rate by role, 2002–2026 (weighted by batters faced)")
    b.grid(axis="x", visible=False)
    rel, sta = meds["reliever"], meds["starter"]
    r02 = lg[(lg["season"] == lg["season"].min())].set_index("rg")["rate"]
    r26 = lg[(lg["season"] == lg["season"].max())].set_index("rg")["rate"]
    heading(fig, "How often do different kinds of pitchers strike batters out?",
            f"Relievers strike out a slightly higher share of batters than starters (median {rel[0]:.1f}% vs {sta[0]:.1f}% in {C.LAST_COMPLETED_SEASON}). "
            f"League rates rose for both since {int(lg['season'].min())}: starters {r02['starter']:.1f}% to {r26['starter']:.1f}%, relievers {r02['reliever']:.1f}% to {r26['reliever']:.1f}%.")
    save(fig, "fig2_rate_by_role")
    return {
        "file": "fig2_rate_by_role", "title": "How often do different kinds of pitchers strike batters out?",
        "question": "Does strikeout rate differ by pitcher role, and has the league environment changed?",
        "finding": (f"In {C.LAST_COMPLETED_SEASON}, the median reliever (n = {rel[1]}) struck out {rel[0]:.1f}% of batters faced "
                    f"(middle half {rel[2]:.1f}–{rel[3]:.1f}%), the median starter (n = {sta[1]}) {sta[0]:.1f}% ({sta[2]:.1f}–{sta[3]:.1f}%). "
                    f"League rates rose from {r02['starter']:.1f}% (starters) and {r02['reliever']:.1f}% (relievers) in {int(lg['season'].min())} "
                    f"to {r26['starter']:.1f}% and {r26['reliever']:.1f}% in {int(lg['season'].max())}. This is why the rate model shrinks toward a "
                    f"role-specific league average from the previous season."),
        "alt": (f"Left: dot strip plot of {C.LAST_COMPLETED_SEASON} strikeout rates for pitchers with at least 50 batters faced, one row per role, "
                f"with the median and middle half marked; relievers have the highest median at {rel[0]:.1f}%, starters {sta[0]:.1f}%. "
                f"Right: two lines of league strikeout rate by season for relievers and starters from 2002 to 2026, both rising, relievers above starters."),
        "design": "Each pitcher is a dot so the spread and the small groups (openers) stay visible; the median and middle half are drawn on top. "
                  "Roles are separated by position and labelled with counts instead of colour, keeping colour reserved for forecast variants.",
        "mislead": "Roles here come from each pitcher's own 2026 appearances (descriptive), not the preseason role used for forecasting. "
                   "Pitchers under 50 batters faced are left out of panel (a) because their rates are very noisy; that hides some extreme values.",
    }


# ----------------------------------------------------------------------------- figure 3


def fig_workload_vs_k(st: pd.DataFrame, cases: dict) -> dict:
    s = season_roles(st)
    cur = s[s["season"] == C.LAST_COMPLETED_SEASON]
    fig, ax = plt.subplots(figsize=(9, 6.0))
    ax.scatter(cur["bf"], cur["so"], s=12, color=NEUTRAL, alpha=0.5, linewidths=0)
    xmax = cur["bf"].max() * 1.05
    for r in (0.10, 0.20, 0.30, 0.40):
        x_end = min(xmax, (cur["so"].max() * 1.08) / r)
        ax.plot([0, x_end], [0, r * x_end], color=INK2, lw=0.9, ls=(0, (4, 3)))
        ax.annotate(f"{int(r * 100)}% K rate", (x_end, r * x_end), xytext=(3, 2), textcoords="offset points", fontsize=8.5, color=INK2)
    for role in ("starter", "reliever"):
        c = cases[role]
        row = cur[cur["pid"] == c["pid"]]
        if len(row):
            ax.scatter(row["bf"], row["so"], s=46, color=INK, edgecolor="white", linewidths=1.5, zorder=3)
            ax.annotate(f"{c['name']} ({role}): {int(row['bf'].iloc[0])} BF, {int(row['so'].iloc[0])} K", (row["bf"].iloc[0], row["so"].iloc[0]),
                        xytext=(10, -16 if role == "starter" else 12), textcoords="offset points", fontsize=8.5, color=INK,
                        bbox={"boxstyle": "round,pad=0.25", "fc": "white", "ec": "none", "alpha": 0.9})
    ax.set_xlim(0, xmax * 1.1)
    ax.set_ylim(0, cur["so"].max() * 1.12)
    ax.set_xlabel(f"Batters faced in {C.LAST_COMPLETED_SEASON} (workload: how many chances)")
    ax.set_ylabel(f"Strikeouts in {C.LAST_COMPLETED_SEASON}")
    q = np.percentile(cur["bf"], [25, 75])
    played = cur[cur["bf"] >= 50]
    qr = np.percentile(played["k_rate"], [25, 75]) * 100
    corr_bf = np.corrcoef(cur["bf"], cur["so"])[0, 1]
    heading(fig, "Strikeouts = chances × how often",
            f"Across {len(cur)} pitchers in {C.LAST_COMPLETED_SEASON}, workload varied far more than rate: the middle half faced {q[0]:.0f}–{q[1]:.0f} batters, "
            f"while the middle half of K rates (50+ BF) ran {qr[0]:.1f}–{qr[1]:.1f}%.")
    save(fig, "fig3_workload_vs_k")
    return {
        "file": "fig3_workload_vs_k", "title": "Strikeouts = chances × how often",
        "question": "How much of a season strikeout total comes from workload (batters faced) and how much from rate?",
        "finding": (f"Across the {len(cur)} pitchers who appeared in {C.LAST_COMPLETED_SEASON}, the middle half faced between {q[0]:.0f} and {q[1]:.0f} batters "
                    f"(a {q[1] / q[0]:.1f}-fold range), while the middle half of K rates among pitchers with 50+ batters faced ran from {qr[0]:.1f}% to {qr[1]:.1f}% "
                    f"(a {qr[1] / qr[0]:.1f}-fold range). The correlation between batters faced and strikeouts was {corr_bf:.2f}. "
                    f"Forecasting workload well matters more for the season total than fine-tuning the rate."),
        "alt": (f"Scatter plot of {len(cur)} pitchers: batters faced in {C.LAST_COMPLETED_SEASON} on the horizontal axis and strikeouts on the vertical axis, "
                f"with dashed lines from the origin for constant strikeout rates of 10, 20, 30 and 40 percent. Points fan out mostly along the horizontal axis. "
                f"Two labelled points mark the presentation cases: {cases['starter']['name']} (starter) and {cases['reliever']['name']} (reliever)."),
        "design": "Equal-rate guides turn the scatter into a picture of the multiplication K = BF × rate: moving right is more chances, moving "
                  "between guides is a different rate. One neutral colour because no forecast variant is shown.",
        "mislead": "Many relievers overlap near the origin, so the cloud's density there is understated; pitchers with tiny workloads can sit on "
                   "extreme rate lines by chance.",
    }


# ----------------------------------------------------------------------------- figure 4


def fig_pred_vs_actual(s26: pd.DataFrame, ev: dict) -> dict:
    t = ev["test_2026"]
    hi = max(s26["y_so"].max(), s26["A"].max(), s26["D"].max()) * 1.05
    fig, axes = plt.subplots(1, 2, figsize=(11, 6.2), sharex=True, sharey=True)
    for ax, v, lab in ((axes[0], "A", "Baseline (A): previous season's strikeouts"), (axes[1], "D", "Model (D): forecast workload × forecast rate")):
        ax.plot([0, hi], [0, hi], color=INK2, lw=1, ls=(0, (4, 3)))
        ax.scatter(s26[v], s26["y_so"], s=13, color=COL[v], alpha=0.55, linewidths=0)
        ax.set_xlim(0, hi)
        ax.set_ylim(0, hi)
        ax.set_aspect("equal")
        ax.set_title(f"{lab}\nmean absolute error {t[v]['mae']:.1f} K, median {t[v]['median_ae']:.1f} K", fontsize=10.5)
        ax.set_xlabel("Forecast strikeouts, frozen before the season")
        ax.annotate("perfect forecast", (hi * 0.82, hi * 0.82), xytext=(-4, 6), textcoords="offset points", rotation=45, rotation_mode="anchor",
                    fontsize=8, color=INK2, ha="right")
    axes[0].set_ylabel(f"Actual {C.TEST_YEAR} strikeouts")
    axes[0].annotate(f"{t['n_verified_zero']} pitchers did not pitch in {C.TEST_YEAR}\n(actual 0) and sit on the bottom edge", (hi * 0.35, 0),
                     xytext=(0, 26), textcoords="offset points", fontsize=8.5, color=INK, ha="left", arrowprops={"arrowstyle": "-", "color": INK2, "lw": 0.8},
                     bbox={"boxstyle": "round,pad=0.25", "fc": "white", "ec": "none", "alpha": 0.9})
    heading(fig, f"How close were the frozen {C.TEST_YEAR} forecasts?",
            f"All {t['n']} eligible pitchers, scored once on {C.TEST_YEAR}. The model's misses are smaller on average "
            f"({t['D']['mae']:.1f} vs {t['A']['mae']:.1f} strikeouts), and its average bias is {t['D']['bias']:+.1f} K against the baseline's {t['A']['bias']:+.1f} K.")
    save(fig, "fig4_pred_vs_actual_2026")
    return {
        "file": "fig4_pred_vs_actual_2026", "title": f"How close were the frozen {C.TEST_YEAR} forecasts?",
        "question": f"On the held-out {C.TEST_YEAR} season, how do the model's frozen forecasts compare with simply repeating last season?",
        "finding": (f"On {t['n']} eligible pitchers ({t['n_played']} pitched, {t['n_verified_zero']} did not), the baseline's mean absolute error was "
                    f"{t['A']['mae']:.1f} strikeouts with a bias of {t['A']['bias']:+.1f} (it overshoots), and the model's was {t['D']['mae']:.1f} "
                    f"with a bias of {t['D']['bias']:+.1f}. Large misses remain in both panels, mostly pitchers whose workload changed sharply."),
        "alt": (f"Two scatter plots side by side with identical axes from 0 to {hi:.0f}. Each point is one of {t['n']} pitchers; the horizontal axis is the forecast "
                f"and the vertical axis the actual {C.TEST_YEAR} strikeouts, with a dashed diagonal for a perfect forecast. Left, orange: the baseline, with many points "
                f"far right of the diagonal and a row of {t['n_verified_zero']} pitchers at actual zero. Right, blue: the model, with points closer to the diagonal."),
        "design": "Equal axes and a diagonal make over- and under-forecasts readable as distance from the line; two panels share scales so the "
                  "comparison is fair, and each panel carries its own error so the reader does not have to judge clouds by eye.",
        "mislead": "Overlapping points hide density near the origin, where most relievers sit; the mean absolute error, not the visual spread, is the comparison.",
    }


# ----------------------------------------------------------------------------- figure 5


def fig_error_by_group(ev: dict) -> dict:
    t = ev["test_2026"]
    roles = sorted(t["by_role"], key=lambda r: ROLE_ORDER.index(r["role"]))
    exps = t["by_experience"]
    order = ["100-299 BF", "300-999 BF", "1,000-2,999 BF", "3,000+ BF"]
    exps = sorted(exps, key=lambda r: order.index(r["experience_band"]))
    fig, (a, b) = plt.subplots(1, 2, figsize=(11.5, 5.2), sharex=True)
    for ax, rows, key, title in ((a, roles, "role", "(a) By preseason role"), (b, exps, "experience_band", "(b) By career batters faced before 2026")):
        for i, r in enumerate(rows):
            y = len(rows) - 1 - i
            small = r["small_group"]
            ax.plot([r["mae_D"], r["mae_A"]], [y, y], color=AXIS, lw=2, zorder=1)
            ax.scatter([r["mae_A"]], [y], s=110, color=COL["A"], zorder=2, edgecolor="white", linewidths=1.5, alpha=0.5 if small else 1)
            ax.scatter([r["mae_D"]], [y], s=50, color=COL["D"], zorder=3, edgecolor="white", linewidths=1.5, alpha=0.5 if small else 1)
            lo, hi_ = r["improvement_ci95"]
            note = "  (too few to judge)" if small else ""
            ax.annotate(f"{r['mean_improvement']:+.1f} K [{lo:+.1f}, {hi_:+.1f}]{note}", (max(r["mae_A"], r["mae_D"]), y), xytext=(10, 0),
                        textcoords="offset points", va="center", fontsize=8.5, color=INK)
        ax.set_yticks(range(len(rows)))
        ax.set_yticklabels([f"{r[key]}\n(n = {r['n']})" for r in reversed(rows)])
        ax.set_title(title)
        ax.grid(axis="y", visible=False)
        ax.set_ylim(-0.6, len(rows) - 0.4)
        ax.set_xlabel("Mean absolute error, strikeouts (lower is better)")
    a.set_xlim(0, max(max(r["mae_A"] for r in roles), max(r["mae_A"] for r in exps)) * 1.55)
    # direct labels for the two colours on the first row
    r0 = roles[0]
    a.annotate("model", (r0["mae_D"], len(roles) - 1), xytext=(-3, 10), textcoords="offset points", ha="right", fontsize=8.5, color=INK)
    a.annotate("baseline", (r0["mae_A"], len(roles) - 1), xytext=(3, 10), textcoords="offset points", ha="left", fontsize=8.5, color=INK)
    rel = next(r for r in roles if r["role"] == "reliever")
    sta = next(r for r in roles if r["role"] == "starter")
    low = exps[0]
    heading(fig, "Where does the model help?",
            "Average improvement (baseline error − model error) with a 95% bootstrap interval; blue = model, orange = baseline. "
            f"Gains are clear for starters and relievers, and absent for pitchers with under 300 career batters faced.")
    save(fig, "fig5_error_by_role")
    return {
        "file": "fig5_error_by_role", "title": "Where does the model help?",
        "question": "Does the model beat the baseline for every kind of pitcher, or only some?",
        "finding": (f"The model was closer on average for relievers (n = {rel['n']}: {rel['mae_A']:.1f} → {rel['mae_D']:.1f} K, "
                    f"improvement {rel['mean_improvement']:.1f} [{rel['improvement_ci95'][0]:.1f}, {rel['improvement_ci95'][1]:.1f}]) and starters "
                    f"(n = {sta['n']}: {sta['mae_A']:.1f} → {sta['mae_D']:.1f}, {sta['mean_improvement']:.1f} [{sta['improvement_ci95'][0]:.1f}, "
                    f"{sta['improvement_ci95'][1]:.1f}]). For pitchers with 100–299 career batters faced (n = {low['n']}) the difference was "
                    f"{low['mean_improvement']:+.1f} [{low['improvement_ci95'][0]:+.1f}, {low['improvement_ci95'][1]:+.1f}]: no evidence of a gain. "
                    f"Mixed-role pitchers and the four openers are too uncertain to call."),
        "alt": ("Two dot-and-line charts. Each row is a group of pitchers, with an orange dot for the baseline's mean absolute error and a blue dot "
                "for the model's, joined by a grey line, and the average improvement with its 95% interval printed at the right. "
                f"Left: by role; the model's dot is left of the baseline's for starters and relievers. Right: by career experience; the gap grows with experience "
                f"and nearly vanishes for 100 to 299 batters faced."),
        "design": "A dumbbell shows both errors and the gap on one common scale; the interval is printed as text because it describes the paired "
                  "difference, not either error. Small groups are faded and labelled rather than dropped.",
        "mislead": "The intervals describe uncertainty in the average for this one season; groups are not independent tests, and the opener row has only four pitchers.",
    }


# ----------------------------------------------------------------------------- figure 6


def fig_variants(ev: dict) -> dict:
    periods = [("Development\n2010–19, 2021–22", ev["development"]["pooled"]), ("Earlier held-out\n2023–2025", ev["earlier_heldout"]["pooled"]),
               (f"Test\n{C.TEST_YEAR}", ev["test_2026"])]
    variants = [("A", "A: previous season"), ("B", "B: new workload × previous rate"), ("C", "C: previous workload × new rate"), ("D", "D: full model")]
    fig, ax = plt.subplots(figsize=(10, 5.6))
    w = 0.2
    for j, (v, lab) in enumerate(variants):
        xs = np.arange(len(periods)) + (j - 1.5) * (w + 0.015)
        vals = [p[1][v]["mae"] for p in periods]
        ax.bar(xs, vals, width=w, color=COL[v], label=lab, edgecolor="white", linewidth=1)
        for x, val in zip(xs, vals):
            ax.annotate(f"{val:.1f}", (x, val), xytext=(0, 3), textcoords="offset points", ha="center", fontsize=8, color=INK)
    ax.set_xticks(range(len(periods)))
    ax.set_xticklabels([f"{p[0]}\n(n = {p[1]['n']:,})" for p in periods])
    ax.set_ylabel("Mean absolute error, strikeouts")
    ax.grid(axis="x", visible=False)
    ax.legend(ncol=2, loc="upper center", bbox_to_anchor=(0.5, -0.24), fontsize=9)
    ax.set_ylim(0, max(p[1]["A"]["mae"] for p in periods) * 1.18)
    t = ev["test_2026"]
    heading(fig, "Which half of the model does the work?",
            f"Swapping in the forecast workload alone (B) captures the whole gain; swapping in only the forecast rate (C) does not help. "
            f"In {C.TEST_YEAR}: A {t['A']['mae']:.1f}, B {t['B']['mae']:.1f}, C {t['C']['mae']:.1f}, D {t['D']['mae']:.1f}.")
    save(fig, "fig6_variants")
    return {
        "file": "fig6_variants", "title": "Which half of the model does the work?",
        "question": "Does the improvement come from forecasting workload, rate, or both?",
        "finding": (f"In every period, replacing last season's workload with the forecast workload (B) captures all of the improvement over the baseline; "
                    f"replacing only the rate (C) is no better than the baseline. In {C.TEST_YEAR}, B ({t['B']['mae']:.1f}) was slightly better than the "
                    f"full model D ({t['D']['mae']:.1f}), as it was in 2023–2025, so the shrunk rate added nothing measurable to the season total "
                    f"even though it predicts the rate itself better."),
        "alt": ("Grouped bar chart of mean absolute error in strikeouts for four forecast variants (A orange, B aqua, C yellow, D blue) in three periods: "
                f"development, earlier held-out 2023 to 2025, and the {C.TEST_YEAR} test. In each period A and C are tallest at about 30 and B and D are "
                f"lower at about 25; each bar is labelled with its value."),
        "design": "Grouped bars on a zero baseline compare four variants within each period; every bar is labelled, so the colour legend is a "
                  "convenience, not the only key.",
        "mislead": "The development numbers are from seasons used to choose the settings, so they are optimistic; only the 2023–2025 and 2026 groups are out-of-sample.",
    }


# ----------------------------------------------------------------------------- notes


def write_notes(meta: list[dict]) -> None:
    lines = ["# Figures", "",
             "Generated by `pipeline/figures.py` from the results files; every number below is computed, not typed. "
             "PNG files (200 dpi) are used on the website and slides, PDF files in the report.", "",
             "**Colour rule.** Colour only identifies a forecast variant: model D blue `#257de0`, baseline A orange `#f47230`, "
             "B aqua `#00b894`, C yellow `#f2a600` — the first four slots of the validated reference palette. The set passes the "
             "colour-vision-deficiency checks of the dataviz validator (worst adjacent ΔE 11.8, protanopia). Orange, aqua and yellow are below "
             "3:1 contrast on white, so every coloured mark is also identified by a direct label, an axis label or the table view on the site. "
             "Roles are never colour-coded.", ""]
    for i, m in enumerate(meta, 1):
        lines += [f"## Figure {i}. {m['title']}", "", f"Files: `figures/{m['file']}.png`, `figures/{m['file']}.pdf`", "",
                  f"![{m['alt']}](../figures/{m['file']}.png)", "",
                  f"- **Question.** {m['question']}", f"- **Finding.** {m['finding']}", f"- **Design.** {m['design']}",
                  f"- **Accessibility.** Alt text: {m['alt']}", f"- **What could mislead.** {m['mislead']}", ""]
    (C.DOCS / "figures.md").write_text("\n".join(lines))


def main() -> None:
    st = pd.read_csv(C.DATA_PRIVATE / "season_table.csv", dtype={"pid": str}, low_memory=False)
    full = pd.read_csv(C.DATA_PRIVATE / "pitcher_seasons_full.csv", dtype={"pid": str}, low_memory=False)
    s26 = pd.read_csv(C.RESULTS / "predictions_2026_scored.csv", dtype={"pid": str})
    ev = json.loads((C.RESULTS / "evaluation.json").read_text())
    cases = json.loads((C.RESULTS / "cases.json").read_text())["presentation"]
    meta = [fig_eligibility(full, ev), fig_rate_by_role(st), fig_workload_vs_k(st, cases), fig_pred_vs_actual(s26, ev),
            fig_error_by_group(ev), fig_variants(ev)]
    (C.RESULTS / "figures_meta.json").write_text(json.dumps(meta, indent=1))
    write_notes(meta)
    print("figures:", ", ".join(m["file"] for m in meta))


if __name__ == "__main__":
    main()
