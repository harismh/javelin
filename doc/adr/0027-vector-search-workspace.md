# ADR-0027 · Use a private workspace for graph search

**[M15](../../ROADMAP.md#m15-reduce-vector-repair-traversal-cost)** · [Decision records](README.md)

## Decision

Keep HNSW traversal and link selection in jank. Each layer search owns
temporary native min and max heaps and a set of visited signed entity IDs.
The workspace stores only distances and IDs. It borrows no mutable graph
state and is destroyed when the search returns. The search returns ordinary
immutable ranked results.

Heap order compares float32-rounded distances, then entity IDs. The
frontier and stopping rule retain the existing construction and search
widths. Initial heap reservation is capped at 64 entries; the heaps can grow
as needed. This avoids reserving a caller's potentially large search width
for a small graph.

The [implementation](../../src/javelin/search/vector_index.jank) keeps the
stored graph and repair format unchanged. The workspace never becomes part
of a published generation or a retained snapshot.

## Consequences

Layer searches avoid allocating a persistent sorted set and repeatedly
copying heap and visited collections. Native scratch space grows with the
visited frontier and is released after each layer search. The change adds a
small C++ interop dependency on standard containers.

Full-generation rollover still rebuilds or restores a complete graph.
This decision changes layer-search overhead and leaves that fallback in place.

The M14 seed failure reported a non-indexable sorted set. Its precise
origin was not captured in the stack trace. A later M15 seed attempt failed
with an unknown raw jank value while the driver destructured sorted seed
entries. That stack contained no graph frames. The driver now constructs
the same batches by entity ID. Neither trace establishes the underlying
runtime cause. The new frontier removes sorted sets from layer search.
[Focused tests](../../test/jank/vector_incremental.jank)
compare the traversal against an independent ordered-list reference,
including ties, sparse IDs, layers, singleton graphs and oversized widths.
They also exercise heap growth and pruning behind a rejected neighbor.
The [maintenance experiment](../../benchmarks/search/vector-maintenance.md)
measures repair and replica traffic.

At 1,024 vectors, M15 admitted all 64/s writes and 2,521–2,560 of
2,560 writes at 128/s. In the corrected 4,096-vector trials it also
admitted all 64/s writes, and admitted 2,481 and 2,558 of 2,560 at
128/s. M14 admitted 1,564 and 1,566 at 128/s on the larger graph.
One M15 trial ended with a served gap of 47 commits after a full
rollover. Its final drain took 12.42 ms. These trials include different
amounts of accepted work.
