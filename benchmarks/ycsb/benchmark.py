#!/usr/bin/env python3
"""Generate deterministic YCSB traces, run both engines serially and verify the recordings."""
import argparse
import csv
import ctypes
import gzip
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import re
import selectors
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PIN = "fc56446e29e0384e4ce5e373c29b6c524c263255"
ENGINES = ("datalevin", "javelin")
WORKLOADS = dict(a={"read", "update"}, b={"read", "update"}, c={"read"},
                 d={"read", "insert"}, e={"scan", "insert"}, f={"read", "rmw"})
WIDTHS = (1, 8)
CASES = list(itertools.product(("kv", "datalog"), WORKLOADS, WIDTHS, ("warmup", "measured")))


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def label(case):
    return "-".join(map(str, case))


def prepare(work, tree, records, warmup, measured):
    check(tree and min(records, warmup, measured) > 0, "Supply --tree and positive trace sizes")
    inputs = work / "inputs"
    inputs.mkdir(parents=True)
    source = inputs / "workload.clj"
    source.write_bytes(subprocess.check_output(
        ["git", "show", f"{PIN}:benchmarks/ycsb-bench/src/ycsb_bench/workload.clj"], cwd=ROOT))
    subprocess.run(["clojure", "-J-Xmx4g", "-M:dev", HERE / "generate.clj", source, inputs,
                    str(records), str(warmup), str(measured), ",".join(WORKLOADS),
                    ",".join(map(str, WIDTHS))], cwd=tree, check=True)
    cases = "\n".join(f"[:{a} :{w} {n} :{p}]" for a, w, n, p in CASES)
    (inputs / "cases.edn").write_text(f"[{cases}]\n")
    plan = dict(datalevin=PIN, seed=17, records=records, warmup=warmup, measured=measured,
                batch=100, fields=10, bytes_per_field=100, max_scan=100, sample_ms=100,
                sha256={p.name: digest(p) for p in sorted(inputs.iterdir())})
    (work / "manifest.json").write_text(json.dumps(plan, indent=2) + "\n")


def capture(proc, log, memory):
    lib = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True)
    usage = (ctypes.c_uint64 * 20)()
    samples = csv.writer(memory, lineterminator="\n")
    samples.writerow(["elapsed_ms", "physical_footprint_bytes"])
    start = tick = time.monotonic()
    with selectors.DefaultSelector() as selector:
        selector.register(proc.stdout, selectors.EVENT_READ)
        while True:
            now = time.monotonic()
            if now >= tick:
                if not lib.proc_pid_rusage(proc.pid, 2, ctypes.byref(usage)):
                    # rusage_info_v2 starts with a 16-byte UUID, then seven
                    # uint64_t counters before ri_phys_footprint.
                    samples.writerow([round((now - start) * 1000), usage[9]])
                    check(usage[9] <= 16 * 1024**3, "Driver exceeded 16 GiB")
                elif proc.poll() is None:
                    raise OSError(ctypes.get_errno(), "Footprint sampling failed")
                tick = now + 0.1
            if selector.select(max(0, tick - time.monotonic())):
                data = os.read(proc.stdout.fileno(), 65536)
                if not data:
                    break
                log.write(data)
                log.flush()
                print(data.decode(), end="", flush=True)
    check(proc.wait() == 0, "Driver failed")


def run(engine, work, tree):
    check(sys.platform == "darwin", "Physical footprint measurement requires macOS")
    plan = json.loads((work / "manifest.json").read_text())
    inputs = work / "inputs"
    check({p.name: digest(p) for p in inputs.iterdir()} == plan["sha256"], "Changed trace inputs")
    if engine == "datalevin":
        check(tree, "Supply --tree pointing to the compiled Datalevin source tree")
        cmd = ["clojure", "-J-Xmx4g", "-M:dev", HERE / "datalevin.clj", HERE / "ycsb_bench.cljc"]
    else:
        tree = ROOT
        cmd = [ROOT / "target/jank/ycsb/ycsb-bench"]
    out = work / engine
    out.mkdir()
    with (work / f"{engine}.csv").open("xb") as log, (work / f"{engine}-memory.csv").open("x") as memory:
        with subprocess.Popen([*cmd, inputs, out], cwd=tree, stdout=subprocess.PIPE, bufsize=0) as proc:
            try:
                capture(proc, log, memory)
            finally:
                if proc.poll() is None:
                    proc.terminate()
    with gzip.open(work / f"{engine}-samples.csv.gz", "xt", compresslevel=6) as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["case", "op", "ns"])
        for case in CASES:
            trace = (inputs / f"{label(case[1:])}.edn").read_text()
            ops = re.findall(r"\[:([a-z]+) ", trace)
            times = (out / f"{label(case)}.ns").read_text().splitlines()
            check(len(ops) == len(times) == plan[case[3]], f"Incomplete trace {case}")
            writer.writerows((label(case), op, ns) for op, ns in zip(ops, times))
    list(verify_engine(work, engine, plan, {}))


def verify_engine(work, engine, plan, traces):
    with (work / f"{engine}.csv").open() as log, gzip.open(work / f"{engine}-samples.csv.gz", "rt") as data:
        events = csv.reader(log)
        samples = csv.DictReader(data)
        for case in CASES:
            api, workload, width, phase = case
            name = label(case)
            loaded, elapsed, verified = next(events), next(events), next(events)
            for row, event in zip((loaded, elapsed, verified), ("loaded", "elapsed", "verified")):
                check(row[:2] == [event, name] and int(row[2]) > 0, f"Invalid {event} for {name}")
            wall = int(elapsed[2])
            latencies = {"all": []}
            ops = []
            for _ in range(plan[phase]):
                row = next(samples)
                op, ns = row["op"], int(row["ns"])
                check(row["case"] == name and op in WORKLOADS[workload] and 0 <= ns <= wall,
                      f"Invalid sample for {name}")
                latencies["all"].append(ns)
                latencies.setdefault(op, []).append(ns)
                ops.append(op)
            check(ops == traces.setdefault(case[1:], ops), f"Mismatched operations for {name}")
            count, committed, durable = map(int, verified[2:])
            check(count == plan["records"] + ops.count("insert") and durable >= committed > 0,
                  f"Incorrect record count or missing WAL acknowledgement for {name}")
            if phase == "measured":
                for op, times in latencies.items():
                    times.sort()
                    percentiles = [times[math.ceil(len(times) * p / 100) - 1] / 1000 for p in (50, 95, 99)]
                    yield [engine, api, workload.upper(), width, op, len(times),
                           int(loaded[2]) / 1e6, wall / 1e6, round(1e9 * len(times) / wall, 2), *percentiles]
        check(next(events) == ["complete", str(len(CASES))] and next(events, None) is None
              and next(samples, None) is None, f"Incomplete or extra data for {engine}")
    with (work / f"{engine}-memory.csv").open() as memory:
        peak = max(int(row["physical_footprint_bytes"]) for row in csv.DictReader(memory))
        check(peak > 0, "No footprint samples")
        print(f"{engine} verified {len(CASES)} phases, peak footprint {peak / 2**20:.1f} MiB")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", *ENGINES, "verify"))
    parser.add_argument("workdir", type=Path)
    parser.add_argument("--tree", type=Path)
    parser.add_argument("--records", type=int, default=10000)
    parser.add_argument("--warmup", type=int, default=1000)
    parser.add_argument("--ops", type=int, default=10000)
    args = parser.parse_args()
    work = args.workdir.resolve()
    if args.action == "prepare":
        prepare(work, args.tree, args.records, args.warmup, args.ops)
    elif args.action == "verify":
        plan = json.loads((work / "manifest.json").read_text())
        traces = {}
        rows = [row for engine in ENGINES for row in verify_engine(work, engine, plan, traces)]
        with (work / "summary.csv").open("w") as out:
            writer = csv.writer(out, lineterminator="\n")
            writer.writerow(["engine", "api", "workload", "workers", "operation", "requests",
                             "load_ms", "wall_ms", "ops_s", "p50_us", "p95_us", "p99_us"])
            writer.writerows(rows)
    else:
        run(args.action, work, args.tree)


if __name__ == "__main__":
    main()
