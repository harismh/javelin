# ADR-0033 · Bulk-build owned projection sets

**[M21](../../ROADMAP.md#m21-bulk-build-owned-projection-sets)** · [Decision records](README.md)

## Decision

For compiler-proven unique, unlabeled, unordered projections, stage owned
tuples and their canonical Jank hashes in bounded, GC-scanned chunks.
Partition the chunks in place by successive hash digits, then construct
the ordinary Immer CHAMP nodes bottom-up. Full-hash collisions use the
set's equality operation and collision nodes. The returned value is a
standard persistent Jank hash set.

The [adapter](../../src/javelin/query/fused_projection.jank) uses the
installed Jank/Immer node constructors and accessors. It checks the
expected GC heap, transience policy, hash width, bitmap geometry and
bitmap fields. These headers are a specific build dependency. A future
Immer header change may require adapting the node construction code
before it compiles. The public Immer range constructor performs repeated
mutable insertions, so it does not provide this bottom-up construction.

## Boundaries

Small streams use the M20 transient insertion path. Staging starts only
after a full batch of 4,096 rows. On workspace exhaustion, staged values
drain once and subsequent batches use M20. No partial results escape.

The stage budget includes its chunk storage, metadata and a fixed stack
allowance. The producer batch, output tuples, final set and collector
overhead occupy additional memory. The adapter uses a batch-local
owned-string cache while copying text under the read lease. No pool
addresses survive in the result.

With this build's 16-byte entries and 16 MiB stage budget, 255 chunks
hold up to 1,044,480 result rows. Larger budgets have an absolute cap of
256 chunks, or 1,048,576 rows. Exceeding either cap drains into the
ordinary M20 transient set. The limit applies to projected rows staged,
regardless of the number of input rows scanned.

[Focused tests](../../test/jank/project_rows.jank) check real hash
collisions, partial final batches and overflow drains, equality, hashing,
transient updates, collection, compaction and close.

## Results

In the [scored comparison](../../benchmarks/relations/bulk-projection.md),
the million-reading projection improved from 310.4 to 101.0 ms warm
and managed allocation fell from 195.5 to 122.7 MB. The filtered join
improved 1.44× and the held-out chain 1.90×. Sampled whole-process
projection peak fell from 1,261.0 to 1,228.1 MiB. Small streams retain
the M20 path, and larger streams can fall back when staging fills.
