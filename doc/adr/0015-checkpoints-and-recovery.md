# ADR-0015 · Checkpoint a recoverable base before retiring journal records

**Proposed · [M2](../../ROADMAP.md#m2-make-checkpoints-recoverable)** · [Decision records](README.md)

## Problem

[Recovery today](../../src/javelin/wal.jank) opens the existing DLMDB
environment, reads its applied sequence number and verifies a journal
starting at 1. It cannot consume an arbitrarily shortened log. A journal
of key-value operations also needs a usable base from which to replay.
A newer marker alone cannot establish that every referenced page survived.

## Proposal

Keep the current synchronous commit settings. With `MDB_NOSYNC`, a
system crash could leave the live database unreadable even after a
journal flush. Any proposal to relax sync must first demonstrate restore
from an independent, verified base and the journal.

1. Capture a consistent base at a physical commit boundary. Record store
   identity, format, schema, generation, final logical revision, applied
   log sequence number (LSN) and integrity checks. Include the named
   database catalog and every referenced column block and pool.
2. Persist and verify the checkpoint before atomically publishing its
   manifest. Make publication durable before pruning any segment required
   by the previous recovery path. Account for retained readers and replicas.
3. Restore a verified base, validate a contiguous log beginning at its
   successor LSN and apply each later frame once. Reject gaps, corruption
   and mismatched generations. Distinguish an incomplete final frame from
   a corrupt complete frame.

## Checkpoint experiments

The [frame encoder](../../src/javelin/wal_frame.jank) builds a contiguous
buffer and limits the body to 2,147,483,647 bytes. Compare two ways to
make large imports and compactions recoverable without building a frame
the size of the import.

**DLMDB copy.** Use the [pinned DLMDB copy API](https://github.com/datalevin/dlmdb/blob/32c59dd6e8eae08a7dd17ed8c2f0fa0a022bbec5/libraries/liblmdb/dlmdb.h#L752-L784)
as the baseline. `mdb_env_copy_prepare` captures a snapshot and releases
the writer mutex. Execute the copy while other writers commit. Keep the
environment open and prevent remapping until the copy handle closes.
Read the applied LSN from the copy, sync the destination explicitly and
verify it. For large changes between checkpoints, test bounded journal
frames for staged blocks followed by one atomic publication record.

**External blocks.** Write immutable blocks and pools under unique names.
Sync their contents and directory entries before committing a manifest
with the generation, block IDs, byte lengths and checksums. Journal that
manifest. Checkpoint and restore must also preserve and verify every
referenced file. Retain blocks needed by older snapshots, recoverable log
segments, checkpoints and [replicas](0018-replicas-and-transport.md).
Recover or collect unreferenced files left by interrupted publication.

Keep journaled column operations disabled until the chosen path passes
the recovery tests.

## Acceptance

Extend [WAL tests](../../test/jank/wal.jank) across frame flush, native
commit, checkpoint publication, rotation and deletion. Exercise crashes
on both sides of each boundary, lost or reordered writes and repeated
restart. Interrupt a block transfer, remove or corrupt a referenced
block and verify that recovery refuses to expose the incomplete
generation. Restore into an empty directory without the original store.

Every acknowledged operation must survive. Recovery may include a batch
whose acknowledgement never reached the caller. Its effects must be
atomic and appear at most once. Compare rows, AVE, columns, counts and
revision numbers. Compare checkpoint and restore duration, bytes written
and retained, peak footprint, time blocked on map growth and p99 write
latency under the same [M2 workload](../../ROADMAP.md#m2-make-checkpoints-recoverable).
