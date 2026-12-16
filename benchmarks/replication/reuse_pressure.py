"""Validate paired replica admissions against native DLMDB page inventories."""
import argparse
import csv
from pathlib import Path
import statistics
import subprocess
import tempfile

from benchmark import save

STEP = ("elapsed_ns", "remaining_bytes", "last_txn", "readers", "oldest_txn", "oldest_revision")
INVENTORY = ("page_size", "last_txn", "high_water_pages", "eligible_free_pages",
             "reader_retained_pages", "recent_free_pages", "readers", "oldest_txn", "vanished_free_ids")
WRITES, EVERY, BATCH = 8192, 1024, 32


def require(condition, message):
    if not condition:
        raise ValueError(message)


def collect(mib, events):
    size = mib * 1048576
    threshold = size // 4
    require(events and len(events[-1]) == 7 and events[-1][:2] == ["verified", str(mib)]
            and events[-1][3:] == list(map(str, (WRITES, EVERY, BATCH, threshold))),
            "Missing or invalid verification")
    try:
        start = int(events[-1][2])
    except (TypeError, ValueError) as error:
        raise ValueError("Invalid starting LSN") from error
    require(start >= 0, "Invalid starting LSN")

    def position(n):
        return start + n + n // EVERY

    steps, inventories, cursor, crossing = [], [], 0, None

    def take(kind, phase, n, fields):
        nonlocal cursor
        require(cursor < len(events) - 1, "Missing event")
        event = events[cursor]
        cursor += 1
        require(event[:3] == [kind, phase, str(n)], "Unexpected event order")
        if kind == "step":
            require(len(event) == 4 + len(fields), "Invalid step width")
            return dict(map_mib=mib, phase=phase, writes=n, result=event[3],
                        **dict(zip(fields, map(int, event[4:]), strict=True)))
        require(len(event) == 3 + len(fields), "Invalid inventory width")
        return dict(map_mib=mib, phase=phase, writes=n,
                    **dict(zip(fields, map(int, event[3:]), strict=True)))

    def step(phase, n, result, revision):
        row = take("step", phase, n, STEP)
        require(row["result"] == result and row["readers"] == 1
                and row["oldest_revision"] == revision
                and min(row[k] for k in STEP) >= 0 and row["remaining_bytes"] <= size,
                "Invalid step or reader")
        if phase != "held":
            require(row["oldest_txn"] == row["last_txn"], "Expected a freshly borrowed revision")
        steps.append(row)
        return row

    for n in range(0, WRITES, BATCH):
        require(cursor < len(events) - 1, "Missing event")
        if crossing is None and events[cursor][:2] == ["step", "held"]:
            held = step("held", n, "ok", start)
            require(held["remaining_bytes"] >= threshold, "Missed threshold crossing")
        else:
            if crossing is None:
                crossing = n
            before = take("inventory", "before", n, INVENTORY)
            guard = step("guard", n, "paused", position(n))
            retry = step("retry", n, "ok", position(n))
            after = take("inventory", "after", n, INVENTORY)
            if inventories:
                require(all(before[k] == inventories[-1][k]
                            for k in ("page_size", "last_txn", "high_water_pages")),
                        "Discontinuous native allocation history")
            require(all(before[k] >= 0 and after[k] >= 0 for k in INVENTORY)
                    and before["page_size"] == after["page_size"] > 0
                    and before["readers"] == after["readers"] == 1
                    and before["oldest_txn"] == after["oldest_txn"] == guard["oldest_txn"] == retry["oldest_txn"]
                    and before["last_txn"] == guard["last_txn"] == retry["last_txn"] < after["last_txn"]
                    and guard["remaining_bytes"] == retry["remaining_bytes"] < threshold
                    and before["eligible_free_pages"] > 0 and after["eligible_free_pages"] > 0
                    and before["vanished_free_ids"] == 0
                    and after["vanished_free_ids"] <= before["eligible_free_pages"]
                    and after["high_water_pages"] >= before["high_water_pages"],
                    "Invalid paired admission or inventory")
            remaining = max(0, (size // before["page_size"] - before["high_water_pages"] - 1)
                            * before["page_size"])
            require(remaining == guard["remaining_bytes"], "Inconsistent map headroom")
            inventories.extend((before, after))
        renewed = step("renewed", n, "ok", position(n))
        require(renewed["remaining_bytes"] >= threshold, "Renewed control crossed threshold")

    require(cursor == len(events) - 1 and crossing is not None and crossing < WRITES - BATCH,
            "Incomplete paired trial")
    guards = [r for r in steps if r["phase"] == "guard"]
    retries = [r for r in steps if r["phase"] == "retry"]
    before_rows, after_rows = inventories[::2], inventories[1::2]
    summary = dict(map_mib=mib, threshold_bytes=threshold, start_lsn=start,
                   final_lsn=position(WRITES), crossing_writes=crossing,
                   held_successes=crossing // BATCH, renewed_successes=WRITES // BATCH,
                   guarded_refusals=len(guards), successful_retries=len(retries),
                   guarded_refusal_rate=round(len(guards) / (crossing // BATCH + len(guards)), 6),
                   high_water_growth_pages=after_rows[-1]["high_water_pages"] - before_rows[0]["high_water_pages"],
                   retries_with_eligible_pages=sum(r["eligible_free_pages"] > 0 for r in before_rows),
                   retries_with_observed_reuse=sum(r["vanished_free_ids"] > 0 for r in after_rows),
                   first_eligible_pages=before_rows[0]["eligible_free_pages"],
                   first_reused_free_ids=after_rows[0]["vanished_free_ids"],
                   guard_total_ms=round(sum(r["elapsed_ns"] for r in guards) / 1e6, 3),
                   retry_total_ms=round(sum(r["elapsed_ns"] for r in retries) / 1e6, 3),
                   guard_median_ms=round(statistics.median(r["elapsed_ns"] for r in guards) / 1e6, 3),
                   retry_median_ms=round(statistics.median(r["elapsed_ns"] for r in retries) / 1e6, 3))
    require(summary["first_eligible_pages"] > 0 and summary["retries_with_observed_reuse"] > 0,
            "No evidence of reusable pages")
    return summary, steps, inventories


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    summaries, steps, inventories = [], [], []
    for mib in (8, 16, 32):
        with tempfile.TemporaryDirectory(prefix="reuse-pressure-", dir=args.output) as root:
            proc = subprocess.run([args.binary.resolve(), root, str(mib)], capture_output=True,
                                  text=True, timeout=600)
            events = list(csv.reader(proc.stdout.splitlines()))
            if proc.returncode or not events or events[-1][:1] != ["verified"]:
                raise RuntimeError(f"{mib} MiB trial failed\n{proc.stderr[-2000:]}\n{proc.stdout[-2000:]}")
            summary, s, i = collect(mib, events)
            summaries.append(summary)
            steps.extend(s)
            inventories.extend(i)
            print(f"{mib} MiB: {summary['guarded_refusals']} refusals, "
                  f"{summary['successful_retries']} successful retries", flush=True)
    save(args.output / "summary.csv", summaries)
    save(args.output / "steps.csv", steps)
    save(args.output / "inventory.csv", inventories)


if __name__ == "__main__":
    main()
