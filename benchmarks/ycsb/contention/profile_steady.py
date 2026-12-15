#!/usr/bin/env python3
"""Sample current AOT prepared YCSB C and E workers at steady state on macOS."""
import argparse
import csv
from collections import Counter
from pathlib import Path
import re
import subprocess
import time

WIDTHS = (2, 4, 8)
APIS = ("datalog", "kv")
CASES = (("c", 257), ("e", 13))


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def classify(path, workers):
    """Count outermost matching frames per sampled stack branch."""
    stack = {}
    stack_categories = {}
    current = None
    unnamed = False
    worker_frame = False
    counts = Counter()
    per_worker = {}

    def finish():
        if current is not None and unnamed:
            per_worker[current] = {**dict(counts), "worker_match": int(worker_frame)}

    for line in path.read_text().split("Total number in stack")[0].splitlines():
        thread = re.match(r"^\s+(\d+) Thread_(\d+)(.*)$", line)
        if thread:
            finish()
            current = thread[2]
            unnamed = not thread[3].strip()
            counts = Counter(samples=int(thread[1]) if unnamed else 0)
            stack.clear()
            stack_categories.clear()
            worker_frame = False
            continue
        if current is None or not unnamed:
            continue
        frame = re.match(r"^([ !+|:]+)(\d+) (\S+)", line)
        if not frame:
            continue
        depth, samples, name = len(frame[1]), int(frame[2]), frame[3]
        stack = {d: s for d, s in stack.items() if d < depth}
        stack_categories = {d: s for d, s in stack_categories.items() if d < depth}
        stack[depth] = name
        if name.startswith(("steady_bench$lane", "steady_bench$point_lane", "steady_bench$point_window")):
            worker_frame = True
        frames = tuple(stack.values())

        validation = any(x.startswith(("ycsb_bench$check_record_BANG", "steady_bench$valid_fields_QMARK_"))
                         for x in frames)
        engine_frame = any(x.startswith("javelin_") for x in frames)
        if name == "__psynch_mutexwait":
            counts["mutex_wait"] += samples
            allocator = any(x.startswith(("GC_malloc", "GC_generic_malloc")) for x in frames)
            lifecycle = any(x.startswith(("javelin_lmdb$locked_", "javelin_lmdb$guarded_probe_id",
                                          "javelin_lmdb$committed_id")) for x in frames)
            transaction = any(x.startswith("javelin_lmdb$read_transaction") for x in frames)
            if validation:
                counts["validation_mutex_wait"] += samples
            if allocator:
                counts["allocator_wait"] += samples
                if "GC_generic_malloc_many" in frames:
                    counts["allocator_refill"] += samples
                if validation:
                    counts["allocator_wait_validation"] += samples
                elif engine_frame:
                    counts["allocator_wait_engine"] += samples
                    if any(x.startswith("javelin_projection::packed_tuple") for x in frames):
                        counts["allocator_wait_packed_tuple"] += samples
                else:
                    counts["allocator_wait_driver"] += samples
                if any(x.startswith("javelin_lmdb$begin_") for x in frames) and any(
                        x.startswith("_jank_eval_str") for x in frames):
                    counts["allocator_wait_begin_edn"] += samples
            elif lifecycle:
                counts["lifecycle_wait"] += samples
            elif transaction:
                counts["transaction_mutex_wait"] += samples
            else:
                counts["other_mutex_wait"] += samples
        if name == "semop" and any("mdb_txn_renew0" in x for x in frames):
            counts["reader_semaphore"] += samples
        if name in {"__psynch_cvwait", "__ulock_wait", "__semwait_signal",
                    "semaphore_wait_trap", "mach_msg_trap", "thread_switch"}:
            counts["scheduler_wait"] += samples

        inherited = set().union(*stack_categories.values()) if stack_categories else set()
        found = set()
        if name.startswith(("javelin_query_projection$projected_", "javelin_projection::packed_tuple")):
            found.add("projection")
        if name.startswith(("ycsb_bench$check_record_BANG", "steady_bench$valid_fields_QMARK_")):
            found.add("check_record")
        if name.startswith("javelin_store$db_"):
            found.add("store_db")
        if name.startswith("jank::runtime::meta("):
            # Use the nearest engine caller. A lookup in check-view can have
            # store/db further up its stack, and db can read meta directly.
            caller = next((x for x in reversed(frames) if x.startswith("javelin_")), "")
            if caller.startswith("javelin_store$check_view_"):
                found.add("snapshot_meta")
            elif caller.startswith(("javelin_store$writer_", "javelin_store$closed_QMARK_",
                                    "javelin_store$group_", "javelin_store$db_", "javelin_store$live_")):
                found.add("connection_meta")
        if name.startswith("folly::SharedMutexImpl<"):
            for category in ("connection_meta", "snapshot_meta"):
                if category in inherited:
                    found.add(category + "_mutex")
        in_lmdb_begin = any(x.startswith("javelin_lmdb$begin_") for x in frames)
        if name.startswith("_jank_eval_str") and in_lmdb_begin:
            found.add("begin_edn_eval")
        if name.startswith("jank::runtime::context::forcefully_read_string") and in_lmdb_begin:
            found.add("begin_edn_read")
        if name.startswith("jank::read::parse::processor::parse_map") and in_lmdb_begin:
            found.add("begin_edn_parse_map")
        if name.startswith("javelin_lmdb$try_probe"):
            found.add("probe_fast_path")
        if name.startswith("javelin_lmdb$guarded_probe_id"):
            found.add("probe_guarded_path")
        if name.startswith("javelin_lmdb$read_transaction"):
            found.add("read_transaction")
        if name.startswith("javelin_lmdb$try_stable_read"):
            found.add("try_stable_read")
        if name.startswith("javelin_lmdb$seed_stable_read"):
            found.add("seed_stable_read")
        if name.startswith(("javelin_kv$get_value", "javelin_kv$get_first_n",
                           "javelin_kv$read_dbi", "javelin_kv$scan")):
            found.add("kv_read")
        if name.startswith(("javelin_kv$dec_value", "javelin_kv_codec$decode")):
            found.add("kv_decode")
        if name.startswith(("javelin_core$execute_prepared", "javelin_core$prepare_q",
                           "javelin_query_planner$dispatch")):
            found.add("prepared_dispatch")
        if name.startswith(("jank::runtime::obj::future", "jank::runtime::future")):
            found.add("future_runtime")
        fresh = found - inherited
        for category in fresh:
            counts[category] += samples
        stack_categories[depth] = found

    finish()
    matched_workers = sum(values["worker_match"] for values in per_worker.values())
    check(matched_workers == workers,
          f"Expected {workers} lane workers in {path}, found {matched_workers}; all unnamed threads are retained")
    rows = [{"thread": tid, **values} for tid, values in per_worker.items()]
    total = Counter()
    for values in per_worker.values():
        if values["worker_match"]:
            total.update({key: value for key, value in values.items() if key != "worker_match"})
        for key, value in values.items():
            if key not in ("samples", "worker_match"):
                check(value <= values["samples"],
                      f"{key} count exceeds worker samples in {path}, thread {values}")
        check(values.get("allocator_wait", 0) == sum(values.get(key, 0) for key in
              ("allocator_wait_validation", "allocator_wait_engine", "allocator_wait_driver")),
              f"Allocator wait breakdown does not sum in {path}, thread {values}")
    return rows, dict(total)


def run_case(binary, inputs, output, api, workload, width, stride, *, precompute_inputs=False, point_mode=None):
    label = f"{api}-{workload}-{width}"
    case_dir = output / label
    case_dir.mkdir(parents=True, exist_ok=False)
    precomputed = precompute_inputs and (api, workload) == ("datalog", "c")
    extra = f" :{point_mode}" if point_mode else ""
    settings = f"[:{api} :{workload} [{width}] {stride} [5000000000 5000000000] {str(precomputed).lower()}{extra}]"
    command = [str(binary), str(inputs), str(case_dir), settings]
    sample_path = case_dir / "workers.txt"
    log_path = case_dir / "run.log"
    stderr_path = case_dir / "stderr.log"
    with log_path.open("x") as log, stderr_path.open("x") as stderr:
        proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=stderr,
                                text=True, bufsize=1)
        try:
            first = proc.stdout.readline().strip()
            log.write(first + "\n")
            check(first == f"loaded,{label},10000", f"Unexpected start from {label}: {first}")
            time.sleep(5.5)
            sample_started = time.monotonic()
            sampled = subprocess.run(["/usr/bin/sample", str(proc.pid), "2", "1", "-file",
                                      str(sample_path)], text=True, capture_output=True)
            sample_elapsed = time.monotonic() - sample_started
            check(sampled.returncode == 0,
                  f"sample failed for {label}: {sampled.stderr.strip()}")
            check(5.5 + sample_elapsed < 10.0,
                  f"sample for {label} extended beyond the measured interval")
            for line in proc.stdout:
                log.write(line)
                log.flush()
            check(proc.wait() == 0, f"Steady-state driver failed for {label}")
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait()
    lines = log_path.read_text().splitlines()
    check(any(line.startswith(f"verified,{label},") for line in lines),
          f"Missing verification for {label}")
    complete = f"complete,1,{point_mode}" if point_mode else "complete,1"
    check(lines[-1] == complete, f"Missing completion marker for {label}")
    return None


def write_counts(output, apis=APIS, cases=CASES, widths=WIDTHS):
    results = []
    for api in apis:
        for workload, _ in cases:
            for width in widths:
                label = f"{api}-{workload}-{width}"
                profile = output / label / "workers.txt"
                worker_rows, total = classify(profile, width)
                results.extend({"api": api, "workload": workload.upper(), "workers": width,
                                **row, "worker_match": "yes" if row.get("worker_match") else "no"}
                               for row in worker_rows)
                results.append({"api": api, "workload": workload.upper(), "workers": width,
                                "thread": "all", "worker_match": "", **total})
    fields = ["api", "workload", "workers", "thread", "worker_match", "samples", "mutex_wait",
              "validation_mutex_wait", "check_record", "allocator_wait", "allocator_refill",
              "allocator_wait_validation", "allocator_wait_engine", "allocator_wait_driver",
              "allocator_wait_packed_tuple",
              "allocator_wait_begin_edn", "begin_edn_eval", "begin_edn_read", "begin_edn_parse_map",
              "lifecycle_wait", "transaction_mutex_wait", "other_mutex_wait", "reader_semaphore",
              "scheduler_wait", "store_db", "connection_meta", "connection_meta_mutex",
              "snapshot_meta", "snapshot_meta_mutex",
              "projection", "probe_fast_path", "probe_guarded_path",
              "read_transaction", "try_stable_read", "seed_stable_read",
              "kv_read", "kv_decode", "prepared_dispatch", "future_runtime"]
    with (output / "counts.csv").open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, restval=0, lineterminator="\n")
        writer.writeheader()
        writer.writerows(results)
    # Keep machine-local thread IDs in the scratch directory.
    public_fields = [field for field in fields if field not in ("thread", "worker_match")]
    with (output / "contention.csv").open("w") as stream:
        writer = csv.DictWriter(stream, public_fields, restval=0, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(row for row in results if row["thread"] == "all")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path,
                        help="steady-state work directory with measure/inputs and bin/steady-bench")
    parser.add_argument("--output", type=Path, required=True,
                        help="fresh profile directory, or existing directory with --reclassify")
    parser.add_argument("--reclassify", action="store_true",
                        help="rebuild counts.csv from existing raw profiles without running benchmarks")
    parser.add_argument("--indexed", action="store_true",
                        help="Profile the indexed field validation control on Datalog C only")
    parser.add_argument("--precompute-inputs", action="store_true",
                        help="Build Datalog C query input vectors before warmup")
    parser.add_argument("--point-mode", choices=("vector", "consume"),
                        help="Use the dedicated Datalog C loop with the selected result path")
    parser.add_argument("--widths", type=int, nargs="+", default=WIDTHS,
                        help="Worker counts to sample or reclassify (default 2 4 8)")
    args = parser.parse_args()
    if args.point_mode and not (args.indexed and args.precompute_inputs):
        parser.error("--point-mode requires --indexed --precompute-inputs")
    if len(set(args.widths)) != len(args.widths) or any(n < 1 or n > 10000 for n in args.widths):
        parser.error("Use distinct worker counts between 1 and 10000")
    if not args.indexed and any(10000 % n for n in args.widths):
        parser.error("Workload E requires evenly divided traces")
    output = args.output.resolve()
    apis = ("datalog",) if args.indexed else APIS
    cases = tuple(case for case in CASES if case[0] == "c") if args.indexed else CASES
    if not args.reclassify:
        check(args.work is not None, "--work is required unless --reclassify is used")
        work = args.work.resolve()
        inputs = work / ("indexed/inputs" if args.indexed else "measure/inputs")
        binary = work / ("indexed-bin/steady-bench" if args.indexed else "bin/steady-bench")
        check(inputs.is_dir() and binary.is_file(), "Missing steady-state inputs or AOT binary")
        output.mkdir(parents=True, exist_ok=False)
        for api in apis:
            for workload, stride in cases:
                for width in args.widths:
                    run_case(binary, inputs, output, api, workload, width, stride,
                             precompute_inputs=args.precompute_inputs, point_mode=args.point_mode)
    else:
        check(output.is_dir(), "Existing profile directory does not exist")
    write_counts(output, apis, cases, args.widths)
    print(f"Profiles and counts saved under {output}")


if __name__ == "__main__":
    main()
