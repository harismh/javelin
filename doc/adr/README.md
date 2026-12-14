# Architecture decision records

[Project overview](../../README.md) · [Roadmap](../../ROADMAP.md)

These drafts distinguish the design in [`cc4dae7a`](https://github.com/harismh/javelin/commit/cc4dae7af7dcf1ccd838836b1e77888cf294e473)
from proposed changes. The current-design records reconstruct decisions
from code, tests and benchmark reports as of December 14, 2026.
The proposals describe what to try and how to judge the result.

## Current design

| Draft | Decision | Main consequence |
| --- | --- | --- |
| [0001](0001-native-jank.md) | Native jank and DLMDB | Native resources have explicit lifetimes. |
| [0002](0002-row-and-column-storage.md) | Row storage and typed imports | Column size depends on the entity ID span. |
| [0003](0003-immutable-snapshots.md) | Immutable database values | Retained snapshots survive writes and close. Opening a store builds the maps. |
| [0004](0004-column-writer.md) | Restricted column writer | Small edits can avoid building the maps. |
| [0005](0005-column-overlays.md) | Cell deltas, overlays and compaction | A scan-only view is readable but cannot be compacted in that state. |
| [0006](0006-snapshot-publication.md) | Snapshot publication and revision probes | A revision check releases the native read before query execution. |
| [0007](0007-journal-and-group-commit.md) | Journal and group commit | One physical commit can cover several logical revisions. |
| [0008](0008-join-trees.md) | Semijoins and weighted counts | Projection determines which combinations contribute to the result. |
| [0009](0009-jank-compilation.md) | Compile query shapes to jank | A compiled function receives fresh data on every execution. |
| [0010](0010-query-planning.md) | Shared planner | Execution and explanation use the same eligibility checks. |
| [0011](0011-indexes-and-search.md) | Ordered keys and snapshot search | Search can use the supplied snapshot even without a persistent index. |
| [0012](0012-loopback-service.md) | Session-scoped remote handles | Handles expire with the session. Traffic stays local. |

## Proposed changes

| Milestone | Draft | Builds on |
| --- | --- | --- |
| M0 | [0013 · Isolate read contention and write latency](0013-measuring-contention.md) | 0003, 0006, 0007, 0009 |
| M1 | [0014 · Retain disk-backed revisions and share column blocks](0014-revision-bound-storage.md) | 0002–0006, 0010 |
| M2 | [0015 · Checkpoint and recover journaled stores](0015-checkpoints-and-recovery.md) | 0005, 0007, 0014 |
| M3 | [0016 · Maintain indexes at the requested revision](0016-transactional-indexes.md) | 0010, 0011, 0014, 0015 |
| M4 | [0017 · Compile more operators to jank](0017-compiled-operators.md) | 0008–0010, 0014, 0016 |
| M5 | [0018 · Replicate and serve snapshots](0018-replicas-and-transport.md) | 0012, 0014, 0015 |

## Reviewing a proposal

Record the outcome and date when a decision is made. Link the change,
the correctness tests and any measurements used to reach it. When a
decision changes, link the earlier and later records in both directions
so readers can follow which assumptions changed.
