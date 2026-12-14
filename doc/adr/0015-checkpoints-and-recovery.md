# ADR-0015 · Checkpoint a recoverable base before retiring journal records

**Draft · Proposal for [M2](../../ROADMAP.md#m2-make-checkpoints-recoverable)** · [Decision records](README.md)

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
4. Specify how new column data becomes recoverable before acknowledging
   an import or compaction. A marker referring to unavailable bytes is
   insufficient. Keep existing restrictions until replay can restore them.

## Acceptance

Extend [WAL tests](../../test/jank/wal.jank) across frame flush, native
commit, checkpoint publication, rotation and deletion. Exercise crashes
on both sides of each boundary, lost or reordered writes and repeated
restart. Also restore into an empty directory without the original live
database.

Every acknowledged operation must survive. Recovery may include a batch
whose acknowledgement never reached the caller. Its effects must be
atomic and appear at most once. Compare rows, AVE, columns, counts and
revision numbers. Record recovery duration, retained bytes and p99 write
latency during [M2](../../ROADMAP.md#m2-make-checkpoints-recoverable).
