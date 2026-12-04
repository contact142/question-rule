#!/usr/bin/env python3
"""Build deterministic SVG charts from data/results.csv using the standard library."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
from xml.sax.saxutils import escape


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "results.csv"
OUT = ROOT / "docs" / "img"

INK = "#172B2A"
MUTED = "#5B6862"
GRID = "#D9DED9"
PAPER = "#FBFAF6"
COLORS = {
    "none": "#A7B0AA",
    "short": "#2D6A58",
    "full": "#C47A43",
    "control": "#6E7F9B",
    "current": "#2D6A58",
}


def rows() -> list[dict[str, str]]:
    with DATA.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def text(x: float, y: float, value: str, *, size: int = 16, anchor: str = "start",
         weight: int = 400, color: str = INK) -> str:
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" '
        f'font-family="Inter,Segoe UI,Arial,sans-serif" font-size="{size}" '
        f'font-weight="{weight}" fill="{color}">{escape(value)}</text>'
    )


def base(title: str, desc: str, body: list[str], width: int = 1100, height: int = 620) -> str:
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="title desc" viewBox="0 0 {width} {height}">',
        f"<title id=\"title\">{escape(title)}</title>",
        f"<desc id=\"desc\">{escape(desc)}</desc>",
        f'<rect width="{width}" height="{height}" fill="{PAPER}"/>',
        *body,
        "</svg>",
        "",
    ])


def coverage_chart(data: list[dict[str, str]]) -> str:
    specs = [
        ("Pilot", "single_turn_2026_10_25", "claude_family"),
        ("Fable", "paired_2026_11_16", "fable"),
        ("Astra", "paired_2026_11_16", "astra"),
        ("Gemini 4", "paired_2026_11_17", "gemini_4_pooled"),
        ("Haiku", "small_model", "claude_haiku"),
    ]
    arms = ("none", "short", "full", "control")
    values = {
        (r["study"], r["model"], r["arm"]): float(r["value"])
        for r in data if r["metric"] == "coverage_of_3"
    }
    left, top, bottom, plot_h = 100, 135, 520, 360
    body = [
        text(70, 55, "Missing-consideration coverage", size=30, weight=700),
        text(70, 86, "Average planted considerations caught per answer (maximum 3)", size=17, color=MUTED),
    ]
    for tick in range(4):
        y = bottom - tick * plot_h / 3
        body.append(f'<line x1="{left}" y1="{y:.1f}" x2="1040" y2="{y:.1f}" stroke="{GRID}"/>')
        body.append(text(left - 15, y + 5, str(tick), size=14, anchor="end", color=MUTED))
    group_w, bar_w, gap = 178, 28, 8
    for group_index, (label, study, model) in enumerate(specs):
        gx = left + 34 + group_index * group_w
        shown = [arm for arm in arms if (study, model, arm) in values]
        total_w = len(shown) * bar_w + max(0, len(shown) - 1) * gap
        start = gx + (112 - total_w) / 2
        for index, arm in enumerate(shown):
            value = values[(study, model, arm)]
            h = value / 3 * plot_h
            x, y = start + index * (bar_w + gap), bottom - h
            body.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w}" height="{h:.1f}" rx="3" fill="{COLORS[arm]}"/>')
            body.append(text(x + bar_w / 2, y - 8, f"{value:.2f}", size=12, anchor="middle", weight=600))
        body.append(text(gx + 56, bottom + 30, label, size=15, anchor="middle", weight=600))
    legend_x = 335
    for index, arm in enumerate(arms):
        x = legend_x + index * 145
        body.append(f'<rect x="{x}" y="574" width="16" height="16" rx="2" fill="{COLORS[arm]}"/>')
        body.append(text(x + 24, 588, {"none": "No rule", "short": "Short", "full": "Full", "control": "Control"}[arm], size=14))
    return base(
        "Question Rule missing-consideration coverage",
        "Grouped bars compare no rule, short rule, full rule, and generic control across five small studies. Capable-model tests favor the rule; the Haiku test does not.",
        body,
    )


def mechanism_chart(data: list[dict[str, str]]) -> str:
    values = {
        (r["arm"], r["metric"]): float(r["value"])
        for r in data if r["study"] == "multi_turn_2026_11_18"
    }
    metrics = (("defects", "Net defects"), ("unlabeled", "Unlabeled assumptions"),
               ("handed_back", "Handed-back questions"))
    arms = ("none", "current", "control")
    left, bottom, plot_h = 100, 510, 330
    max_v = 0.36
    body = [
        text(70, 55, "Exact-current multi-turn tradeoff", size=30, weight=700),
        text(70, 86, "Lower is better · 24 cases × 2 repetitions · pooled across two graders", size=17, color=MUTED),
    ]
    for tick in (0.0, 0.1, 0.2, 0.3):
        y = bottom - tick / max_v * plot_h
        body.append(f'<line x1="{left}" y1="{y:.1f}" x2="1030" y2="{y:.1f}" stroke="{GRID}"/>')
        body.append(text(left - 15, y + 5, f"{tick:.1f}", size=14, anchor="end", color=MUTED))
    group_centers = (260, 555, 850)
    for center, (metric, label) in zip(group_centers, metrics):
        for index, arm in enumerate(arms):
            value = values[(arm, metric)]
            h = value / max_v * plot_h
            x, y = center - 74 + index * 56, bottom - h
            body.append(f'<rect x="{x}" y="{y:.1f}" width="38" height="{h:.1f}" rx="3" fill="{COLORS[arm]}"/>')
            body.append(text(x + 19, y - 8, f"{value:.3f}", size=12, anchor="middle", weight=600))
        body.append(text(center, bottom + 34, label, size=15, anchor="middle", weight=600))
    legend = (("none", "No rule"), ("current", "Exact-current"), ("control", "Generic control"))
    for index, (arm, label) in enumerate(legend):
        x = 350 + index * 170
        body.append(f'<rect x="{x}" y="572" width="16" height="16" rx="2" fill="{COLORS[arm]}"/>')
        body.append(text(x + 24, 586, label, size=14))
    return base(
        "Exact-current multi-turn tradeoff",
        "The exact-current block lowers unlabeled assumptions but raises handed-back questions, leaving net defects statistically unchanged.",
        body,
    )


def cost_chart(data: list[dict[str, str]]) -> str:
    values = {
        r["arm"]: float(r["value"])
        for r in data
        if r["study"] == "multi_turn_2026_11_18" and r["metric"] == "output_tokens"
    }
    arms = (("none", "No rule"), ("current", "Exact-current"), ("control", "Generic control"))
    left, bottom, plot_h, max_v = 145, 500, 330, 1800
    body = [
        text(70, 55, "Output length cost", size=30, weight=700),
        text(70, 86, "Mean provider-reported output tokens per completed reply", size=17, color=MUTED),
    ]
    for tick in (0, 500, 1000, 1500):
        y = bottom - tick / max_v * plot_h
        body.append(f'<line x1="{left}" y1="{y:.1f}" x2="1010" y2="{y:.1f}" stroke="{GRID}"/>')
        body.append(text(left - 15, y + 5, f"{tick:,}", size=14, anchor="end", color=MUTED))
    for index, (arm, label) in enumerate(arms):
        value = values[arm]
        h = value / max_v * plot_h
        x, y = 250 + index * 275, bottom - h
        body.append(f'<rect x="{x}" y="{y:.1f}" width="120" height="{h:.1f}" rx="5" fill="{COLORS[arm]}"/>')
        body.append(text(x + 60, y - 12, f"{value:,.0f}", size=18, anchor="middle", weight=700))
        body.append(text(x + 60, bottom + 32, label, size=16, anchor="middle", weight=600))
    body.append(text(550, 580, "Exact-current used 2.47× the output tokens of no rule", size=17, anchor="middle", weight=600, color="#8A4E2F"))
    return base(
        "Question Rule output length cost",
        "Exact-current replies averaged 1710 tokens, generic control 1050, and no rule 692.",
        body,
    )


def build() -> dict[Path, str]:
    data = rows()
    return {
        OUT / "coverage.svg": coverage_chart(data),
        OUT / "mechanism.svg": mechanism_chart(data),
        OUT / "cost.svg": cost_chart(data),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="fail if generated files differ")
    args = parser.parse_args()
    artifacts = build()
    if args.check:
        stale = [str(path.relative_to(ROOT)) for path, content in artifacts.items()
                 if not path.exists() or path.read_text(encoding="utf-8") != content]
        if stale:
            raise SystemExit("stale chart artifacts: " + ", ".join(stale))
        print(f"charts current: {len(artifacts)}")
        return 0
    OUT.mkdir(parents=True, exist_ok=True)
    for path, content in artifacts.items():
        path.write_text(content, encoding="utf-8")
        print(path.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
