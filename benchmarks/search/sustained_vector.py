"""Run the same paced vector updates and concurrent closed-loop ANN queries."""
import argparse
import csv
import math
from pathlib import Path
import subprocess
import tempfile
import time

from benchmark import footprint

HERE = Path(__file__).resolve().parent


def p99(samples):
    return sorted(samples)[math.ceil(len(samples) * .99) - 1] / 1e6 if samples else None


def summarize(output, mode, rate, seconds, rows, trial, size, process_peak):
    trace = list(csv.reader(output.splitlines()))
    fields = lambda key: [row[1:] for row in trace if row and row[0] == key]
    if (fields("verified") != [[str(rows)]] or len(fields("write")) != rate * seconds
            or len(fields("recall-before")) != 16 or len(fields("recall")) != 16):
        raise ValueError(f"Incomplete run: {output[-1200:]}")
    writes = [(int(a), int(b), status) for a, b, status in fields("write")]
    accepted = [(a, b) for a, b, status in writes if status == "ok"]
    duration = seconds * 10**9
    reads = [int(n) for (n,) in fields("read")]
    [(before, after, drain, status)] = fields("drain")
    peak_delta = int(fields("peak")[0][0])
    if mode != "datalevin" and int(after) != 0:
        raise ValueError(f"{mode} left pending edits after maintenance drain")
    if mode in ("m11", "m11-reject", "m12", "m13") and peak_delta > 64:
        raise ValueError(f"{mode} exceeded the configured delta cap: {peak_delta}")
    builds = fields("build")
    if mode == "m11-reject" and (builds or not reads or len(accepted) == len(writes)):
        raise ValueError("Refusal stress must include reads and refusals with live maintenance disabled")
    return dict(mode=mode, rate=rate, seconds=seconds, rows=rows, trial=trial,
                offered=len(writes), accepted=len(accepted),
                accepted_at_end=sum(b <= duration for _, b in accepted),
                rejections=len(writes)-len(accepted),
                pending_at_end=sum(b > duration for _, b, _ in writes),
                writer_drain_ms=max(0, writes[-1][1]-duration)/1e6,
                write_p99_ms=p99([b-a for a, b in accepted]),
                response_p99_ms=p99([b-i*10**9//rate for i, (_, b, s) in enumerate(writes) if s == "ok"]),
                reads=len(reads), read_p99_ms=p99(reads),
                recall_before_drain=sum(int(n) for (n,) in fields("recall-before"))/160,
                recall_at_10=sum(int(n) for (n,) in fields("recall"))/160,
                peak_delta=peak_delta if mode != "datalevin" else None,
                delta_at_drain=int(before) if mode != "datalevin" else None,
                delta_drained=int(after) if mode != "datalevin" else None,
                maintenance_calls=len(builds) if mode != "datalevin" else None,
                maintenance_published=sum(s == "published" for _, s in builds) if mode != "datalevin" else None,
                maintenance_stale=sum(s == "stale" for _, s in builds) if mode != "datalevin" else None,
                maintenance_p99_ms=p99([int(n) for n, _ in builds]),
                maintenance_drain_status=status if mode != "datalevin" else None,
                maintenance_drain_ms=int(drain)/1e6 if mode != "datalevin" else None,
                disk_allocated_bytes=size, phys_footprint_peak_sampled_bytes=process_peak)


def run_trial(args, mode, cmd, cwd, rate, trial):
    with tempfile.TemporaryDirectory(prefix="javelin-vector-") as temp:
        store = Path(temp) / "store"
        log = args.output / f"{trial}-{rate}-{mode}.log"
        with log.open("w") as stream:
            proc = subprocess.Popen(
                [*cmd, store, str(args.rows), str(rate), str(args.seconds), mode],
                stdout=stream, cwd=cwd)
            started, peak = time.monotonic(), None
            while proc.poll() is None:
                try:
                    sample = footprint(proc.pid)
                except RuntimeError:
                    sample = None
                if sample is not None:
                    peak = max(sample, peak or 0)
                if time.monotonic() - started > 600:
                    proc.kill()
                    proc.wait()
                    raise TimeoutError(mode)
                time.sleep(.02)
            if proc.returncode:
                raise RuntimeError(f"{mode} exited {proc.returncode}; see {log}")
        size = sum(p.stat().st_blocks * 512 for p in store.rglob("*") if p.is_file())
        return summarize(log.read_text(), mode, rate, args.seconds, args.rows, trial, size, peak)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("m11", type=Path)
    p.add_argument("m10", type=Path)
    p.add_argument("datalevin", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--rates", nargs="+", type=int, default=[128, 512, 2048])
    p.add_argument("--seconds", type=int, default=10)
    p.add_argument("--rows", type=int, default=1024)
    p.add_argument("--trials", type=int, default=2)
    p.add_argument("--trial-offset", type=int, default=0, help="Resume numbering and arm rotation")
    p.add_argument("--m12", type=Path, help="Binary for the incremental-persistence arm")
    p.add_argument("--m13", type=Path, help="Binary for the optimized replay and repair arm")
    p.add_argument("--modes", nargs="+", choices=["m13", "m12", "m11", "m10", "datalevin", "m11-reject"],
                   default=["m11", "m10", "datalevin"])
    p.add_argument("--continue-on-error", action="store_true", help="Record failed arms separately")
    args = p.parse_args()
    if min(args.rows, args.seconds, args.trials, *args.rates) <= 0 or args.trial_offset < 0:
        p.error("Use positive row counts, durations, trials, and rates, and a nonnegative trial offset")
    if args.rows + max(args.rates) * args.seconds >= 1000000:
        p.error("Workload vector seeds would overlap the held-out points")
    arms = [("m11", [args.m11.resolve()], None), ("m10", [args.m10.resolve()], None),
            ("datalevin", ["clojure", "-M:dev", HERE / "sustained_vector_datalevin.clj"], args.datalevin),
            ("m11-reject", [args.m11.resolve()], None)]
    if "m12" in args.modes:
        if args.m12 is None:
            p.error("Supply --m12 for the M12 comparison")
        arms.insert(0, ("m12", [args.m12.resolve()], None))
    if "m13" in args.modes:
        if args.m13 is None:
            p.error("Supply --m13 for the M13 comparison")
        arms.insert(0, ("m13", [args.m13.resolve()], None))
    arms = [arm for arm in arms if arm[0] in set(args.modes)]
    args.output.mkdir(parents=True)
    failed = False
    with (args.output/"runs.csv").open("x", newline="") as f:
        writer = None
        for trial in range(args.trial_offset, args.trial_offset + args.trials):
            for rate in args.rates:
                j = trial % len(arms)
                for mode, cmd, cwd in arms[j:] + arms[:j]:
                    try:
                        row = run_trial(args, mode, cmd, cwd, rate, trial + 1)
                    except (RuntimeError, ValueError, TimeoutError) as exc:
                        if not args.continue_on_error:
                            raise
                        failed = True
                        with (args.output / "failures.csv").open("a", newline="") as failures:
                            csv.writer(failures).writerow((trial + 1, rate, mode, str(exc)))
                        print(f"Unverified {mode} at {rate}/s; see trial log", flush=True)
                        continue
                    if writer is None:
                        writer = csv.DictWriter(f, fieldnames=row.keys(), lineterminator="\n")
                        writer.writeheader()
                    writer.writerow(row)
                    f.flush()
                    print(row, flush=True)
    if failed:
        raise SystemExit(f"Some trials failed verification; see {args.output / 'failures.csv'}")


if __name__ == "__main__":
    main()
