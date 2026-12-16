"""Run the frozen composition experiment, keeping first calls and warm passes separate."""
import argparse
import csv
import ctypes
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WORKLOAD = HERE / "composition.edn"
CASES = ("q1", "q3", "two", "hub", "three")
FIELDS = ("engine", "round", "query", "ns", "rows", "plan", "source", "allocated_bytes", "collections")
FUSION_FIELDS = (*FIELDS, "kernel", "gc_ns", "trial", "input_rows")
STEADY_FIELDS = (*FUSION_FIELDS[:-2], "between_gc_ns", "trial", "input_rows")
HEAP_FIELDS = ("engine", "stage", "used_bytes", "heap_bytes", "footprint_bytes", "full_gc_ns", "count_bytes")
DRIVERS = ("composition_bench.jank", "datalevin.clj", "composition.py")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fingerprint():
    source = sorted((ROOT / "src").rglob("*.jank"), key=str)
    lines = "".join(f"{digest(p)}  {p.relative_to(ROOT)}\n" for p in source)
    return hashlib.sha256(lines.encode()).hexdigest()


def sample_footprint(proc, samples):
    """The Clojure launcher execs Java, so the same PID covers startup and queries."""
    lib = ctypes.CDLL("/usr/lib/libproc.dylib")
    # Darwin rusage_info_v2 has a UUID followed by 18 uint64_t counters.
    usage = (ctypes.c_uint64 * 20)()
    while proc.poll() is None:
        if lib.proc_pid_rusage(proc.pid, 2, ctypes.byref(usage)) == 0:
            samples.append(usage[9])
        time.sleep(0.1)


def run(cmd, cwd, data, phase, native, samples=None):
    """Check subprocess output as well as status. Some AOT errors exit zero."""
    steady = phase in ("steady", "steady-columns")
    rounds = 21 if steady else 4
    order = [(r, CASES[(r + i) % len(CASES)]) for r in range(rounds) for i in range(len(CASES))]
    command = [*cmd, data, WORKLOAD, phase]
    if phase == "load":
        out = subprocess.check_output(command, cwd=cwd, text=True)
        if out.strip():
            raise RuntimeError(out)
        return
    with subprocess.Popen(command, cwd=cwd, text=True, stdout=subprocess.PIPE) as proc:
        if samples is not None:
            monitor = threading.Thread(target=sample_footprint, args=(proc, samples))
            monitor.start()
        try:
            for r, name in order:
                line = proc.stdout.readline()
                fields = next(csv.reader([line]))
                extra = []
                if native:
                    fusion = steady or phase in ("fusion", "unfused")
                    length = 11 if steady else 10 if fusion else 8
                    if len(fields) != length or fields[:2] != [str(r), name]:
                        raise RuntimeError(f"{phase} expected {r} {name}, got {line}")
                    _, _, ns, count, plan, source, allocated, gc, *extra = fields
                    if not plan or not allocated.isdecimal() or not gc.isdecimal():
                        raise RuntimeError(f"Malformed measurement {line}")
                    if fusion:
                        expected = "row" if phase == "unfused" else "fused-batch"
                        if (extra[0] != expected or not all(v.isdecimal() for v in extra[1:])
                                or int(extra[1]) > int(ns)):
                            raise RuntimeError(f"Expected {expected} and GC time, got {line}")
                else:
                    if len(fields) != 3 or fields[0] != name:
                        raise RuntimeError(f"JVM expected {r} {name}, got {line}")
                    _, ns, count = fields
                    plan = source = allocated = gc = ""
                if int(ns) <= 0 or int(count) <= 0:
                    raise RuntimeError(f"Empty measurement {line}")
                yield r, name, int(ns), int(count), plan, source, allocated, gc, *extra
            extra = proc.stdout.read()
            if proc.wait() != 0 or extra.strip():
                raise RuntimeError(f"Unexpected output or failure {extra}")
        except BaseException:
            if proc.poll() is None:
                proc.terminate()
            raise
        finally:
            if samples is not None:
                monitor.join()


def inspect_heap(out, data, baseline, native):
    """Keep full collections in their own fresh processes after timing."""
    with (out / "heap.csv").open("x", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(HEAP_FIELDS)
        for name, runner, phase in (("Baseline", baseline, "heap"), ("Javelin", native, "heap"),
                                    ("Columns", native, "heap-columns")):
            print(f"Heap samples {name}", flush=True, file=sys.stderr)
            cmd, cwd = runner
            result = subprocess.check_output([*cmd, data, WORKLOAD, phase], cwd=cwd, text=True)
            rows = list(csv.reader(result.splitlines()))
            stages = ["before", "open", "counted", "queried", "closed"]
            if len(rows) != len(stages) or [row[0] for row in rows if row] != stages:
                raise RuntimeError(f"Incomplete heap samples for {name}: {result}")
            for row in rows:
                if (len(row) != len(HEAP_FIELDS) - 1 or min(map(int, (row[1], row[2], row[4]))) <= 0
                        or int(row[3]) < -1 or not row[5].isdecimal()):
                    raise RuntimeError(f"Invalid heap sample {row}")
                writer.writerow((name, *row))
            stream.flush()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="Output of prepare_composition.py")
    parser.add_argument("datalevin", type=Path, help="Datalevin checkout with compiled Java classes")
    parser.add_argument("out", type=Path, help="New results directory")
    parser.add_argument("--binary", type=Path, default=ROOT / "target/jank/composition/composition-bench")
    parser.add_argument("--preloaded", action="store_true", help="Reuse both completed loads")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--fusion", action="store_true",
                       help="Run three rotating trials against Datalevin and the unfused row path")
    modes.add_argument("--steady", type=Path, metavar="BASELINE_BINARY",
                       help="Compare 20 repeats on default and scoped reads, Datalevin and a prior engine")
    args = parser.parse_args()
    data = args.data.resolve()
    binary = args.binary.resolve()
    native = ([binary], ROOT)
    jvm = (["clojure", "-J-Xmx5g", "-M:dev", HERE / "datalevin.clj"], args.datalevin.resolve())
    if not args.preloaded and any((data / d).exists() for d in ("columns", "datalevin", "javelin")):
        parser.error("Prepare fresh input for a new load.")
    args.out.mkdir(parents=True)
    hashes = {"source": fingerprint(), "binary": digest(binary), "workload": digest(WORKLOAD),
              "facts": digest(data / "facts.bin"), "manifest": digest(data / "manifest.edn")}
    if args.fusion or args.steady:
        inputs = json.loads((data / "input-rows.json").read_text())
        if set(inputs) != set(CASES) or any(n <= 0 for n in inputs.values()):
            raise ValueError("Missing or empty aggregation inputs")
        hashes["input_rows"] = digest(data / "input-rows.json")
    if args.steady:
        baseline = ([args.steady.resolve()], ROOT)
        hashes["baseline_binary"] = digest(args.steady)
        for filename in DRIVERS:
            hashes[filename] = digest(HERE / filename)
    (args.out / "hashes.json").write_text(json.dumps(hashes, indent=2) + "\n")
    if not args.preloaded:
        for runner in (native, jvm):
            list(run(*runner, data, "load", runner == native))
    sizes = {}
    times = {}
    footprints = []
    if args.steady:
        runs = [("Javelin", native, "steady"), ("Datalevin", jvm, "steady"),
                ("Baseline", baseline, "steady"), ("Columns", native, "steady-columns")]
        fields = STEADY_FIELDS
    else:
        runs = [("Javelin", native, "fusion" if args.fusion else "composition"),
                ("Datalevin", jvm, "composition"),
                ("Unfused", native, "unfused") if args.fusion else ("Control", native, "without")]
        fields = FUSION_FIELDS if args.fusion else FIELDS
    with (args.out / "results.csv").open("x", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(fields)
        for trial in range(len(runs) if args.fusion or args.steady else 1):
            for engine, runner, phase in runs[trial:] + runs[:trial]:
                print(f"Trial {trial + 1} {engine}", flush=True, file=sys.stderr)
                samples = [] if args.steady and sys.platform == "darwin" else None
                for row in run(*runner, data, phase, runner != jvm, samples):
                    r, name, ns, count, plan = row[:5]
                    if sizes.setdefault(name, count) != count:
                        raise RuntimeError(f"Cardinality changed for {name}")
                    if r:
                        times.setdefault((engine, name), []).append(ns)
                    print(f"{r} {name:6} {ns / 1e6:10.3f} ms {plan}", flush=True, file=sys.stderr)
                    if args.fusion or args.steady:
                        if runner == jvm:
                            row += ("",) * (len(fields) - len(row) - 3)
                        row += (trial + 1, inputs[name])
                    if len(row) + 1 != len(fields):
                        raise RuntimeError(f"Wrong field count for {engine} {phase}")
                    writer.writerow((engine, *row))
                    stream.flush()
                if samples is not None:
                    if not samples or not max(samples):
                        raise RuntimeError(f"No physical footprint samples for {engine}")
                    footprints.append((engine, trial + 1, len(samples), max(samples)))
    if footprints:
        with (args.out / "footprint.csv").open("x", newline="") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(("engine", "trial", "samples", "peak_footprint_bytes"))
            writer.writerows(footprints)
    if args.steady:
        inspect_heap(args.out, data, baseline, native)
        if (digest(args.steady) != hashes["baseline_binary"]
                or any(digest(HERE / f) != hashes[f] for f in DRIVERS)):
            raise RuntimeError("Baseline binary or drivers changed during measurement")
    if fingerprint() != hashes["source"] or digest(binary) != hashes["binary"] or digest(WORKLOAD) != hashes["workload"]:
        raise RuntimeError("Source, binary or workload changed during measurement")
    for (engine, name), samples in times.items():
        print(f"{engine:10} {name:6} {statistics.median(samples)/1e6:12.3f} ms")


if __name__ == "__main__":
    main()
