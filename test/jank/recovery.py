#!/usr/bin/env python3
"""Crash a disposable AOT child at the journal, checkpoint and restore boundaries."""
import argparse
from pathlib import Path
import resource
import shutil
import signal
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def exercise(binary, tmp):
    crashes = 0

    def run(path, action, arg="-", *, stop=False, archive="-", write_limit=None):
        nonlocal crashes

        def restrict_writes():
            # Only the disposable child is limited. Obtain an actual short
            # write and EFBIG from the kernel instead of mocking the WAL.
            signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
            resource.setrlimit(resource.RLIMIT_FSIZE, (write_limit, write_limit))

        result = subprocess.run([binary, path, action, str(arg), archive], capture_output=True,
                                preexec_fn=restrict_writes if write_limit is not None else None,
                                timeout=60, text=True, errors="replace")
        ok = result.returncode == 77 if stop else (
            result.returncode == 0 and result.stdout.strip().endswith("RECOVERY-OK"))
        check(ok, f"{path.name} {action} {arg} exited {result.returncode}\n"
                  f"{result.stdout[-1500:]}\n{result.stderr[-1500:]}")
        crashes += int(stop)

    def restart(path, revision, *, action="check"):
        # A second attach exercises the applied marker, even for an exported suffix.
        for _ in range(2):
            run(path, action, revision)

    def clone(source, name):
        return shutil.copytree(source, tmp / name)

    # Source directories are copied only after the child has stopped.
    original = tmp / "original"
    original.mkdir()
    run(original, "init")
    run(original, "abort-import")
    check((original / "live/javelin.wal").stat().st_size == 0, "Aborted import left chunks")
    def exercise_commit(source, operation, before, after, *, action="check"):
        prefix = (source / "live/javelin.wal").read_bytes()
        events = ["before-flush", "after-flush", "after-commit", "ack"]
        if operation not in ("batch", "bounded-edit", "rows-edit", "refs-edit"):
            events.insert(0, "staged")
        for event in events:
            path = clone(source, f"{operation}-{event}")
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
                    restart(damaged / "live", before, action=action)
                    check(journal.read_bytes() == prefix, "Incomplete commit left staged data")
                else:
                    # Model a lost native commit after the acknowledgement.
                    # Only the WAL survives at its acknowledged position.
                    redo = clone(source, f"{operation}-lost-pages")
                    (redo / "live/javelin.wal").write_bytes(data)
                    restart(redo / "live", after, action=action)
                    run(damaged, "reject", "tail")
                    check(journal.read_bytes() == data[:-1], "Rewrote a damaged committed log")
                    journal.write_bytes(data + data[len(prefix):])
                    run(damaged, "reject", "tail")
                    journal.write_bytes(data)
                    restart(damaged / "live", after, action=action)
            # Process exit alone leaves completed writes in the OS page cache.
            # A staged block has no publication record and must be discarded.
            restart(path / "live", before if event == "staged" else after, action=action)
        run(source, operation)
        restart(source / "live", after, action=action)

    rows = tmp / "rows"
    rows.mkdir()
    run(rows, "rows-init")
    # Crash after journal sync but before DLMDB commit for both the
    # generation and the first edit. Each restart must use the saved indexes.
    saved = clone(rows, "saved")
    run(saved, "rows-save", "after-flush", stop=True)
    restart(saved / "live", 1, action="check-saved")
    run(saved, "rows-edit", "after-flush", stop=True)
    restart(saved / "live", 2, action="check-saved")
    # Replacing only the graph commits another frame at the same revision.
    for event in ("after-flush", "after-commit"):
        replacement = clone(saved, f"rebuilt-{event}")
        run(replacement, "rows-rebuild", event, stop=True)
        restart(replacement / "live", 2, action="check-rebuilt")
    patch = tmp / "patch"
    patch.mkdir()
    run(patch, "patch-init")
    for event in ("after-flush", "after-commit"):
        replica = clone(patch, f"patch-{event}")
        run(replica, "patch-rebuild", event, stop=True)
        run(replica, "check-patch")
    follow_patch = tmp / "follow-patch"
    follow_patch.mkdir()
    run(follow_patch, "patch-follow-init")
    for event, native_lsn in (("after-replica-sync", 3), ("after-replica-batch-1", 5)):
        fixture = clone(follow_patch, "vector-" + event)
        run(fixture, "patch-follow", event, stop=True)
        run(fixture / "replica", "check-native-marker", native_lsn)
        run(fixture, "patch-follow")
        run(fixture, "patch-follow")
    run(follow_patch, "patch-follow")
    run(rows, "copy")
    exercise_commit(rows, "rows-edit", 1, 2, action="check-rows")
    run(rows, "export")
    run(rows, "restore")
    restart(rows / "restored", 2, action="check-rows")

    refs = tmp / "refs"
    refs.mkdir()
    run(refs, "refs-init")
    run(refs, "copy")
    exercise_commit(refs, "refs-edit", 1, 2, action="check-refs")
    run(refs, "export")
    run(refs, "restore")
    restart(refs / "restored", 2, action="check-refs")

    for operation, before, after in [("import", 0, 1), ("batch", 1, 3), ("compact", 3, 4)]:
        exercise_commit(original, operation, before, after)

    # Limit the next append to eight bytes of a frame. The live handle
    # must fail the operation and reopening must discard that exact tail.
    short = clone(original, "short-write")
    journal = short / "live/javelin.wal"
    prefix = journal.read_bytes()
    run(short, "reject", "tail", write_limit=len(prefix) + 8)
    partial = journal.read_bytes()
    check(len(partial) == len(prefix) + 8 and partial.startswith(prefix + b"JVW1"),
          "Did not exercise a partial WAL header")
    restart(short / "live", 4)
    check(journal.read_bytes() == prefix, "Failed append changed a prior commit")
    run(short, "tail")
    restart(short / "live", 5)

    bounded = tmp / "bounded"
    bounded.mkdir()
    run(bounded, "bounded-init")
    exercise_commit(bounded, "bounded-import", 0, 1, action="check-bounded")
    run(bounded, "bounded-copy")
    exercise_commit(bounded, "bounded-edit", 1, 2, action="check-bounded")
    exercise_commit(bounded, "bounded-compact", 2, 3, action="check-bounded")
    run(bounded, "bounded-export")
    run(bounded, "restore")
    restart(bounded / "restored", 3, action="check-bounded")

    # A large durable follower suffix is replayed in atomic native batches.
    # Kill the process before the first batch, between batches, and after the
    # last batch but before the serving snapshot can be published.
    batches = tmp / "replica-batches"
    batches.mkdir()
    run(batches, "batch-replica-init")
    for phase, applied in (("before-replica-batch", 0),
                           ("after-replica-batch-1", 16),
                           ("after-replica-batch-2", 20)):
        case = clone(batches, "replica-" + phase)
        run(case, "follow-batched", phase, stop=True)
        # An ordinary attach must replay the entire synced suffix. Inspect
        # the persisted native marker without running recovery first.
        run(case / "replica", "check-native-marker", applied)
        restart(case / "replica", 20, action="check-batch-replica")
        run(case, "follow-batched")
        restart(case / "replica", 20, action="check-batch-replica")

    # Stop with the scoped reader still pinned. A pre-append refusal must
    # preserve the exact journal prefix. A real map failure after one native
    # batch must recover only its durable suffix, even on repeated restart.
    pressure = tmp / "pressure"
    pressure.mkdir()
    run(pressure, "pressure-init")
    prefix = (pressure / "replica/javelin.wal").read_bytes()
    check(prefix, "Expected an existing replica journal prefix")
    for mode in ("pressure-live", "pressure-sealed"):
        for phase, applied, served in (("paused", 2, 2), ("full", 18, 19)):
            case = clone(pressure, f"{mode}-{phase}")
            replica = case / "replica"
            journal = replica / "javelin.wal"
            run(case, mode, phase, stop=True)
            after = journal.read_bytes()
            check(after.startswith(prefix) and (after == prefix) == (phase == "paused"),
                  "Unexpected journal change under reader pressure")
            run(replica, "check-native-marker", applied)
            restart(replica, served, action="check-pressure")
            check(journal.read_bytes() == after, "Recovery rewrote the durable journal")
            run(case, mode, "retry")
            complete = journal.read_bytes()
            check(complete.startswith(prefix) and len(complete) > len(prefix), "Missing suffix")
            if phase == "full":
                check(complete == after, "Reappended the recovered suffix")
            run(case, mode, "retry")
            restart(replica, 19, action="check-pressure")
            check(journal.read_bytes() == complete, "Retry duplicated journal frames")

    for fmt in ("copy", "blocks"):
        path = clone(original, fmt)
        run(path, fmt, "before-publish", stop=True)
        check(not (path / "base").exists(), "Exposed a partial checkpoint")
        run(path, fmt, "after-publish", stop=True)
        # A killed bootstrap leaves either no public name or a complete
        # read-only base. A retry must never replace an existing replica.
        for phase in ("bootstrap-verified", "bootstrap-image-copied", "bootstrap-marker-written",
                      "before-bootstrap-publish", "after-bootstrap-publish"):
            case = clone(path, f"{fmt}-{phase}")
            run(case, "bootstrap", phase, stop=True)
            visible = phase == "after-bootstrap-publish"
            check((case / "replica").exists() == visible, "Wrong bootstrap boundary")
            if not visible:
                run(case, "bootstrap")
            run(case, "reject", "bootstrap")
            restart(case / "replica", 4, action="check-replica")
        # Retire a real rotation, including one commit after the checkpoint.
        # Every cut must allow both a live reopen and a standalone restore.
        retiring = clone(path, fmt + "-retirement")
        for action in ("tail", "rotate", "export"):
            run(retiring, action)
        for phase in ("before-retire", "after-unlink", "after-retire"):
            case = clone(retiring, f"{fmt}-{phase}")
            archive, = (case / "live").glob("javelin.wal.archive-*")
            run(case, "retire", phase, archive=archive.resolve(), stop=True)
            check(archive.exists() == (phase == "before-retire"), "Wrong retirement boundary")
            restart(case / "live", 5)
            run(case, "retire", archive=archive.resolve())
            check(not archive.exists(), "Retirement retry failed")
            run(case, "restore")
            restart(case / "restored", 5)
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
    # The source has three physical commits and four logical revisions.
    # Even a crash before publication must recover the full durable suffix.
    follower = clone(stream, "follower")
    run(follower, "bootstrap")
    prefix = (follower / "replica/javelin.wal").read_bytes()
    for phase in ("before-export", "after-export", "before-replica-sync", "after-replica-sync",
                  "after-replica-apply", "ack"):
        case = clone(follower, f"follower-{phase}")
        run(case, "follow", phase, stop=True)
        if phase == "before-replica-sync":
            # Model a short append before fsync, independently of process exit.
            journal = case / "replica/javelin.wal"
            appended = journal.read_bytes()
            check(appended.startswith(prefix) and len(appended) > len(prefix) + 8,
                  "Expected a newly appended replica suffix")
            journal.write_bytes(appended[:len(prefix) + 8])
        untouched = phase in ("before-export", "after-export", "before-replica-sync")
        restart(case / "replica", 0 if untouched else 4, action="check-replica")
        run(case, "follow")
        restart(case / "replica", 4, action="check-replica")
        run(case, "tail")
        run(case, "follow")
        restart(case / "replica", 5, action="check-replica")
    # Trim only the follower. Across a crash its local journal must be
    # exactly the old history or exactly the new origin, and either one
    # must allow a pinned revision to be reopened and extended.
    run(follower, "follow")
    original_log = (follower / "replica/javelin.wal").read_bytes()
    primary_log = (follower / "live/javelin.wal").read_bytes()
    trimmed = clone(follower, "trimmed")
    run(trimmed, "trim-replica")
    new_log = (trimmed / "replica/javelin.wal").read_bytes()
    check(len(new_log) < len(original_log), "Trim left the entire follower history")
    for phase in ("replica-trim-staged", "before-replica-trim-replace",
                  "after-replica-trim-replace", "after-replica-trim-sync", "ack"):
        case = clone(follower, phase)
        run(case, "trim-replica", phase, stop=True)
        expected = original_log if phase.startswith(("replica-trim-staged", "before-")) else new_log
        check((case / "replica/javelin.wal").read_bytes() == expected, "Partial follower journal")
        check((case / "live/javelin.wal").read_bytes() == primary_log, "Trim changed the primary")
        restart(case / "replica", 4, action="check-replica")
        run(case, "trim-replica")
        run(case, "tail")
        run(case, "follow")
        restart(case / "replica", 5, action="check-replica")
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
