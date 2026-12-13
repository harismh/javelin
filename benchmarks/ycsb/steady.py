#!/usr/bin/env python3
"""Time the same prepared YCSB streams on warmed stores. See steady.md."""
import argparse
import csv
import gzip
import hashlib
import itertools
import json
import math
from pathlib import Path
import re
from statistics import median
import subprocess
import sys

from benchmark import HERE, ROOT, PIN, capture, check, digest

WIDTHS = (2, 4, 8)
TRACE = 10000
STRIDE = {"c": 257, "e": 13, "a": 13, "b": 41}
POOL = 524288
ENGINES = ("javelin", "datalevin")
POINT_MODES = ("vector", "consume")


def schedule(pair=None, widths=WIDTHS):
    check(isinstance(widths, (list, tuple)) and widths
          and all(type(n) is int and 1 <= n <= TRACE for n in widths)
          and len(set(widths)) == len(widths), "Expected distinct, positive worker counts up to the trace length")
    if pair not in ("kv-c", "datalog-c"):
        check(all(TRACE % width == 0 for width in widths), "Write workloads require evenly divided traces")
    # Keep each matched pair adjacent. Rotate worker order across mixes.
    for i, (mix, api) in enumerate(itertools.product(STRIDE, ("datalog", "kv"))):
        if pair and pair != f"{api}-{mix}":
            continue
        offset = i % len(widths)
        order = widths[offset:] + widths[:offset]
        # Alternate which API runs Javelin first on successive workloads.
        for engine in (reversed(ENGINES) if (i + i // 2) % 2 else ENGINES):
            yield engine, api, mix, order


def prepare(work, args):
    check(args.tree and min(args.warmup_ms, args.window_ms, args.windows) > 0,
          "Supply a Datalevin tree and positive window sizes")
    groups = list(schedule(args.pair, args.widths or WIDTHS))
    inputs = work / "inputs"
    inputs.mkdir(parents=True)
    source = inputs / "workload.clj"
    source.write_bytes(subprocess.check_output(
        ["git", "show", f"{PIN}:benchmarks/ycsb-bench/src/ycsb_bench/workload.clj"], cwd=ROOT))
    subprocess.run(["clojure", "-J-Xmx4g", "-M:dev", args.drivers / "generate.clj", source, inputs,
                    "10000", "1000", str(TRACE), "a,b,c,e", "1", str(POOL)], cwd=args.tree, check=True)
    # Save only the operation order for checking the worker counters offline.
    with gzip.open(work / "patterns.csv.gz", "wt") as out:
        writer = csv.writer(out, lineterminator="\n")
        for mix in STRIDE:
            data = (inputs / f"{mix}-1-measured.edn").read_text()
            pattern = "".join(op[0] for op in re.findall(r"\[:([a-z]+) ", data))
            check(len(pattern) == TRACE, "Bad trace size")
            writer.writerow([mix, pattern])
    sources = sorted((ROOT / "src").rglob("*.jank"))
    plan = dict(datalevin=PIN, seed=17, records=10000, trace=TRACE, insert_pool=POOL,
                durations_ms=[args.warmup_ms] + [args.window_ms] * args.windows,
                stride=STRIDE, schedule=groups, footprint_ms=100,
                source_sha256=hashlib.sha256(b"".join(p.read_bytes() for p in sources)).hexdigest(),
                driver_sha256={n: digest(args.drivers / n) for n in ("steady_bench.cljc", "ycsb_bench.cljc", "generate.clj")},
                patterns_sha256=digest(work / "patterns.csv.gz"),
                sha256={p.name: digest(p) for p in sorted(inputs.iterdir())})
    if args.pair:
        plan["pair"] = args.pair
    if args.widths:
        plan["widths"] = args.widths
    if args.precompute_inputs:
        plan["precompute_inputs"] = True
    if args.point_mode:
        plan["point_mode"] = {"javelin": args.point_mode, "datalevin": "vector"}
    (work / "manifest.json").write_text(json.dumps(plan, indent=2) + "\n")


def run(work, args, plan, group):
    engine, api, mix, widths = group
    stem = f"{engine}-{api}-{mix}"
    folder = work / stem
    inputs = work / "inputs"
    stamped = work / f"{stem}-samples.gz"
    if stamped.exists():
        verify_group(work, plan, group)
        print("Verified existing", stem, flush=True)
        return
    folder.mkdir()
    if engine == "datalevin":
        cwd = args.tree
        cmd = ["clojure", "-J-Xmx4g", "-M:dev", "-i", args.drivers / "ycsb_bench.cljc",
               args.drivers / "steady_bench.cljc"]
    else:
        cwd = ROOT
        cmd = [args.binary.resolve()]
    # Convert before crossing into jank. A five-second window overflows a
    # 32-bit millisecond-to-nanosecond multiplication on jank 0.1-alpha.
    durations_ns = [ms * 1_000_000 for ms in plan["durations_ms"]]
    precomputed = plan.get("precompute_inputs", False) and (api, mix) == ("datalog", "c")
    mode = plan.get("point_mode", {}).get(engine)
    extra = f" :{mode}" if mode else ""
    settings = f"[:{api} :{mix} {widths} {plan['stride'][mix]} {durations_ns} {str(precomputed).lower()}{extra}]"
    print("Running", stem, widths, flush=True)
    with (work / f"{stem}.csv").open("xb") as log, (work / f"{stem}-memory.csv").open("x") as mem:
        with subprocess.Popen([*cmd, inputs, folder, settings], cwd=cwd, stdout=subprocess.PIPE,
                              bufsize=0) as proc:
            try:
                capture(proc, log, mem)
            finally:
                if proc.poll() is None:
                    proc.terminate()
    # Observations are in case, lane, then window order. Each lane log
    # records how many samples to consume, including partial periods.
    with gzip.open(stamped, "wb") as out:
        for n in widths:
            out.write((folder / f"{api}-{mix}-{n}.ns").read_bytes() + b"\n")
    verify_group(work, plan, group)
    print("Verified", stem, flush=True)


METRICS = ["ops_s", "cpu_cores", "cpu_us_per_op", "p50_us", "p95_us", "p99_us"]
PREFIX = ["engine", "api", "workload", "workers"]
COUNTERS = ["requests", "writes", "wall_ns", "cpu_ns"]


def metrics(ops, wall_ns, cpu_ns, samples):
    times = sorted(samples)
    pct = [times[math.ceil(len(times) * p / 100) - 1] / 1000 for p in (50, 95, 99)]
    return [round(ops * 1e9 / wall_ns, 2), round(cpu_ns / wall_ns, 4),
            round(cpu_ns / ops / 1000, 4), *pct]


def verify_group(work, plan, group):
    engine, api, mix, widths = group
    stem = f"{engine}-{api}-{mix}"
    with gzip.open(work / "patterns.csv.gz", "rt") as stream:
        pattern = dict(csv.reader(stream))[mix]
    check(len(pattern) == plan["trace"] and set(pattern) == set({"a": "ru", "b": "ru", "c": "r", "e": "si"}[mix]),
          f"Invalid operations for {stem}")
    stride = plan["stride"][mix]
    limits = [ms * 1000000 for ms in itertools.accumulate(plan["durations_ms"])]
    windows, cases = [], []
    with (work / f"{stem}-memory.csv").open() as stream:
        peaks = [int(row["physical_footprint_bytes"]) for row in csv.DictReader(stream)]
    # libproc can still see the exited process with a zero footprint.
    check(peaks and min(peaks) >= 0 and max(peaks) > 0, "Missing process footprint")
    with (work / f"{stem}.csv").open() as log, gzip.open(work / f"{stem}-samples.gz", "rt") as raw:
        events = csv.reader(log)
        for width in widths:
            label = f"{api}-{mix}-{width}"
            check(next(events) == ["loaded", label, str(plan["records"])], "Load mismatch")
            steps = [[] for _ in limits]
            inserts = 0
            for worker in range(width):
                stream = pattern[worker::width]
                writes = stream.count("u") + stream.count("i")
                last_n = last_wall = last_cpu = 0
                for step, limit in enumerate(limits):
                    row = next(events)
                    check(row[:4] == ["lane", label, str(worker), str(step)], f"Wrong lane in {stem}")
                    n, changes, wall, cpu, count = map(int, row[4:])
                    cycles, tail = divmod(n, len(stream))
                    prefix = stream[:tail]
                    expected = cycles * writes + prefix.count("u") + prefix.count("i")
                    check(n > last_n and changes == expected, f"Incorrect operations in {stem}")
                    check(wall >= limit and wall > last_wall and cpu > last_cpu, f"Invalid clock in {stem}")
                    check(count == (math.ceil((n - last_n) / stride) if step else 0), "Wrong sample count")
                    samples = [int(next(raw)) for _ in range(count)]
                    check(all(0 <= t <= wall - last_wall for t in samples), "Invalid request latency")
                    steps[step].append((n, changes, wall, cpu, samples))
                    last_n, last_wall, last_cpu = n, wall, cpu
                if mix == "e":
                    inserts += changes
            verified = next(events)
            check(verified[:2] == ["verified", label], f"No store audit for {stem}")
            records, committed, durable = map(int, verified[2:])
            check(records == plan["records"] + inserts and durable >= committed > 0,
                  f"Bad size or WAL watermark in {stem}")
            key = [engine, api, mix.upper(), width]
            pooled, rates = [], []
            for step, lanes in enumerate(steps):
                n, changes, wall, cpu, samples = zip(*lanes)
                # Use the last worker over each common deadline and include its overrun.
                totals = sum(n), sum(changes), max(wall), max(cpu)
                if step:
                    ops, writes, ns, cpu_ns = [v - p for v, p in zip(totals, prior)]
                    check(ns > 0 and cpu_ns > 0, "Overlapping time windows")
                    times = list(itertools.chain.from_iterable(samples))
                    stats = metrics(ops, ns, cpu_ns, times)
                    windows.append([*key, step, ops, writes, ns, cpu_ns,
                                    max(wall) - limits[step], len(times), *stats])
                    pooled.extend(times)
                    rates.append(stats[0])
                else:
                    warmup = totals
                prior = totals
            # A stalled operation can make adjacent windows very unequal.
            # Report the whole interval, retaining the median as a diagnostic.
            ops, writes, ns, cpu_ns = [v - p for v, p in zip(totals, warmup)]
            cases.append([*key, ops, writes, ns, cpu_ns, len(pooled),
                          *metrics(ops, ns, cpu_ns, pooled), median(rates)])
        complete = ["complete", str(len(widths))]
        if "point_mode" in plan:
            complete.append(plan["point_mode"][engine])
        check(next(events) == complete and next(events, None) is None
              and next(raw, None) is None, f"Extra or incomplete data for {stem}")
    return windows, cases, [engine, api, mix.upper(), round(max(peaks) / 2**20, 2)]


def write(work, name, fields, rows):
    with (work / name).open("w") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(fields)
        writer.writerows(rows)


def check_plan(work, plan):
    check(digest(work / "patterns.csv.gz") == plan["patterns_sha256"], "Changed operation patterns")
    check(isinstance(plan.get("precompute_inputs", False), bool), "Invalid query input mode")
    if "point_mode" in plan:
        check(plan.get("pair") == "datalog-c" and plan.get("precompute_inputs")
              and plan["point_mode"] in [{"javelin": mode, "datalevin": "vector"} for mode in POINT_MODES],
              "Invalid Datalog C point loop settings")
    expected = list(schedule(plan.get("pair"), plan.get("widths", WIDTHS)))
    check(expected and plan["schedule"] == json.loads(json.dumps(expected)), "Unexpected case schedule")
    check(plan["stride"] == STRIDE and plan["datalevin"] == PIN, "Unexpected benchmark configuration")


def verify(work, plan):
    check_plan(work, plan)
    windows, memory, cases = [], [], []
    for group in plan["schedule"]:
        rows, results, peak = verify_group(work, plan, group)
        memory.append(peak)
        cases.extend(results)
        windows.extend(rows)
    check(len(cases) == sum(len(group[3]) for group in plan["schedule"])
          and len(windows) == len(cases) * (len(plan["durations_ms"]) - 1),
          "Incomplete steady-state results")
    write(work, "windows.csv", PREFIX + ["window"] + COUNTERS + ["overrun_ns", "samples"] + METRICS, windows)
    write(work, "summary.csv", PREFIX + COUNTERS + ["samples"] + METRICS + ["median_window_ops_s"], cases)
    write(work, "footprint.csv", ["engine", "api", "workload", "peak_mib"], memory)
    print(f"Verified {len(cases)} cases, {len(windows)} timed windows, {sum(r[5] for r in windows):,} requests")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "compare", "verify"])
    parser.add_argument("workdir", type=Path)
    parser.add_argument("--tree", type=Path)
    parser.add_argument("--drivers", type=Path, default=HERE, help="Sources used to build both drivers")
    parser.add_argument("--binary", type=Path, default=ROOT / "target/jank/steady/steady-bench")
    parser.add_argument("--warmup-ms", type=int, default=5000)
    parser.add_argument("--window-ms", type=int, default=5000)
    parser.add_argument("--windows", type=int, default=3)
    parser.add_argument("--widths", nargs="+", type=int,
                        help="Worker counts for prepare (default 2 4 8). Only C allows uneven lanes.")
    parser.add_argument("--pair", choices=[f"{api}-{mix}" for api in ("datalog", "kv") for mix in STRIDE],
                        help="Prepare one engine pair with the same ordering as in the full run")
    parser.add_argument("--precompute-inputs", action="store_true",
                        help="Build Datalog C query input vectors before warmup on both engines")
    parser.add_argument("--point-mode", choices=POINT_MODES,
                        help="Use the dedicated Datalog C loop. Datalevin always returns a vector.")
    args = parser.parse_args()
    args.drivers = args.drivers.resolve()
    if (args.pair or args.widths) and args.action != "prepare":
        parser.error("Set --pair and --widths during prepare. Later steps use the manifest.")
    if args.precompute_inputs and (args.action != "prepare" or args.pair not in (None, "datalog-c")):
        parser.error("Use --precompute-inputs with prepare for the full schedule or --pair datalog-c")
    if args.point_mode and not (args.precompute_inputs and args.pair == "datalog-c"):
        parser.error("Use --point-mode with prepare --pair datalog-c --precompute-inputs")
    work = args.workdir.resolve()
    if args.action == "prepare":
        prepare(work, args)
        return
    plan = json.loads((work / "manifest.json").read_text())
    if args.action == "compare":
        check_plan(work, plan)
        check(args.tree and args.tree.is_dir() and args.binary.is_file() and sys.platform == "darwin",
              "Supply a compiled Datalevin checkout and native benchmark binary on macOS")
        check({p.name: digest(p) for p in (work / "inputs").iterdir()} == plan["sha256"], "Changed inputs")
        check(all(digest(args.drivers / n) == h for n, h in plan["driver_sha256"].items()), "Changed drivers")
        for group in plan["schedule"]:
            run(work, args, plan, group)
    verify(work, plan)


if __name__ == "__main__":
    main()
