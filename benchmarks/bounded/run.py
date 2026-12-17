#!/usr/bin/env python3
"""Compare identical public Datalog forms with in-memory and bounded execution."""
import argparse
import csv
import ctypes
import platform
import subprocess
import tempfile
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CASES = {
    "small": ("ordered", 1024, 0, 0),
    "top-k": ("top-k", 30000, 0, 0),
    "sort": ("ordered", 30000, 0, 65536),
    "skew": ("join", 1024, 180, 65536),
    "automatic-medium": ("ordered", 75000, 0, 0),
    "automatic": ("ordered", 100000, 0, 0),
    "duplicates": ("duplicates", 100000, 0, 0),
}
STAGE_FIELDS = (
    "phase", "runs", "merge_runs", "bytes_written", "peak_buffer_bytes",
    "peak_merge_bytes", "max_open_runs", "blocks", "replays",
)


def footprint_sampler(pid):
    if platform.system() != "Darwin":
        return lambda: None
    rusage = ctypes.CDLL("/usr/lib/libproc.dylib").proc_pid_rusage
    counters = (ctypes.c_uint64 * 20)()
    return lambda: counters[9] if rusage(pid, 2, ctypes.byref(counters)) == 0 else None


def read_trial(command, cwd, log_dir, iterations, scratch):
    events = []
    stages = []
    active = None
    failure = []
    run = None
    done = False
    measured = False
    log_dir.mkdir()
    with (log_dir / "stderr.log").open("w") as errors:
        proc = subprocess.Popen(command, cwd=cwd, text=True, stdout=subprocess.PIPE, stderr=errors)
        sample = footprint_sampler(proc.pid)
        lock = threading.Lock()
        stop = threading.Event()

        def monitor():
            while not stop.wait(0.01):
                with lock:
                    if active is not None and not measured:
                        memory = sample()
                        if memory is not None:
                            active["samples"] += 1
                            active["peak_footprint_bytes"] = max(active["peak_footprint_bytes"], memory)

        def collect():
            nonlocal active, run, done, measured
            try:
                with (log_dir / "stdout.log").open("w") as output:
                    for line in proc.stdout:
                        output.write(line)
                        tag, *fields = line.rstrip("\n").split(",")
                        if tag == "begin":
                            if active is not None or int(fields[0]) != len(events):
                                raise ValueError(f"Unexpected query begin: {line!r}")
                            run = int(fields[0])
                            with lock:
                                next_sample = sample()
                                measured = False
                                active = {
                                    "run": run, "samples": int(next_sample is not None),
                                    "peak_footprint_bytes": next_sample or 0,
                                }
                        elif tag == "stage":
                            if active is None:
                                raise ValueError("Spill stage reported outside active query")
                            values = [fields[0], *map(int, fields[1:])]
                            stages.append({"run": run, **dict(zip(STAGE_FIELDS, values, strict=True))})
                        elif tag == "measured":
                            if active is None or measured or int(fields[0]) != run:
                                raise ValueError(f"Unexpected measurement marker: {line!r}")
                            with lock:
                                memory = sample()
                                if memory is not None:
                                    active["samples"] += 1
                                    active["peak_footprint_bytes"] = max(active["peak_footprint_bytes"], memory)
                                measured = True
                        elif tag == "end":
                            finished, rows, elapsed_ns = map(int, fields)
                            if active is None or not measured or finished != run or elapsed_ns <= 0:
                                raise ValueError(f"Unexpected query completion: {line!r}")
                            with lock:
                                events.append({**active, "rows": rows, "elapsed_ns": elapsed_ns})
                                active = None
                        elif tag == "done":
                            done = True
            except (OSError, ValueError) as exc:
                failure.append(exc)
                proc.kill()

        observer = threading.Thread(target=monitor)
        collector = threading.Thread(target=collect)
        observer.start()
        collector.start()
        try:
            proc.wait(timeout=600)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            collector.join()
            stop.set()
            observer.join()
    if failure:
        raise RuntimeError(f"Invalid benchmark trace in {log_dir}") from failure[0]
    if proc.returncode or not done or len(events) != iterations + 1:
        raise RuntimeError(f"Incomplete benchmark trial in {log_dir} (exit {proc.returncode})")
    if any(scratch.iterdir()):
        raise RuntimeError(f"Spill files remained in {scratch}")
    return events, stages


def trial(args, case, label, repeat):
    workload, n, skew, forced_budget = CASES[case]
    budget = forced_budget if label in {"frozen-forced", "forced"} else 0
    with tempfile.TemporaryDirectory(prefix="spill-", dir=args.output) as path:
        common = [label, workload, str(n), str(skew), str(args.iterations), str(budget), path]
        if label == "datalevin":
            command = ["clojure", "-M:dev", HERE / "datalevin.clj", *common]
            cwd = args.datalevin
        else:
            binary = {"m15": args.baseline, "frozen": args.frozen,
                      "frozen-forced": args.frozen}.get(label, args.candidate)
            command = [binary, *common]
            cwd = ROOT
        rows, stages = read_trial(command, cwd, args.output / f"{case}-{repeat}-{label}",
                                  args.iterations, Path(path))
    expected = {
        "ordered": n,
        "join": skew * skew + n - skew,
        "top-k": min(32, max(0, n - 17)),
        "duplicates": n // 8,
    }[workload]
    if any(record["rows"] != expected for record in rows):
        raise ValueError(f"Unexpected result cardinality for {case}/{label}")
    for run in rows:
        work = [item for item in stages if item["run"] == run["run"]]
        if case in {"small", "top-k"} and work:
            raise ValueError(f"Small query selected a bounded stage for {case}/{label}")
        if label in {"frozen-forced", "forced"} or (
            case in {"automatic", "automatic-medium", "duplicates"} and label in {"frozen", "m16"}
        ):
            phase = "ordered-distinct" if label in {"m16", "forced"} else "sort"
            if not any(item["phase"] == phase and item["max_open_runs"] > 1 for item in work):
                raise ValueError(f"Expected external sorting with merge for {case}/{label}")
        if case == "skew" and label == "forced":
            if not any(item["phase"] == "join" and item["replays"] > 1 for item in work):
                raise ValueError("Skew workload did not replay the right side across join blocks")
    context = dict(case=case, trial=repeat, engine=label, n=n, skew=skew, forced_budget=budget)
    return ([{**context, **item} for item in rows], [{**context, **item} for item in stages])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("baseline", "candidate", "datalevin", "output"):
        parser.add_argument(f"--{key}", type=lambda value: Path(value).resolve(), required=True)
    parser.add_argument("--frozen", type=lambda value: Path(value).resolve(),
                        help="Also measure the optional frozen pre-optimization M16 binary")
    parser.add_argument("--cases", choices=CASES, nargs="+", default=list(CASES))
    parser.add_argument("--iterations", type=int, default=2)
    parser.add_argument("--trials", type=int, default=2)
    args = parser.parse_args()
    if args.iterations < 1 or args.trials < 1:
        parser.error("must run at least one measured iteration and one trial")
    args.output.mkdir(parents=True, exist_ok=True)
    context = ["case", "trial", "engine", "n", "skew", "forced_budget", "run"]
    with (args.output / "runs.csv").open("x", newline="") as rows_file, \
         (args.output / "stages.csv").open("x", newline="") as stages_file:
        rows = csv.DictWriter(rows_file, context + ["samples", "peak_footprint_bytes", "rows", "elapsed_ns"],
                              lineterminator="\n")
        stages = csv.DictWriter(stages_file, context + list(STAGE_FIELDS), lineterminator="\n")
        rows.writeheader()
        stages.writeheader()
        for repeat in range(1, args.trials + 1):
            for case in args.cases:
                arms = ["m15", "m16", "datalevin"]
                if args.frozen:
                    arms.insert(1, "frozen")
                if CASES[case][-1]:
                    arms[-1:-1] = ["frozen-forced", "forced"] if args.frozen else ["forced"]
                if repeat % 2 == 0:
                    arms.reverse()
                for label in arms:
                    print(f"{case} trial {repeat} {label}", flush=True)
                    run_rows, run_stages = trial(args, case, label, repeat)
                    rows.writerows(run_rows)
                    stages.writerows(run_stages)
                    rows_file.flush()
                    stages_file.flush()


if __name__ == "__main__":
    main()
