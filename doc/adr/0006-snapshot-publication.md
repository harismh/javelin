# ADR-0006 · Validate publication with reusable revision probes

**Accepted · Current design** · [Decision records](README.md)

## Context

A fresh read checks DLMDB for external writes. Reopening a native
transaction under a shared lock for every revision check adds contention
even when the database is unchanged.

## Current decision

[Writers](../../src/javelin/store.jank) update each connection's view
before publishing the immutable pair of snapshot and native transaction
ID. A fresh reader checks the ID and confirms the same published root
still surrounds its read. A mismatch triggers a guarded refresh or retry.

[The native layer](../../src/javelin/lmdb.jank) offers eight slots for
reset `MDB_NOTLS` read transactions on eligible handles. One reader
claims a slot, renews the transaction, reads its ID and resets it.
A guarded path remains available when no slot can be claimed.

## Consequences

The probe releases its revision immediately. A KV read or range cursor
needs a live transaction for longer. Close, remapping and changes to
named databases must account for active readers and cached slots.

See [reader lifecycle tests](../../test/jank/lmdb_readers.jank),
[publication tests](../../test/jank/snapshot_concurrency.jank) and
[point-read profiles](../../benchmarks/ycsb/point-consumer.md#allocation-and-contention).
These profiles distinguish metadata access from allocator and lifecycle waits.
