#!/usr/bin/env python3
"""Measure bounded vector replication with live and retained follower readers."""
import argparse
import csv
import math
from pathlib import Path
import re
import subprocess
import tempfile
import time

from benchmark import footprint


def p99(samples, scale=1):
    return sorted(samples)[math.ceil(0.99 * len(samples)) - 1] / scale if samples else None


def summarize(text, rows, rate, seconds):
    raw = list(csv.reader(text.splitlines()))

    def fields(key):
        return [line[1:] for line in raw if line and line[0] == key]

    endpoint_rows = fields("verified")
    if len(endpoint_rows) != 1:
        raise ValueError("Incomplete replica trace: expected one verified endpoint")
    [[verified, initial, endpoint, primary_wal_bytes, replica_wal_bytes,
      primary_wal_base, replica_wal_base]] = endpoint_rows
    initial, endpoint = int(initial), int(endpoint)
    duration = seconds * 10**9
    writes = [(int(a), int(b), event) for a, b, event in fields("write")]
    accepted = [(a, b) for a, b, event in writes if event == "ok"]
    builds = [(int(a), int(b), status, kind) for a, b, status, kind in fields("repair")]
    assert int(verified) == rows and len(writes) == rate * seconds
    assert all(event in ("ok", "overload") for _, _, event in writes)
    assert len(fields("recall")) == 16
    changes = {int(lsn): kind for lsn, kind in fields("generation")}
    assert all(initial < lsn <= endpoint and kind in ("patch", "rollover", "full")
               for lsn, kind in changes.items())
    assert all(status in ("published", "stale", "unchanged") for _, _, status, _ in builds)
    counts = {f"{shape}_{refresh}": 0 for shape in ("rows", "patch", "rollover", "full_gen")
              for refresh in ("full", "incremental")}
    served = initial
    sync_live, sync_patch, sync_rollover, sync_drain, delivered = [], [], [], [], {}
    for phase, a, b, before, after, captured, state, size in fields("sync"):
        a, b, before, after, captured, size = map(int, (a, b, before, after, captured, size))
        assert phase in ("live", "drain") and b >= a
        assert served == before <= after <= captured <= endpoint and after - before <= 8
        if after == before:
            assert state == "unchanged"
            continue
        assert 0 < size <= 2 * 1024 * 1024
        assert state in ("full", "incremental")
        kinds = {changes[lsn] for lsn in range(before + 1, after + 1) if lsn in changes}
        shape = ("full_gen" if "full" in kinds else
                 "rollover" if "rollover" in kinds else
                 "patch" if "patch" in kinds else "rows")
        counts[f"{shape}_{state}"] += 1
        (sync_live if phase == "live" else sync_drain).append(b - a)
        if phase == "live" and shape == "patch":
            sync_patch.append(b-a)
        if phase == "live" and shape == "rollover":
            sync_rollover.append(b-a)
        for lsn in range(before + 1, after + 1):
            delivered[lsn] = b
        served = after
    assert served == endpoint
    row_commits = [lsn for lsn in range(initial + 1, endpoint + 1) if lsn not in changes]
    assert len(row_commits) == len(accepted), "Each successful edit must commit one frame"
    propagation = [max(0, delivered[lsn] - b)
                   for lsn, (_, b) in zip(row_commits, accepted) if b <= duration]

    watermarks = [tuple(map(int, record)) for record in fields("watermark")]
    assert len(watermarks) == seconds + 1
    assert all(initial <= served <= applied <= ack <= endpoint for _, ack, applied, served in watermarks)
    assert all(left[0] <= right[0] and all(a <= b for a, b in zip(left[1:], right[1:]))
               for left, right in zip(watermarks, watermarks[1:]))
    gaps = [ack - applied for _, ack, applied, _ in watermarks]
    served_gaps = [ack - served for _, ack, _, served in watermarks]
    elapsed = (watermarks[-1][0] - watermarks[seconds // 2][0]) / 1e9
    backlog_growth = (gaps[-1] - gaps[seconds // 2]) / elapsed
    [[pending, drain_status, drain_persistence, maintain_ns, replica_ns]] = fields("drain")
    [[peak]] = fields("peak")
    assert 0 <= int(peak) <= 64
    live = [int(n) for (n,) in fields("live")]
    pinned = [int(n) for (n,) in fields("pinned")]
    assert live and pinned
    return dict(
        offered=len(writes), accepted=len(accepted),
        accepted_by_deadline=sum(b <= duration for _, b in accepted),
        refused=len(writes) - len(accepted),
        requests_past_deadline=sum(b > duration for _, b, _ in writes),
        accepted_write_p99_ms=p99([b-a for a, b in accepted], 1e6),
        response_p99_ms=p99([b - i * 10**9 // rate for i, (_, b, event) in enumerate(writes)
                            if event == "ok"], 1e6),
        live_read_p99_ms=p99(live, 1e6), pinned_read_p99_ms=p99(pinned, 1e6),
        live_reads=len(live), pinned_reads=len(pinned),
        maintenance_p99_ms=p99([b-a for a, b, _, _ in builds], 1e6),
        peak_pending_ids=int(peak), pending_before_drain=int(pending),
        primary_drain_kind=drain_persistence, primary_drain_status=drain_status,
        primary_drain_ms=int(maintain_ns) / 1e6, replica_drain_ms=int(replica_ns) / 1e6,
        served_write_lag_p99_ms=p99(propagation, 1e6),
        live_sync_p99_ms=p99(sync_live, 1e6), patch_sync_p99_ms=p99(sync_patch, 1e6),
        rollover_sync_p99_ms=p99(sync_rollover, 1e6), drain_sync_p99_ms=p99(sync_drain, 1e6),
        backlog_peak=max(gaps), backlog_end=gaps[-1], backlog_p99=p99(gaps),
        backlog_growth_commits_s=backlog_growth, served_lsn_gap_end=served_gaps[-1],
        patch_commits=sum(kind == "patch" for kind in changes.values()),
        rollovers=sum(kind == "rollover" for kind in changes.values()),
        other_full_generations=sum(kind == "full" for kind in changes.values()),
        initial_lsn=initial, final_lsn=endpoint, primary_wal_bytes=int(primary_wal_bytes),
        replica_wal_bytes=int(replica_wal_bytes),
        primary_wal_growth_bytes=int(primary_wal_bytes)-int(primary_wal_base),
        replica_wal_growth_bytes=int(replica_wal_bytes)-int(replica_wal_base),
        recall_at_10=sum(int(n) for (n,) in fields("recall")) / 160,
        **counts,
    ), watermarks


def run(binary, output, rows, rate, seconds, mode, trial, trigger=24, profile=False):
    path = output / f"{trial}-{rate}-{mode}.log"
    with tempfile.TemporaryDirectory(dir=output, prefix="vector-replica-") as work, path.open("w") as stream:
        with subprocess.Popen([binary, work, str(rows), str(rate), str(seconds), str(trigger),
                               "profile" if profile else "score"],
                              stdout=stream, stderr=subprocess.STDOUT) as proc:
            until = time.monotonic() + 600
            peak = None
            while proc.poll() is None:
                if time.monotonic() > until:
                    proc.kill()
                    raise TimeoutError(path)
                try:
                    sample = footprint(proc.pid)
                except RuntimeError:
                    sample = None
                if sample is not None:
                    peak = max(sample, peak or 0)
                time.sleep(0.02)
            if proc.returncode:
                raise RuntimeError(f"{mode} exited {proc.returncode}. See {path}")
        summary, watermarks = summarize(path.read_text(), rows, rate, seconds)
        for side in ("primary", "replica"):
            summary[f"{side}_allocated_bytes"] = sum(
                p.stat().st_blocks * 512 for p in (Path(work) / side).rglob("*") if p.is_file()
            )
        return dict(mode=mode, rate=rate, seconds=seconds, rows=rows, trial=trial,
                    process_peak_bytes=peak, **summary), watermarks


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline", type=Path)
    p.add_argument("candidate", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--rows", type=int, default=1024)
    p.add_argument("--rates", type=int, nargs="+", default=[128, 512])
    p.add_argument("--seconds", type=int, default=20)
    p.add_argument("--trials", type=int, default=2)
    p.add_argument("--trigger", type=int, default=24)
    p.add_argument("--profile", action="store_true")
    p.add_argument("--labels", nargs=2, default=["m13", "m14"])
    p.add_argument("--continue-on-error", action="store_true")
    args = p.parse_args()
    if min(args.seconds, args.trials, *args.rates) <= 0 or args.rows < 32:
        p.error("Use positive trials, rates and duration, and at least 32 vectors")
    if not 1 <= args.trigger <= 64:
        p.error("Maintenance trigger must be between 1 and the 64-edit cap")
    if args.rows + max(args.rates) * args.seconds >= 1000000:
        p.error("Workload seed range would reach held-out queries")
    if (not all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}", label) for label in args.labels)
            or len({label.casefold() for label in args.labels}) != 2):
        p.error("Use two distinct filename-safe labels (1–32 ASCII letters, digits, underscores or hyphens)")
    if len(set(args.rates)) != len(args.rates):
        p.error("Use distinct offered rates so trial logs have unique names")
    args.output.mkdir(parents=True, exist_ok=False)
    arms = list(zip(args.labels, (args.baseline.resolve(), args.candidate.resolve())))
    failed = False
    with (args.output / "runs.csv").open("x", newline="") as out, (
        args.output / "watermarks.csv"
    ).open("x", newline="") as samples:
        table = None
        timeline = csv.writer(samples, lineterminator="\n")
        timeline.writerow(["mode", "rate", "trial", "elapsed_ns", "primary_ack_lsn",
                           "replica_applied_lsn", "replica_served_lsn"])
        for rate in args.rates:
            for trial in range(1, args.trials + 1):
                for mode, binary in arms if trial % 2 else reversed(arms):
                    print(f"{rate}/s trial {trial}, {mode}", flush=True)
                    try:
                        summary, watermarks = run(binary, args.output, args.rows, rate, args.seconds, mode,
                                                  trial, args.trigger, args.profile)
                    except (AssertionError, ValueError, RuntimeError, TimeoutError) as error:
                        if not args.continue_on_error:
                            raise
                        failed = True
                        with (args.output / "failures.csv").open("a", newline="") as failures:
                            csv.writer(failures, lineterminator="\n").writerow(
                                (mode, rate, trial, type(error).__name__, str(error))
                            )
                        continue
                    if table is None:
                        table = csv.DictWriter(out, fieldnames=summary, lineterminator="\n")
                        table.writeheader()
                    table.writerow(summary)
                    timeline.writerows([mode, rate, trial, *sample] for sample in watermarks)
                    out.flush()
                    samples.flush()
    if failed:
        raise SystemExit(f"Unverified runs are listed in {args.output / 'failures.csv'}")


if __name__ == "__main__":
    main()
