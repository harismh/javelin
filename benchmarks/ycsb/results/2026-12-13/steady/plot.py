"""Plot full-interval throughput and the range of rates across windows."""
import csv
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import NullLocator

ROOT = Path(__file__).resolve().parent
SERIES = [("datalevin", "Datalevin", "^", "#218245"),
          ("javelin", "Javelin", "o", "#c52e49")]
WORKERS = [2, 4, 8]
MIXES = [("A", "50% updates"), ("B", "5% updates"),
         ("C", "Reads only"), ("E", "95% scans")]
INK, MUTED, GRID = "#202a31", "#475762", "#dce3e7"
plt.rcParams.update({"svg.hashsalt": "javelin-ycsb-steady", "text.color": INK})

rates = defaultdict(list)
with (ROOT / "windows.csv").open() as stream:
    for row in csv.DictReader(stream):
        key = row["api"], row["workload"], int(row["workers"]), row["engine"]
        rates[key].append(float(row["ops_s"]))
with (ROOT / "summary.csv").open() as stream:
    sustained = {(r["api"], r["workload"], int(r["workers"]), r["engine"]): float(r["ops_s"])
                 for r in csv.DictReader(stream)}


def tick(n):
    if n >= 1e6:
        return f"{n / 1e6:g}M"
    if n >= 1e3:
        return f"{n / 1e3:g}k"
    return str(n)


fig, axes = plt.subplots(2, 4, figsize=(13.2, 7.6), sharey="col")
fig.subplots_adjust(left=.079, right=.977, top=.772, bottom=.093, wspace=.32, hspace=.38)
fig.text(.026, .925, "Steady-state YCSB throughput", weight="bold", fontsize=19)
fig.text(.026, .872, "Requests per second   ·   Full interval and range across three windows   ·   Log scale shared within each column",
         color=MUTED, fontsize=11.5)
fig.text(.53, .018, "Workers", fontsize=11, ha="center", color=MUTED)
for col, (mix, label) in enumerate(MIXES):
    axes[0, col].set_title(f"{mix}  ·  {label}", loc="left", fontsize=12, weight="bold", pad=11)
    values = [x for (_, w, _, _), group in rates.items() if w == mix for x in group]
    lo, hi = min(values), max(values)
    margin = (hi / lo) ** .085
    lo, hi = lo / margin, hi * margin
    ticks = [base * 10**p for p in range(8) for base in (1, 3) if lo <= base * 10**p <= hi]
    for row, (api, title) in enumerate([("datalog", "Datalog"), ("kv", "Key-value")]):
        ax = axes[row, col]
        ax.set_yscale("log")
        ax.set_yticks(ticks, [tick(n) for n in ticks])
        ax.yaxis.set_minor_locator(NullLocator())
        ax.set_ylim(lo, hi)
        ax.set_xlim(-.16, len(WORKERS) - .84)
        ax.set_xticks(range(len(WORKERS)), WORKERS)
        ax.tick_params(axis="both", length=0, pad=6, colors=MUTED, labelsize=10, labelleft=True)
        ax.grid(axis="y", color=GRID, linewidth=.85)
        for side in ax.spines.values():
            side.set_visible(False)
        if not col:
            ax.set_ylabel(title, fontsize=12, weight="bold", color=INK, labelpad=12)
        for z, (engine, name, marker, color) in enumerate(SERIES):
            samples = [rates[api, mix, n, engine] for n in WORKERS]
            if any(len(group) != 3 for group in samples):
                raise ValueError(f"Incomplete series for {api}/{mix}/{engine}")
            mid = [sustained[api, mix, n, engine] for n in WORKERS]
            err = [[abs(fn(group) - m) for group, m in zip(samples, mid)] for fn in (min, max)]
            # Dodge whiskers so two close medians still show both ranges.
            x = [i + (z - .5) * .055 for i in range(len(WORKERS))]
            ax.errorbar(x, mid, yerr=err, label=name, marker=marker, markersize=6,
                        linewidth=2, capsize=3, color=color, zorder=z + 3)
handles, labels = axes[0, 0].get_legend_handles_labels()
fig.legend(handles[::-1], labels[::-1], ncol=len(SERIES), loc="upper right", bbox_to_anchor=(.985, .972),
           frameon=False, fontsize=11, columnspacing=1.5)
out = ROOT / "throughput.svg"
fig.savefig(out, metadata={"Date": None})
out.write_text("\n".join(line.rstrip() for line in out.read_text().splitlines()) + "\n")
