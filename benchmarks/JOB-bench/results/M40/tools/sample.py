#!/usr/bin/env python3
"""Sample Darwin footprint and cumulative page-in/disk-read counters of a native benchmark."""
import argparse
import csv
import ctypes
import errno
import gzip
import json
import subprocess
import time
from pathlib import Path

INTERVAL = 0.1
LIB = None


def prepare_library():
    global LIB
    if LIB is None:
        LIB = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True)
        LIB.proc_pid_rusage.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_void_p]


class RUsage(ctypes.Structure):
    # rusage_info_v2, from Darwin sys/resource.h.
    _fields_ = [("uuid", ctypes.c_uint8 * 16), ("values", ctypes.c_uint64 * 18)]


def sample(pid):
    if LIB is None:
        prepare_library()
    usage = RUsage()
    if LIB.proc_pid_rusage(pid, 2, ctypes.byref(usage)):
        error = ctypes.get_errno()
        if error == errno.ESRCH:
            return None
        raise OSError(error, "Could not sample native benchmark")
    return (usage.values[6], usage.values[7], usage.values[4], usage.values[16])


def run(prefix, command):
    prepare_library()
    prefix = Path(prefix)
    started = time.monotonic()
    rows = []
    with (
        prefix.with_suffix(".ednl").open("x") as output,
        prefix.with_suffix(".stderr").open("x") as errors,
        subprocess.Popen([str(x) for x in command], stdout=output, stderr=errors) as process,
    ):
        while process.poll() is None:
            counters = sample(process.pid)
            if counters and min(counters[:2]) > 0:
                rows.append((time.monotonic() - started, *counters))
            time.sleep(INTERVAL)
        code = process.wait()
    with gzip.open(prefix.with_suffix(".memory.csv.gz"), "wt") as output:
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(("elapsed_seconds", "resident_bytes", "physical_footprint_bytes", "pageins", "disk_read_bytes"))
        writer.writerows((f"{t:.6f}", rss, phys, pageins, read) for t, rss, phys, pageins, read in rows)
    result = {
        "elapsed_seconds": time.monotonic() - started,
        "sample_interval_seconds": INTERVAL,
        "samples": len(rows),
        "peak_resident_bytes": max((r[1] for r in rows), default=0),
        "peak_physical_footprint_bytes": max((r[2] for r in rows), default=0),
        "last_sample_pageins": rows[-1][3] if rows else 0,
        "last_sample_disk_read_bytes": rows[-1][4] if rows else 0,
        "exit_code": code,
    }
    prefix.with_suffix(".memory.json").write_text(json.dumps(result, indent=2) + "\n")
    # The native Jank runtime can print an exception and return exit code 0.
    output = prefix.with_suffix(".ednl").read_text()
    errors = prefix.with_suffix(".stderr").read_text()
    if code or any(line.startswith("#error") for line in output.splitlines()) or "uncaught-exception" in errors:
        raise RuntimeError(f"Benchmark failed, inspect {prefix.name}.ednl and .stderr")
    if not rows:
        raise RuntimeError(f"No memory observations for {prefix.name}")
    return result


def validate_memory(prefix):
    """Recompute sampled peaks and verify the process status from raw capture."""
    prefix = Path(prefix)
    result = json.loads(prefix.with_suffix(".memory.json").read_text())
    with gzip.open(prefix.with_suffix(".memory.csv.gz"), "rt") as stream:
        rows = list(csv.DictReader(stream))
    assert rows and len(rows) == result["samples"] and result["exit_code"] == 0
    times = [float(row["elapsed_seconds"]) for row in rows]
    assert times == sorted(times) and times[0] >= 0
    for key in ("resident_bytes", "physical_footprint_bytes"):
        values = [int(row[key]) for row in rows]
        assert min(values) > 0 and max(values) == result["peak_" + key]
    if "last_sample_pageins" in result:
        for key in ("pageins", "disk_read_bytes"):
            values = [int(row[key]) for row in rows]
            assert values == sorted(values) and values[-1] == result["last_sample_" + key]
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prefix", type=Path)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    print(json.dumps(run(args.prefix, args.command)))
