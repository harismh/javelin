# ADR-0021 · Pause replica replay under map pressure

**Proposed · [M8](../../ROADMAP.md#m8-pause-replica-replay-under-map-pressure)** · [Decision records](README.md)

## Problem

An ordinary snapshot can outlive the store. A scoped column read borrows
addresses inside a DLMDB mapping. Its transaction limits page reuse, and
the mapping must stay in place until every borrower finishes. A growing
replica can exhaust the map after it has synced new journal frames but
before it has applied all of them. Its old snapshot remains readable,
but completing the durable suffix requires recovery.

## Decision

Expose the local state through [`d/storage-stats`](../../examples/jank/README.md#storage-diagnostics).
The [store](../../src/javelin/store.jank) tracks the native transaction
ID, logical revision and monotonic start time of each active column read.
Readers with identical keys share a count. The registry retains no
transaction, snapshot or page pointer. The smallest transaction ID limits
reuse among these readers. For ties, report the earliest start.

[DLMDB statistics](../../src/javelin/lmdb.jank) give the mapping size,
page size and last committed page number. Count the whole unused pages
above that number, excluding the allocator's final boundary page. This
calculation opens no transaction and walks no free list.

Let a caller set a minimum unused tail in bytes on both live transfers
and sealed imports. The default is zero. Keep the existing
[replay order](0019-independent-stores.md#durable-replay-and-publication).

1. Verify the segment, budget, store identity and continuity. Return
   normally for an empty transfer or a proven duplicate.
2. Before [appending unseen frames](../../src/javelin/wal.jank), check
   the borrow count and remaining space under the replica's own guard.
   The count covers entry and exit as well as the active read itself.
   If a borrower prevents resizing and the tail is below the requested
   minimum, report `:op :replica-map-pressure`. Release the writer slot.
3. On that refusal the journal, native marker and published root stay
   unchanged. Callers can finish their reads and retry on the same
   connection. The engine never cancels a reader or waits for it to
   finish while holding the writer slot.

## Limits and evidence

The check reserves no pages. It can pause early when reusable space
exists below the high-water mark. A large transfer or a late reader
can still cause `MDB_MAP_FULL`. Once append begins, failures follow
the existing recovery protocol. Other processes and unrelated native
transactions fall outside the column-reader registry.

The [lifetime tests](../../test/jank/replica_columns.jank) cover nested
and overlapping readers through compaction and exceptions. The
[transfer tests](../../test/jank/replica_pressure.jank) check both entry
points, the exact threshold, unchanged journal length, duplicate replay
and same-connection retry. The [paired trials](../../benchmarks/replication/pressure.md)
compare paused transfers with real map failures on the same journal.

## M8 outcome on December 16, 2026

Keep the default at zero. A threshold can give a caller time to
finish long reads. It cannot predict whether a transfer will fit.

- In the [reuse trial](../../benchmarks/replication/pressure.md#when-the-check-pauses-too-early),
  DLMDB reused free pages for all 530 transfers that the guard refused
  after a long read ended. Each retry kept the same newer view pinned.
- The [boundary tests](../../test/jank/replica_pressure_limits.jank)
  exhausted the map with one large compaction and with a reader that
  entered after admission. Both failures left the old root readable.
- Four [process exits](../../test/jank/pressure_recovery.jank) covered
  refusal and partial replay on both transfer paths. A refusal preserved
  the exact journal prefix. After partial replay, the first reopen
  finished the durable suffix. Repeating the transfer added no frames.
- The [disabled checks](../../test/jank/replica_pressure.jank) make the
  capacity sampler throw if invoked. Both omitted and explicit zero
  thresholds still applied new commits with a reader present.

Full free-list scans remain in the benchmark. Adding them to every
transfer would still leave the size of the next allocation and the
arrival of later readers unresolved.
