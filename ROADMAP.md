# Javelin roadmap

**One immutable revision per database value.** A prepared query should
be able to read a row, follow an index and scan a column without seeing
different versions of a fact. Changing the plan, evicting a cache entry
or compacting the store must preserve that result.

[Current implementation](README.md#how-javelin-works) ·
[Decision records](doc/adr/README.md) ·
[Datalevin coverage](README.md#whats-missing-from-the-datalevin-port)

## Proposed architecture

```text
                    Datalog query
                          │
               Planner and jank compiler
                          │
                Immutable snapshot N
                ╱         │         ╲
        Rows and AVE   Typed blocks   Secondary indexes
                ╲         │         ╱
              Base and changes visible at N
                          │
                   DLMDB and journal
```

A commit publishes a new snapshot. Compaction can replace a base while
older readers still use it. Recovery must reconstruct the same committed
facts before the database accepts queries.

Three identifiers matter when these paths meet.

| Identifier | What it identifies |
| --- | --- |
| Datalog revision | The logical database value a query or transaction report can observe. |
| DLMDB transaction ID | The native snapshot checked by a fresh reader. |
| Journal sequence number (LSN) | The position of a replayable frame in the write-ahead log. |

For example, two successful writes in one [group commit](doc/adr/0007-journal-and-group-commit.md)
can produce reports for revisions 100 and 101. Both share one native
commit and one journal frame. A reader holding the first report must
still see revision 100 after the second write changes the same row.

## Work order

Start the M0 experiments and design the M1 snapshot lifetime together.
M1 can prototype paged columns on today's non-journaled stores. M2 is
the point at which a unified journaled writer can be evaluated. The
remaining milestones depend on those guarantees. All six are proposals.

## M0 Measure contention

**First experiment.** Read connection metadata once per `d/db` call.
Keep the ownership, closed-state and publication checks intact. Separately
test reader reuse for KV lookups and instrument write latency from queue
entry through publication. Keep synchronous durability enabled.

Compare repeated Datalog YCSB C runs at 4, 8 and 14 workers using the
[matched vector API](benchmarks/ycsb/point-consumer.md#matched-vector-results).
Report callback runs separately. For KV C and E and write mixes A and B,
repeat the [steady-state workloads](benchmarks/ycsb/steady.md) at 2, 4 and 8
workers. Publish throughput, p50, p99, CPU time per operation and variation
between runs. Keep changes that improve the measured bottleneck without
breaking snapshot or handle lifetime tests.

[ADR-0013 · Experiments and controls](doc/adr/0013-measuring-contention.md)

## M1 Make snapshots disk-backed

Start with a retained snapshot, a later write and a forced cache miss.
Prove that point reads and index ranges still agree at each revision.
Then replace whole-column copies with immutable blocks and compact
sparse changes in bounded memory.

Exercise three sparse [`postLinks` attributes](benchmarks/stats-ceb/overlay-analysis.md#sparse-ranges-and-fallback)
together with string edits.
Keep every edit through compaction and reopen. Compare all 146 counts
and the changed facts with a reference snapshot. Report copied bytes,
fresh-view time, opening cost and peak footprint against the
[transactional STATS-CEB baseline](benchmarks/stats-ceb/transactions.md).
Scale to IMDb only after testing eviction and reclamation.

[ADR-0014 · Snapshot lifetime and paged columns](doc/adr/0014-revision-bound-storage.md)

## M2 Make checkpoints recoverable

Define a durable base, its journal position and the records required to
replay later commits. Test interrupted checkpoint publication and log
rotation before allowing old records to be discarded. Extend the same
recovery protocol to column imports, transactions and compaction.

Demonstrate that a restart preserves every acknowledged write across
row and column reads, with no partially visible batch. Check that the
same writer supports new entities, tempids, unique upserts and full
transaction reports on an imported store. Measure log growth, recovery
time and write latency during checkpoints. Exercise the common writer
with YCSB A/B, then the Write and TPC-C-derived workloads.

[ADR-0015 · Recovery and durability](doc/adr/0015-checkpoints-and-recovery.md)

## M3 Maintain transactional indexes

Start with an incoming-reference lookup across attributes. Add full-text
postings and document path indexes, then evaluate vector indexing.
Let a selective index supply candidate entity IDs to a typed scan.

Compare exact results with a scan at the requested revision during
writes, index rebuilds and recovery. Check ordering and limits as well
as membership. Report approximate vector recall separately. Measure
query cost, write amplification and index size on graph and search workloads.

[ADR-0016 · Index visibility and search semantics](doc/adr/0016-transactional-indexes.md)

## M4 Compile more Datalog to jank

Start with a grouped aggregate that can reuse join counts. Extend the
compiler to multivalued attributes, top-k queries and cyclic joins.
Test sparse index probes and dense scans on the same query. Add bounded
intermediates and spill for joins that exceed the memory budget.

Check results against the general evaluator or independent reference
answers. Track compilation time, reuse, execution time and peak footprint
separately. Keep JOB and STATS-CEB as regressions while adding TPC-H,
DSB and LDBC SNB cases. Expand rule and graph coverage as operators land.

[ADR-0017 · Compiled operators and fallback](doc/adr/0017-compiled-operators.md)

## M5 Replicate and serve snapshots

Restore a verified checkpoint into a fresh store, then follow the journal
on a read-only replica. Specify how clients request a minimum revision.
Keep the default service on loopback while designing authenticated,
encrypted transport and bounded streaming results.

Exercise interrupted transfers, duplicate records, missing records,
slow clients and reconnects during writes. Compare the primary and
replica at the same revision. Measure replication lag and remote YCSB
latency alongside the embedded baseline. Automatic failover needs a
separate design for write ownership.

[ADR-0018 · Replication and remote access](doc/adr/0018-replicas-and-transport.md)

## How to evaluate a change

Use the same workload, output contract, durability and validation on
both engines. Compare against the previous Javelin build and original
Datalevin where supported. Record the commits, hardware, data size,
warm-up and run order. Identify archived baselines and disclose any
excluded preparation work. Report physical footprint separately from
mapped file size and allocation counters.

Keep the measurements with the [benchmarks](benchmarks/). Link the
evidence from the relevant decision record, including regressions,
fallbacks and unsuccessful experiments.
