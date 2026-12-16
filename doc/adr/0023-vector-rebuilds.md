# ADR-0023 · Rebuild vector graphs outside the writer

**Proposed · [M10](../../ROADMAP.md#m10-rebuild-vector-graphs-outside-the-writer)** · [Decision records](README.md)

## Problem

In [M9](0022-persistent-search-indexes.md), changing 257 vectors in a
1,024-node graph took 1.71 seconds with persistence enabled. During
that transaction a write to an unrelated entity also had to wait.
The existing search algorithm already combines an immutable graph with
an exact map of changes. How much work can move outside the writer
without losing edits or changing the revision a reader observes?

## Decision

Keep synchronous maintenance as the default. With
[`:vector-opts {:rebuild :deferred}`](../../examples/jank/README.md#rebuilding-vector-graphs),
transactions record edits and tombstones in the existing immutable
delta, even past the usual threshold. Row and column compaction preserve
the deferred delta. `d/explain` reports `:rebuild-needed?` when its size
exceeds the larger of 64 and one quarter of the graph's node count.

The [caller](../../src/javelin/core.jank) chooses when and on which thread
to run `d/rebuild-vector-index!`. It handles one attribute per call.
An empty delta returns `:unchanged`. The [store](../../src/javelin/store.jank)
otherwise proceeds in three steps.

1. Read an immutable snapshot. Build the replacement from its live
   vectors. If the attribute has a [saved base](../../src/javelin/search/generation.jank),
   encode and checksum the replacement here. This step holds no writer,
   native read transaction or lifecycle lock.
2. Acquire the writer and read the current snapshot. Require the original
   graph and base values by identity, plus the same saved generation ID.
   A second builder can change the graph without advancing the revision.
   A save can change the generation ID without changing the graph.
   Either conflict returns `:stale` and leaves the winner intact.
3. [Rebase](../../src/javelin/search/vector_index.jank) changes onto the
   replacement and publish it with the current rows. If the delta is
   identical, install the replacement directly. Otherwise examine the
   union of entity IDs in the source and current deltas, including IDs
   that disappeared from the current delta. The result reports
   `:published` and the number of changes still in the delta.

For example, suppose the old graph holds vector A for entity 7. At
the start of a build, the delta replaces it with B. The new graph will
therefore contain B. A concurrent write restores A. That removes entity
7 from the old graph's delta, so reading only the latest delta would
lose the reversal. Checking both sets of IDs puts A on top of B.
A concurrent deletion similarly leaves a tombstone if the replacement
still contains the entity.

## Publication and recovery

The durable path stores the prepared bytes, markers for the rebased
delta and the current header, then retires the old keys in the same
DLMDB transaction. Other attributes retain their bases. One journal
frame covers publication at the current logical revision. An unsaved
index changes only the in-memory snapshot. A reader that holds an
earlier snapshot keeps its original graph and delta.

The [race tests](../../test/jank/vector_rebuild.jank) pause a builder
while another thread writes, publishes, closes the store or compacts
disk rows. [Persistence tests](../../test/jank/vector_publication.jank)
check recovery above the threshold and replay with intervening writes.
[Rebase tests](../../test/jank/vector_rebase.jank) cover reversals,
deletions and nearest-neighbor results. The [crash harness](../../benchmarks/recovery/README.md#what-survived-a-restart)
checks publication on both sides of the native commit.

## Limits

The caller must schedule maintenance. The delta can grow to include
every vector and even approximate queries score live delta entries
exactly. During construction both graphs can be live, and two builders
can duplicate work. A stale candidate is discarded without a retry.
Reopening without a valid saved base still builds from the recovered
rows. Publishing a large encoded graph still occupies the writer for
the native update and journal sync. The [benchmark](../../benchmarks/search/rebuild.md)
separates the batch acknowledgment, graph work, competing write pauses
and journal growth.

## M10 outcome on December 16, 2026

Keep deferred rebuilds opt-in. For 257 replacements in a 1,024-vector
store, [isolated acknowledgment](../../benchmarks/search/rebuild.md#one-writer)
fell from 1,526.87 ms to 6.36 ms. Publication after encoding took
0.64 ms. The two frames added 156.2 KiB to the journal, up from
135.5 KiB. The [other writer](../../benchmarks/search/rebuild.md#a-second-writer-on-the-same-store)
completed a median of 283 changes during maintenance. This experiment
does not establish whether a builder can keep pace with continuous
changes to the same vector attribute.
