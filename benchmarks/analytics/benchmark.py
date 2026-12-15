"""Run the analytics pilot sequentially, rejecting incomplete native and JVM passes."""
import argparse
import csv
from pathlib import Path
import statistics
import subprocess
import sys

HERE = Path(__file__).resolve().parent
WORKLOAD = HERE / "workload.edn"
QUERIES = ("q4", "q6", "minimum", "orders", "is1", "is3", "degree", "triangles")
MEASURED = ("first", "second", "third")
DIAGNOSTICS = {
    "isolated": ("orders", "triangles"),
    "spill": ("orders", "triangles"),
    "control": ("triangles",) * 5,
    "traversal": ("triangles",) * 5,
    "orders-repeat": ("q4",) * 5,
}
FIELDS = ("engine", "phase", "query", "rows", "ns", "runs", "bytes_written",
          "allocated_bytes", "collections")


def run(engine, phase, command, directory, data):
    # Some jank AOT exceptions appear on stdout with a successful exit code.
    proc = subprocess.run([*command, data, WORKLOAD, phase], cwd=directory,
                          check=True, text=True, stdout=subprocess.PIPE)
    rows = list(csv.reader(proc.stdout.splitlines()))
    expected = () if phase == "load" else DIAGNOSTICS.get(phase, QUERIES)
    if tuple(row[0] for row in rows if row) != expected or len(rows) != len(expected):
        raise RuntimeError(f"Incomplete {engine} {phase} pass\n{proc.stdout}")
    native = engine == "Javelin"
    for row in rows:
        if len(row) != (7 if native else 3) or not all(v.isdecimal() for v in row[1:]):
            raise RuntimeError(f"Unexpected {engine} {phase} record {row}")
        name, ns, count, *metrics = row
        if int(ns) <= 0 or int(count) <= 0:
            raise RuntimeError(f"Empty {engine} measurement {row}")
        if native and phase == "spill" and min(map(int, metrics[:2])) <= 0:
            raise RuntimeError(f"Expected a spill for {name}")
        yield (engine, phase, name, count, ns, *metrics)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="Fresh directory produced by prepare.py")
    parser.add_argument("datalevin", type=Path, help="Compiled Datalevin source tree")
    parser.add_argument("output", type=Path, help="New CSV file")
    parser.add_argument("--binary", type=Path,
                        default=HERE.parents[1] / "target/jank/analytics/analytics-bench")
    parser.add_argument("--control", type=Path,
                        help="Same driver compiled against 01407a2a for a triangle comparison")
    args = parser.parse_args()
    data = args.data.resolve()
    if any((data / name).exists() for name in ("javelin", "columns", "datalevin")):
        parser.error("Use a fresh data directory to avoid reloading an existing store.")
    native = ("Javelin", [args.binary.resolve()], HERE)
    jvm = ("Datalevin", ["clojure", "-J-Xmx5g", "-M:dev", HERE / "datalevin.clj"],
           args.datalevin.resolve())
    passes = [(runner, phase) for phase in ("load", "warmup", *MEASURED)
              for runner in (native, jvm)]
    passes.extend([(native, "isolated"), (native, "spill")])
    if args.control:
        passes.append((("Javelin", [args.control.resolve()], HERE), "control"))
    passes.extend((runner, phase) for runner in (native, jvm)
                  for phase in ("traversal", "orders-repeat"))
    times = {}
    counts = {}
    with args.output.open("x", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(FIELDS)
        for (engine, command, directory), phase in passes:
            print(engine, phase, file=sys.stderr, flush=True)
            for row in run(engine, phase, command, directory, data):
                name, count, ns = row[2:5]
                if counts.setdefault(name, count) != count:
                    raise RuntimeError(f"Row count changed for {name}")
                if phase in MEASURED:
                    times.setdefault((name, engine), []).append(int(ns))
                writer.writerow(row + ("",) * (len(FIELDS) - len(row)))
            stream.flush()
    for (name, engine), samples in times.items():
        print(f"{name:12} {engine:10} {statistics.median(samples) / 1e6:10.3f} ms")


if __name__ == "__main__":
    main()
