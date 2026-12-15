#!/usr/bin/env python3
"""Verify recorded transactional STATS-CEB measurements without either runtime."""
import argparse
import csv
import json
from math import ceil
from pathlib import Path
from statistics import median

from transactions import ATTRS, BATCH, CHANGES, FACTS, HERE, INPUTS, LEVELS, ROWS


def check(ok, context):
    if not ok:
        raise ValueError(context)


def read_stage(rows, step, total, previous, passes, engine, answers, base, last_revision, commits):
    check(next(rows) == ["step", str(step), str(total)], f"Unexpected checkpoint {step}")
    compacted = step == len(LEVELS)
    point = step - int(compacted)
    if compacted:
        tag, elapsed, columns, entities = next(rows)
        check(tag == "compact" and int(columns) == len(ATTRS) and int(entities) == total
              and int(elapsed) > 0, "Unexpected compaction receipt")
        maintenance = {"compact_ms": int(elapsed) / 1e6, "columns_rewritten": int(columns)}
    writes = []
    full = []
    for i, offset in enumerate(range(previous, total, BATCH), 1):
        tag, s, idx, n, elapsed = next(rows)
        check((tag, int(s), int(idx), int(n)) == ("write", step, i, min(BATCH, total - offset))
              and int(elapsed) > 0, f"Invalid write at {step}/{i}")
        writes.append(int(elapsed))
        if int(n) == BATCH:
            full.append(int(elapsed))
    commits += len(writes)
    samples = []
    for run in range(passes + 1):
        tag, s, r, setup, facts, revision, mode = next(rows)
        check((tag, int(s), int(r)) == ("view", step, run)
              and int(setup) >= 0 and int(facts) == FACTS - total // 10,
              f"Bad view or stale fact count at {step}/{run}")
        revision = int(revision)
        if engine == "javelin":
            check(mode == "typed" and revision == 1 + commits + int(compacted),
                  f"Wrong Javelin view at {step}/{run}")
        else:
            check(mode == "indexed", f"Wrong Datalevin view at {step}/{run}")
        check(revision > last_revision if not run else revision == last_revision,
              f"Unexpected revision at {step}/{run}")
        last_revision = revision
        query_ns = 0
        for q in range(1, 147):
            tag, s, r, query, actual, ns = next(rows)
            check((tag, int(s), int(r), int(query)) == ("query", step, run, q)
                  and int(actual) >= 0 and int(ns) > 0, f"Bad observation at {step}/{run}/{q}")
            expected = base[q] if not step else answers.setdefault((point, q), int(actual))
            check(int(actual) == expected, f"{engine} {step}/{run}/{q} got {actual}, expected {expected}")
            query_ns += int(ns)
        if run:
            samples.append((int(setup), query_ns, int(setup) + query_ns))
    check(next(rows) == ["end", str(step)], f"Missing end marker at {step}")
    changed = sum(answers[point, q] != base[q] for q in base) if step else 0
    timings = [median(series) / 1e6 for series in zip(*samples)]
    # Split the median total into its actual components for the stacked chart.
    # The two independent medians need not add to the median total.
    ordered = sorted(samples, key=lambda sample: sample[2])
    middle = ordered[(passes - 1) // 2:passes // 2 + 1]
    result = {
        "engine": engine, "step": step, "percent": LEVELS[point] / 10, "entities": total,
        "commits": len(writes), "updated_answers": changed, "write_total_ms": sum(writes) / 1e6,
        "full_batch_median_ms": median(full) / 1e6 if full else "",
        "full_batch_p95_ms": sorted(full)[ceil(0.95 * len(full)) - 1] / 1e6 if full else "",
        "view_ms": timings[0], "queries_ms": timings[1], "view_and_queries_ms": timings[2],
        "view_component_ms": median(s[0] for s in middle) / 1e6,
    }
    if compacted:
        result.update(maintenance)
    return result, last_revision, commits


def verify_events(folder, engine, last_step):
    """Match optional footprint samples to actual markers in driver order."""
    with (folder / f"{engine}.csv").open(newline="") as stream:
        expected = []
        for event, *fields in csv.reader(stream):
            if event == "step":
                step = fields[0]
            if event in ("step", "write", "view", "end", "compact"):
                index = fields[1] if event in ("write", "view") else ""
                expected.append((step, event, index))
    with (folder / f"{engine}-events.csv").open(newline="") as stream:
        last = -1
        seen = []
        for row in csv.DictReader(stream):
            elapsed = int(row["elapsed_ms"])
            check(elapsed >= last and int(row["physical_footprint_bytes"]) > 0,
                  f"Bad event sample for {engine}")
            last = elapsed
            seen.append((row["step"], row["event"], row["index"]))
    # The process can release its address space before the final end marker is read.
    check(seen == expected or seen + [(str(last_step), "end", "")] == expected,
          f"Footprint events do not match {engine} driver output")


def verify(folder, engine, answers, base):
    info = json.loads((folder / f"{engine}.json").read_text())
    check(info["engine"] == engine and info["inputs"] == INPUTS and info["passes"] > 0
          and info["changes_sha256"] == CHANGES and info["sample_interval_ms"] == 100,
          f"Invalid experiment inputs for {engine}")
    compact = engine == "javelin" and info.get("post_compaction", False)
    last_step = len(LEVELS) if compact else len(LEVELS) - 1
    peaks = {}
    with (folder / f"{engine}-memory.csv").open(newline="") as stream:
        last = -1
        released = False
        for row in csv.DictReader(stream):
            stage = int(row["step"])
            size = int(row["physical_footprint_bytes"])
            check(int(row["elapsed_ms"]) > last and -1 <= stage <= last_step,
                  f"Bad memory sample for {engine}")
            last = int(row["elapsed_ms"])
            # macOS can report zero after releasing the address space but
            # before closing stdout. Accept only a trailing run at shutdown.
            if size == 0 and stage == last_step and stage in peaks:
                released = True
                continue
            check(size > 0 and not released, f"Invalid footprint for {engine}")
            peaks[stage] = max(peaks.get(stage, 0), size)
    with (folder / f"{engine}.csv").open(newline="") as stream:
        rows = csv.reader(stream)
        check(next(rows) == ["loading"], f"Missing start for {engine}")
        tag, elapsed = next(rows)
        check(tag == "ready" and int(elapsed) > 0, f"Missing load time for {engine}")
        previous = commits = 0
        revision = -1
        results = []
        for step in range(last_step + 1):
            level = LEVELS[min(step, len(LEVELS) - 1)]
            total = round(level * ROWS / 1000)
            result, revision, commits = read_stage(rows, step, total, previous, info["passes"],
                                                    engine, answers, base, revision, commits)
            result["peak_footprint_mib"] = round(peaks[step] / 2**20, 2)
            results.append(result)
            previous = total
        check(next(rows) == ["done"] and next(rows, None) is None, f"Incomplete {engine} output")
    if info.get("event_samples"):
        verify_events(folder, engine, last_step)
    peak = max(peaks[k] for k in range(-1, len(LEVELS)))
    print(f"{engine}: {commits} commits, {info['passes'] * len(LEVELS) * 146} timed counts, "
          f"load {int(elapsed)/1e9:.3f} s, peak {peak/2**20:.1f} MiB")
    return info["passes"], results


def plot(folder, native, jvm):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MaxNLocator

    ink, muted = "#202a31", "#475762"
    plt.rcParams.update({"font.size": 11, "text.color": ink, "svg.hashsalt": "transactions"})
    fig, ax = plt.subplots(figsize=(11, 5.9))
    fig.subplots_adjust(top=.78, left=.12, right=.94, bottom=.13)
    fig.text(.045, .91, "STATS-CEB after committed changes", size=18, weight="bold")
    fig.text(.045, .855, "Median time to open one view and count all 146 queries", color=muted, size=12)
    y = list(range(len(native)))
    top, bottom = [i - .18 for i in y], [i + .18 for i in y]
    setup = [r["view_component_ms"] / 1000 for r in native]
    queries = [(r["view_and_queries_ms"] - r["view_component_ms"]) / 1000 for r in native]
    indexed = [r["view_and_queries_ms"] / 1000 for r in jvm]
    # Once setup takes only a few milliseconds it is narrower than a pixel.
    # Use the same pass's setup time in a label instead of a sliver of color.
    inline_setup = max(setup) < .01 * max(indexed)
    if inline_setup:
        ax.barh(top, [a + b for a, b in zip(setup, queries)], height=.29,
                color="#bd2747", label="Javelin")
        ax.barh(bottom, indexed, height=.29, color="#25854a", label="Datalevin")
    else:
        ax.barh(top, queries, height=.29, color="#bd2747", label="Javelin queries")
        ax.barh(top, setup, left=queries, height=.29, color="#ffac69", label="Javelin view setup")
        ax.barh(bottom, indexed, height=.29, color="#25854a", label="Datalevin view + queries")
    for positions, data in ((top, native), (bottom, jvm)):
        for pos, row in zip(positions, data):
            x = row["view_and_queries_ms"] / 1000
            label = f"{x:.2f} s"
            if inline_setup and data is native:
                label += f"   ({row['view_component_ms']:.1f} ms setup)"
            ax.annotate(label, (x, pos), xytext=(6, 0), textcoords="offset points",
                        va="center", fontsize=10)
    ax.set_yticks(y, [f"{r['percent']:g}%" for r in native], weight="bold", color=ink)
    ax.set_ylabel("Entities changed", labelpad=14, color=muted)
    ax.set_ylim(len(y) - .5, -.5)
    ax.set_xlim(0, max(r["view_and_queries_ms"] for r in native + jvm) / 1000 * 1.14)
    ax.xaxis.set_major_locator(MaxNLocator(nbins=7, steps=[1, 2, 5, 10]))
    ax.set_xlabel("Seconds per pass", labelpad=8, color=muted)
    ax.grid(axis="x", color="#dfe4e6", linewidth=.8)
    ax.set_axisbelow(True)
    ax.tick_params(axis="both", length=0, pad=7)
    ax.spines[:].set_visible(False)
    ax.legend(ncols=3, loc="lower left", bbox_to_anchor=(-.01, 1), frameon=False,
              handlelength=1.25, handletextpad=.55, columnspacing=2)
    dst = folder / "read-times.svg"
    fig.savefig(dst, metadata={"Date": None}, facecolor="white")
    dst.write_text("\n".join(line.rstrip() for line in dst.read_text().splitlines()) + "\n")
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--datalevin", type=Path, help="Reuse Datalevin recordings from another run")
    parser.add_argument("--plot", action="store_true", help="Render the SVG with Matplotlib")
    args = parser.parse_args()
    reference = HERE / "results/2026-12-12/weighted/per-query.csv"
    with reference.open(newline="") as stream:
        base = {int(r["id"]): int(r["expected_count"]) for r in csv.DictReader(stream)}
    check(set(base) == set(range(1, 147)), "Incomplete base reference")
    answers = {}
    n, native = verify(args.directory, "javelin", answers, base)
    m, jvm = verify(args.datalevin or args.directory, "datalevin", answers, base)
    check(n == m, "Different number of passes")
    if len(native) > len(jvm):
        post = native.pop()
        print(f"compaction: {post['compact_ms']:.3f} ms, {n * 146} more timed counts verified")
        with (args.directory / "compaction.csv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=post.keys(), lineterminator="\n")
            writer.writeheader()
            writer.writerow(post)
    with (args.directory / "summary.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=native[0].keys(), lineterminator="\n")
        writer.writeheader()
        for pair in zip(native, jvm):
            writer.writerows(pair)
    if args.plot:
        plot(args.directory, native, jvm)


if __name__ == "__main__":
    main()
