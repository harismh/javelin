"""Compare three reader lifetimes on replicas of exactly the same journal."""
import argparse
import csv
import subprocess
import tempfile
from pathlib import Path

from benchmark import save

READERS = ("snapshot", "renewed", "held")
FIELDS = ("writes", "compactions", "revision", "data_bytes", "wal_bytes", "first_reused_pages",
          "page_size", "last_txn", "high_water_pages", "main_pages", "free_db_pages", "free_pages",
          "eligible_free_pages", "recent_free_pages", "reader_retained_pages", "active_readers",
          "oldest_reader_txn", "reuse_before_txn")


def boundaries(every, hold, after):
    yield "start", 0, 0
    for cycle in range(1, hold + after + 1):
        yield "updates", every * cycle, cycle - 1
        if cycle == hold:
            yield "before-release", every * cycle, cycle
            yield "release", every * cycle, cycle
            yield "first-commit", every * cycle + 16, cycle
        else:
            yield "compact", every * cycle, cycle


def check_sample(row, initial, every, hold):
    last = row["last_txn"]
    # Each batch of 16 edits is a native transaction. Each physical
    # compaction has its own journal position and one native commit.
    commits = row["writes"] // 16 + row["compactions"]
    if (row["revision"] != initial["revision"] + row["writes"] + row["compactions"]
            or last != initial["last_txn"] + commits):
        raise ValueError("Unexpected journal revision or DLMDB commit count")

    oldest = -1
    if row["phase"] in ("updates", "compact", "before-release") and row["writes"] <= hold * every:
        if row["reader"] == "held":
            oldest = initial["last_txn"]
        elif row["reader"] == "renewed":
            oldest = initial["last_txn"] + (row["writes"] // every - 1) * (every // 16 + 1)
    if (row["active_readers"] != int(oldest >= 0) or row["oldest_reader_txn"] != oldest
            or row["reuse_before_txn"] != (last if oldest < 0 else oldest)):
        raise ValueError("Unexpected reader lifetime or allocator cutoff")

    high = row["high_water_pages"]
    retained = row["reader_retained_pages"]
    if (any(row[k] < 0 for k in FIELDS if k != "oldest_reader_txn")
            or not row["page_size"] or row["page_size"] != initial["page_size"]
            or high != 2 + row["main_pages"] + row["free_db_pages"] + row["free_pages"]
            or row["free_pages"] != row["eligible_free_pages"] + row["recent_free_pages"] + retained
            or (oldest < 0 and retained)
            or (row["phase"] != "first-commit" and row["first_reused_pages"])):
        raise ValueError("Inconsistent page inventory")


def summarize_reader(rows):
    start, end = rows[0], rows[-1]
    i = next(i for i, r in enumerate(rows) if r["phase"] == "release")
    before, released, first = rows[i-1:i+2]
    unchanged = ("last_txn", "revision", "high_water_pages", "data_bytes", "wal_bytes",
                 "free_pages", "recent_free_pages", "main_pages", "free_db_pages")
    retained = before["reader_retained_pages"]
    if (any(before[k] != released[k] for k in unchanged)
            or released["eligible_free_pages"] != before["eligible_free_pages"] + retained):
        raise ValueError("Release must only change reuse eligibility")
    if first["last_txn"] != released["last_txn"] + 1 or first["first_reused_pages"] > retained:
        raise ValueError("Invalid page reuse across first commit")
    high = [r["high_water_pages"] for r in rows]
    if high != sorted(high):
        raise ValueError("Unexpected decrease in committed high water")
    # The measurement on each side of compaction isolates its extension
    # of the high-water mark. It cannot count writes to reused pages.
    maintenance = sum(high[j] - high[j-1] for j in range(1, i)
                      if rows[j]["phase"] in ("compact", "before-release"))
    return dict(reader=start["reader"], page_size=start["page_size"], start_pages=high[0],
                peak_retained_pages=max(r["reader_retained_pages"] for r in rows),
                retained_at_release=retained, eligible_after_release=released["eligible_free_pages"],
                first_reused_pages=first["first_reused_pages"], pages_at_release=high[i],
                growth_during_updates=high[i] - high[0] - maintenance,
                growth_during_compaction=maintenance, growth_after_release=high[-1] - high[i],
                final_pages=high[-1], final_data_bytes=end["data_bytes"], final_wal_bytes=end["wal_bytes"])


def analyze(events, every, hold, after):
    points = list(boundaries(every, hold, after))
    if len(events) != len(READERS) * len(points):
        raise ValueError("Missing or extra retention samples")
    samples = []
    for i, (phase, writes, compacted) in enumerate(points):
        for j, reader in enumerate(READERS):
            event = events[i * len(READERS) + j]
            if event[:3] != ["pages", reader, phase] or len(event) != 3 + len(FIELDS):
                raise ValueError("Unexpected retention event")
            row = dict(reader=reader, phase=phase, **dict(zip(FIELDS, map(int, event[3:]))))
            if (row["writes"], row["compactions"]) != (writes, compacted):
                raise ValueError("Unexpected measurement boundary")
            samples.append(row)
            check_sample(row, samples[0], every, hold)
        if len({r["wal_bytes"] for r in samples[-len(READERS):]}) != 1:
            raise ValueError("Replicas differ in journal size")
    return samples, [summarize_reader(samples[j::len(READERS)]) for j in range(len(READERS))]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--rows", type=int, default=8192)
    parser.add_argument("--every", type=int, default=1024, help="Writes per compaction")
    parser.add_argument("--hold", type=int, default=60, help="Compactions with scoped readers")
    parser.add_argument("--after", type=int, default=60, help="Compactions after release")
    args = parser.parse_args()
    if (args.hold < 1 or args.after < 1 or not 64 <= args.every <= args.rows
            or args.every % 32 or args.rows % 32):
        parser.error("Use positive phases and multiples of 32 with 64 <= every <= rows")
    args.output.mkdir(parents=True)
    params = list(map(str, [args.rows, args.every, args.hold, args.after]))
    with tempfile.TemporaryDirectory(prefix="javelin-pages-", dir=args.output) as root:
        # AOT failures can print an exception and return success. Require
        # the exact trailer written after all three databases are reopened.
        proc = subprocess.run([args.binary.resolve(), root, *params], capture_output=True, text=True)
        events = list(csv.reader(proc.stdout.splitlines()))
        n = args.every * (args.hold + args.after)
        if proc.returncode or not events or events[-1] != ["verified", *params, str(n)]:
            raise RuntimeError(f"Unverified retention run\n{proc.stderr[-1500:]}\n{proc.stdout[-2600:]}")
        samples, summaries = analyze(events[:-1], args.every, args.hold, args.after)
    save(args.output / "samples.csv", samples)
    save(args.output / "summary.csv", [dict(rows=args.rows, every=args.every, hold=args.hold,
                                           after=args.after, **summary) for summary in summaries])
    for s in summaries:
        print(f"{s['reader']} retained {s['retained_at_release']} pages, reused "
              f"{s['first_reused_pages']} on the first commit, grew by "
              f"{s['growth_after_release']} pages after release")


if __name__ == "__main__":
    main()
