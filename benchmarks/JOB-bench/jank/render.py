#!/usr/bin/env python3
"""Plot JOB timings for Javelin, Datalevin, PostgreSQL and SQLite."""

import argparse
import csv
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator
from matplotlib.patches import Rectangle

ENGINES = [
    ("jank_ms", "Javelin", "#c52e49", "jank_median_seconds"),
    ("fc56446e_ms", "Datalevin", "#2ca02c", "jvm_median_seconds"),
    ("postgres_ms", "PostgreSQL", "#1f77b4", "postgres_seconds"),
    ("sqlite_lower_bound_ms", "SQLite", "#76549b", "sqlite_lower_bound_seconds"),
]
INK, MUTED, GRID = "#202a31", "#475762", "#d4dade"


def duration(ms, _):
    return f"{ms / 1000:g} s" if ms >= 1000 else f"{ms:g} ms"


def save(fig, out, stem):
    vector = out / f"{stem}.svg"
    fig.savefig(vector, format="svg", facecolor="white", metadata={"Date": None})
    vector.write_text("\n".join(line.rstrip() for line in vector.read_text().splitlines()) + "\n")
    fig.savefig(out / f"{stem}.png", dpi=160, facecolor="white")
    plt.close(fig)


def bounds(items):
    values = [sum(float(row[field]) for row in item) for field, *_ in ENGINES for item in items]
    return 10 ** math.floor(math.log10(min(values)) - .08), 10 ** math.ceil(math.log10(max(values)) + .04)


def panel(ax, items, lo, hi, variants=False):
    ax.set_yscale("log")
    ax.set_ylim(lo, hi)
    ticks = [10.0 ** i for i in range(-5, 9) if lo <= 10.0 ** i <= hi]
    ax.yaxis.set_major_locator(FixedLocator(ticks))
    ax.yaxis.set_major_formatter(FuncFormatter(duration))
    ax.yaxis.set_minor_locator(NullLocator())
    ax.tick_params(length=0, pad=5, colors=MUTED, labelsize=8.5)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=GRID, linewidth=.7)
    for side in ("top", "left", "right"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    width = .81 / len(ENGINES)
    for i, (field, engine, color, _) in enumerate(ENGINES):
        for x, group in enumerate(items):
            t = sum(float(row[field]) for row in group)
            statuses = {row["sqlite_status"] for row in group} if engine == "SQLite" else set()
            timeout = "timeout" in statuses
            pos = x + (i - (len(ENGINES) - 1) / 2) * width
            ax.bar(pos, t - lo, bottom=lo, color=color, width=width * .91,
                   hatch="////" if timeout else None, edgecolor="#39204e" if timeout else color,
                   linewidth=.4 if timeout else 0, zorder=2)
            if "different" in statuses:
                ax.plot(pos, t, marker="o", linestyle="none", ms=3.6, mew=.9,
                        mfc="white", mec="#361c50", zorder=3)
    ax.set_xlim(-.58, len(items) - .42)
    labels = [group[0]["query" if variants else "family"] for group in items]
    ax.set_xticks(range(len(items)), labels=labels, rotation=45 if variants else 0,
                  ha="right" if variants else "center")


def header(fig, summary, title, subtitle, note=None):
    height = fig.get_figheight()
    paired = "postgres_suite_seconds" in summary
    fig.text(.027, 1 - .39 / height, title, color=INK, fontsize=19, weight="bold")
    fig.text(.027, 1 - .68 / height, subtitle, color=MUTED, fontsize=10.5)
    for i, (_, label, color, key) in enumerate(ENGINES):
        x = .028 + i * .95 / len(ENGINES)
        y = 1 - 1.16 / height
        fig.add_artist(Rectangle((x, y), .008, .18 / height, transform=fig.transFigure, color=color))
        fig.text(x + .014, y, label, va="baseline", color=INK, weight="bold", fontsize=11.5)
        lower = "≥ " if label == "SQLite" else ""
        fig.text(x + .014, y - .25 / height, f"{lower}{summary[key]:.3f} s",
                 color=MUTED, fontsize=10.5)
    if note is None and paired:
        order = summary["measurement"]["schedule"]
        note = (f"Javelin and PostgreSQL show medians from {summary['timed_passes_per_engine']} {order} runs each. "
                "Datalevin and SQLite use December 6–7, 2026 results on the same M4 Pro. ")
    elif note is None:
        note = (f"Javelin ran in {len(summary['jank_suite_seconds'])} fresh processes. "
                "The other engines use December 6–7, 2026 results on the same M4 Pro. ")
    fig.text(.027, .33 / height, note + "Legend times cover all 113 queries.", fontsize=9, color=MUTED)
    fig.text(.027, .12 / height,
             f"Hatching marks {len(summary['sqlite_timeouts'])} SQLite timeouts counted at 60 s each. "
             f"Open circles mark results affected by {len(summary['sqlite_differences'])} differing SQLite answers "
             "with default LIKE behavior.", fontsize=9, color=MUTED)


def order_chart(out, consecutive, alternating):
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.35))
    fig.subplots_adjust(left=.07, right=.976, top=.71, bottom=.22, wspace=.23)
    fig.text(.026, .907, "JOB suite time by run order", fontsize=17, color=INK, weight="bold")
    fig.text(.026, .831, "Each point covers 113 queries after warm-up. Lower is faster. "
             "Each panel has its own time scale.", fontsize=10, color=MUTED)
    for ax, title, key in zip(axes, ("Javelin", "PostgreSQL 18.6"), ("jank", "postgres")):
        ax.set_title(title, loc="left", fontsize=12, color=INK, weight="bold", pad=7)
        for series, label, color, marker in [(consecutive, "Consecutive", "#23668d", "o"),
                                              (alternating, "Alternating", "#bd3a4e", "D")]:
            values = series[f"{key}_suite_seconds"]
            ax.plot(range(1, len(values)+1), values, color=color, label=label,
                    linewidth=1.8, marker=marker, markersize=5, markeredgecolor="white", markeredgewidth=.6)
        ax.set_ylim(bottom=0, top=ax.get_ylim()[1]*1.07)
        ax.set_xticks(range(1, consecutive["timed_passes_per_engine"] + 1))
        ax.set_xlabel("Measured pass", fontsize=9, color=INK)
        ax.yaxis.set_major_formatter(FuncFormatter(lambda s, _: f"{s:g} s"))
        ax.tick_params(length=0, pad=5, colors=MUTED, labelsize=9)
        ax.set_axisbelow(True)
        ax.grid(axis="y", color=GRID, linewidth=.7)
        for edge in ("left", "top", "right"):
            ax.spines[edge].set_visible(False)
        ax.spines["bottom"].set_color(GRID)
    fig.legend(*axes[0].get_legend_handles_labels(), ncol=2, loc="lower center",
               frameon=False, fontsize=10, labelcolor=INK)
    save(fig, out, "job-run-order")


def render(out, readme=False):
    source = out
    note = None
    if readme:
        # Keep the paired comparison intact. Only the README uses later Javelin timings.
        results = Path(__file__).resolve().parents[1] / "results"
        source = results / "2026-12-12-paired"
        study = json.loads((results / "job-encoding/evidence/four-arm-pairs.json").read_text())
        times = study["per_query_median_ns"]["candidate-encoded"]
        note = ("Javelin used compressed columns in six warm passes. Other engines use earlier "
                "runs on the same M4 Pro. ")
    with (source / "per-query.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    summary = json.loads((source / "summary.json").read_text())
    if readme:
        if set(times) != {row["query"] for row in rows}:
            raise ValueError("Compressed JOB query names differ from the paired study")
        for row in rows:
            row["jank_ms"] = times[row["query"]] / 1_000_000
        summary["jank_median_seconds"] = study["median_seconds"]["candidate-encoded"]
    groups = [[r for r in rows if int(r["family"]) == i] for i in range(1, 34)]
    if len(rows) != 113 or not all(groups):
        raise ValueError("Incomplete comparison")
    plt.rcParams.update({"font.family": "DejaVu Sans", "svg.fonttype": "none",
                         "svg.hashsalt": "javelin-job", "hatch.linewidth": .65})
    alternating = out / "alternating/summary.json"
    if not readme and alternating.is_file():
        order_chart(out, summary, json.loads(alternating.read_text()))
    fig, ax = plt.subplots(figsize=(16.4, 6.3))
    fig.subplots_adjust(left=.056, right=.986, top=.73, bottom=.19)
    header(fig, summary, "IMDb JOB latency by query family",
           "113 queries  ·  33 families  ·  Sum of per-query times on a logarithmic scale  ·  Lower is faster", note)
    panel(ax, groups, *bounds(groups))
    ax.set_xlabel("Query family", fontsize=10, color=INK, labelpad=8)
    if readme:
        save(fig, out, "job-compressed")
        return
    save(fig, out, "job-family-latency")

    fig, axes = plt.subplots(3, 1, figsize=(16.4, 11.2))
    fig.subplots_adjust(left=.058, right=.984, top=.821, bottom=.102, hspace=.52)
    header(fig, summary, "IMDb JOB latency for all 113 queries",
           "Original query variants in numeric family order  ·  All panels share a logarithmic scale  ·  Lower is faster")
    limits = bounds([[r] for r in rows])
    for ax, first in zip(axes, (1, 12, 23)):
        section = [[r] for r in rows if first <= int(r["family"]) < first + 11]
        panel(ax, section, *limits, variants=True)
        ax.set_title(f"Families {first}–{first + 10}", loc="left", fontsize=11, color=INK, pad=8, weight="bold")
    save(fig, out, "job-query-latency")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument("--readme", action="store_true",
                        help="Write the README chart from the archived JOB studies to this directory")
    args = parser.parse_args()
    render(args.results, args.readme)
