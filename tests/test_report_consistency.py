"""The written report and the usability script must match the results files exactly.

pipeline/report.py records every printed number (source, format, value, text) in docs/report/numbers.json.
These tests re-read each source, re-format it, and check that the text still appears in the document,
then spot-check the headline numbers against the raw evaluation outputs independently.
Run:  .venv/bin/python -m pytest tests/test_report_consistency.py
"""
from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
from pathlib import Path

import pandas as pd
import pytest

from pipeline.report import fmt, resolve

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs" / "report"
NUMBERS = json.loads((REPORT / "numbers.json").read_text())
DOCS = {}


def doc(rel: str) -> str:
    if rel not in DOCS:
        DOCS[rel] = (ROOT / rel).read_text()
    return DOCS[rel]


def same(a, b) -> bool:
    if isinstance(a, bool) or isinstance(b, bool) or isinstance(a, str) or isinstance(b, str):
        return a == b
    return abs(float(a) - float(b)) <= 1e-9 * max(1.0, abs(float(a)))


@pytest.mark.parametrize("key", sorted(NUMBERS))
def test_number_matches_source_and_document(key):
    e = NUMBERS[key]
    v = resolve(e["source"])
    assert same(v, e["value"]), f"{key}: source now gives {v!r}, report used {e['value']!r} (re-run pipeline.report)"
    assert fmt(e["kind"], v) == e["text"], f"{key}: formatting changed"
    for rel in e["docs"]:
        text = doc(rel)
        assert e["text"] in text or html.escape(e["text"], quote=False) in text, f"{key}: '{e['text']}' not found in {rel}"


def test_headlines_against_raw_evaluation():
    ev = json.loads((ROOT / "results" / "evaluation.json").read_text())
    t = ev["test_2026"]
    md = doc("docs/report/report.md")
    for s in (f"{t['A']['mae']:.1f}", f"{t['D']['mae']:.1f}", f"{t['paired_vs_A']['mean_improvement_k']:.1f}",
              f"{t['paired_vs_A']['bootstrap95'][0]:.1f}", f"{t['paired_vs_A']['bootstrap95'][1]:.1f}", f"{t['n']:,}"):
        assert s in md, s
    assert f"n = {t['n']:,} eligible pitchers" in md


def test_headline_mae_recomputed_from_predictions():
    s = pd.read_csv(ROOT / "results" / "predictions_2026_scored.csv", dtype={"pid": str})
    s = s[s["target_status"].isin(["played", "verified_zero"])]
    mae_d = (s["D"] - s["y_so"]).abs().mean()
    mae_a = (s["A"] - s["y_so"]).abs().mean()
    assert f"{mae_d:.1f}" == NUMBERS["t.D.mae"]["text"]
    assert f"{mae_a:.1f}" == NUMBERS["t.A.mae"]["text"]
    d = (s["A"] - s["y_so"]).abs() - (s["D"] - s["y_so"]).abs()
    assert f"{d.mean():.1f}" == NUMBERS["t.paired.mean"]["text"]
    assert int((d > 0).sum()) == NUMBERS["t.paired.win"]["value"]
    assert int((d < 0).sum()) == NUMBERS["t.paired.loss"]["value"]


def test_required_sections_present():
    md = doc("docs/report/report.md")
    for h in ["## Executive summary", "## 1. Data preparation", "## 2. Exploratory analysis", "## 3. Visualization story",
              "## 4. Dashboard", "## 5. Evaluation", "## 6. Bias, ethics and limitations", "## 7. Findings", "## 8. Recommendation",
              "## 9. What was learned", "## References and data attribution"]:
        assert h in md, h
    assert "It is not a test of the mean" in md


def test_all_six_figures_embedded_and_exist():
    md = doc("docs/report/report.md")
    for f in sorted((ROOT / "figures").glob("fig*.png")):
        assert f"../../figures/{f.name}" in md, f.name
    assert len(re.findall(r'<figure class="fig">', md)) == 6


def test_no_email_addresses():
    for rel in ["docs/report/report.md", "docs/usability/test_script.md", "docs/usability/feedback_form.md", "docs/usability/revision_log.md"]:
        assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", doc(rel)), rel


def test_usability_reliever_follows_rule():
    f = pd.read_csv(ROOT / "results" / "forecasts_2027.csv", dtype={"pid": str})
    pick = f[f["role"] == "reliever"].sort_values(["projected_k", "pid"], ascending=[False, True]).iloc[0]
    script = doc("docs/usability/test_script.md")
    assert pick["name"] in script
    assert f"{pick['projected_k']:.1f}" in script
    assert "Pending: no peer feedback received yet" in doc("docs/usability/revision_log.md")


@pytest.mark.skipif(shutil.which("pdfinfo") is None, reason="pdfinfo not installed")
def test_pdf_page_count_in_range():
    pdf = REPORT / "strikeout_forecast_report.pdf"
    assert pdf.exists()
    out = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True, check=True).stdout
    pages = int(re.search(r"Pages:\s+(\d+)", out).group(1))
    assert 5 <= pages <= 10, pages
    assert pdf.stat().st_mtime >= (REPORT / "report.html").stat().st_mtime - 5, "PDF is older than the HTML; re-run pipeline.report"
