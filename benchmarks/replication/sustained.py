"""Offer writes on a fixed schedule and measure the primary queue and replica backlog."""
import argparse
from bisect import bisect_left, bisect_right
from pathlib import Path

from benchmark import collect, percentile, save, summarize

SECOND = 1_000_000_000


def measure(args, key, writes, batches, origin, rate):
    result = summarize(args, key, writes, batches)
    key = dict(**key, rate=rate, seconds=args.seconds)
    due = [origin + i * SECOND // rate for i in range(len(writes))]
    starts, acks = zip(*writes)
    if any(start < t for start, t in zip(starts, due)):
        raise ValueError("Write issued before its deadline")
    queue = [start - t for start, t in zip(starts, due)]
    response = [ack - t for ack, t in zip(acks, due)]
    result.update(key, queue_p99_ns=percentile(queue, 99), response_p99_ns=percentile(response, 99),
                  peak_pending=max(i - bisect_right(acks, t) for i, t in enumerate(due, 1)))
    published = [b["published_ns"] for b in batches]

    def served(t):
        return bisect_right(published, t) * args.batch

    if batches:
        # The old exporter walked all commits since rotation through the
        # captured tip, then read one bounded batch again to locate its end.
        # The new exporter reports its actual seek and batch reads.
        scan = key["mode"] == "scan"
        for b in batches:
            if b["scanned"] != (-1 if scan else b.get("commits", args.batch)):
                raise ValueError(f"Unexpected scan count at {b['through']}: {b['scanned']}")
        work = sum(b["captured"] + args.batch if scan else b["scanned"] for b in batches)
        sync = [b["published_ns"] - b["start_ns"] for b in batches]
        lag = [published[i // args.batch] - t for i, t in enumerate(acks)]
        q = len(batches) // 4
        result.update(primary_commit_reads=work,
                      first_sync_p50_ns=percentile(sync[:q], 50),
                      last_sync_p50_ns=percentile(sync[-q:], 50),
                      first_lag_p99_ns=percentile(lag[:q * args.batch], 99),
                      last_lag_p99_ns=percentile(lag[-q * args.batch:], 99),
                      peak_backlog=max(i - served(t) for i, t in enumerate(acks, 1)),
                      backlog_at_last_ack=len(acks) - served(acks[-1]))

    # Windows are half open. Include the drain so a slower writer cannot
    # hide queued requests and a slower reader must demonstrably catch up.
    finish = published[-1] if batches else acks[-1]
    windows = []
    for second in range(1, (finish - origin) // SECOND + 2):
        t = origin + second * SECOND
        count = bisect_left(acks, t)
        offered = min(len(writes), second * rate)
        point = dict(**key, second=second, offered=offered, acknowledged=count,
                     pending=offered - count)
        if batches:
            visible = served(t - 1)
            point.update(served=visible, backlog=count - visible)
        windows.append(point)
    if windows[-1]["pending"] or windows[-1].get("backlog", 0):
        raise ValueError("Work still pending at end of run")
    end = windows[args.seconds - 1]
    result.update(pending_at_stop=end["pending"], ack_at_stop=end["acknowledged"])
    if batches:
        growth = (end["backlog"] - windows[0]["backlog"]) / (args.seconds - 1)
        result.update(backlog_at_stop=end["backlog"], growth_per_s=round(growth, 3))
    return result, windows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--base", type=Path, help="5f3e86ab built with the same paced driver")
    parser.add_argument("--writer", action="store_true", help="Include Javelin without a replica")
    parser.add_argument("--datalevin", type=Path, help="Datalevin checkout for strict writer control")
    parser.add_argument("--rows", type=int, default=8192)
    parser.add_argument("--rates", nargs="+", type=int, default=[512, 1024])
    parser.add_argument("--seconds", type=int, default=10)
    parser.add_argument("--batch", type=int, default=32)
    parser.add_argument("--rounds", type=int, default=3)
    args = parser.parse_args()
    if (args.seconds < 2 or args.rounds < 1 or args.rows < max(args.batch, 64) or args.batch < 1
            or any(r * args.seconds < 4 * args.batch or r * args.seconds % args.batch for r in args.rates)):
        parser.error("Use at least two seconds, four whole batches and at least one batch of rows")
    args.output.mkdir(parents=True)
    arms = ["cursor"]
    if args.base:
        arms.insert(0, "scan")
    if args.writer:
        arms.append("writer")
    if args.datalevin:
        arms.append("datalevin")
    trials, windows, steps = [], [], []
    for i in range(args.rounds):
        for rate in (args.rates if i % 2 == 0 else reversed(args.rates)):
            args.writes = rate * args.seconds
            offset = i % len(arms)
            for order, label in enumerate(arms[offset:] + arms[:offset], 1):
                data = collect(args, label, i + 1, order, rate)
                result, points = measure(args, *data, rate)
                trials.append(result)
                windows.extend(points)
                steps.extend(dict(**b, rate=rate, origin_ns=data[3]) for b in data[2])
                save(args.output / "trials.csv", trials)
                save(args.output / "windows.csv", windows)
                save(args.output / "batches.csv", steps)
                print(f"{i+1} {rate}/s {label} pending {result['pending_at_stop']}"
                      f" write p99 {result['write_p99_ns']/1e6:.3f} ms"
                      + (f" backlog {result['backlog_at_stop']} peak {result['peak_backlog']}"
                         f" lag p99 {result['lag_p99_ns']/1e6:.1f} ms"
                         f" drain {result['drain_ns']/1e6:.1f} ms" if data[2] else ""), flush=True)


if __name__ == "__main__":
    main()
