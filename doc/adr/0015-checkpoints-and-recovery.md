# ADR-0015 · Checkpoint a recoverable base before retiring journal records

**Proposed · [M2](../../ROADMAP.md#m2-make-checkpoints-recoverable)** · [Decision records](README.md)

## Problem

[Physical redo](../../src/javelin/wal.jank) needs a usable base and a
contiguous sequence of changes. A newer marker alone cannot establish
that every referenced page survived. Truncating a journal without a
verified recovery point can make the remaining records unusable.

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

## Prototype

The [ordinary writer](../../test/jank/journal_columns.jank) stages binary
values in chunks of up to 1 MiB. The commit frame records their ordered
checksums, store identity and previous commit checksum. Redo reserves each
value in DLMDB and copies the verified chunks directly into place.
Recovery drops a trailing group of chunks that lacks a commit frame.
The [bounded writer](../../test/jank/journal_writer.jank) uses the same
protocol for imports, edits and compaction. It recovers before admitting
readers and keeps the existing restrictions on schema and entity creation.

The [checkpoint API](../../examples/jank/README.md#checkpoints-and-recovery)
publishes a compact DLMDB image as one file or as 8 MiB transfer blocks.
Both contain the live columns and pools inside the image. A separate
[backup experiment](../../benchmarks/recovery/follow-up.md) reuses immutable
column files across two generations. Live storage and journal replay
still use DLMDB in that experiment.

An [export](../../src/javelin/wal_segment.jank) pins the journal extent
under the writer lock. It declares the base and final LSN, their checksums
and the exact number of bytes between them. Restore verifies the image
and export, replays into a staging directory and syncs it before publication.
The separate rotation operation holds the writer lock while installing
the suffix and keeps the old log under a unique archive name.

The caller can [retire one archive](../../test/jank/journal_archives.jank)
once all other consumers have released it. First verify a checkpoint
within the archive's range and a sealed export that covers the archive's
end on the same chain. Sync both and restore them into a fresh directory.
Check that the live journal continues from the export through the durable
watermark. Recheck file identities and the watermark under the writer
lock before unlinking and syncing the directory. An interrupted caller
can retry the same path. This assumes a trusted directory and stable
backup files. External retention policy remains the caller's responsibility.

The [recovery experiments](../../benchmarks/recovery/README.md) cover
process exits, short writes and missing or damaged data. Device power
loss and filesystem reordering remain open.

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
