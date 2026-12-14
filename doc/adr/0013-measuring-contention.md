# ADR-0013 · Isolate contention before changing the read or write contract

**Draft · Proposal for [M0](../../ROADMAP.md#m0-measure-contention)** · [Decision records](README.md)

## Evidence

In the [14-worker callback profile](../../benchmarks/ycsb/point-consumer.md#allocation-and-contention),
50.64% of sampled stacks included connection metadata. The 43.44% inside
the underlying shared mutex includes execution and waiting. These shares
overlap. Neither predicts how much throughput a change will recover.

KV point reads have a different [lifecycle bottleneck](../../benchmarks/ycsb/steady.md#where-workers-waited).
The [write runs](../../benchmarks/ycsb/steady.md#variation-under-writes)
also show stalls whose cause is unresolved.

## Proposal

Run three independent experiments against the same build.

1. **Fresh snapshots.** Read connection metadata once in
   [`store/db`](../../src/javelin/store.jank). Reuse the references while
   checking live state, writer ownership and the published root. Measure
   this before replacing the connection type.
2. **KV reads.** Prototype bounded reader reuse for a point lookup, then
   a range. Hold the transaction through the last borrowed byte or cursor
   access. Preserve a guarded fallback. Resolve the named database under
   the lease or validate its catalog generation. A cached integer handle
   can become stale after [drop and recreate](../../src/javelin/kv.jank).
3. **Writes.** Measure queue delay, batch size, encoding, append, journal
   sync, native commit and publication separately. Compare traced and
   untraced runs to quantify instrumentation overhead. Keep the current
   [durability settings](0007-journal-and-group-commit.md).

## Acceptance

Use the [M0 comparison](../../ROADMAP.md#m0-measure-contention) for
each isolated change. Show the distribution across runs and the effect
at low worker counts. Check external commits, read-slot exhaustion,
failed renewal, DBI reuse, resize and close races. Reject a speedup that
returns a stale revision or a value from another named database.

Defer changes to the connection representation until the first experiment
shows what repeated metadata reads cost.
