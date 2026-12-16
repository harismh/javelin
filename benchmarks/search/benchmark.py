#!/usr/bin/env python3
"""Prepare isolated stores, reopen each in a new process, and verify the probes."""
import argparse
import csv
import ctypes
import hashlib
from pathlib import Path
import platform
import statistics
import subprocess
import tempfile
import threading

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MODES = ("previous", "rebuild", "saved", "datalevin")
FIELDS = ("insert_ns", "save_ns", "encoded_bytes", "edit_ns", "store_bytes",
          "open_ns", "probe_ns", "open_and_probe_ns", "open_footprint_bytes",
          "vector_batch_ns", "vector_wal_growth_bytes")


def footprint(pid):
    if platform.system() != "Darwin":
        return None
    # rusage_info_v2 has a 16-byte UUID followed by 18 uint64_t counters.
    counters = (ctypes.c_uint64 * 20)()
    if ctypes.CDLL("/usr/lib/libproc.dylib").proc_pid_rusage(pid, 2, ctypes.byref(counters)):
        raise RuntimeError("Cannot measure the open process")
    return counters[9]


def run(args, mode, path, action, kind, n):
    params = [path, action, kind, str(n)]
    if mode == "datalevin":
        cmd = ["clojure", "-M:dev", HERE / "datalevin.clj", *params]
        cwd = args.datalevin
    elif mode == "previous":
        cmd = [args.previous, *params]
        cwd = ROOT
    else:
        cmd = [args.binary, *params, mode]
        cwd = ROOT
    lines, samples, errors = [], [], []

    def collect(proc):
        try:
            for line in proc.stdout:
                lines.append(line.strip())
                if lines[-1] == "opened":
                    samples.append(footprint(proc.pid))
                    proc.stdin.write("!")
                    proc.stdin.flush()
        except Exception as exc:
            errors.append(exc)
            proc.kill()

    with tempfile.TemporaryFile(mode="w+") as log, subprocess.Popen(
            cmd, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log,
            text=True, errors="replace") as proc:
        reader = threading.Thread(target=collect, args=(proc,))
        reader.start()
        try:
            proc.wait(timeout=300)
        finally:
            if proc.poll() is None:
                proc.kill()
            reader.join()
        if errors:
            raise errors[0]
        # jank can print an uncaught exception with exit status zero.
        if (proc.returncode or not lines or not lines[-1].startswith("verified,")
                or len(samples) != int(action == "open")):
            log.seek(0)
            raise RuntimeError(f"{cmd} failed\n{lines[:8]}\n{log.read()[-1800:]}")
    values = tuple(map(int, lines[-1].split(",")[1:]))
    if action == "open":
        elapsed, probes, batch = values
        if (kind != "text") != (batch > 0):
            raise RuntimeError("Unexpected vector batch time")
        return elapsed, probes, elapsed + probes, samples[0], batch or None
    insert, save, size, edit = values
    if not (size > 0 and save > 0 if mode == "saved" else size == save == 0):
        raise RuntimeError("Unexpected save receipt")
    return insert, save, size, edit


def trial(args, mode, kind, n, i):
    with tempfile.TemporaryDirectory(prefix="javelin-search-") as tmp:
        path = Path(tmp) / "store"
        setup = run(args, mode, path, "prepare", kind, n)
        size = sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
        wal = path / "javelin.wal"
        track_wal = kind != "text" and mode != "datalevin"
        before = wal.stat().st_size if track_wal else None
        measured = run(args, mode, path, "open", kind, n)
        growth = wal.stat().st_size - before if track_wal else None
    return dict(workload=kind, rows=n, mode=mode, trial=i,
                **dict(zip(FIELDS, (*setup, size, *measured, growth), strict=True)))


def medians(results):
    groups = {}
    for r in results:
        key = r["workload"], r["rows"], r["mode"]
        groups.setdefault(key, []).append(r)
    for (kind, n, mode), group in groups.items():
        yield dict(workload=kind, rows=n, mode=mode, trials=len(group),
                   **{field: statistics.median(r[field] for r in group)
                      if group[0][field] is not None else None for field in FIELDS})


def write_csv(path, data):
    with path.open("x", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=data[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=ROOT / "target/jank/search/reopen-bench")
    parser.add_argument("--previous", type=Path, help="Optional previous Javelin build")
    parser.add_argument("--datalevin", type=Path, required=True, help="Original Datalevin checkout")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--text-rows", type=int, default=4096)
    parser.add_argument("--vector-rows", type=int, default=1024)
    args = parser.parse_args()
    args.binary = args.binary.resolve()
    args.datalevin = args.datalevin.resolve()
    if args.rounds < 1 or not all(80 <= n <= 32000 for n in (args.text_rows, args.vector_rows)):
        parser.error("Provide at least one round and 80–32000 rows")
    args.out.mkdir(parents=True, exist_ok=False)
    print("binary sha256", hashlib.sha256(args.binary.read_bytes()).hexdigest(), flush=True)
    modes = MODES if args.previous else MODES[1:]
    if args.previous:
        args.previous = args.previous.resolve()
        print("previous sha256", hashlib.sha256(args.previous.read_bytes()).hexdigest(), flush=True)
    results = []
    for i in range(args.rounds):
        # Rotate which engine runs first for each case across fresh trials.
        offset = i % len(modes)
        for kind in ("text", "vector", "mixed"):
            n = args.text_rows if kind == "text" else args.vector_rows
            for mode in modes[offset:] + modes[:offset]:
                result = trial(args, mode, kind, n, i + 1)
                print(result, flush=True)
                results.append(result)
    write_csv(args.out / "trials.csv", results)
    write_csv(args.out / "summary.csv", list(medians(results)))


if __name__ == "__main__":
    main()
