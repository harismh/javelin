# ADR-0031 · Fuse typed projection batches

**[M19](../../ROADMAP.md#m19-fuse-typed-projection-batches)** · [Decision records](README.md)

## Decision

Use the existing typed batch producer for eligible ordinary relation
projections. Compile slot readers and a projection strategy from snapshot
metadata. Unordered unique projections stream directly into owned results.
Other projections use a bounded hash table for the projected `:with` basis
and a bounded heap for eligible ordered windows. Decode strings only when
emitting results. All borrowed addresses remain inside the read lease.

The [implementation](../../src/javelin/query/fused_projection.jank) keeps
planning, result construction and cleanup in Jank. Native primitives perform
bounded hash, comparison and heap operations on the typed buffers. String
equality uses content across pools, and ordering follows the evaluator's
UTF-16 order. The existing M18 path handles unsupported shapes and retries
after a private reduction exceeds its budget.

## Boundaries

The fused path supports the typed row source's scalar and reference types.
It requires a complete projected order or source key for ordered execution.
Large windows retain M18's external-sort route. A hash table or heap that
cannot fit the configured stage budget declines before returning results.
The projection and `:with` basis may contain at most 32 distinct variables.
The producer's fixed 4,096-row batch is allocated separately from the
stage budget. The hash path preallocates the greatest power-of-two table
that fits the remaining budget and accepts up to 75% occupancy. The
bounded heap is used for unique, small ordered windows. These allocations
can make small duplicate-heavy queries use more native memory than their
input size would suggest.
Returned collections still occupy memory. The plan describes eligibility
and reports that runtime fallback remains possible.

[Focused tests](../../test/jank/project_rows.jank) cover direct and prepared
queries, distinct and `:with` semantics, UTF-16 boundaries, embedded NULs,
retained snapshots, compaction, close, and a retry after a full batch.
See the [measured comparison](../../benchmarks/relations/late-materialization.md)
for results and limitations.
