#!/usr/bin/env python3
"""Replay the YCSB C point query against three database views. See reader-reuse.md."""
import argparse
import csv
import gzip
import json
from pathlib import Path
from statistics import median
import subprocess

from benchmark import HERE, ROOT, capture, check, digest

ENGINES = ("before", "readers", "javelin", "datalevin")
VARIANTS = (*ENGINES, "projection", "dispatch", "owner", "inputs", "global", "local", "pool")
PATHS = ("pinned", "published", "fresh")
LEGACY_WIDTHS = [1, 2, 4, 8]
# Reuse the published trace without generating worker-specific key streams.
REFERENCE = json.loads((HERE / "results/2026-12-13/manifest.json").read_text())


def cases(plan):
    widths = plan.get("widths", LEGACY_WIDTHS)
    check(widths and all(type(w) is int and 0 < w <= plan["trace"] for w in widths)
          and widths == sorted(set(widths)), "Expected distinct increasing worker counts")
    for r in range(plan["rounds"] + 1):
        for width in widths if r % 2 == 0 else reversed(widths):
            for i in range(len(PATHS)):
                path = PATHS[(i + r) % len(PATHS)]
                yield r, width, path, f"{r}-{width}-{path}"


def run(args, work):
    engine = args.action
    inputs = args.inputs.resolve()
    for file in ("base.edn", "c-1-measured.edn"):
        check(digest(inputs / file) == REFERENCE["sha256"][file], f"Wrong input {file}")
    check(args.repeats > 0 and args.rounds > 0, "Expected positive repeats and rounds")
    plan = dict(repeats=args.repeats, rounds=args.rounds, sample_every=17,
                records=REFERENCE["records"], trace=REFERENCE["measured"])
    if args.widths != LEGACY_WIDTHS:
        plan["widths"] = args.widths
    schedule = list(cases(plan))
    work.mkdir(parents=True, exist_ok=True)
    config = work / "config.json"
    if config.exists():
        check(json.loads(config.read_text()) == plan, "Cannot mix measurement settings")
    else:
        config.write_text(json.dumps(plan, indent=2) + "\n")
    if engine == "datalevin":
        cwd = args.tree.resolve()
        cmd = ["clojure", "-J-Xmx4g", "-M:dev", "-i", HERE / "ycsb_bench.cljc",
               HERE / "snapshot_bench.cljc"]
    else:
        cwd = ROOT
        cmd = [(args.binary or ROOT / "target/jank/snapshots/snapshot-bench").resolve()]
    out = work / engine
    out.mkdir()
    with (work / f"{engine}.csv").open("xb") as log, (work / f"{engine}-memory.csv").open("x") as memory:
        widths = "[" + " ".join(map(str, args.widths)) + "]"
        with subprocess.Popen([*cmd, inputs, out, str(args.repeats), str(args.rounds), widths],
                              cwd=cwd, stdout=subprocess.PIPE, bufsize=0) as proc:
            try:
                capture(proc, log, memory)
            finally:
                if proc.poll() is None:
                    proc.terminate()
    with gzip.open(work / f"{engine}.ns.gz", "xt") as samples:
        for _, _, _, label in schedule:
            samples.write((out / f"{label}.ns").read_text() + "\n")
    verify_engine(work, engine, plan)


def verify_engine(work, engine, plan):
    runs = []
    with (work / f"{engine}.csv").open() as log, gzip.open(work / f"{engine}.ns.gz", "rt") as samples:
        events = csv.reader(log)
        for r, width, path, label in cases(plan):
            action, case, requests, elapsed = next(events)
            n, ns = int(requests), int(elapsed)
            check((action, case) == ("pass", label) and ns > 0 and
                  n == plan["trace"] * (plan["repeats"] if r else 1), f"Bad run {label}")
            step = plan["sample_every"]
            # Workers 0 through n % width - 1 receive one extra request.
            count = sum(len(range(i, n, width * step)) for i in range(width))
            times = sorted(int(next(samples)) for _ in range(count))
            check(0 <= times[0] <= times[-1] <= ns, f"Bad sample {label}")
            p = [times[(count * k - 1) // 100] / 1000 for k in (50, 95, 99)]
            if r:
                runs.append([engine, path, width, r, n, ns, round(1e9 * n / ns, 2), *p])
        verified, records, trace, lsn = next(events)
        check(verified == "verified" and int(records) == plan["records"] and
              int(trace) == plan["trace"] and int(lsn) > 0 and
              next(events, None) is None and next(samples, None) is None, "Incomplete or extra data")
    with (work / f"{engine}-memory.csv").open() as memory:
        peak = max(int(row["physical_footprint_bytes"]) for row in csv.DictReader(memory))
        check(peak > 0, "No footprint samples")
    print(f"{engine}: {sum(row[4] for row in runs):,} timed reads verified, peak {peak / 2**20:.1f} MiB")
    return runs


def verify(work, engines=ENGINES, orders=None):
    folders = [work / name for name in orders] if orders else [work]
    check(len(set(folders)) == len(folders), "Repeated benchmark directory")
    plan = json.loads((folders[0] / "config.json").read_text())
    check(plan["records"] == REFERENCE["records"] and plan["trace"] == REFERENCE["measured"]
          and plan["sample_every"] == 17 and min(plan["repeats"], plan["rounds"]) > 0,
          "Invalid workload C settings")
    rows = []
    for i, folder in enumerate(folders):
        check(json.loads((folder / "config.json").read_text()) == plan, "Changed run settings")
        for engine in engines:
            for row in verify_engine(folder, engine, plan):
                row[3] += i * plan["rounds"]
                rows.append(row)
    write_tables(work, engines, rows)


def write_tables(work, engines, rows):
    metrics = ["reads_s", "p50_us", "p95_us", "p99_us"]
    widths = sorted({row[2] for row in rows})
    with (work / "rounds.csv").open("w") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["engine", "path", "workers", "round", "reads", "wall_ns", *metrics])
        writer.writerows(rows)
    with (work / "summary.csv").open("w") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["engine", "path", "workers", *metrics])
        for engine in engines:
            for path in PATHS:
                for width in widths:
                    key = [engine, path, width]
                    values = [row[6:] for row in rows if row[:3] == key]
                    # Even round counts can put a median halfway between two nanoseconds.
                    writer.writerow([*key, *(round(median(v), 4) for v in zip(*values))])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=(*VARIANTS, "verify"))
    parser.add_argument("workdir", type=Path)
    parser.add_argument("--inputs", type=Path)
    parser.add_argument("--tree", type=Path)
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--widths", type=int, nargs="+", default=list(range(1, 9)),
                        help="Increasing worker counts (default 1 through 8)")
    parser.add_argument("--engines", nargs="+", choices=VARIANTS, default=ENGINES,
                        help="Builds to include when verifying an experiment")
    parser.add_argument("--orders", nargs="+", help="Combine matching recording subdirectories")
    args = parser.parse_args()
    if args.action == "verify":
        verify(args.workdir.resolve(), args.engines, args.orders)
    elif args.action not in ("javelin", "datalevin") and not args.binary:
        parser.error("Supply --binary pointing to a separate native build")
    elif not args.inputs or (args.action == "datalevin" and not args.tree):
        parser.error("Supply --inputs for all runs, plus --tree for Datalevin")
    else:
        run(args, args.workdir.resolve())
