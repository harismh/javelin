# ADR-0007 · Journal key-value mutations and share durable commits

**Accepted · Current design** · [Decision records](README.md)

## Context

Concurrent writers can share persistence work. Datalog callers still
need a revision per successful request and the correct before and after
values in each full report.

## Current decision

With `{:wal? true}`, the [journal](../../src/javelin/wal.jank) appends
one checksummed commit frame per nonempty physical transaction. Binary
column writes first stage bounded chunks. The frame covers their ordered
checksums, the store identity and the previous frame checksum. The writer
flushes the journal before DLMDB commits the data, checksum and applied
log sequence number (LSN) together. Recovery checks continuity from the
start or a verified checkpoint boundary, replays complete frames beyond
the marker and trims a torn tail including its unpublished chunks.

The [writer queue](../../src/javelin/writer.jank) lets a caller proceed
immediately when the writer is idle. Under contention, the next owner can
combine up to eight compatible requests. Validation can reject one
request. A storage failure fails the batch. [Datalog reports](../../test/jank/datalog_batch.jank)
preserve intermediate values. Other readers see the final publication.

## Consequences

Several logical revisions can share one journal position. The
[batching experiment](../../benchmarks/ycsb/batching.md) found a
2.47× throughput gain on eight-worker Datalog A and a small regression
on KV B. [Recovery tests](../../test/jank/wal.jank) cover the current
format. [Rotation](0015-checkpoints-and-recovery.md) retains the previous
log. [Manual retirement](../../test/jank/journal_archives.jank) requires
a verified restore and matching live history. Automatic deletion remains open.
