# ADR-0007 · Journal key-value mutations and share durable commits

**Accepted · Current design** · [Decision records](README.md)

## Context

Concurrent writers can share persistence work. Datalog callers still
need a revision per successful request and the correct before and after
values in each full report.

## Current decision

With `{:wal? true}`, the [journal](../../src/javelin/wal.jank) appends
one checksummed frame of key-value operations per nonempty physical
commit. It flushes the frame before DLMDB commits the data and applied
log sequence number (LSN) together. Recovery checks a contiguous sequence
from LSN 1, replays complete frames beyond the marker and trims a torn
tail. Replaying operations such as put and delete requires a readable
base database.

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
format. Retiring a prefix needs a [checkpoint protocol](0015-checkpoints-and-recovery.md).
