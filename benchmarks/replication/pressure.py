"""Compare an opt-in replica map threshold with unguarded replay of the same journal."""
import argparse
import csv
from pathlib import Path
import subprocess
import tempfile

from benchmark import save

FIELDS = ("time_ns", "map_bytes", "page_size", "remaining_bytes", "last_txn", "readers",
          "oldest_txn", "oldest_revision", "age_ms", "durable_lsn", "applied_lsn", "served_lsn")
MODES = ("control", "guarded")


def collect(mib, events):
    if not events or events[-1][:2] != ["verified", str(mib)]:
        raise ValueError("Missing final verification after reopen")
    start, writes, every, batch, overlap = map(int, events[-1][2:])
    if (writes, every, batch, overlap) != (8192, 1024, 32, 512):
        raise ValueError("Unexpected workload")
    size = mib * 1048576
    threshold = size // 4
    attempts = {mode: [] for mode in MODES}
    finished = {}

    def position(n):
        return start + n + n // every

    for kind, mode, n, *values in events[:-1]:
        n = int(n)
        if len(finished) == len(MODES) or mode != MODES[len(finished)]:
            raise ValueError("Unexpected trial order")
        if kind == "finished":
            final_size, end = map(int, values)
            if end != position(writes):
                raise ValueError("Replica did not catch up")
            finished[mode] = (n, final_size)
            continue
        if kind != "attempt":
            raise ValueError("Unexpected event")
        row = dict(map_mib=mib, mode=mode, writes=n, result=values[0])
        row.update(zip(FIELDS, map(int, values[1:]), strict=True))
        attempts[mode].append(row)

    control, guarded = (attempts[mode] for mode in MODES)
    if len(finished) != 2 or not control or len(guarded) < 2:
        raise ValueError("Incomplete trial")
    full = control[-1]
    paused, retry = guarded[-2:]
    if (full["result"] != "full" or paused["result"] != "paused" or retry["result"] != "paused"
            or any(row["result"] != "ok" for row in guarded[:-2])):
        raise ValueError("Expected a map failure and two rejected transfers")
    if finished["control"][0] != full["writes"] + batch or finished["guarded"][0] != paused["writes"]:
        raise ValueError("Wrong resume point")

    for mode, rows in attempts.items():
        origin = rows[0]["time_ns"]
        for i, row in enumerate(rows):
            n = row["writes"]
            second = row is retry
            pin = overlap if second else 0
            if (n != (i - int(second)) * batch or n >= writes or row["map_bytes"] != size or row["page_size"] <= 0
                    or not 0 <= row["remaining_bytes"] < size or row["remaining_bytes"] % row["page_size"]
                    or row["readers"] != (1 if second or n < overlap else 2)
                    or row["oldest_revision"] != position(pin) or row["age_ms"] < 0
                    or row["oldest_txn"] != rows[pin // batch]["last_txn"]):
                raise ValueError(f"Inconsistent reader or map at {mode} write {n}")
            row["time_ns"] -= origin
            if i and row["time_ns"] < rows[i - 1]["time_ns"]:
                raise ValueError("Non-monotonic attempt clock")
            watermarks = (row["served_lsn"], row["applied_lsn"], row["durable_lsn"])
            if row is full:
                if not (watermarks[0] == position(n) <= watermarks[1] < watermarks[2] == position(n + batch)):
                    raise ValueError("Map failure has no pending durable suffix")
            else:
                rejected = mode == "guarded" and row["remaining_bytes"] < threshold
                if (row["result"] != ("paused" if rejected else "ok")
                        or watermarks != (position(n if rejected else n + batch),) * 3):
                    raise ValueError("Unexpected admission or publication")

    # The control's clock measures the warning interval on uninterrupted replay.
    # Never subtract timestamps from different trials.
    crossed = next((r for r in control if r["remaining_bytes"] < threshold), None)
    if not crossed or crossed["writes"] != paused["writes"] or retry["remaining_bytes"] != paused["remaining_bytes"]:
        raise ValueError("Threshold crossing mismatch")
    for row, reference in zip(guarded[:-1], control):
        if any(row[k] != reference[k] for k in ("page_size", "last_txn", "remaining_bytes")):
            raise ValueError("Unmatched native allocation history")
    lead = full["writes"] - paused["writes"]
    summary = dict(map_mib=mib, threshold_bytes=threshold, paused_after=paused["writes"],
                   pause_remaining_bytes=paused["remaining_bytes"], full_after=full["writes"],
                   full_remaining_bytes=full["remaining_bytes"], warning_batches=lead // batch,
                   warning_writes=lead, warning_ms=round((full["time_ns"] - crossed["time_ns"]) / 1e6, 3),
                   control_resume=finished["control"][0], guarded_resume=finished["guarded"][0],
                   control_final_bytes=finished["control"][1], guarded_final_bytes=finished["guarded"][1],
                   start_lsn=start, final_writes=writes, final_lsn=position(writes))
    return summary, control + guarded


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    summaries, samples = [], []
    for mib in (8, 16, 32):
        with tempfile.TemporaryDirectory(prefix="replica-", dir=args.output) as root:
            proc = subprocess.run([args.binary.resolve(), root, str(mib)], capture_output=True,
                                  text=True, timeout=300)
            events = list(csv.reader(proc.stdout.splitlines()))
            if proc.returncode or not events or events[-1][0] != "verified":
                raise RuntimeError(f"Trial failed on {mib} MiB\n{proc.stdout[-2000:]}\n{proc.stderr[-2000:]}")
            summary, rows = collect(mib, events)
            print(f"{mib} MiB: paused after {summary['paused_after']}, "
                  f"control filled after {summary['full_after']}, "
                  f"{summary['warning_batches']} more complete batches", flush=True)
            summaries.append(summary)
            samples.extend(rows)
    save(args.output / "summary.csv", summaries)
    save(args.output / "attempts.csv", samples)


if __name__ == "__main__":
    main()
