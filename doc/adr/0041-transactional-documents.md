# ADR-0041 · Transactional document indexes

**[M29](../../ROADMAP.md#m29-index-transactional-documents)** · [Decision records](README.md)

## Decision

Publish an immutable index for each declared Idoc attribute alongside the
snapshot revision. Index typed scalar leaves by their map path and value.
Omit array positions from indexed paths to support implicit array traversal.
Keep a reverse set of terms per entity so a transaction can update the
affected documents and share unchanged postings with retained snapshots.

Numeric values use persistent balanced AVL trees per path and scalar type. Equality
descends to the value and range queries descend to the bounds. Integer and
floating-point values remain distinct. Repeated leaves contribute one entity
to a posting. Explicit array positions use the same postings as a superset
and are verified against the document. Conjunctions can require verification
when different array elements supply different leaves. Paths with one wildcard
select matching path keys and then use their typed postings. Wildcards
require verification. More complex wildcard paths retain the matcher fallback.

## Lifecycle

Ordinary transactions, simulated transactions and incremental replica
refresh advance indexes from the final affected rows. Aborted transactions
leave the published snapshot untouched. Row compaction advances the index
revision while preserving older snapshots.

Document indexes are derived in memory and rebuilt from authoritative rows
on open. The existing durable search generation continues to save full-text
and vector indexes only. A durable document format is deferred to M30.

## Query behavior

The standard `idoc-match` relation uses eligible postings to narrow entities.
ID-only results can avoid fetching documents when membership is exact.
Queries requiring document values fetch them from the same snapshot.
Unsupported forms and missing or stale indexes use the existing matcher.
Explain reports the chosen search strategy and fallback reason. Candidate
counts and document fetches can be inspected through the Idoc trace.

## Validation

[Index lifecycle tests](../../test/jank/idoc_index.jank) cover retained
snapshots, transaction aborts, compaction, reopen, replication and numeric
tree updates. [Query tests](../../test/jank/idoc_query.jank) compare indexed
results with the scan path. The [document study](../../benchmarks/idoc/README.md)
records query and write costs against M28 and Datalevin.

The study used two processes per engine per size and 24 timed queries per
shape per engine per size. At 10,000 documents, median times in M28, M29 and
Datalevin order were 38.888, 6.353 and 1.407 ms for bounded ranges. Recursive
wildcards took 704.586, 67.085 and 1.315 ms. M29 remained slower than
Datalevin on five of six shapes at this size.

Across sizes, 260 M29 exact ID traces fetched zero documents. At 10,000
documents, load took 461, 1,693 and 906 ms and reopen took 782, 2,039 and
74 ms in the same engine order. Median sealed-phase peak physical process
footprint was 486, 916 and 854 MiB, including the runner and oracle.
