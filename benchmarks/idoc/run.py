#!/usr/bin/env python3
"""Run matched document fixtures in serial; retain raw logs and physical sizes."""
import argparse
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import re
import subprocess
import threading
import time

HERE = Path(__file__).resolve().parent
ARMS = ("m28", "m29", "datalevin", "m30", "m30-unsaved", "m31", "m31-unsaved")

sampler_spec = spec_from_file_location("bounded_sampler", HERE.parent / "bounded" / "run.py")
sampler_module = module_from_spec(sampler_spec)
sampler_spec.loader.exec_module(sampler_module)
footprint_sampler = sampler_module.footprint_sampler


def footprint(directory):
    files = []
    for p in sorted(directory.rglob("*")):
        if p.is_file():
            try:
                stat = p.stat()
            except FileNotFoundError:
                continue  # A transient WAL file may disappear during the sample.
            files.append({"path": str(p.relative_to(directory)), "logical_bytes": stat.st_size,
                          "physical_bytes": stat.st_blocks * 512})
    return {"files": files,
            "logical_bytes": sum(f["logical_bytes"] for f in files),
            "physical_bytes": sum(f["physical_bytes"] for f in files)}


def trace_field(line, key):
    match = re.search(rf":{re.escape(key)} ([^, }}\]]+)", line)
    return match.group(1) if match else None


def check_trace(line, arm, rows, previous):
    shape = trace_field(line, "shape")
    source = trace_field(line, "source")
    matches = int(trace_field(line, "match-count"))
    candidate = int(trace_field(line, "candidate-count"))
    verifier = int(trace_field(line, "verify-count"))
    fetch = int(trace_field(line, "doc-fetch-count"))
    exact = trace_field(line, "exact?") == "true"
    if previous != (source, shape, matches):
        raise RuntimeError(f"Trace count does not match previous oracle-checked timing: {line}")
    if not 0 <= matches <= candidate <= rows:
        raise RuntimeError(f"Invalid candidate/match count: {line}")
    if arm == "m29" or arm.startswith(("m30", "m31")):
        if trace_field(line, "indexed?") != "true":
            raise RuntimeError(f"Expected indexed route: {line}")
        expected_exact = (shape in (":nested", ":range", ":array")
                          or (arm.startswith(("m30", "m31")) and shape in (":wildcard-one", ":wildcard-depth")))
        if exact != expected_exact:
            raise RuntimeError(f"Unexpected exactness: {line}")
        if exact and (fetch or verifier or candidate != matches):
            raise RuntimeError(f"Exact ID-only query fetched or verified: {line}")
        if not exact and (fetch != candidate or verifier != candidate):
            raise RuntimeError(f"Conservative route skipped candidate verification: {line}")
    elif arm == "m28" and (exact or fetch != rows or verifier != rows or candidate != rows):
        raise RuntimeError(f"M28 baseline did not use expected scan: {line}")


def run(arm, trial, fixture, output, binaries, datalevin):
    run_dir = output / f"{fixture.stem}-{trial}-{arm}"
    run_dir.mkdir(parents=True)
    db = run_dir / "db"
    db.mkdir()
    if arm == "datalevin":
        cmd = ["clojure", "-M:dev", str(HERE / "idoc_datalevin.clj"), str(db), str(fixture)]
        cwd = datalevin
    else:
        cmd = [str(binaries[arm]), str(db), str(fixture)]
        cwd = HERE
        if arm.startswith(("m30", "m31")):
            cmd.append("save" if arm in ("m30", "m31") else "unsaved")
    t = time.monotonic()
    checkpoints = {}
    counts = {}
    with (run_dir / "raw.edn").open("w") as log:
        process = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, text=True, bufsize=1)
        sample = footprint_sampler(process.pid)
        stop = threading.Event()
        lock = threading.Lock()
        stage = "startup"
        process_memory = {}

        def record_sample():
            value = sample()
            if value is not None:
                entry = process_memory.setdefault(stage, {"samples": 0, "peak_bytes": 0})
                entry["samples"] += 1
                entry["peak_bytes"] = max(value, entry["peak_bytes"])

        def monitor():
            while not stop.wait(0.01):
                with lock:
                    record_sample()

        observer = threading.Thread(target=monitor)
        observer.start()
        previous = None
        rows = int(fixture.stem.split("-")[1])
        try:
            for line in process.stdout:
                log.write(line if line.startswith("{:phase") or line.startswith("{:stage")
                          else ";; " + line)
                marker = re.search(r":stage :([\w-]+)", line)
                if marker:
                    with lock:
                        record_sample()
                        stage = marker.group(1)
                        record_sample()
                match = re.search(r":phase :([\w-]+)", line)
                if match:
                    phase = match.group(1)
                    counts[phase] = counts.get(phase, 0) + 1
                    query_timing = (phase in ("sealed", "post-update", "reopen-check")
                                    or (phase == "mixed" and trace_field(line, "op") == ":query"))
                    if query_timing:
                        previous = (":" + phase, trace_field(line, "shape"),
                                    int(trace_field(line, "matches")))
                    if phase == "trace":
                        check_trace(line, arm, rows, previous)
                        previous = None
                    if phase in ("load", "save", "close", "reopen", "passed"):
                        checkpoints[phase] = footprint(db)
            returncode = process.wait()
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            stop.set()
            observer.join()
    expected = {"load": 1, "sealed": 72, "trace": 122, "mixed": 120,
                "post-update": 10, "close": 1, "reopen": 1, "reopen-check": 10, "passed": 1}
    if arm.startswith(("m30", "m31")):
        expected["origin"] = 1
        if arm in ("m30", "m31"):
            expected["save"] = 1
    record = {"arm": arm, "trial": trial, "fixture": fixture.name,
              "fixture_sha256": hashlib.sha256(fixture.read_bytes()).hexdigest(),
              "seconds": time.monotonic() - t, "counts": counts, "returncode": returncode,
              "process_footprint_samples": process_memory,
              "footprint_samples": checkpoints, "after_exit": footprint(db)}
    (run_dir / "metadata.json").write_text(json.dumps(record, indent=2) + "\n")
    if counts != expected or returncode:
        raise RuntimeError(f"Incomplete run: {run_dir}. Expected {expected}, got {counts}, rc {returncode}")
    print(f"{run_dir.name}: {record['seconds']:.2f}s", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--m28", type=Path)
    parser.add_argument("--m29", type=Path)
    parser.add_argument("--m30", type=Path)
    parser.add_argument("--m31", type=Path)
    parser.add_argument("--datalevin", type=Path, required=True)
    parser.add_argument("--fixture", type=Path, nargs="+", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--trials", type=int, default=2)
    parser.add_argument("--arms", nargs="+", choices=ARMS, default=ARMS[:3])
    args = parser.parse_args()
    if "m28" in args.arms and args.m28 is None:
        parser.error("--m28 is required for the m28 arm")
    if any(arm.startswith("m30") for arm in args.arms) and args.m30 is None:
        parser.error("--m30 is required for the M30 arms")
    if any(arm.startswith("m31") for arm in args.arms) and args.m31 is None:
        parser.error("--m31 is required for the M31 arms")
    if "m29" in args.arms and args.m29 is None:
        parser.error("--m29 is required for the m29 arm")
    binaries = {"m29": args.m29.resolve()} if args.m29 else {}
    if args.m28:
        binaries["m28"] = args.m28.resolve()
    if args.m30:
        binaries.update({arm: args.m30.resolve() for arm in ("m30", "m30-unsaved")})
    if args.m31:
        binaries.update({arm: args.m31.resolve() for arm in ("m31", "m31-unsaved")})
    for fixture in args.fixture:
        for trial in range(args.trials):
            arms = args.arms[trial % len(args.arms):] + args.arms[:trial % len(args.arms)]
            for arm in arms:
                run(arm, trial + 1, fixture.resolve(), args.output.resolve(), binaries,
                    args.datalevin.resolve())


if __name__ == "__main__":
    main()
