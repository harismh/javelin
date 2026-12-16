# ADR-0020 · Refresh replicas across column compactions

**Proposed · [M7](../../ROADMAP.md#m7-replicate-during-column-compaction)** · [Decision records](README.md)

## Problem

A primary can change a score in an imported store by replacing one row
and recording a fixed-width cell. In M6 the replica read the entire
column base and rebuilt every index after each transfer. The
[first M7 experiment](../../benchmarks/replication/mixed.md) avoided
that work between compactions. A compaction still forced a rebuild,
even when every changed row was already visible on the replica.

## Decision

Keep the [durable replay protocol](0019-independent-stores.md), journal
format and publication boundary. The replica can update its ordinary
immutable snapshot from the net changes across the transfer.

1. During [replay](../../src/javelin/wal.jank), collect distinct IDs
   from the complete entity replacements in all the incoming commits.
   Apply derived AVE entries and fixed-width cell deltas to storage too.
   Retain only IDs and the first and last recognized compaction revisions
   for refresh. No pointer into a journal frame survives replay.
2. Recognize the compactor's sequence of page writes and retirements,
   three prefix clears and final header. Check the new page keys against
   the generation in the manifest. A retired page must be older and no
   longer live. Keep the touched IDs across these physical changes,
   including multiple compactions in a single transfer.
3. Check the previous publication's journal position against the start
   of the changes. Require compatible schema and import layout. A new
   base revision must match the last recognized compaction. If a delta
   manifest is present, it must cover the recovered revision.
4. In one [native read](../../src/javelin/store.jank), check the final
   replacement of each touched entity. An encoded empty map hides a base
   row. If compaction removed the replacement, [read those IDs](../../src/javelin/columns/transactional.jank)
   from the new base together. Apply only the net changes to the entity,
   AVE, VAE, identity and search indexes, then publish once.

For example, a score changes from 10 to 12, compaction folds 12 into a
new page, and a later edit changes it to 15. A replica receiving all
three commits publishes the change from 10 to 15. If the first edit
was already served and only the compaction arrives, the revision
advances but the rows and indexes can be shared.

A missing replacement without a compaction, an unknown operation,
an import, a schema change or a lost starting position requires a full
refresh. The same applies above 32,768 distinct IDs per transfer or
32,768 mutations in a single compaction frame. Reopening still rebuilds
from durable storage. This relies on the local writer and verified
journal, including the compactor's guarantee that folding a replacement
preserves its logical value.

## Queries during replay

A transfer claims the writer before copying its input. A query may
still borrow columns if the transaction it pins has the native ID of
the publication supplied to the query. Once replay advances native
storage, a query on the previous publication uses its immutable rows.
Explicit requests for live columns still report `:replica-busy` during
this gap. Existing scoped readers retain their pinned pages.

For [filtered integer sums](../../src/javelin/query/filtered_sum.jank)
with one entity in `:with`, the row path uses the same operands, ranges
and arithmetic as the query. It can accumulate directly because each
matching entity contributes once. Missing attributes skip the row.
Unsupported input can still use the general evaluator.

## Evidence and limits

The [replica tests](../../test/jank/replica_columns.jank) forbid a
base scan during eligible transfers. They cover tombstones, repeated
edits, compactions, old snapshots, index parity, reader access on both
sides of replay and an interrupted transfer. The [sum tests](../../test/jank/filtered_sum.jank)
compare retained values with the general evaluator.

The [follow-up workload](../../benchmarks/replication/refresh.md)
measures publication delays and times the five reader queries separately.
In the [native page experiment](../../benchmarks/replication/retention.md),
an ordinary snapshot held for 61,440 writes blocked no page reuse.
A column view spanning the same 60 compactions held back 24,984 pages.
The oldest native transaction determines which free pages the next
writer can reuse. Returning from the callback advanced that boundary
without changing the length of the data file.

Keep an ordinary snapshot when separate calls must share a revision.
Renewing a column view between scans can reduce storage growth when a
newer revision is acceptable. The replica still needs headroom for a
long individual scan. A per-store retention budget remains open.
