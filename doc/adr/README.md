# Architecture decision records

[Project overview](../../README.md) · [Roadmap](../../ROADMAP.md)

On December 14, 2026, we accepted ADRs 0001–0012 as the record of the
design implemented in [`cc4dae7a`](https://github.com/harismh/javelin/commit/cc4dae7af7dcf1ccd838836b1e77888cf294e473).
The tables distinguish accepted decisions from proposals and measured
experiments. A public interface can have several experimental execution
strategies. The implementation limits and results belong to each study.

## Accepted interfaces

The M73–M79 review on December 26, 2026 records the public contracts in
0060, 0075 and 0080 individually. The limits on cache size, query shapes
and scheduling remain subject to measurement.

| Interface | Contract | Implementation studies |
| --- | --- | --- |
| [Immutable reads](../../README.md#immutable-snapshots-and-mutable-execution) | One revision for rows, search and columns | [Paged revisions](0014-revision-bound-storage.md), [index consistency](0016-transactional-indexes.md) |
| [Filtered reads](../../examples/jank/README.md#authorized-reads) | Resolve a live principal at each read, or filter one fixed snapshot | [Filtered databases](0060-filtered-databases.md), [visible transitions](0083-detached-view-transitions.md) |
| [Subscribed queries](../../examples/jank/README.md#query-subscriptions) | A reader owns its cursor and can skip revisions | [Manual refresh](0075-pull-based-subscriptions.md), [answer sharing](0079-shared-subscriptions.md) |
| [Listeners](../../examples/jank/README.md#listening-for-changes) | One callback at a time per reader, with coalesced changes | [Delivery](0080-subscription-delivery.md), [worker sharing](0084-listener-scheduling.md) |

The [provenance compiler](0065-factorized-provenance.md) and
[comparison of proofs](0072-differential-provenance.md) remain internal.
The database does not retain permanent history by default.

## Current design

| ADR | Accepted decision | Main consequence |
| --- | --- | --- |
| [0001](0001-native-jank.md) | Native jank and DLMDB | Native resources have explicit lifetimes. |
| [0002](0002-row-and-column-storage.md) | Row storage and typed imports | Column size depends on the entity ID span. |
| [0003](0003-immutable-snapshots.md) | Immutable database values | Retained snapshots survive writes and close. Opening a store builds the maps. |
| [0004](0004-column-writer.md) | Restricted column writer | Small edits can avoid building the maps. |
| [0005](0005-column-overlays.md) | Cell deltas, overlays and compaction | Edits replace individual pages. Compaction streams them into one DLMDB commit. |
| [0006](0006-snapshot-publication.md) | Snapshot publication and revision probes | A revision check releases the native read before query execution. |
| [0007](0007-journal-and-group-commit.md) | Journal and group commit | One physical commit can cover several logical revisions. |
| [0008](0008-join-trees.md) | Semijoins and weighted counts | Projection determines which combinations contribute to the result. |
| [0009](0009-jank-compilation.md) | Compile query shapes to jank | A compiled function receives fresh data on every execution. |
| [0010](0010-query-planning.md) | Shared planner | Execution and explanation use the same eligibility checks. |
| [0011](0011-indexes-and-search.md) | Ordered keys and snapshot search | Search can use the supplied snapshot even without a persistent index. |
| [0012](0012-loopback-service.md) | Session-scoped remote handles | Handles expire with the session. Traffic stays local. |
| [0071](0071-history-policy.md) | Keep durable history optional | Readers can retain immutable values and request provenance. Applications decide which events to preserve. |

## Milestones and experiments

| Milestone | Decision record | Builds on |
| --- | --- | --- |
| M0 | [0013 · Isolate read contention and write latency](0013-measuring-contention.md) | 0003, 0006, 0007, 0009 |
| M1 | [0014 · Retain disk-backed revisions and share column blocks](0014-revision-bound-storage.md) | 0002–0006, 0010 |
| M2 | [0015 · Checkpoint and recover journaled stores](0015-checkpoints-and-recovery.md) | 0005, 0007, 0014 |
| M3 | [0016 · Maintain indexes at the requested revision](0016-transactional-indexes.md) | 0010, 0011, 0014, 0015 |
| M4 | [0017 · Compile more operators to jank](0017-compiled-operators.md) | 0008–0010, 0014, 0016 |
| M5 | [0018 · Replicate and serve snapshots](0018-replicas-and-transport.md) | 0012, 0014, 0015 |
| M6 | [0019 · Coordinate independent stores](0019-independent-stores.md) | 0006, 0007, 0013, 0018 |
| M7 | [0020 · Refresh replicas across column compactions](0020-replica-columns.md) | 0005, 0006, 0016, 0018, 0019 |
| M8 | [0021 · Pause replica replay under map pressure](0021-replica-map-pressure.md) | 0003, 0006, 0018–0020 |
| M9 | [0022 · Persist Datalog search indexes](0022-persistent-search-indexes.md) | 0011, 0014–0016, 0018, 0020 |
| M10 | [0023 · Rebuild vector graphs outside the writer](0023-vector-rebuilds.md) | 0003, 0016, 0022 |
| M11 | [0024 · Bounded vector maintenance](0024-bounded-vector-maintenance.md) | 0022, 0023 |
| M12 | [0025 · Persist incremental vector graph repairs](0025-incremental-vector-persistence.md) | 0022–0024 |
| M13 | [0025 · Reduce graph repair and replay work](0025-incremental-vector-persistence.md#m13--reduce-repair-and-replay-work) | 0025 |
| M14 | [0026 · Refresh replica vector graphs incrementally](0026-replica-vector-refresh.md) | 0018, 0020, 0025 |
| M15 | [0027 · Use a private workspace for graph search](0027-vector-search-workspace.md) | 0023–0026 |
| M16 | [0028 · Bound intermediate storage for general joins](0028-bounded-general-joins.md) | 0008–0010, 0017 |
| M17 | [0029 · Differential checks for query compilation](0029-compiler-properties.md) | 0017, 0028 |
| M18 | [0030 · Compile typed relation projections](0030-compiled-relation-projections.md) | 0017, 0028, 0029 |
| M19 | [0031 · Fuse typed projection batches](0031-late-materialized-projections.md) | 0017, 0028, 0030 |
| M20 | [0032 · Construct owned projection results efficiently](0032-owned-projection-results.md) | 0028, 0030, 0031 |
| M21 | [0033 · Bulk-build owned projection sets](0033-bulk-projection-sets.md) | 0031, 0032 |
| M22 | [0034 · Compile typed negation](0034-typed-negation.md) | 0017, 0030, 0031 |
| M23 | [0035 · Compile disjunctions as row filters](0035-logical-filters.md) | 0029, 0031, 0034 |
| M24 | [0036 · Compose branches with joins and aggregates](0036-composable-branches.md) | 0029–0031, 0034, 0035 |
| M25 | [0037 · Infer functional dependencies across branches](0037-branch-dependencies.md) | 0029–0031, 0036 |
| M26 | [0038 · Prune unused branch outputs](0038-branch-liveness.md) | 0029, 0035–0037 |
| M27 | [0039 · Fuse exact distinct aggregation](0039-distinct-aggregation.md) | 0028, 0030, 0031, 0038 |
| M28 | [0040 · Spill distinct bases as typed runs](0040-typed-spill.md) | 0028, 0039 |
| M29 | [0041 · Transactional document indexes](0041-transactional-documents.md) | 0016, 0022 |
| M30 | [0042 · Durable document postings](0042-durable-document-postings.md) | 0041 |
| M31 | [0043 · Document index allocation](0043-document-index-allocation.md) | 0041, 0042 |
| M32 | [0044 · Unified search and analytical execution](0044-unified-search-and-analytics.md) | 0041–0043 |
| M33 | [0045 · Bound selective grouped counts](0045-bounded-grouped-point-probes.md) | 0044 |
| M34 | [0046 · Select dense search joins in bounded blocks](0046-dense-search-selections.md) | 0045 |
| M35 | [0047 · Track column changes by attribute](0047-attribute-coverage.md) | 0005, 0014, 0046 |
| M36 | [0048 · Project search results from typed relations](0048-search-relations.md) | 0030, 0033, 0044, 0046, 0047 |
| M37 | [0049 · Choose search access paths at execution time](0049-costed-search-access.md) | 0010, 0045, 0046, 0047, 0048 |
| M38 | [0050 · Reuse ordering during bulk ingestion](0050-bulk-ingestion.md) | 0002, 0011, 0023, 0025, 0027 |
| M39 | [0051 · Store typed columns in immutable segments](0051-segmented-columns.md) | 0002, 0004, 0005, 0008, 0014, 0050 |
| M40 | [0052 · Traverse segmented columns during query execution](0052-segment-traversal.md) | 0005, 0008, 0051 |
| M41 | [0053 · Skip irrelevant segments and reuse join selections](0053-query-locality.md) | 0005, 0008, 0051, 0052 |
| M42 | [0054 · Read large columns efficiently](0054-scan-io.md) | 0005, 0051, 0052, 0053 |
| M43 | [0055 · Size dense scan windows in bytes](0055-adaptive-scans.md) | 0051–0054 |
| M44 | [0056 · Choose an integer encoding per segment](0056-column-encoding.md) | 0005, 0051, 0052, 0055 |
| M45 | [0057 · Split a reduction within one read transaction](0057-parallel-scans.md) | 0005, 0055, 0056 |
| M46 | [0058 · Check reader and writer progress at the same time](0058-mixed-workloads.md) | 0005, 0020, 0056, 0057 |
| M47 | [0059 · Authorize reads before query execution](0059-authorized-reads.md) | 0003, 0010–0012, 0016, 0019 |
| M48 | [0060 · Filter snapshots and live connections](0060-filtered-databases.md) · Accepted interface | 0003, 0006, 0010, 0011, 0059 |
| M49 | [0061 · Share the work of filtering a database](0061-policy-reuse.md) | 0003, 0006, 0059, 0060 |
| M50 | [0062 · Check compiled queries across revisions](0062-compiler-test-feedback.md) | 0003, 0029, 0040 |
| M51 | [0063 · Refresh readers across several committed revisions](0063-committed-changes.md) | 0006, 0007, 0060, 0061 |
| M52 | [0064 · Maintain a positive query across revisions](0064-incremental-positive-queries.md) | 0008, 0038, 0039, 0062, 0063 |
| M53 | [0065 · Compile factorized provenance](0065-factorized-provenance.md) | 0008, 0009, 0036, 0039, 0063, 0064 |
| M54 | [0066 · Share the join graph and native operators](0066-shared-join-graph.md) | 0008, 0010, 0036, 0039, 0065 |
| M55 | [0067 · Defer explanation planning](0067-deferred-provenance-planning.md) | 0063, 0065, 0066 |
| M56 | [0068 · Explain minima and ties](0068-minimum-witnesses.md) | 0008, 0063, 0065, 0066, 0067 |
| M57 | [0069 · Maintain aggregates across revisions](0069-incremental-aggregates.md) | 0063, 0064, 0065, 0068 |
| M58 | [0070 · Build aggregate indexes in one pass](0070-aggregate-builders.md) | 0063, 0065, 0069 |
| M59 | [0072 · Explain how a query result changed](0072-differential-provenance.md) | 0063, 0065, 0068–0071 |
| M60 | [0073 · Reuse unchanged proofs across snapshots](0073-reuse-unchanged-proofs.md) | 0063, 0069, 0071, 0072 |
| M61 | [0074 · Limit memory use during packed comparisons](0074-packed-proof-memory.md) | 0065, 0072, 0073 |
| M62 | [0075 · Refresh a subscribed query on demand](0075-pull-based-subscriptions.md) · Accepted interface | 0063, 0064, 0071, 0074 |
| M63 | [0076 · Update nested pull results across revisions](0076-incremental-pull-projections.md) | 0003, 0063, 0064, 0075 |
| M64 | [0077 · Rebuild subscription state in one pass](0077-subscription-rebuilds.md) | 0064, 0065, 0070, 0075, 0076 |
| M65 | [0078 · Use indexed joins for subscription rebuilds](0078-subscription-probes.md) | 0064, 0075, 0076, 0077 |
| M66 | [0079 · Share immutable subscription results](0079-shared-subscriptions.md) | 0060, 0061, 0075, 0076, 0078 |
| M67 | [0080 · Deliver changed subscription results](0080-subscription-delivery.md) · Accepted interface | 0060, 0063, 0075, 0079 |
| M68 | [0081 · Share policy projections during delivery](0081-shared-policy-projections.md) | 0061, 0063, 0079, 0080 |
| M69 | [0082 · Reuse unchanged children in a nested pull](0082-nested-pull-sharing.md) | 0063, 0076, 0079 |
| M70 | [0083 · Maintain pulls on authorized views](0083-detached-view-transitions.md) | 0060, 0061, 0076, 0081, 0082 |
| M71 | [0084 · Share delivery workers across listeners](0084-listener-scheduling.md) | 0079, 0080, 0081 |
| M72 | [0085 · Update ordered child lists](0085-ordered-pull-membership.md) | 0076, 0082, 0083 |
| M73 | [0086 · Maintain filtered reports](0086-filtered-reports.md) | 0064, 0079, 0080, 0083 |
| M74 | [0087 · Follow incoming references](0087-dependency-routes.md) | 0064, 0076, 0082 |
| M75 | [0088 · Maintain aggregate subscriptions](0088-subscription-aggregates.md) | 0069, 0070, 0086 |
| M76 | [0089 · Bound incremental work](0089-maintenance-budget.md) | 0065, 0078, 0088 |
| M77 | [0090 · Route listener wakeups](0090-listener-dependencies.md) | 0063, 0080, 0084 |
| M78 | [0091 · Follow paged rows](0091-paged-subscriptions.md) | 0014, 0060, 0086, 0087 |
| M79 | [0092 · Bound shared state](0092-subscription-resources.md) | 0063, 0079, 0090 |

## Reviewing a proposal

Record the outcome and date when a decision is made. Link the change,
the correctness tests and the measurements used to reach it. If a new
decision replaces an earlier one, mark the earlier record **Superseded**
and link the two records with **Superseded by** and **Supersedes**.
