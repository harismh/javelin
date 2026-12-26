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

M0 measures the existing engine. M1 tests snapshot lifetime and paged
columns. M2 adds recovery for both writers on imported stores.

M3 now covers [incoming references](README.md#incoming-references),
[ordered string ranges](doc/adr/0016-transactional-indexes.md#ordering),
[text and vector search](README.md#search) and [hybrid queries](README.md#hybrid-queries).
Keep M2 recovery tests running as indexes change. Measure each new
lookup and its write cost once its results match a scan. Save full
comparisons for milestone reviews or reproducible regressions.

M4 compiles [grouped counts across blocks](README.md#grouped-counts-across-blocks),
chooses an access path for each incoming leaf and handles
[multivalued attributes](README.md#counting-multivalued-attributes).
The [analytics pilot](benchmarks/analytics/README.md) exercises filtered
sums, cross-column existence checks, packed triangle counts, grouped
spilling, ordered limits and generated paged minima.
The [composition experiment](benchmarks/analytics/composition.md)
checks how the same row source and aggregate handle several combinations
of joins, arithmetic and top-k. [Operator fusion](benchmarks/analytics/fusion.md)
reduces median execution time and allocation on all five cases.

M5 serves [immutable replicas](#m5-replicate-and-serve-snapshots) from
verified journal segments. M6 tests whether [independent stores](#m6-coordinate-independent-stores)
can sustain concurrent writes and replay without a growing queue.
M7 adds [column compaction and retained readers](#m7-replicate-during-column-compaction)
to the same schedule. M8 tests [replica replay on small maps](#m8-pause-replica-replay-under-map-pressure).
M9 measures [saving and reopening Datalog search indexes](#m9-persist-datalog-search-indexes).
M10 moves [vector graph construction outside the writer](#m10-rebuild-vector-graphs-outside-the-writer).
M11 adds [bounded vector maintenance](#m11-bounded-vector-maintenance).
M12 persists [incremental vector repairs](#m12-persist-incremental-vector-repairs).
M13 reduces [graph repair and replay work](#m13-reduce-graph-repair-and-replay-work).
M14 refreshes [replica vector graphs](#m14-incremental-replica-vector-refresh) from verified repairs.
M15 reduces [vector repair traversal cost](#m15-reduce-vector-repair-traversal-cost).
M16 bounds [general query intermediates](#m16-bound-general-query-intermediates).
M17 checks [query compilation with plans and generated cases](#m17-check-query-compilation-with-plans-and-generated-cases).
M18 compiles [typed relation projections](#m18-compile-typed-relation-projections).
M19 adds [late materialization](#m19-fuse-typed-projection-batches).
M20 improves [owned projection results](#m20-construct-owned-projection-results-efficiently).
M21 [bulk-builds owned projection sets](#m21-bulk-build-owned-projection-sets).
M22 compiles [negation over typed columns](#m22-compile-typed-negation-and-anti-joins).
M23 adds [disjunctions that filter rows](#m23-compile-disjunctions-as-row-filters).
M24 lets [branches supply values to later operators](#m24-compose-branches-with-joins-and-aggregates).
M25 [infers functional dependencies across branches](#m25-infer-functional-dependencies-across-branches).
M26 [prunes unused branch outputs](#m26-prune-unused-branch-outputs).
M27 [fuses exact distinct aggregation](#m27-fuse-exact-distinct-aggregation).
M28 [spills distinct bases as typed runs](#m28-spill-distinct-bases-as-typed-runs).
M29 [indexes transactional documents](#m29-index-transactional-documents).
M30 [saves document postings](#m30-save-document-postings).
M31 [reduces document index allocation](#m31-reduce-document-index-allocation).
M32 [unifies search and analytical execution](#m32-unified-search-and-analytical-execution).
M33 [bounds selective grouped counts](#m33-bounded-selective-grouped-counts).
M34 [selects dense search joins in bounded blocks](#m34-dense-search-selections).
M35 [tracks edits by attribute](#m35-attribute-level-column-changes).
M36 [projects search results from typed relations](#m36-typed-search-relations).
M37 [costs search paths at execution time](#m37-costed-search-access-and-measured-explain).
M38 [reuses ordering during bulk ingestion](#m38-bulk-ingestion).
M39 [splits large attributes into immutable segments](#m39-segmented-column-storage).
M40 [reduces the cost of crossing segment boundaries](#m40-segment-traversal).
M41 [prunes scans and limits repeated reads in large joins](#m41-scale-aware-query-planning-and-data-locality).
M42 [improves scans of data larger than RAM](#m42-scans-of-data-larger-than-ram).
M43 [sizes scan windows in bytes](#m43-adaptive-scan-planning).
M44 [compresses immutable columns](#m44-adaptive-column-compression).
M45 [divides a query among workers](#m45-parallel-query-execution).
M46 [checks mixed workloads during compaction](#m46-mixed-transactional-and-analytical-workloads).
M47 [authorizes reads within one tenant store](#m47-authorized-reads).
M48 [filters snapshots and live connections](#m48-filtered-databases).
M49 [shares the work of filtering a database](#m49-policy-construction-and-reuse).
M50 [checks compiler changes across revisions](#m50-check-compiler-changes-across-revisions).
M51 [tracks committed changes](#m51-track-committed-changes) so readers can catch up across transactions.
M52 [maintains positive query results](#m52-maintain-positive-query-results) as the supporting facts change.
M53 [tests a shared provenance compiler](#m53-test-a-shared-provenance-compiler) for answers, support counts and explanations.
M54 [shares the join graph and native operators](#m54-share-the-join-graph-and-native-operators) with the provenance compiler.
M55 [defers explanation planning](#m55-defer-explanation-planning) until a query needs to visit individual facts.
M56 [explains minima](#m56-explain-minima) when several matches tie or a transaction removes a winner.
M57 [maintains aggregates](#m57-maintain-aggregates) when a transaction changes the facts behind a result.
M58 [builds aggregate indexes in one pass](#m58-build-aggregate-indexes-in-one-pass) and measures how much work falls on the writer.
M59 [explains changes in a query result](#m59-explain-how-a-query-result-changed) using two available snapshots.
M60 [reuses unchanged proofs](#m60-reuse-unchanged-proofs-across-snapshots) when a reader asks for explanations repeatedly.
M61 [limits memory use during packed comparisons](#m61-limit-memory-use-during-packed-comparisons) and measures each stage of the read.
M62 [refreshes a subscribed query on demand](#m62-pull-based-subscriptions) across committed revisions.
M63 [updates nested pull results](#m63-incremental-pull-projections) when a related entity changes.
M64 [rebuilds subscription state in one pass](#m64-rebuild-subscription-state-in-one-pass) over the matches of each eligible branch.
M65 [uses indexed joins during rebuilds](#m65-indexed-joins-for-subscription-rebuilds) and collects the rows that enter or leave a result.
M66 [shares immutable subscription results](#m66-share-immutable-subscription-results) across readers of the same authorized snapshot.
M67 [delivers subscription changes](#m67-deliver-subscription-changes) to a listener as the store publishes new revisions.
M68 [shares policy projections](#m68-share-policy-projections-during-delivery) when several listeners need the same authorized snapshot.
M69 [updates a nested pull](#m69-reuse-unchanged-children-in-a-nested-pull) when a child of a single root changes.
M70 [updates a pull through a live filter](#m70-maintain-pulls-on-authorized-views) using only changes visible to the reader.
M71 [shares delivery workers](#m71-share-delivery-workers-across-listeners) across listeners on a local store.
M72 [updates ordered child lists](#m72-update-ordered-child-lists) when a few children enter or leave a nested pull.
M73 [maintains filtered reports](#m73-maintain-filtered-reports) from changes visible to each reader.
M74 [follows incoming references](#m74-follow-incoming-references) to find affected roots.
M75 [maintains aggregate subscriptions](#m75-maintain-aggregate-subscriptions) from distinct contributions.
M76 [bounds incremental work](#m76-bound-incremental-work) on dense edits and large products.
M77 [routes listener wakeups](#m77-route-listener-wakeups) using query and pull dependencies.
M78 [follows paged rows](#m78-follow-paged-rows) through filters, joins and pulls.
M79 [bounds shared state](#m79-bound-shared-state) and separates summaries from exact changes.

## M0 Measure contention

First separate the four connection metadata reads from the two snapshot
metadata reads in the prepared point path. Measure each optimization
independently, then together. Track allocator waits for both result APIs.
Test pooled KV readers against a forced map resize during a range scan.
Time queued writes through publication, separating journal sync from
native commit. Keep synchronous durability enabled.

Compare repeated Datalog YCSB C runs at 4, 8 and 14 workers using the
[matched vector API](benchmarks/ycsb/point-consumer.md#matched-vector-results).
Report callback runs separately. For KV C and E and write mixes A and B,
repeat the [steady-state workloads](benchmarks/ycsb/steady.md) at 2, 4 and 8
workers. Publish throughput, p50, p99, CPU time per operation and variation
between runs. Keep changes that improve the measured bottleneck without
breaking snapshot or handle lifetime tests.

[ADR-0013 · Experiments and controls](doc/adr/0013-measuring-contention.md) ·
[M0 measurements](benchmarks/ycsb/m0.md)

## M1 Make snapshots disk-backed

The opt-in disk row store now retains ordinary snapshots independently
of the connection. [Grouped reports](test/jank/datalog_batch.jank)
keep their own rows and AVE after eviction, compaction and close.
The [retention experiment](benchmarks/ycsb/revisions.md) compares
per-request changes with persisted versions and checks file release
while a prepared query remains live.

The [STATS-CEB experiment](benchmarks/stats-ceb/pages.md) combines
three sparse `postLinks` attributes, a dense score and pooled values.
It checks all 146 counts and the changed facts through compaction and
reopen. The [paged scan and join comparison](benchmarks/stats-ceb/paged-queries.md)
shows that the 255-commit replay recovered its query performance before
and after compaction. The [writer replay](benchmarks/stats-ceb/column-writes.md)
now spends less time committing edits than the contiguous writer. Private
pages are released when a read ends, but peak footprint is still higher.
Measure the cost of overlapping readers and how many private pages each
query actually visits. Test longer retention windows and repeated
compaction before choosing a default layout or scaling to IMDb.

[ADR-0014 · Snapshot lifetime and paged columns](doc/adr/0014-revision-bound-storage.md) ·
[Generation ownership and batch visibility](doc/snapshot-lifetime.md)

## M2 Make checkpoints recoverable

The [ordinary writer](test/jank/journal_columns.jank) can import, edit
and compact journaled columns. It supports new entities, tempids,
identity upserts and full transaction reports. The [bounded writer](test/jank/journal_writer.jank)
uses the same journal for imports, edits to existing entities and
compaction without building a full in-memory snapshot. The [crash tests](test/jank/recovery.py)
compare rows, AVE, column reads and revisions after reopening and after
restoring a fresh store from a checkpoint and a sealed journal export.
Rotation keeps the previous log. [Explicit retirement](test/jank/journal_archives.jank)
checks a disposable restore and continuity through the live commit.

The [first measurements](benchmarks/recovery/README.md) compare two ways
to package a compact DLMDB copy, force a write to outgrow a pinned map
and run Datalog YCSB A and B. The [follow-up](benchmarks/recovery/follow-up.md)
measures shared column files across two backups and traces writer waits.
The [data-file sync experiment](benchmarks/ycsb/sync.md) relates those
waits to DLMDB page writes and disk activity. The two longest calls in
the [follow-up trace](benchmarks/ycsb/io-stalls.md) overlapped slow syncs
in a separate process. Keep synchronous commits while developing M3.
Next, test sustained reader pressure, power loss and reordered writes.
Measure live external storage separately from backup reuse. Establish
how readers, old backups and replicas pin history before automatic
deletion. Extend the Write and TPC-C recovery fixtures into timed workloads.

[ADR-0015 · Recovery and durability](doc/adr/0015-checkpoints-and-recovery.md)

## M3 Maintain transactional indexes

The first index groups incoming references across attributes.
[Differential tests](test/jank/reverse_index.jank) compare it with row
scans on retained and current snapshots. [Group commit](test/jank/datalog_batch.jank)
and [recovery tests](test/jank/recovery.py) cover intermediate reports,
replay and restore. Measure lookup cost, write amplification and retained
memory on graphs with different numbers of incoming edges per target.

The [binary key tests](test/jank/binary_keys.jank) compare AVE scans with
Datalog's UTF-16 ordering and check the format upgrade. [Prepared ranges](test/jank/projection.jank)
and [retained disk snapshots](test/jank/disk_rows.jank) exercise limits,
updates and compaction.

[Text postings](test/jank/fulltext_index.jank) update by term and entity
block. [Vector search](test/jank/vector_index.jank) ranks exactly by
default and offers an immutable HNSW graph with an exact scan of recent
changes. [Snapshot tests](test/jank/search_snapshot.jank) compare both
indexes with scans. [Hybrid queries](test/jank/search_hybrid.jank)
intersect ranked hits and probe typed columns at the same revision.

Next, index document paths and typed values. Extend candidate joins to
incoming references. [M9](#m9-persist-datalog-search-indexes) measures
the cost of rebuilding search indexes on open and replacing a graph
during a write.

Compare exact results with a scan at the requested revision during
writes, index rebuilds and recovery. Check ordering and limits as well
as membership. Report approximate vector recall separately. Measure
query cost, write amplification and index size on graph and search workloads.

[ADR-0016 · Index visibility and search semantics](doc/adr/0016-transactional-indexes.md)

## M4 Compile more Datalog to jank

The first [grouped count path](src/javelin/query/group_count.jank) combines
weights for shared parents across blocks. [Differential tests](test/jank/group_count.jank)
cover multiplicity, prepared queries, revision changes and ranked search.
[Group keys](test/jank/grouped.jank) use decoded values across string pools.
The [regrouped STATS-CEB workload](benchmarks/stats-ceb/README.md#grouped-counts)
checks totals for all 146 joins.

[Access path tests](test/jank/group_access.jank) cover mixed probes and
scans, skewed references, sparse IDs and changes after preparation.
The [STATS-CEB comparison](benchmarks/stats-ceb/README.md#probes-and-scans-for-grouped-counts)
varies parent selectivity and child filters on bulk and transactional columns.

[Packed counts](src/javelin/query/many_count.jank) read offsets directly
for eligible per-entity counts. [Differential tests](test/jank/many_count.jank)
cover projection, `:with`, distinct counts and incoming multivalued references.
[Transaction tests](test/jank/many_transactions.jank) compare with a row
store through edits, compaction, reopen and checkpoint restore.

[Spill tests](test/jank/group_spill.jank) force multiple runs for groups
and distinct bindings. [Top-k tests](test/jank/top_k.jank) check heap
size and duplicate elimination. [Reference cycles](test/jank/cyclic.jank)
intersect neighbors in one revision. [Generated minima](test/jank/paged_minimum.jank)
scan overlapping page intervals across gaps larger than 32 bits.

[TPC-H Q6](test/jank/filtered_sum.jank) compiles arithmetic over filtered
rows. [Q4](test/jank/group_exists.jank) compares two date columns and
counts each qualifying order once. [Triangle counts](test/jank/triangle.jank)
can intersect packed references and emit a single weight per root.

The [composed planner](src/javelin/query/pipeline.jank) binds scalar
inputs and connects directed reference trees to grouped arithmetic.
[Regression tests](test/jank/pipeline.jank) compare with the evaluator
before and after writes and compaction. The
[frozen workload](benchmarks/analytics/composition.edn) adds multiple
aggregates, a three-way join, and two- and three-hop graph traversals.

The [batch path](src/javelin/query/fusion.jank) reads up to 4,096 rows
at a time and fuses arithmetic with accumulator updates. In the
[comparison with Datalevin](benchmarks/analytics/fusion.md), the median
five-query pass took 48 ms against Datalevin’s 224 ms. Two long garbage
collections put Javelin behind in cumulative query time.

The [80-pass comparison](benchmarks/analytics/heap.md) traced most of
the stalls to an untimed fact count that allocated 2.39 GB. Counting
postings, sharing immutable sets and ranking groups before boxing brought
total query time to 3.66 s against Datalevin’s 16.04 s. A scoped column
view took 2.36 s on the same queries.

Next, measure the cost of acquiring a typed view for each query. Compare
reuse within a revision against a fresh view after writes and compaction.
Keep ordinary snapshots readable after close. Track native buffers and
retained indexes separately, then vary batch size independently of storage
layout. Reserve new queries for a comparison with the engine frozen and
the same operators disabled in the control.

Check results against the general evaluator or independent reference
answers. Track compilation time, reuse, execution time and peak footprint
separately. Keep JOB and STATS-CEB as regressions while adding TPC-H,
DSB and LDBC SNB cases. Expand rule and graph coverage as operators land.

[ADR-0017 · Compiled operators and fallback](doc/adr/0017-compiled-operators.md)

## M5 Replicate and serve snapshots

The [local replica](examples/jank/README.md#local-read-replicas) follows a
journaled Datalog primary in caller-driven batches. Bootstrap verifies a
copy or a sequence of blocks before publishing a read-only store. Readers
can require a minimum revision. The [integration test](test/jank/replica.jank)
compares results across writes and keeps a prior snapshot pinned during
replay. [Process-exit tests](test/jank/recovery.py) interrupt bootstrap,
transfer and application of grouped writes and column compaction.

In a [512-write burst](benchmarks/replication/README.md), incremental
refresh and per-commit locking reduced p99 replica lag from 2.31 s to
177 ms and primary write p99 from 7.72 ms to 0.79 ms. Explicit local
journal trimming every 128 writes cut peak retained bytes by 75%.
The same tests show a tradeoff between time spent waiting for the
primary and time spent waiting for the replica.

Each reader now [resumes at a verified journal position](test/jank/replica_cursor.jank).
Rotation and reopen invalidate old offsets. In the [sustained benchmark](benchmarks/replication/sustained.md),
each 32-commit sync read 32 primary commits. At 1,024 scheduled writes/s
for 12 seconds, median backlog growth fell from 521 commits/s to zero.
One trial still stalled, and the longer runs exposed queues on both sides.

Track each consumer's required history before automating retirement
on the primary. Budget retired data across sessions, limit cursor lifetimes and
test slow clients and reconnects during compaction. Keep the service on
loopback while designing authenticated, encrypted transport and bounded
streaming results. Compare remote YCSB latency with the embedded baseline.
Automatic failover needs a separate design for write ownership.

[ADR-0018 · Replication and remote access](doc/adr/0018-replicas-and-transport.md)

## M6 Coordinate independent stores

The [native environment](src/javelin/lmdb.jank) owns its writer and
lifecycle lock. All connections to that environment share it. A replica
can [apply a sealed transfer](test/jank/store_isolation.jank) while a
primary write is still open. Live export still has to capture a committed
boundary on the primary.

After syncing a verified suffix, the [replica](src/javelin/wal.jank)
commits groups of up to 16 entries or 8 MiB to DLMDB. One larger entry
runs alone. Readers see a single publication for the entire transfer.
[Crash tests](test/jank/recovery.py) check the native marker before
reopening and verify the recovered snapshot after each interruption.

In [three one-minute trials](benchmarks/replication/coordination.md)
at 1,024 scheduled writes/s, replica backlog peaked at 56, 49 and 80
commits. Median p99 lag fell from 16.52 s to 191 ms. The primary still
queued up to 5,075 writes with a replica and 5,026 on its own.

In a separate [timing run](benchmarks/replication/coordination.md#where-the-time-went),
the standalone writer spent 76% of its service time in native commit.
One commit took 3.51 s. [Follow-up traces](benchmarks/replication/native/README.md)
placed 77–79% of primary native commit time in data-file sync. In two
[control runs](benchmarks/replication/native/control.md) an independent
file stalled during a DLMDB flush. The multi-second pause remains
unexplained.

[ADR-0019 · Coordinate independent stores](doc/adr/0019-independent-stores.md)

## M7 Replicate during column compaction

In the [first mixed workload](benchmarks/replication/mixed.md), M6
fell over 6,200 acknowledged writes behind in 12 seconds. Updating
only the rows and indexes affected between compactions let M7 finish
six one-minute runs within one batch at 1,024 scheduled writes/s.
Each compaction still triggered a rebuild.

The [replica](src/javelin/store.jank) now tracks changed entities
across recognized compactions. A compaction alone advances the revision
without changing any rows. The [regression test](test/jank/replica_columns.jank)
holds the old column pages and ordinary snapshot while the replica
applies edits on both sides of a compaction.

In [two more one-minute runs](benchmarks/replication/refresh.md) on
8,192 rows, all 3,840 syncs refreshed incrementally. The five-query
reader check took 24.9–26.5 ms at p99. The backlog peaked at 75
acknowledged writes. A sum on the current snapshot still accounted for
83–84% of reader time, excluding the pause between checks.

In the [page retention experiment](benchmarks/replication/retention.md),
one native view spanned 61,440 writes and 60 compactions. It blocked
reuse of 390.4 MiB. An ordinary snapshot at the same revision blocked
no native pages. The first commit after release reused six of the
previously blocked pages. The next 61,440 writes fit in the existing file.

[ADR-0020 · Refresh replicas across column compactions](doc/adr/0020-replica-columns.md)

## M8 Pause replica replay under map pressure

**M8 complete. Keep the check opt-in.** `d/storage-stats` reports the
oldest local column reader and the unused tail of the map. A caller can
set `:min-map-headroom-bytes` to pause before journal append while
readers prevent resizing. The default stays at zero.

In the [small-map experiment](benchmarks/replication/pressure.md), two
column reads overlapped on 8, 16 and 32 MiB replicas. When the unused
tail first fell below 25%, the unguarded replicas had 11, 23 and 39
successful transfers left. After the oldest reader finished, the newer
one still prevented resizing. Once both finished, all three guarded
replicas caught up on their original connections.

The [follow-up trial](benchmarks/replication/pressure.md#when-the-check-pauses-too-early)
replaced a long read with short ones. The same 25% threshold refused
530 transfers. All 530 fit under the same readers when retried with
the check disabled. DLMDB reused pages below the high-water mark.

The check can also [miss a failure](benchmarks/replication/pressure.md#when-the-check-misses-a-failure).
A single compaction can consume more than the remaining tail, and a
reader can start after admission. The [crash tests](benchmarks/recovery/README.md#what-survived-a-restart)
verified that live and sealed transfers recover from the last native
commit without publishing a partial result or duplicating journal entries.

[ADR-0021 · Pause replica replay under map pressure](doc/adr/0021-replica-map-pressure.md)

## M9 Persist Datalog search indexes

**M9 complete. Keep saves opt-in.** A local writer can
[save its current text postings and vector graphs](examples/jank/README.md#saving-search-indexes)
without changing the Datalog revision. Later transactions mark changed
entities. On open, Javelin checks the saved bases and applies each marked
entity's final value from the recovered rows. A damaged base causes that
attribute to rebuild. The default still rebuilds both indexes on open.

[Lifecycle tests](test/jank/search_persistence.jank) cover retained readers,
aborted saves, edits, deletes, graph replacement, typed column compaction
and replica refresh. Two [crash tests](benchmarks/recovery/README.md#what-survived-a-restart)
interrupt a save and a later edit between journal sync and DLMDB commit.

In the [four-round comparison](benchmarks/search/README.md), median
open time for 1,024 vectors fell from 1.61 s to 16.5 ms. With
4,096 documents, saved text opened in 413 ms. Original Datalevin
opened that store in 116 ms. Saving increased Javelin's on-disk
size by 51–77% across the three fixtures.

[ADR-0022 · Persist Datalog search indexes](doc/adr/0022-persistent-search-indexes.md)

## M10 Rebuild vector graphs outside the writer

**M10 complete. Keep scheduling explicit.** With
[deferred rebuilds](examples/jank/README.md#rebuilding-vector-graphs),
the writer commits vector changes before graph construction. A separate call builds
and encodes a graph from an immutable snapshot. Publication checks the
graph and saved base identities, then carries forward intervening edits.
The [race tests](test/jank/vector_rebuild.jank) cover deletion, reversion,
a second builder, row compaction and close.

In [four rounds](benchmarks/search/rebuild.md), the median slowest
competing write fell from 1,481.50 ms to 2.60 ms. The graph still
took about 1.5 seconds to maintain. The two commits added 15.3% more
journal bytes than synchronous replacement. M11 measures sustained
vector writes and bounded maintenance.

[ADR-0023 · Rebuild vector graphs outside the writer](doc/adr/0023-vector-rebuilds.md)

## M11 Bounded vector maintenance

Opt into a cap on distinct pending vector edits. Callers schedule
maintenance explicitly and retry writes rejected by the cap. Small
insertion and replacement windows use incremental HNSW repair. Deletions
and larger windows fall back to a full rebuild. Publication rebases
intervening edits and rejects a replacement that would exceed the cap.

[Incremental graph tests](test/jank/vector_incremental.jank) check
topology, exact results, serialization and held-out recall.
[Bounded integration tests](test/jank/vector_bounded.jank) check
coalescing, overflow, recovery and replication.

In the [sustained experiment](benchmarks/search/sustained-vector.md), both
64/s trials accepted all 640 writes with peaks of 36 and 39 pending IDs.
At 128/s the trials refused 11 and 51 writes. At 512/s only 1,226–1,295 of
5,120 offered writes were accepted. Bounded admission trades acceptance
under pressure for a bounded exact overlay. Both quiescent recall@10
checkpoints scored 1.00 in all eight M11 trials across 16 probes each.
These checkpoints do not measure recall during active updates.

[ADR-0024 · Bounded vector maintenance](doc/adr/0024-bounded-vector-maintenance.md)

## M12 Persist incremental vector repairs

Persist changed HNSW nodes and their rewired neighbors as repair records
under a saved base. Restore the exact topology before applying later
logical edits. Full rebuilds and bounded-chain checkpoints retain the
full-generation path.

[Codec tests](test/jank/vector_patch.jank) exercise existing deltas,
neighbor-only changes, reversions and invalid records.
[ADR-0025 · Persist incremental vector graph repairs](doc/adr/0025-incremental-vector-persistence.md)

In the [fixed-edit experiment](benchmarks/search/vector-persistence.md),
40 repairs reduced combined edit and publication WAL growth by 65%.
Median preparation rose from 63.05 to 81.53 ms, while publication
remained about 0.72 ms. Reopening after 32 patches took 60.18 ms versus
16.76 ms for a full base. The mixed run also showed lower acceptance
and higher ANN latency at 512 offered writes/s. The savings favor
write volume at the expense of preparation and reopen time.

## M13 Reduce graph repair and replay work

Graph maintenance reuses layer-search distances and traverses normalized
immutable vectors in a native distance loop. Patch replay validates each
record and materializes the final links for each changed node.
Degree, search width, float32 results and persisted topology retain their
existing contracts.

[Distance and graph tests](test/jank/vector_incremental.jank) cover ties,
multi-leaf vectors and restored results. The
[replay experiment](benchmarks/search/vector-replay.md) measures the
remaining preparation and reopen costs.
[ADR-0025 · Reduce graph repair and replay work](doc/adr/0025-incremental-vector-persistence.md#m13--reduce-repair-and-replay-work)

In the [matched experiment](benchmarks/search/vector-replay.md), median
preparation fell from 77.64 to 26.73 ms at 32 cycles and 32-patch reopen
from 61.38 to 41.25 ms. Seven-patch reopen fell from 28.45 to 20.50 ms.
At 512 offered writes/s, M13 accepted 1,960–2,048 by the deadline versus
763–792 on M12. The matched M11 comparison retained lower ANN p99.

## M14 Incremental replica vector refresh

Apply verified unseen graph repairs to the follower's matching immutable
generation, then restore its final exact delta from the current rows.
Physical publications can share a logical revision. Missing proof and
full-generation rollover retain the full-refresh fallback.

[Replica regression tests](test/jank/vector_patches.jank) cover rebased
markers, mixed edits and multiple graph heads.
[ADR-0026 · Refresh replica vector graphs incrementally](doc/adr/0026-replica-vector-refresh.md)
describes the checks and limitations.

In the [scored experiment](benchmarks/search/vector-replication.md),
all 350 patch-only batches refreshed incrementally and six rollover
batches used full refresh. At 32 offered writes/s both versions accepted
every write, with write-to-serve p99 falling from 268–290 ms to
11–16 ms. At 128/s M14 accepted 1,716–1,768 of 2,560 offered writes.

## M15 Reduce vector repair traversal cost

Use a private, stack-scoped native workspace for the layer search heaps
and visited IDs. The graph and published snapshots remain immutable.
Search widths, link selection and the stored format stay unchanged.
The workspace reserves at most 64 entries initially and grows as needed.

[Focused tests](test/jank/vector_incremental.jank) compare layer results
with an independent reference, including ties and sparse IDs.
[ADR-0027 · Use a private workspace for graph search](doc/adr/0027-vector-search-workspace.md)
and the [maintenance experiment](benchmarks/search/vector-maintenance.md)
describe the tradeoffs.

M15 admitted all 64/s writes in both trials at both graph sizes.
At 128/s it admitted 2,521–2,560 of 2,560 writes with 1,024 vectors,
and 2,481–2,558 with 4,096. One larger trial ended 47 served commits
behind after a full rollover and drained in 12.42 ms.

## M16 Bound general query intermediates

[ADR-0028](doc/adr/0028-bounded-general-joins.md) adds an automatic
bounded path for eligible general joins and projected ordering. Hash blocks
are bounded by estimated bytes, and private spools allow skewed and
multiway joins to stream. Existing typed and selective plans retain
priority. Unsupported forms keep the general evaluator. Returned results
still occupy memory. The [bounded-query experiment](benchmarks/bounded/README.md)
records the measured tradeoffs. On the skewed join, peak footprint fell
57% and elapsed time fell 7% against M15. The 100,000-row sort reduced
footprint by 42% and took 3.7 times as long.

The [optimized follow-up](benchmarks/bounded/optimization.md) combines
full-column ordered distinct into one sort stage, with bounded merge passes.
At 100,000 rows it took 1.442 s and 193.2 MiB versus M15's 1.576 s and
354.7 MiB. Original Datalevin took 0.102 s and 773.9 MiB. Duplicate-heavy
inputs still lag M15. All 144 passes verified output and cleanup.

## M17 Check query compilation with plans and generated cases

[ADR-0029](doc/adr/0029-compiler-properties.md) adds 15 normalized
[plan fixtures](test/reference/compiler-plans/README.md) with actual
execution checks and deterministic property checks against an independent
map-and-set model. Generated
schemas, query shapes and transactions exercise direct, prepared,
bounded and retained-snapshot execution. Typed imports and compaction
are checked on disk. Failures can be minimized and saved as replayable
EDN without changing normal query APIs. All 106 seeds across the default
and extended ranges passed, including observed ordered-distinct and
JIT execution. The plan fixtures verify physical execution as well as
the reported plans.

## M18 Compile typed relation projections

[ADR-0030](doc/adr/0030-compiled-relation-projections.md) extends the typed
row source to ordinary relation projections. Reusable precompiled slot readers support
joins, filters and prepared inputs. Existing selective and aggregate plans
retain priority. Distinctness, `:with` and ordered windows use the existing
bounded operators where needed. Ambiguous pagination and unsupported
shapes retain the general evaluator. See the [projection experiment](benchmarks/relations/README.md)
for measured results and tradeoffs. Warm direct projection improved from
479.1 to 143.9 ms and the filtered join from 205.3 to 35.5 ms against M17.
Datalevin remained faster on these warm cases.

## M19 Fuse typed projection batches

[ADR-0031](doc/adr/0031-late-materialized-projections.md) adds streaming
owned results, bounded distinct tables and bounded top-k selection over
typed batches. Strings are copied only for emitted results. Unsupported
shapes and budget exhaustion retry through M18. The
[late-materialization experiment](benchmarks/relations/late-materialization.md)
records measured results and remaining costs.

## M20 Construct owned projection results efficiently

[ADR-0032](doc/adr/0032-owned-projection-results.md) constructs narrow
immutable tuples directly and grows the active hash buckets as needed
inside one budgeted allocation. Dense entries retain insertion order
through rehashing. Wide results retain the general reader. The
[result-materialization experiment](benchmarks/relations/result-materialization.md)
records the measured tradeoffs. At one million readings, warm large-output
queries improved 1.24–1.41×, below the 2–4× target. Managed allocation
fell 44–50% across those queries. The roughly 12 MiB duplicate-query
footprint penalty disappeared.

## M21 Bulk-build owned projection sets

[ADR-0033](doc/adr/0033-bulk-projection-sets.md) stages unique unordered
projection tuples with canonical hashes and builds ordinary persistent
sets bottom-up. Small streams and exhausted staging budgets retain the
M20 insertion path. The adapter depends on the installed Jank/Immer
node layout. The [bulk-projection experiment](benchmarks/relations/bulk-projection.md)
records performance and limitations. At one million readings, warm
projection improved 3.07× with 37.2% less managed allocation. Filtered
join improved 1.44× and the held-out chain 1.90×.

## M22 Compile typed negation and anti-joins

[ADR-0034](doc/adr/0034-typed-negation.md) compiles connected negated
fact patterns into pinned existence probes. Fused batches and the typed
row source reject rows with a matching witness, including multivalued
attributes and correlated reference chains. Unsupported forms retain
the general evaluator. The [negation study](benchmarks/relations/negation.md)
measured a 629.17 to 1.75 ms warm improvement for missing-attribute
negation at 32,768 readings. At one million readings the eligible
queries took 42.8–127.9 ms warm, compared with 41.0–59.5 seconds on M21.
In M22, putting an `or` inside `not` still sent the whole query to the
general evaluator.

## M23 Compile disjunctions as row filters

[ADR-0035](doc/adr/0035-logical-filters.md) extends the typed row source
to evaluate `or` and `or-join` when the outer query already supplies the
bindings the branches expose. A row passes once even if several branches
match. Inside `not`, the first match rejects the row. In M23, branches
that produced new outer bindings still used the general evaluator.

In the [disjunction benchmark](benchmarks/relations/disjunction.md),
the nested exclusion returned 26,756 rows from 32,768 readings. Its warm
median fell from 1,497 ms on M22 to 4.54 ms on M23. Original Datalevin
took 21.54 ms on the same query. At one million readings, the three
queries took 103–130 ms on M23 in a single warm run each. The two that
returned over 800,000 rows used more memory than Datalevin.

## M24 Compose branches with joins and aggregates

[ADR-0036](doc/adr/0036-composable-branches.md) extends a typed row with
values produced by `or` and `or-join`. A branch can supply a person ID
to a later join or a number to an aggregate. Several branches can
produce the same values. Javelin removes those duplicates for each
input row, then applies the query's usual projection and `:with` rules.

The [composition study](benchmarks/relations/composition.md) reserved
one query until the compiler was frozen. It combines two branch outputs,
two joins, a negation and grouped sums and counts. At 32,768 readings
its warm median fell from 5,850 ms on M23 to 4.00 ms on M24. Original
Datalevin took 51.55 ms. After a separate check exposed a bug in the
aggregate sorter, the corrected build repeated the query in 3.89 ms.

Removing three redundant `:with` variables gave the same result on this
data but took 143.86 ms in one warm call. Both branches looked up the
same single-valued owner attribute. M24 still checked for duplicates
before aggregating.

The gains apply to the newly compiled queries. In the longer
[control runs](benchmarks/relations/composition.md#controls), the two
existing negation queries took 1.5–3.5% longer than on M23.

## M25 Infer functional dependencies across branches

[ADR-0037](doc/adr/0037-branch-dependencies.md) explains when a branch
output can be left out of the key that identifies a row. If every arm
reads the same single-valued owner attribute from the same reading,
the reading ID determines the owner. A query that keeps the reading ID
can omit the owner from `:with` and still feed the fused aggregate.

In the [dependency study](benchmarks/relations/dependencies.md), the
query without `:with` took 134.65 ms on M24, 3.85 ms on M25 and
50.19 ms on original Datalevin at 32,768 readings. A held-out query
that passed values through two successive disjunctions fell from
43.12 ms to 3.20 ms. These are warm medians.

In a final comparison with 100 warm calls per query, M25 took
3.14 ms without `:with` and 3.13 ms with it. An existing owner lookup
ran slower on M25 in the first two comparisons and faster in the
last, so its performance change remains uncertain.

When two branches produced different values that the query ignored,
M25 sent both to the aggregate for duplicate removal. At one million
readings that query took 12.64 seconds on M25 and 373 ms on Datalevin
in one warm call each.

## M26 Prune unused branch outputs

[ADR-0038](doc/adr/0038-branch-liveness.md) describes how the compiler
decides which values need to leave a branch. To count films with a
writer or director, the first matching credit is enough. Add
`:with ?person` and each distinct person must contribute to the count
for that film. A later join on `?person` also needs the binding, even
when the result omits it.

In the [liveness study](benchmarks/relations/liveness.md), the query
that discarded the branch value took 2.59 ms on M26, down from
113.66 ms on M25 at 32,768 readings. Original Datalevin took 31.88 ms.
Two queries held back until the compiler was frozen improved from
219.81 to 3.20 ms and from 106.28 to 3.17 ms. These are warm medians.

At one million readings the original query took 12.99 seconds on a
fresh run of M25, 38.45 ms on M26 and 391 ms on Datalevin. Different
readings can still share the same tag and rank. Counting each such
pair once required duplicate removal across input rows and took
787 ms on M26 and 614 ms on Datalevin. Each million-reading result
comes from one warm call.

## M27 Fuse exact distinct aggregation

Queries that drop a source identity can still count, sum or average each
distinct combination of group fields, aggregate inputs and `:with`
fields. The typed reducer remembers these combinations across batches
and updates each group once per combination. It keeps the cheaper reducer
when uniqueness is proven.

The two tables share the spill budget. Capacity and arithmetic guards
discard the private partial result and retry the existing exact path.

At one million readings, shared-ranks fell from 930.24 ms on M26 to
59.60 ms on M27, compared with 694.03 ms on original Datalevin.
Region-ranks fell from 3,020.57 ms to 106.41 ms, compared with
356.72 ms on Datalevin. These direct-query medians use four warm calls
per engine over two fresh processes each.

The wider `:with ?owner` stress workload had 923,076 distinct keys at
one million readings, exceeding capacity. M27 fell back to the exact
spill path and took 80.85 s versus 0.98 s on Datalevin. This result uses
one warm call per engine and does not isolate retry overhead.

See the [decision record](doc/adr/0039-distinct-aggregation.md) and
[measurement report](benchmarks/relations/distinct-aggregation.md).

## M28 Spill distinct bases as typed runs

When the in-memory basis or group table fills, restart the typed query
against the pinned snapshot. Sort and deduplicate the full logical basis in bounded
runs, merge them with bounded fan-in and stream group-first tuples into
the arithmetic reducer. The existing exact path remains available for
unsupported bounds and arithmetic.

At one million readings, owner-witnesses took 895.87 ms on M28 and
1,511.89 ms on original Datalevin. These direct-query medians use four warm
calls across two processes per engine. Maximum warm physical footprint was
63.5 MiB and 1,455.5 MiB respectively. The archived M27 sample took 80.85 s
and reached 320.8 MiB in one warm call. The cross-run holdout retained
250,496 distinct tuples from one million input rows.

See [ADR-0040](doc/adr/0040-typed-spill.md) and the
[typed spilling study](benchmarks/relations/typed-spilling.md).

## M29 Index transactional documents

Publish typed document postings with each immutable snapshot. Update only
affected entities and share unchanged postings. Use bounded numeric trees for
ranges and verify candidates for explicit positions, wildcards and conjunctions
that can span array elements. ID-only queries can skip document fetches when
membership is exact.

Rebuild derived document indexes from rows on reopen. Durable document index
files remain a separate milestone. Full-text and vector index formats are unchanged.

At 10,000 documents, nested equality took 0.921 ms on M29, 32.346 ms on
M28 and 0.748 ms on Datalevin. Same-event conjunction took 1.437 ms,
58.038 ms and 2.817 ms respectively. M29 beat M28 on all six shapes and
Datalevin on one of six at 10,000 documents and five of six at 1,000.
The index increased 10,000-document load time from 461 ms to 1,693 ms
and reopen time from 782 ms to 2,039 ms.

See [ADR-0041](doc/adr/0041-transactional-documents.md) and the
[document indexing study](benchmarks/idoc/README.md).

## M30 Save document postings

Save typed document postings with the search generation and restore them
without scanning source documents. Replay dirty entities after the saved
revision. Use structural paths for exact single-leaf wildcard ID queries.
Explicit positions and correlated conjunctions retain verification.

At 10,000 documents, saved M30 reopened in 916 ms versus 1,804 ms on
M29 and 2,150 ms on unsaved M30. Saving took 901 ms and wrote 964 KB.
Recursive wildcard queries took about 3.3 ms on both M30 arms before
saving, versus 58.7 ms on M29 and 1.0 ms on Datalevin. Load time rose
from 1,444 to 1,791 ms, and array matching was 31% slower than M29.
Patches and replacements cost 15% and 11% more.

See [ADR-0042](doc/adr/0042-durable-document-postings.md) and the
[M30 document study](benchmarks/idoc/M30.md).

## M31 Reduce document index allocation

Build structural paths directly while walking documents. Preserve unchanged
reverse terms and update the path directory only when structural paths enter
or leave the index. Project ID-only search bindings without constructing
unused result tuples. Keep the existing document matching and snapshot contract.
Traverse numeric postings in order during saving, reuse the ID sorting buffer,
and publish decoded construction data only after making it persistent.

At 10,000 documents, the saved-arm load median fell from 1,782 to 1,458 ms
and array matching from 4.98 to 3.15 ms. Saving fell from 851 to 27 ms for
964 KB, with sampled save footprint falling from 1,046 to 771 MiB.
Saved reopen fell from 912 to 758 ms. Patch and replacement medians fell
from 0.427 to 0.385 ms and 0.589 to 0.512 ms. These results use two trials
per configuration. Datalevin remained faster for load, array matching and
reopen. Correlated conjunction timings changed little.

See [ADR-0043](doc/adr/0043-document-index-allocation.md) and the
[M31 document study](benchmarks/idoc/M31.md).

## M32 Unified search and analytical execution

Use document, text and vector search results to qualify typed joins and
grouped counts. Follow incoming scalar references through current postings
and preserve the count basis for each group. Rank each search independently
before applying document membership and column predicates. Keep general
evaluation available for unsupported shapes and stale indexes.

At 5,000 films, broad document grouping fell from 196.835 to 87.918 ms.
Three-search grouping fell from 275.667 to 27.386 ms for one film and two
credits. Text/document and vector/document grouping regressed from 2.080 to
22.992 ms and 5.972 to 31.388 ms respectively. Sampled sealed process
footprint rose from 208.1 to 256.9 MiB. Column preparation before sparse
probes is a possible contributor. The study did not time individual stages.

See [ADR-0044](doc/adr/0044-unified-search-and-analytics.md) and the
[M32 study](benchmarks/analytics/M32.md).

## M33 Bounded selective grouped counts

Reduce small search-selected groups through snapshot-scoped point reads and
exact incoming postings before preparing a full column overlay. Reuse the
grouped count-basis proof and equality narrowing. Bound root and child work
and retain the block path for broad or unsupported queries.

The clean-column crossover favored point reads through 512 roots in the
tested count-only and filtered cases. Filtered probes lost their advantage
at 768 roots. The mixed replacement workload also favored the selective
path by avoiding full replacement inspection and patch derivation.

At 5,000 films, text/document grouping fell from 21.422 to 1.491 ms and
filtered vector/document grouping from 28.954 to 4.766 ms. Ranked grouping
fell from 21.273 to 1.529 ms, and three-search grouping from 25.991 to
4.344 ms. Broad document grouping retained the block path and measured
86.445 and 78.671 ms. At 1,000 films it measured 8.399 and 8.523 ms.

See [ADR-0045](doc/adr/0045-bounded-grouped-point-probes.md) and the
[M33 study](benchmarks/analytics/M33.md).

## M34 Dense search selections

Select dense search results in bounded masks, push supported root predicates
into typed scans and defer bindings and group keys until qualification.
Fuse eligible incoming grouped counts using bounded per-root counters.
Retain sparse point probes, including low-coverage dirty views without
current fixed-width deltas. Preserve independent search ranking and ordinary
evaluation for unsupported shapes.

At 5,000 films, the scored broad forward join fell from 136.341 to
51.718 ms and broad grouping from 84.888 to 31.371 ms. Datalevin measured
8.780 and 9.538 ms respectively. Sealed process peak fell from 256.704 to
206.290 MiB, compared with 862.330 MiB for Datalevin. Broad document search
alone was slightly slower at 18.286 ms versus 17.419 ms on M33.

See [ADR-0046](doc/adr/0046-dense-search-selections.md) and the
[M34 study](benchmarks/analytics/M34.md).

## M35 Attribute-level column changes

Track the fields touched by a transaction. A search-only update can
leave every field of a typed join unchanged. For the fields that do
change, apply fixed-width edits or compare just the affected entities.
Keep compact references at four bytes when their new values fit and
widen them when necessary. Full snapshots retain the replacement scan
whenever a field lacks coverage.

At 5,000 films, the matched M34 and M35 runs put the broad forward
join at 56.276 and 25.232 ms, and grouped counts at 36.611 and
14.748 ms. Loading rose from 15.24 to 16.61 seconds. Returning the
broad document IDs alone still took 19.289 ms.

See [ADR-0047](doc/adr/0047-attribute-coverage.md) and the
[M35 study](benchmarks/analytics/M35.md).

## M36 Typed search relations

Feed search-selected IDs directly into projection or use them to gather
single-valued attributes from the same revision. The producer identifies
which variables uniquely determine a row. That lets the consumer omit
redundant work while preserving Datalog distinctness, `:with`, ordering
and limits. Ranked sources finish their own windows before filtering.

On 5,000 films, returning 4,616 document matches took 1.613 ms,
down from 19.294 ms on M35. The forward join fell from 24.507 to
3.468 ms. Broad grouping still took 14.930 ms. Selecting between
points and typed reads after a transaction remains important.

See [ADR-0048](doc/adr/0048-search-relations.md) and the
[M36 study](benchmarks/analytics/M36.md).

## M37 Costed search access and measured explain

Choose how to read a set of search matches once their IDs are known.
A forward join can probe a few entities, gather typed values by ID or
filter a dense interval. For an incoming join, count directly from
the index when possible and account for the cost of reading children
when a predicate needs their values. Check snapshot eligibility and
memory limits independently of the cost estimate.

Use `d/explain {:run? true}` on a local query to see the completed
route, elapsed time, result and available operator measurements.
The default explanation still describes the plan without running it.

On 5,000 films, the selective forward join took 0.984 ms, down from
1.645 ms in M36. After the mixed transaction it fell from 7.693 to
1.123 ms. A second run confirmed the improvement and a smaller
regression in ranked grouping. Broad grouping still consumed 48% of
the total time for one call to each of the 14 non-vector queries.

See [ADR-0049](doc/adr/0049-costed-search-access.md), the
[M37 study](benchmarks/analytics/M37.md) and the
[M34–M37 benchmark report](benchmarks/analytics/M34-M37.md).

## M38 Bulk ingestion

Export an eligible snapshot in entity, attribute and value order.
Sort entity IDs and rank the schema's attributes once. Only
multivalued fields need a value sort. During search ingestion,
extend an HNSW graph if its existing nodes form the exact prefix
of a fresh build. Use the same token boundaries for the bounded
ASCII scanner and the Unicode analyzer.

At 5,000 films, median load time fell from 12.82 s to 2.96 s and
peak footprint during loading fell from 233 MiB to 203 MiB.
Datalevin took 0.84 s and peaked at 799 MiB. Graph construction
still accounted for 44% of a separate instrumented load. Across
the 14 document and text queries, the sum of the warmed medians
fell from 28.76 ms to 27.56 ms.

See [ADR-0050](doc/adr/0050-bulk-ingestion.md) and the
[M38 study](benchmarks/analytics/M38.md).

## M39 Segmented column storage

Split large typed columns into immutable ranges with local value
pools. Keep each physical file within DLMDB's single-value limit.
Publish the ranges together and let compiled queries visit them
through the same snapshot and Datalog API.

The synthetic store grew from 1.1 billion to 2,167,649,107 facts in
five group imports. The final file occupied 20.75 GiB. Both revisions
reopened with exact counts. The benchmark used prebuilt columns and
checked the stored bytes separately from query timing.

On JOB, all 113 answers matched the archive. The first four passes
included several long pauses. Across those passes and two confirmation
passes, the median suite took 4.01 s on M38, 3.98 s on M39 with the
original layout and 4.26 s on M39 with segmented columns. The six
queries traced separately kept the same plans and candidate counts.
Query 31c made 29 requests for column ranges that returned 410
physical slices. The original layout allowed direct access.

See [ADR-0051](doc/adr/0051-segmented-columns.md) and the
[M39 study](benchmarks/JOB-bench/results/M39/README.md).

## M40 Segment traversal

Scans and joins now walk the snapshot's interval vector by index.
Reference joins reuse the same candidate masks across segments.
Tests cover gaps, edits, clipped intervals and mixed reference widths.

On a fixed IMDb file, the median for all 113 queries fell from
4.123 s to 3.862 s on segmented columns. The original layout went
from 3.899 s to 3.923 s. Segmentation cost 5.7% in M39 and saved
1.6% in M40 in this comparison. A separate schedule that switched
files saw longer pauses on the original layout. All 4,520 answers
across both schedules matched the archive, including warm-ups.

See [ADR-0052](doc/adr/0052-segment-traversal.md) and the
[M40 comparison](benchmarks/JOB-bench/results/M40/README.md).

## M41 Scale-aware query planning and data locality

Save bounds on integers, references and string prefixes when installing
a column group. Skip a segment when its bounds rule out a match. For a
single reference between two large inputs, eligible counts and minima
can filter the targets once and reuse that selection across all source
windows. The planner keeps the previous windowed join if it estimates
that the new plan would need more than 256 MiB of working memory.

On a synthetic store with 152 million entities on each side, the
median time for a broad count fell from 6.86 s to 239 ms with
clustered references and from 7.94 s to 546 ms with shuffled
references. Each median covers two runs per build. A more selective
filter took 29 ms with clustered references and 531 ms with shuffled
references on M41. Shuffling spreads the matches across the store
and limits how much the segment bounds can rule out.

Two single-table scans had to read almost every value across 32
columns. Each process read about 36.3 GiB from disk. M41 took 1.3%
longer on the source and 3.0% longer on the target, with one run per
build and opposite run orders. Computing the bounds also added a
pass at import. In separate tests the median time to install a group
rose from 99 to 174 ms for 32 million numeric facts and from 31 to
53 ms for four million labels.

The 113 IMDb queries gave the same results on both layouts. Median
suite time changed by +0.16% on the original layout and −0.50% on
segmented columns across two measured passes per build.

See [ADR-0053](doc/adr/0053-query-locality.md) and the
[M41 study](benchmarks/JOB-bench/results/M41/README.md).

## M42 Scans of data larger than RAM

When a dense scan needs almost every page, ask the operating system
to read the next range of values. Make that decision after pruning
each interval. For a wide reference join, choose a larger block when
the packed selection and working masks still fit within 256 MiB.
Readers share the same immutable columns and keep their own masks.

On a 24 GiB machine, a 64-column join over 152 million entities per
side took **281.0 s on M41 and 62.1 s on M42**. Both runs read about
73.1 GiB from disk and counted 144,875,020 matches. Each build ran
once on the same file. The original M41 run had taken 418 s.

With a range filter on the target, the same join took 58.2 s on M41
and 12.7 s on M42. Scanning the two sides separately saved 39–40%
per scan. These counts use the existing single-table plan with
read-ahead.

All 113 IMDb queries returned the expected answers. Median suite
time changed by +0.13% on the original layout and −1.54% on the
segmented layout, with two measured passes per build. The broad
wildcard query on the synthetic store still had to read the string
pool. Its median rose from 53.1 s to 56.7 s with substantial variation
between the two passes.

See [ADR-0054](doc/adr/0054-scan-io.md) and the
[M42 study](benchmarks/JOB-bench/results/M42/README.md).

## M43 Adaptive scan planning

For a dense scan over one entity variable, Javelin sizes the window
from the widths of its columns and the bytes it can request ahead of
time. The query stays the same. Inspect the window in `d/explain`.

The [M42 diagnostic](benchmarks/JOB-bench/results/M42/README.md#single-table-slice-size-diagnostic)
cut one source scan from 75.35 s to 34.92 s. In a fresh comparison on
the same 85.10 GiB database, the source scan took **100.53 s on M42
and 31.25 s on M43**. Reversing the order on the target yielded
191.02 s and 31.00 s respectively. Each scan read about 36.3 GiB
and returned 147,250,014 matches. Each build ran once per side.

The 64-column join kept its packed plan and took 62.67 s and 63.13 s.
The benefit depends on how a plan reads its input.

See [ADR-0055](doc/adr/0055-adaptive-scans.md) and the
[M43 study](benchmarks/JOB-bench/results/M43/README.md).

## M44 Adaptive column compression

When publishing a signed integer segment in DLMDB, Javelin compares
packed offsets, a small dictionary and raw values. Readers can look
up one value or scan a bounded range without expanding the column.
Compaction can choose a different encoding for an edited page.

The 10,783,058,824-fact store fell from **85.10 GiB to 21.76 GiB**.
The 64 synthetic payload columns repeat every 1,024 rows and fit in
10 bits per value. The space savings depend on the distribution of
the values in each segment.

In one pair the large join went from 56.50 s to 39.15 s. On a fresh
IMDb import the file shrank by 8.0% and the median time for 113
queries increased by 12.7%. Decoding costs matter when the data
already fits in memory.

The [search follow-up](benchmarks/JOB-bench/results/M45/gather-repair.md)
restored direct access to encoded values in the fused row reader.
The query planner can again gather ratings and studio names for a set
of document matches in one pass.

See [ADR-0056](doc/adr/0056-column-encoding.md) and the
[M44 study](benchmarks/JOB-bench/results/M44/README.md).

## M45 Parallel query execution

Javelin divides eligible counts and integer minima over one entity
variable into disjoint ranges of a snapshot. The caller keeps the
read transaction open, participates in the scan and combines private
partial answers in range order. Concurrent queries share a bounded
allowance of helper threads.

With 13 integer filters on 152 million entities, median elapsed time
fell from **4.95 s on one worker to 0.685 s on eight** over two runs
per setting. Process CPU time stayed between 4.95 s and 5.07 s.
This measures the latency of one query.

The first parallel loop took 49.69 s on a raw scan larger than RAM.
The planner now estimates the physical input after segment pruning.
For that scan it retained the column loop, taking 27.67 s against
27.26 s for the preceding build.

See [ADR-0057](doc/adr/0057-parallel-scans.md) and the
[M45 study](benchmarks/JOB-bench/results/M45/README.md).

## M46 Mixed transactional and analytical workloads

The mixed workload checks point lookups, sums and full-text results
against both the current revision and a retained snapshot. A writer
updates 16,384 entities in turn and compacts every 1,024 writes.

At 512 scheduled writes per second, M42 and the new build both
completed **30,720 writes and 30 compactions**. The new build had one
write pending at 60 seconds and finished the last write and compaction
44 ms later. The retained reader kept old pages live. The data file
grew to 3.00 GB during the run.

A separate test exercised the ordinary row store on both Javelin and
Datalevin. The p99 write acknowledgment took 16.00 ms on Javelin and
0.55 ms on Datalevin. A 4.11 s stall in Javelin left thousands of
writes waiting. Its cause remains open.

See [ADR-0058](doc/adr/0058-mixed-workloads.md) and the
[M46 study](benchmarks/replication/results/M46/README.md).

## M47 Authorized reads

An application binds an authenticated principal to a tenant connection.
The same `d/q` form can run with full access, a subset of attributes,
or access to the orders at a few branches. Each call resolves the
current grant, including calls through an existing prepared query.

Javelin materializes visible rows and indexes for each effective
grant. If a reviewer leaves a branch, the manager's next query
still sees the orders but can no longer follow the reviewer link.
Javelin updates the affected references even when the orders
themselves stay the same.

On 81,920 entities, the first point lookup took **3.09 ms** for a
grant covering 320 entities and **842 ms** for one covering 40,960.
A second reader with the same wide grant took **0.12 ms** for that
lookup. Javelin checks permission on each call and shares the indexes
across readers with identical grants.

After one person moved out of scope, the next lookup took less than
0.45 ms. Skipping two commits forced a rebuild that took 576–619 ms.
A bounded history of changed entity IDs could cover more than one
revision without retaining old snapshots.

See [ADR-0059](doc/adr/0059-authorized-reads.md) and the
[M47 study](benchmarks/authorization/README.md).

## M48 Filtered databases

Use [`d/filter`](examples/jank/README.md#authorized-reads) to select
facts from a fixed database value or to bind a live connection to a
principal. A snapshot predicate runs once per fact. The live source
checks its principal and resolves one revision for each operation,
including prepared reads.

The schema pairs each `:read` pattern with a local `:in` binding and
`:where` clauses. This lets a manager see one branch's totals and
another branch's audit notes without granting all four combinations.
The resulting database has its own indexes. Ordinary queries, reverse
lookups and search all see the same facts.

On 46,360 source facts, binding a live filter for 22,784 visible facts
and making the first point lookup took 896 ms. A warm pass over 14 queries took
104 ms, essentially level with a separate store of visible facts.
One visible edit cost 8.73 ms on the next lookup. Two commits between
reads forced an 843 ms rebuild.

See [ADR-0060](doc/adr/0060-filtered-databases.md), the
[tenant access example](examples/jank/README.md#tenant-access) and the
[M48 measurements](benchmarks/authorization/M48/README.md).

## M49 Policy construction and reuse

When a manager and an order both refer to a team, policies for separate
order attributes can share the team lookup. A live `d/filter` handle
checks the reader's identity on every operation. The connection reuses
an indexed selection only when it can verify that the new reader can
see exactly the same facts at the same revision.

With 22,784 visible facts, binding and the first lookup fell from
894 ms to 68 ms in matched runs. A different reader with equivalent
permissions took 0.78 ms. The next lookup after one visible edit took
1.03 ms. Two commits between reads still forced a rebuild, costing
70 ms. The [M49 study](benchmarks/authorization/M49/README.md) also
tests eviction, revocation and rules that need additional joins.
See [ADR-0061](doc/adr/0061-policy-reuse.md) for the reuse criteria.

## M50 Check compiler changes across revisions

Two posts have three tags between them. A query that counts posts
returns two. Add `:with ?tag` to count each post and tag together and
the answer becomes three. Retract one tag and the same prepared query
must return two for the new revision and three for the original.

The [generated scenarios](test/reference/compiler-plans/README.md)
compare direct and prepared execution with an independent model after
each edit. Sixteen combinations cover every pair of filters, branches
and result shapes. The extended run checks all 64 combinations.
The [runner](examples/jank/README.md#tests) separates a quick local
check from the full regression suite and the larger generated run.

The [small JOB fixtures](test/reference/job/README.md) now produce
at least one nonempty result in **all 33 query families**, up from 11.
The original 113 queries still run on the original data. A second
fixture adds positive answers for 28 more queries and tests how
removing a single cast note changes the results.

See [ADR-0062](doc/adr/0062-compiler-test-feedback.md) for the checks
and the [runner measurements](benchmarks/testing/M50/README.md) for
the cost of compiling and rerunning them.

## M51 Track committed changes

A live report can miss several transactions between reads. A bounded
window of changed entities and attributes lets a filtered reader revisit
the affected rows at the new revision. If it cannot account for every
change, it rebuilds the selection from the requested snapshot.

An internal consumer can also request the facts added and removed
while it is active. [ADR-0063](doc/adr/0063-committed-changes.md)
explains how logical changes relate to group commit and recovery.
The [refresh study](benchmarks/authorization/M51/README.md) measures
catch-up after 1 to 33 commits and the cost to writers.

## M52 Maintain positive query results

A post can have the same label through its tag and its owner. Removing
the tag changes the number of ways to derive the answer. The label
disappears only when the last derivation goes away.

An internal plan tracks those counts for a subset of positive joins,
unions and scalar counts. It follows changed facts back to affected
entities. A change to one owner can reach enough posts to make a
full rebuild cheaper than updating each post. The plan can now choose
between those routes at each revision. Both publish an immutable
result and the counts needed for the next edit. Ordinary `d/q` calls
keep no maintenance state.

[ADR-0064](doc/adr/0064-incremental-positive-queries.md) describes the
supported plans, the [independent checks](test/jank/incremental_witnesses.jank)
and when a plan has to start over. The [maintenance study](benchmarks/query-maintenance/M52/README.md)
compares small edits with updates affecting every post. The
[adaptive follow-up](benchmarks/query-maintenance/adaptive/README.md)
measures how well the plan chooses between the two routes.

## M53 Test a shared provenance compiler

One film has 20 actors and 10 directors. A query that projects the film
returns one row. There are 200 ways to produce it. An explanation can
keep the two lists of credits and the instruction to combine them.
That takes 30 references to facts, plus the structure of the expression.

The [prototype](src/javelin/query/provenance.jank) compiles a positive
query once and interprets the same factors as membership, counts or
expressions over facts. An optional [retained result](src/javelin/query/provenance_storage.jank)
can share unchanged expressions across revisions. Ordinary `d/q` calls
continue to use the existing planner and store no provenance.

[ADR-0065](doc/adr/0065-factorized-provenance.md) describes the experiment.
The [measurements](benchmarks/provenance/M53/README.md) separate the
cost of answering a query from the cost of keeping its explanation.

## M54 Share the join graph and native operators

Two posts can share an author even when the query asks for no author
attributes. The [join planner](src/javelin/query/semijoin.jank) represents
the shared author ID as a join key. The provenance compiler can use
that same graph to follow a reference in either direction and still
record the original fact in each explanation.

When a caller needs only the answer, eligible plans can reuse weighted
counts, fused projections and grouped reductions. The [design](doc/adr/0066-shared-join-graph.md)
describes how these routes preserve distinct results. The
[comparison](benchmarks/provenance/M54/README.md) tests both coverage
and execution time against ordinary and prepared queries.

## M55 Defer explanation planning

A report can count matching posts from typed columns. Explaining why
one post qualified takes a different operation. The engine must trace
the facts that support it. The [experimental compiler](src/javelin/query/provenance.jank)
checks the query and its joins up front. It builds the instructions
for tracing facts only when needed. A reader can reuse those instructions
on a later snapshot without reusing the earlier snapshot's answers.

[ADR-0067](doc/adr/0067-deferred-provenance-planning.md) describes what
the two paths share. The [measurements](benchmarks/provenance/M55/README.md)
separate planning, the first answer, repeated execution and the cost
of asking for an explanation.

## M56 Explain minima

A report can show the earliest release date and the lowest rating
even when they belong to different films. Each value has its own
supporting facts. Removing one of two tied ratings can change the
explanation while the report stays the same. Removing the last tie
can change the reported rating as well.

[ADR-0068](doc/adr/0068-minimum-witnesses.md) describes how the
compiler keeps track of those alternatives. The
[comparison](benchmarks/provenance/M56/README.md) separates the cost
of finding minima on the full JOB database from that of explaining
and maintaining them on smaller fixtures.

## M57 Maintain aggregates

Two drivers exchange their ratings. The lowest rating stays the same,
but a different driver now holds it. A reader that keeps an explanation
needs the new facts. A reader that keeps only the minimum can reuse
the value.

The [retained query](doc/adr/0069-incremental-aggregates.md) tracks
which combinations of values enter or leave a group. Counts and sums
can change when a combination gains its first proof or loses its last.
Removing the last proof of a minimum promotes the next candidate. The
[comparison](benchmarks/provenance/M57/README.md) measures the cost of
updating these results and rebuilding them after larger edits.

## M58 Build aggregate indexes in one pass

A change to one store can move thousands of sales between groups.
[M57](#m57-maintain-aggregates) sometimes spent more time rebuilding
the index than the previous version spent recomputing the answer.

The [new builder](doc/adr/0070-aggregate-builders.md) takes each
distinct combination directly from the proof counts. It accumulates
changes in private working memory and publishes an immutable result.
The [comparison](benchmarks/provenance/M58/README.md) also measures
the time to commit a write, record the exact changes and refresh a
reader against the new revision.

## M59 Explain how a query result changed

Three invoices move $12,000 of sales from East to West. Which records
changed? The invoices might be identical in both snapshots. Updating a
single customer's region can move all three through the join.

The [experiment](doc/adr/0072-differential-provenance.md) compares the
same query at both revisions. It separates changes to the answer from
changes to the facts supporting it. The [benchmarks](benchmarks/provenance/M59/README.md)
measure the cost of building explanations from scratch and reusing
work a reader has already done. [Durable history](doc/adr/0071-history-policy.md)
remains optional. Any intervening edits that cancel out are invisible
to this comparison.

## M60 Reuse unchanged proofs across snapshots

Eight invoices change groups in a report over thousands of sales.
[M59](#m59-explain-how-a-query-result-changed) could tell which eight
had changed, yet still opened every invoice's proof to find out which
facts the report used.

An [experimental reader](doc/adr/0073-reuse-unchanged-proofs.md)
counts how many invoices use each fact. When the last invoice stops
using a fact, the reader checks whether the fact still exists. The
[comparison](benchmarks/provenance/M60/README.md) measures the extra
time and memory to build those counts, how much work they save on
small edits and what happens when the reader needs to rebuild.

## M61 Limit memory use during packed comparisons

Packing proofs saves space between reads. Comparing two snapshots can
bring those proofs back into memory. [M60](#m60-reuse-unchanged-proofs-across-snapshots)
recorded a higher process footprint even with the reader index off.

The [investigation](doc/adr/0074-packed-proof-memory.md) separates
memory held by the reader from temporary work during comparison. The
[benchmarks](benchmarks/provenance/M61/README.md) follow a reader
through a small edit and compare two independently prepared snapshots.

## M62 Pull-based subscriptions

A screen may refresh once while a writer commits many transactions.
Keep the query and its last immutable answer together. On request, move
to one committed snapshot and report the net change since the previous
successful refresh. A reader can skip revisions and still get the same
answer as a fresh query.

The [subscription API](examples/jank/README.md#query-subscriptions)
uses [bounded change tracking](doc/adr/0063-committed-changes.md) for
eligible queries. The [design](doc/adr/0075-pull-based-subscriptions.md)
describes when to run the query again and how closing a connection
releases reader state. The [benchmarks](benchmarks/subscriptions/M62/README.md)
compare refresh with direct and prepared queries and measure the cost
to writers.

## M63 Incremental pull projections

A customer’s card can change when someone edits an order, even when
the customer still matches the query. In [M62](#m62-pull-based-subscriptions)
one reader projecting related data accounted for over half the time
spent on writes and polls in a four-reader workload.

Compile the references in a pull pattern into paths the reader can
follow back to affected entities. Check both snapshots when a link
moves. Share unchanged results and preserve the order and multiplicity
of a fresh query. The [design](doc/adr/0076-incremental-pull-projections.md)
describes when the reader can reuse work. The
[benchmarks](benchmarks/subscriptions/M63/README.md) compare refresh
with M62 and measure the cost of retaining the result.

## M64 Rebuild subscription state in one pass

A listing can keep its badge even when the seller stops supplying it.
The next edit may remove the listing’s own badge. A reader catching
up after a long pause must know whether that was the last match.

In [M63](benchmarks/subscriptions/M63/README.md), rebuilds accounted
for 9% of polls and 92% of refresh time in the four-reader workload.
Build the contributions of each entity and the totals for each output
key as the query runs. Keep temporary collections private until the
reader can publish a complete immutable answer. The
[decision record](doc/adr/0077-subscription-rebuilds.md) covers the
distinctness rules. The [measurements](benchmarks/subscriptions/M64/README.md)
include the next small edit, the cost of writes and the memory left
after closing readers.

## M65 Indexed joins for subscription rebuilds

When an edit changes most rows or a subscriber falls behind, the
reader may have to rebuild its answer. In the 8,192-post
[M64 workload](benchmarks/subscriptions/M64/README.md), these rebuilds
accounted for 97.8% of the time spent refreshing four subscriptions.

Use the planner’s lookup order to read the snapshot’s entity and value
indexes directly. Count every match, including matches that support the
same row. Compare the new answer with that reader’s last answer to
report which rows appeared or disappeared. The
[decision record](doc/adr/0078-subscription-probes.md) describes when
the indexes suffice. The [measurements](benchmarks/subscriptions/M65/README.md)
cover setup, refreshes, writes and memory.

## M66 Share immutable subscription results

Two subscribers can reach the same answer after seeing different
commits. [M65](benchmarks/subscriptions/M65/README.md) spent 2.55 s
rebuilding the same union for two readers across three large runs.

Reuse the matching rows and their supporting state when the query,
inputs and snapshot agree. Compute each report from the answer that
reader last saw. For a live [policy filter](#m49-policy-construction-and-reuse),
resolve the principal's access before looking for shared work. The
[decision record](doc/adr/0079-shared-subscriptions.md) covers reader
lifetimes and permission changes. The [benchmarks](benchmarks/subscriptions/M66/README.md)
compare one reader with several readers following the same query.

## M67 Deliver subscription changes

A live screen needs a fresh answer after a write. If the screen is
busy, the writer should still be able to commit and the next redraw
should reflect the latest state.

Let a [listener](examples/jank/README.md#listening-for-changes) take
over the same refresh operation a reader can perform on demand. Keep
one pending signal per store. Recheck access for a live filter and
send only a changed answer. The [decision record](doc/adr/0080-subscription-delivery.md)
defines when a callback can run. The [measurements](benchmarks/subscriptions/M67/README.md)
separate the cost of committing a write from the wait for its result.

## M68 Share policy projections during delivery

When four listeners wake together, several can build identical filtered
databases before any of them has finished. That also prevents them from
sharing the query result, which requires the same snapshot object.

Verify each reader's identity and resolve the policy bindings on the
revision being read. Let one worker build the visible rows and indexes
for matching readers. Keep the [final revision check](doc/adr/0081-shared-policy-projections.md)
and delivery cursor private to each reader. The [measurements](benchmarks/subscriptions/M68/README.md)
also revisit the cost of large writes with no listeners attached.

## M69 Reuse unchanged children in a nested pull

An order can appear twice on a screen, once in a customer's order list
and again in a list of featured orders. Each list can select different
fields. Keep one [composed query](examples/jank/README.md#a-composed-pull-for-a-screen)
and one immutable answer for the screen.

For an eligible scalar pull, track which child occupies each position
in a list. Follow changes through the [pull pattern](doc/adr/0082-nested-pull-sharing.md)
and copy the affected paths. Check that moving a child updates future
dependencies even when the displayed values happen to be equal. Measure
[leaf edits and membership changes](benchmarks/subscriptions/M69/README.md)
separately.

## M70 Maintain pulls on authorized views

An order can stay on the screen while the sales rep's name
disappears. The rep moved to another branch, and the reader can
no longer see the target of the reference.

Carry a [summary of the visible changes](doc/adr/0083-detached-view-transitions.md)
from one filtered view to the next. Apply it only to a subscription
that holds its exact predecessor. Rebuild on an access change or a gap.
Compare [visible edits, hidden writes and transfers](benchmarks/subscriptions/M70/README.md)
and check each reader's private version against its own last answer.

## M71 Share delivery workers across listeners

A store with thousands of open screens needs to remember each screen's
last answer. It can [share the threads](doc/adr/0084-listener-scheduling.md)
that refresh those answers. Keep queries and callbacks off the writer.
Let a slow reader catch up from its own last result without accumulating
one task per commit.

Check that other readers advance during a blocked callback and that
closing a connection leaves listeners on sibling connections running.
Measure [delivery, writer latency and idle cost](benchmarks/subscriptions/M71/README.md)
as the listener count grows. Verify that the last close releases the
workers and that a new listener can start immediately.

## M72 Update ordered child lists

Changing an order's price can replace one map. Transferring it to
another customer also changes the positions of later orders. M71 sorted
the list again and rebuilt its position map even for a single move.

Keep [sorted child IDs](doc/adr/0085-ordered-pull-membership.md) with
the current pull result. Find the affected positions, shift the suffix
and reuse the other child maps. Check that two orders with the same price
can exchange places without losing track of the next price edit.
Measure [front, middle and tail changes](benchmarks/subscriptions/M72/README.md)
on ordinary and filtered cards. Separate allocation during a refresh
from the space retained by the active subscription and past answers.

## M73 Maintain filtered reports

When two orders have the same price, hiding one may change the order
count while leaving the set of prices alone. Maintain [visible
support](doc/adr/0086-filtered-reports.md) for eligible queries.
Rebuild if the authorized snapshots cannot be connected. Distinguish
background refresh, authorization and callback failures without keeping
private data in diagnostics. [Measure](benchmarks/subscriptions/M73/README.md)
the cost of refreshing, writing and keeping the reader open.

## M74 Follow incoming references

To find a customer's orders, follow the reference backwards. When
one moves, follow it forward on both snapshots to find both owners.
Record these [directions](doc/adr/0087-dependency-routes.md) when
preparing a join. Reuse a nested pull's dependencies and prepare its
selectors once per build. [Compare](benchmarks/subscriptions/M74/README.md)
first answers, sparse changes and full rebuilds on plain and filtered data.

## M75 Maintain aggregate subscriptions

Two matching labels can refer to the same sale. Use the [aggregate
basis](doc/adr/0088-subscription-aggregates.md) to decide when that sale
enters or leaves a group. Preserve ties and remove a group when its
last sale disappears. [Check](benchmarks/subscriptions/M75/README.md)
grouped counts and sums, minima and scalar results against an independent
calculation after each edit.

## M76 Bound incremental work

A small edit can affect many roots or many combinations within a
single root. [Limit the work](doc/adr/0089-maintenance-budget.md)
spent discovering those roots and probing their matches. Count
independent witnesses in factors when the root determines the answer.
Rebuild when an update would cost too much. [Compare](benchmarks/subscriptions/M76/README.md)
branching queries with ordinary probes.

## M77 Route listener wakeups

A price edit can change a receipt. An unrelated note can leave every
total alone. [Index listeners](doc/adr/0090-listener-dependencies.md)
by the attributes their plans read. Schedule all filtered readers so a
grant change can always reach them. Missing coverage wakes every reader.
[Measure](benchmarks/subscriptions/M77/README.md) unrelated writes,
then prove that a relevant write still reaches each listener.

## M78 Follow paged rows

Use the [same revision-bound reads](doc/adr/0091-paged-subscriptions.md)
for in-memory rows and evictable pages. Check the visible result after
page eviction, a transfer, a permission change and compaction. Retain an
older answer through close and reopen. [Compare](benchmarks/subscriptions/M78/README.md)
the same transactions and queries under both storage policies.

## M79 Bound shared state

Use row and attribute summaries for local subscriptions. Reserve exact
old and new values for readers that request them. [Limit shared
caches](doc/adr/0092-subscription-resources.md) by estimated size and
entry count. Make skipping or evicting a cached answer safe for a
reader that lags behind. [Measure](benchmarks/subscriptions/M79/README.md)
writer latency, retained state and release with different reader counts.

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
