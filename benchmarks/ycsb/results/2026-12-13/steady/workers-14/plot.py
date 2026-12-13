"""Rebuild the Datalog C scaling chart from steady.py verify output."""
import csv
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

ROOT = Path(__file__).resolve().parent
SERIES = [("javelin", "Javelin", "o", "#c52e49"),
          ("datalevin", "Datalevin", "^", "#218245")]
WORKERS = range(1, 15)
INK, MUTED, GRID = "#202a31", "#475762", "#dce3e7"
plt.rcParams.update({"svg.hashsalt": "javelin-datalog-14", "text.color": INK})

with (ROOT / "summary.csv").open() as stream:
    results = {(r["engine"], int(r["workers"])): r for r in csv.DictReader(stream)}
windows = defaultdict(list)
with (ROOT / "windows.csv").open() as stream:
    for row in csv.DictReader(stream):
        windows[row["engine"], int(row["workers"])].append(float(row["ops_s"]) / 1e6)

fig, (rates, tails) = plt.subplots(2, 1, figsize=(10.4, 7.5), sharex=True,
                                   height_ratios=[1.3, 1])
fig.subplots_adjust(left=.076, right=.972, bottom=.116, top=.79, hspace=.38)
fig.text(.035, .927, "YCSB C  ·  Datalog point reads", fontsize=19, weight="bold")
fig.text(.035, .876, "15 seconds per worker count   ·   Whiskers show the range across three 5-second windows",
         fontsize=11, color=MUTED)
rates.set_title("Million reads per second", loc="left", pad=10, weight="bold")
tails.set_title("99th percentile latency (µs)", loc="left", pad=10, weight="bold")

for engine, label, marker, color in SERIES:
    rows = [results[engine, n] for n in WORKERS]
    values = [float(r["ops_s"]) / 1e6 for r in rows]
    spread = [windows[engine, n] for n in WORKERS]
    bounds = [[v - min(w) for v, w in zip(values, spread)],
              [max(w) - v for v, w in zip(values, spread)]]
    style = dict(marker=marker, color=color, markersize=7, linewidth=2.2,
                 markeredgecolor="white", markeredgewidth=1, label=label)
    rates.errorbar(WORKERS, values, yerr=bounds, fmt="none", ecolor=color,
                   elinewidth=1.3, capsize=4, alpha=.75)
    rates.plot(WORKERS, values, **style)
    tails.plot(WORKERS, [float(r["p99_us"]) for r in rows], **style)

for ax in (rates, tails):
    ax.set_xticks(WORKERS)
    ax.set_xlim(.65, 14.35)
    ax.set_ylim(bottom=0)
    ax.yaxis.set_major_locator(MaxNLocator(5))
    ax.tick_params(length=0, colors=MUTED, labelsize=10, pad=7, labelbottom=True)
    ax.spines[:].set_visible(False)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=GRID)
tails.set_xlabel("Workers", color=MUTED, labelpad=9, fontsize=11)
fig.legend(*rates.get_legend_handles_labels(), ncol=2, frameon=False,
           loc="center right", bbox_to_anchor=(.98, .94), fontsize=11, columnspacing=1.3)
path = ROOT / "scaling.svg"
fig.savefig(path, metadata={"Date": None})
path.write_text("".join(line.rstrip() + "\n" for line in path.read_text().splitlines()))
