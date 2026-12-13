"""Draw the median and range of each three-pass prepared YCSB replay."""
import argparse
import csv
from pathlib import Path
from statistics import median

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.transforms import blended_transform_factory

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--results", type=Path, default=Path(__file__).resolve().parent)
ROOT = parser.parse_args().results
SERIES = [("javelin", "Javelin", "o", "#c52e49"),
          ("before", "Previous Javelin", "s", "#687984"),
          ("datalevin", "Datalevin", "^", "#238532")]
MIXES = [("A", "50% updates"), ("B", "5% updates"),
         ("C", "Reads only"), ("E", "95% scans")]
INK, MUTED, LINE = "#202a31", "#475762", "#d4dade"
plt.rcParams["svg.hashsalt"] = "javelin-ycsb-writes"

rates = {}
with (ROOT / "rounds.csv").open() as stream:
    for row in csv.DictReader(stream):
        if row["operation"] == "all":
            key = row["api"], row["workload"], int(row["workers"]), row["engine"]
            rates.setdefault(key, []).append(float(row["ops_s"]))

fig, axes = plt.subplots(1, 2, figsize=(12.6, 7.5))
fig.subplots_adjust(left=.207, right=.977, top=.786, bottom=.075, wspace=.115)
fig.text(.026, .925, "Embedded YCSB requests per second", fontsize=18, weight="bold", color=INK)
fig.text(.026, .874, "Median and range of three runs  ·  Logarithmic scale  ·  Higher is better",
         fontsize=11.5, color=MUTED)
fig.legend(handles=[Line2D([], [], color=color, marker=marker, markersize=8,
                           linewidth=1.6, label=name) for _, name, marker, color in SERIES],
           frameon=False, fontsize=10.8, ncol=3, columnspacing=1.25, handlelength=1.65,
           labelcolor=INK, loc="upper right", bbox_to_anchor=(.985, .967))
fig.text(.026, .807, "Workload", fontsize=11, weight="bold", color=INK)
fig.text(.185, .807, "Workers", ha="right", fontsize=11, weight="bold", color=INK)

for ax, (api, title) in zip(axes, [("datalog", "Datalog"), ("kv", "Key-value")]):
    ax.set_title(title, fontsize=13, weight="bold", color=INK, loc="left", pad=11)
    ax.set_xscale("log")
    ax.set_xlim(280, 5_000_000)
    ax.set_xticks([1e3, 1e4, 1e5, 1e6], ["1k", "10k", "100k", "1M"])
    ax.set_ylim(7.52, -.52)
    ax.set_yticks([])
    ax.tick_params(axis="both", which="both", length=0, pad=8, colors=MUTED, labelsize=11)
    ax.grid(which="major", axis="x", color=LINE, linewidth=.9)
    for side in ax.spines.values():
        side.set_visible(False)
    for i, (workload, label) in enumerate(MIXES):
        top = i * 2 - .5
        if i % 2 == 0:
            ax.axhspan(top, top + 2, color="#f4f7f8", zorder=-2)
        if ax is axes[0]:
            left = blended_transform_factory(fig.transFigure, ax.transData)
            ax.text(.026, top + .82, workload, transform=left, va="center",
                    color=INK, fontsize=15, weight="bold")
            ax.text(.026, top + 1.2, label, transform=left, va="center", color=MUTED, fontsize=10.5)
        for j, width in enumerate([1, 8]):
            y = 2 * i + j
            if ax is axes[0]:
                ax.text(-.085, y, str(width), ha="center", va="center", color=MUTED,
                        fontsize=12, transform=ax.get_yaxis_transform())
            for k, (engine, _, marker, color) in enumerate(SERIES):
                values = rates[api, workload, width, engine]
                if len(values) != 3 or not 280 < min(values) <= max(values) < 5_000_000:
                    raise ValueError(f"Unexpected rates for {api}/{workload}/{width}/{engine}")
                mid = median(values)
                ax.errorbar(mid, y + (k - 1) * .228, xerr=[[mid - min(values)], [max(values) - mid]],
                            fmt=marker, markersize=7, color=color, elinewidth=1.6, capsize=3)

out = ROOT / "throughput.svg"
fig.savefig(out, metadata={"Date": None})
out.write_text("\n".join(line.rstrip() for line in out.read_text().splitlines()) + "\n")
