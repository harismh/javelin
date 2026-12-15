# ADR-0013 · Isolate contention before changing the read or write contract

**Proposed · [M0](../../ROADMAP.md#m0-measure-contention)** · [Decision records](README.md)

## Evidence

At [`7e744274`](https://github.com/harismh/javelin/tree/7e74427491c321fde10c886155df671cb6dc0b82/src/javelin),
the common local prepared point lookup with no explicit view read
metadata six times. In `store/db`, the closed check, two writer lookups
and store lookup read the connection four times. `check-view` read the
original snapshot twice for its scope and owner checks.

Reclassifying the saved [YCSB C profiles](../../benchmarks/ycsb/point-consumer.md#allocation-and-contention)
at 14 workers gives these shares of sampled worker stacks.

| Result | Samples | Connection metadata | Snapshot metadata | BDWGC allocator waits |
| --- | ---: | ---: | ---: | ---: |
| Vector | 12,586 | 5,262 (41.81%) | 209 (1.66%) | 1,793 (14.25%) |
| Callback | 14,532 | 7,359 (50.64%) | 292 (2.01%) | 2 (0.01%) |

The original [profiler](../../benchmarks/ycsb/contention/profile_steady.py) attributed
`jank::runtime::meta` under `closed?`, `writer` and `group` to the connection.
The snapshot column counts the same frame under `check-view` in the
original local stack samples. The archived CSV omits that breakdown.
Metadata samples include execution and waiting. They cannot predict
the throughput recovered by removing a read.

KV point reads have a different [lifecycle bottleneck](../../benchmarks/ycsb/steady.md#where-workers-waited).
The [write runs](../../benchmarks/ycsb/steady.md#variation-under-writes)
also show stalls whose cause is unresolved.

## Proposal

Compare each experiment against the same baseline.

1. **Fresh snapshots.** First extend the profiler to separate connection
   and snapshot metadata even if a lookup moves into `store/db`. Then
   measure a single connection metadata read and, independently, a
   prepared lookup that skips `check-view` only for an ordinary unscoped
   snapshot identified at preparation. Test both changes together.
   Validate scoped lifetimes, thread ownership and explicitly supplied
   views on every execution. Preserve closure and publication checks.
2. **KV reads.** Prototype bounded reader reuse for a point lookup, then
   a range. Hold the transaction through the last borrowed byte or cursor
   access. Preserve a guarded fallback. Resolve the named database under
   the lease or validate its catalog generation. A cached integer handle
   can become stale after [drop and recreate](../../src/javelin/kv.jank).
3. **Writes.** Measure queue delay, batch size, encoding, append,
   [journal `fsync`](../../src/javelin/wal_file.jank), native commit and
   publication separately. Correlate slow requests with their batch.
   Separate native page flush and metadata writes if commit time dominates.
   Compare traced and untraced runs under identical
   [durability settings](0007-journal-and-group-commit.md).

On macOS, the [pinned DLMDB build](../../script/build-jank-dlmdb) maps
`MDB_FDATASYNC` to `fsync`. With the benchmark's default flags, the
[commit path](https://github.com/datalevin/dlmdb/blob/32c59dd6e8eae08a7dd17ed8c2f0fa0a022bbec5/libraries/liblmdb/mdb.c#L8044-L8050)
flushes pages, syncs the data file and writes metadata. A slow native
commit alone cannot identify which step stalled.

## Acceptance

Use the [M0 comparison](../../ROADMAP.md#m0-measure-contention) for
each isolated change. Publish metadata samples and allocator waits for
vectors and callbacks separately. Check external commits,
[expired prepared views](../../test/jank/projection.jank), slot exhaustion,
failed renewal, DBI reuse and close races.

The [YCSB driver](../../benchmarks/ycsb/ycsb_bench.cljc) starts with a
4 GiB map. Add a separate [small-map test](../../test/jank/lmdb_readers.jank)
that holds a pooled KV range cursor open while an insert forces
`MDB_MAP_FULL`. Verify the writer cannot remap under the cursor, the
reader sees a stable page, and a retry after release succeeds exactly
once. Check ordered scans and the journal position after reopening.

The [M0 measurements](../../benchmarks/ycsb/m0.md) isolate these costs
without changing the connection representation. The revised profiler
identifies the nearest engine caller of `meta`, including a direct read
in `store/db`, and records the snapshot and connection samples separately.
