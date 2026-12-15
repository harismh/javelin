#!/usr/bin/env python3
"""Run paired fresh-store checkpoint trials and record per-phase memory peaks."""
import argparse
import csv
import ctypes
from pathlib import Path
import subprocess
import sys
import threading


def process_memory():
    if sys.platform == "darwin":
        lib = ctypes.CDLL("/usr/lib/libproc.dylib")
        usage = (ctypes.c_uint64 * 20)()

        def sample(pid):
            if lib.proc_pid_rusage(pid, 2, ctypes.byref(usage)) == 0:
                return usage[9]
            return 0

        return "physical-footprint", sample

    def sample(pid):
        try:
            with open(f"/proc/{pid}/status") as status:
                for line in status:
                    if line.startswith("VmRSS:"):
                        return int(line.split()[1]) * 1024
        except FileNotFoundError:
            pass
        return 0

    return "rss", sample


def directory_size(root):
    stats = [p.stat() for p in root.rglob("*") if p.is_file()]
    return sum(s.st_size for s in stats), sum(s.st_blocks * 512 for s in stats)


def trial(args, destination, format_name, iteration):
    destination.mkdir()
    log_file = destination / "run.csv"
    command = [
        str(args.binary.resolve()), str(destination), format_name,
        str(args.rows), str(args.payload_bytes), str(args.writes),
    ]
    phase = ["startup"]
    peaks = {}
    stop = threading.Event()
    kind, memory = process_memory()
    with subprocess.Popen(command, text=True, stdout=subprocess.PIPE) as proc:
        def observe():
            while not stop.is_set():
                current = phase[0]
                peaks[current] = max(peaks.get(current, 0), memory(proc.pid))
                stop.wait(0.02)

        observer = threading.Thread(target=observe, daemon=True)
        observer.start()
        try:
            with log_file.open("w") as log:
                events = {}
                for line in proc.stdout:
                    log.write(line)
                    event, *fields = line.strip().split(",")
                    if event == "phase":
                        phase[0] = fields[0]
                    else:
                        events[event] = fields
            if proc.wait() != 0 or "done" not in events:
                raise RuntimeError(f"Checkpoint trial failed. See {log_file}")
        finally:
            stop.set()
            observer.join()

    checkpoint_ns, at_lsn, image_bytes, overlapped, overlap_p99, write_p99 = map(
        int, events["checkpoint"])
    export_ns, through = map(int, events["export"])
    restore_ns, restored_lsn, restored_revision = map(int, events["restore"])
    revision, facts = map(int, events["verified"])
    if through != restored_lsn or through - at_lsn != args.writes or revision != restored_revision:
        raise RuntimeError(f"Checkpoint trial did not verify all writes. See {log_file}")
    checkpoint_bytes, checkpoint_allocated = directory_size(destination / "checkpoint")
    live_journal = (destination / "live/javelin.wal").stat().st_size
    live_data = (destination / "live/data.mdb").stat().st_size
    suffix = (destination / "suffix.wal").stat().st_size
    restored_bytes, restored_allocated = directory_size(destination / "restored")
    return dict(
        run=iteration, format=format_name, rows=args.rows, payload_bytes=args.payload_bytes,
        writes=args.writes, checkpoint_ns=checkpoint_ns, export_ns=export_ns,
        restore_ns=restore_ns, capture_lsn=at_lsn, restored_lsn=restored_lsn,
        revision=revision, facts=facts, image_bytes=image_bytes,
        checkpoint_bytes=checkpoint_bytes, checkpoint_allocated_bytes=checkpoint_allocated,
        live_journal_bytes=live_journal, live_data_bytes=live_data,
        suffix_bytes=suffix, restored_bytes=restored_bytes,
        restored_allocated_bytes=restored_allocated, overlapping_writes=overlapped,
        overlapping_p99_ns=overlap_p99 if overlapped else "", writer_p99_ns=write_p99,
        memory_kind=kind, process_peak_bytes=max(peaks.values(), default=0),
        checkpoint_peak_bytes=peaks.get("checkpoint", ""),
        restore_peak_bytes=peaks.get("restore", ""),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--rows", type=int, default=8192)
    parser.add_argument("--payload-bytes", type=int, default=4096)
    parser.add_argument("--writes", type=int, default=256)
    parser.add_argument("--rounds", type=int, default=3)
    args = parser.parse_args()
    if min(args.rows, args.payload_bytes, args.writes, args.rounds) < 1:
        parser.error("rows, payload bytes, writes and rounds must be positive")

    args.output.mkdir(parents=True)
    with (args.output / "checkpoints.csv").open("w", newline="") as results:
        writer = None
        for iteration in range(1, args.rounds + 1):
            formats = ("copy", "blocks") if iteration % 2 else ("blocks", "copy")
            for format_name in formats:
                result = trial(args, args.output / f"{iteration}-{format_name}", format_name, iteration)
                if writer is None:
                    writer = csv.DictWriter(results, fieldnames=list(result), lineterminator="\n")
                    writer.writeheader()
                writer.writerow(result)
                results.flush()
                print(
                    f"{iteration} {format_name} {result['checkpoint_ns'] / 1e6:.1f} ms checkpoint, "
                    f"{result['restore_ns'] / 1e6:.1f} ms restore, "
                    f"{result['overlapping_writes']} overlapping writes",
                    flush=True,
                )


if __name__ == "__main__":
    main()
