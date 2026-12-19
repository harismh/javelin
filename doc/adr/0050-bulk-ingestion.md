# ADR-0050 · Reuse ordering during bulk ingestion

**[M38](../../ROADMAP.md#m38-bulk-ingestion)** · [Decision records](README.md)

## Context

The [search benchmark](../../benchmarks/analytics/unified_search.cljc)
first transacts the typed facts into a temporary store, exports the
columns and imports them into a durable database. It then transacts
the documents and vectors in batches of 500. A profile of M37 traced
most of the load time to two operations. Sorting facts repeatedly
encoded the same keys. Each automatic vector rebuild reinserted
every earlier movie into the graph.

Keep the transactions, their validation and the point at which each
revision becomes visible. Reuse order when the current snapshot can
establish it. No caller needs to promise sorted input.

## Export facts in entity, attribute, value order

The [EAV key](../../src/javelin/index.jank) starts with a fixed-width
entity ID in signed order. The attribute encoding identifies where
the value begins. Two facts with different entity IDs can therefore
be ordered without looking at their attributes or values.

For an unfiltered `d/datoms` read of an eligible in-memory snapshot,
[enumerate the entities](../../src/javelin/core.jank) in numeric order.
Rank the schema's attributes by their encoded keys and visit only the
attributes present on each entity. Within a multivalued attribute,
encode each value once and sort by those bytes. Single values need
no comparison. The output includes attributes marked `:db/noindex`.

The optimization requires a complete entity map and supported scalar
types. Filtered reads, other index orders, column views and unsupported
schemas keep the existing paths. The [exporter](../../src/javelin/columns/ingest.jank)
still validates the stream and the importer still checks both passes
before publishing the column directory.

## Extend a vector graph built in ID order

The [HNSW builder](../../src/javelin/search/vector_index.jank) inserts
nodes in ascending ID order. Inserting a node can update links on
older nodes, but it can only visit nodes already inserted. If the next
batch contains exclusively higher IDs, the old graph is the exact
intermediate state of a fresh build. Sort the new IDs and continue
insertion from that state. Persistent maps let the new revision
replace links while readers keep the previous graph.

The builder records the largest inserted ID in graph metadata. It
checks every pending change when a rebuild is due. A deletion,
replacement, lower ID or missing proof requires a full build.
Incremental repairs clear the proof. A graph restored from disk also
lacks it. The metadata carries no reference to an older graph and
does not change the saved format. Rebuild thresholds and the rules
for querying pending edits stay the same.

## Index text with the same token boundaries

For all-ASCII strings up to 64 KiB, the [analyzer](../../src/javelin/search/analyzer.jank)
can read bytes directly. Its separator table comes from the existing
predicate. It lowercases ASCII letters, skips tokens of 128 or more
UTF-16 code units and returns owned strings. A larger input or a
single non-ASCII byte sends the entire string to the streaming Unicode
analyzer. This bounds the size of the temporary token vector. Both
paths share stop-word removal, term frequencies and ranking.

## Verification

- [EAV ordering](../../test/jank/canonical_datoms.jank) compares against
  the full binary key sort, checks saved facts and reads an earlier
  snapshot after edits.
- [Vector construction](../../test/jank/vector_append.jank) compares
  graph contents, frozen bytes and exact and approximate searches with
  a fresh build. It covers gaps, replacements, deletion and reopening.
- [Text indexing](../../test/jank/fulltext_index.jank) compares the
  analyzer paths across all 128 ASCII values, boundary lengths and
  multilingual text.

In the [5,000-film profile](../../benchmarks/analytics/results-m38/diagnostics/README.md),
reading facts in EAV order took 336 ms, down from 6,252 ms. Six graph
compactions inserted 4,000 nodes in total, down from 12,000. Both
versions finished with 4,000 nodes in the graph and the same 1,000
pending vectors to check exactly. Graph compaction still took 1.29 s,
about 44% of the instrumented load.

The [M38 study](../../benchmarks/analytics/M38.md) measures end-to-end
load time and peak footprint separately with the profiling hooks off.
