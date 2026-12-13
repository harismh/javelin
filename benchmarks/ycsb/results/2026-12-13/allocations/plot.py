"""Plot the measured round ranges and medians from snapshots/rounds.csv."""
import argparse
import csv
from math import ceil
from pathlib import Path
from statistics import median

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--results", type=Path, default=Path(__file__).resolve().parent)
parser.add_argument("--allocators", action="store_true", help="Compare tuple leaf allocators")
parser.add_argument("--latency", action="store_true", help="Plot p99 latency in microseconds")
args = parser.parse_args()
output = args.results
SERIES = [("before", "Javelin before", "#687984", "s", "--"),
          ("datalevin", "Datalevin", "#238532", "^", "-"),
          ("javelin", "Javelin", "#c52e49", "o", "-")]
if args.allocators:
    SERIES = [("global", "Global list", "#687984", "s", "--"),
              ("local", "Worker list", "#286bb1", "^", "-"),
              ("javelin", "Default", "#c52e49", "o", "-")]
PATHS = [("pinned", "Pinned", "One snapshot for the entire run"),
         ("published", "Published", "Read @conn on each request"),
         ("fresh", "Fresh", "Call (d/db conn) on each request")]
INK, MUTED, GRID = "#202a31", "#475762", "#d4dade"
plt.rcParams["svg.hashsalt"] = "javelin-snapshots"

with (output / "snapshots/rounds.csv").open() as stream:
    rounds = list(csv.DictReader(stream))
widths = sorted({int(r["workers"]) for r in rounds})
metric = "p99_us" if args.latency else "reads_s"
engines = {s[0] for s in SERIES}
peak = max(float(row[metric]) for row in rounds if row["engine"] in engines)
step = ceil(peak / 140) * 20 if args.latency else max(100_000, ceil(peak / 340_000) * 50_000)
dense = len(widths) > 7

fig, axes = plt.subplots(1, 3, figsize=(12.6, 4.6), sharey=True)
fig.subplots_adjust(left=.064, right=.98, top=.72, bottom=.17, wspace=.16)
title = "Tuple allocation and reads per second" if args.allocators else "Datalog point reads per second"
if args.latency:
    title = "Datalog p99 latency in microseconds"
fig.text(.032, .91, title, weight="bold", color=INK, size=17)
counts = {key: sum(r["engine"] == key and r["path"] == "pinned" and r["workers"] == "1"
                   for r in rounds) for key, *_ in SERIES}
if args.allocators:
    assert len(set(counts.values())) == 1
    caption = f"{counts['javelin']} rounds per allocation strategy"
else:
    assert counts["before"] == counts["javelin"]
    caption = f"{counts['javelin']} rounds per Javelin build, {counts['datalevin']} for Datalevin"
fig.text(.032, .847, f"Median and range    /    {caption}", color=MUTED, size=11)
for ax, (path, title, subtitle) in zip(axes, PATHS):
    ax.text(0, 1.057, title, transform=ax.transAxes, weight="bold", color=INK, size=13)
    ax.text(0, .985, subtitle, transform=ax.transAxes, color=MUTED, size=10)
    pad = .45 if dense else .14
    ax.set(xlim=(-pad, len(widths) - 1 + pad), ylim=(0, 7.45 * step))
    ticks = [i for i, w in enumerate(widths) if len(widths) <= 8 or i == 0 or w % 2 == 0]
    ax.set_xticks(ticks, [str(widths[i]) for i in ticks])
    ticks_y = list(range(0, 7 * step, step))
    labels_y = [str(t) if t == 0 or args.latency else
                (f"{t / 1e6:g}M" if dense and t >= 1e6 else f"{t // 1000}k") for t in ticks_y]
    ax.set_yticks(ticks_y, labels_y)
    ax.tick_params(length=0, pad=7, colors=MUTED, labelsize=10)
    ax.set_xlabel("Workers", labelpad=7, color=MUTED, size=10)
    ax.spines[:].set_visible(False)
    ax.grid(axis="y", color=GRID, linewidth=.7)
    for engine, label, color, marker, style in SERIES:
        rates = [[float(r[metric]) for r in rounds if r["engine"] == engine and
                  r["path"] == path and int(r["workers"]) == width] for width in widths]
        assert all(len(x) == counts[engine] for x in rates)
        middle = [median(x) for x in rates]
        spread = [[abs(extreme(x) - median(x)) for x in rates] for extreme in (min, max)]
        ax.errorbar(range(len(widths)), middle, yerr=spread, color=color, capsize=2 if dense else 4,
                    elinewidth=1 if dense else 1.5, marker=marker, markersize=4 if dense else 7,
                    linewidth=2 if dense else 2.4, linestyle=style, label=label)
handles, labels = axes[0].get_legend_handles_labels()
fig.legend([h[0] for h in handles], labels, frameon=False, ncol=3, fontsize=11,
           labelcolor=INK, loc="upper right", bbox_to_anchor=(.985, .964), columnspacing=1.6)
out = output / ("allocators.svg" if args.allocators else "scaling.svg")
if args.latency:
    out = output / ("allocator-latency.svg" if args.allocators else "latency.svg")
fig.savefig(out, metadata={"Date": None})
out.write_text("\n".join(line.rstrip() for line in out.read_text().splitlines()) + "\n")
