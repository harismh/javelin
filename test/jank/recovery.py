#!/usr/bin/env python3
"""Crash a disposable AOT child at the journal, checkpoint and restore boundaries."""
import argparse
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def exercise(binary, tmp):
    crashes = 0

    def run(path, action, arg="-", *, stop=False):
        nonlocal crashes
        result = subprocess.run([binary, path, action, str(arg)], capture_output=True,
                                timeout=60, text=True, errors="replace")
        ok = result.returncode == 77 if stop else (
            result.returncode == 0 and result.stdout.strip().endswith("RECOVERY-OK"))
        check(ok, f"{path.name} {action} {arg} exited {result.returncode}\n"
                  f"{result.stdout[-1500:]}\n{result.stderr[-1500:]}")
        crashes += int(stop)

    def restart(path, revision):
        # A second attach exercises the applied marker, even for an exported suffix.
        for _ in range(2):
            run(path, "check", revision)

    def clone(source, name):
        return shutil.copytree(source, tmp / name)

    # Source directories are copied only after the child has closed every handle.
    original = tmp / "original"
    original.mkdir()
    run(original, "init")
    run(original, "abort-import")
    check((original / "live/javelin.wal").stat().st_size == 0, "Aborted import left chunks")
    for operation, before, after in [("import", 0, 1), ("batch", 1, 3), ("compact", 3, 4)]:
        prefix = (original / "live/javelin.wal").read_bytes()
        events = ["before-flush", "after-flush", "after-commit", "ack"]
        if operation != "batch":
            events.insert(0, "staged")
        for event in events:
            path = clone(original, f"{operation}-{event}")
            run(path, operation, event, stop=True)
            if event in ("before-flush", "ack"):
                # Model a lost tail separately from a process exit. Preserve
                # identical database pages and shorten only the journal.
                damaged = clone(path, f"{operation}-{event}-short")
                journal = damaged / "live/javelin.wal"
                data = journal.read_bytes()
                check(data.startswith(prefix) and len(data) > len(prefix), "Missing transaction")
                journal.write_bytes(data[:-1])
                if event == "before-flush":
                    restart(damaged / "live", before)
                    check(journal.read_bytes() == prefix, "Incomplete commit left staged data")
                else:
                    run(damaged, "reject", "tail")
                    check(journal.read_bytes() == data[:-1], "Rewrote a damaged committed log")
                    journal.write_bytes(data + data[len(prefix):])
                    run(damaged, "reject", "tail")
                    journal.write_bytes(data)
                    restart(damaged / "live", after)
            # Process exit alone leaves completed writes in the OS page cache.
            # A staged block has no publication record and must be discarded.
            restart(path / "live", before if event == "staged" else after)
        run(original, operation)
        restart(original / "live", after)

    for fmt in ("copy", "blocks"):
        path = clone(original, fmt)
        run(path, fmt, "before-publish", stop=True)
        check(not (path / "base").exists(), "Exposed a partial checkpoint")
        run(path, fmt, "after-publish", stop=True)
        # Rotate on either side of the atomic rename. Keep the original
        # journal and continue using whichever complete log won the rename.
        old_bytes = (path / "live/javelin.wal").read_bytes()
        for phase in ("before-rotate", "after-rotate"):
            run(path, "rotate", phase, stop=True)
            restart(path / "live", 4)
            check(any(p.read_bytes() == old_bytes for p in (path / "live").glob("javelin.wal.archive-*")),
                  "Interrupted rotation lost the old journal")
        check((path / "live/javelin.wal").stat().st_size < len(old_bytes), "No rollover")
        run(path, "tail", "ack", stop=True)
        restart(path / "live", 5)
        run(path, "export", "before-export", stop=True)
        check(not (path / "segment").exists(), "Exposed a partial export")
        run(path, "export", "after-export", stop=True)
        # Simulate total loss of both the store and the original input.
        restore = tmp / (fmt + "-standalone")
        restore.mkdir()
        shutil.copytree(path / "base", restore / "base")
        shutil.copyfile(path / "segment", restore / "segment")
        run(restore, "restore", "before-restore", stop=True)
        check(not (restore / "restored").exists(), "Exposed a partial restore")
        run(restore, "restore", "after-restore", stop=True)
        restart(restore / "restored", 5)
        run(restore, "reject", "restore")
        restart(restore / "restored", 5)

    # Start at a new store, so the exported suffix itself must carry all
    # imported values, the two-revision commit and compaction's prefix deletes.
    stream = tmp / "from-empty"
    stream.mkdir()
    for action in ("init", "copy", "import", "batch", "compact", "export"):
        run(stream, action)
    log = stream / "segment"
    good = log.read_bytes()
    header = 16 + struct.unpack_from(">I", good, 4)[0]
    check(good[header:header + 4] == b"JVWC", "Missing staged binary block")
    cut = header + 16 + struct.unpack_from(">I", good, header + 4)[0]
    second = cut + 16 + struct.unpack_from(">I", good, cut + 4)[0]
    check(good[cut:cut + 4] == b"JVWC", "Fixture must exercise multiple chunks")
    for invalid in [b"", good[:8], good + b"extra", good[:-1], good[:header], good[:header] + good[cut:],
                    good[:header] + good[cut:second] + good[header:cut] + good[second:],
                    good[:cut - 1] + bytes([good[cut - 1] ^ 1]) + good[cut:]]:
        log.write_bytes(invalid)
        run(stream, "reject", "restore")
        check(not (stream / "restored").exists(), "Damaged journal was published")
    log.write_bytes(good)
    run(stream, "restore")
    restart(stream / "restored", 4)
    # A restored store is writable and can itself become a recovery source.
    next_store = tmp / "next"
    next_store.mkdir()
    (stream / "restored").rename(next_store / "live")
    for action in ("blocks", "tail", "export", "restore"):
        run(next_store, action)
    restart(next_store / "restored", 5)
    print(f"Verified {crashes} abrupt exits, damaged segments and repeated restores")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=ROOT / "target/jank/recovery/recovery-driver")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="javelin-recovery-") as scratch:
        exercise(args.binary.resolve(), Path(scratch))


if __name__ == "__main__":
    main()
