# ADR-0044 · Unified search and analytical execution

**[M32](../../ROADMAP.md#m32-unified-search-and-analytical-execution)** · [Decision records](README.md)

## Decision

Use search results as candidate entity IDs for typed column joins and grouped
counts. Recognize document matches alongside text and vector searches. Finish
each ranked search at its own requested limit before testing document
membership. A filter never refills a ranked result.

Follow scalar references in either direction when the current snapshot has
exact postings for an incoming edge. Unify bound values and preserve one row
per matching incoming entity. Grouped counts retain their ordinary basis,
including variables in :with. Use the general evaluator when the shape,
index revision, snapshot or access path cannot be verified.

Exact document postings can supply IDs without fetching documents. Correlated
and positional conditions still require verification where postings alone
cannot establish a match. Preserve existing projections and search options.
Explain describes the selected access path without running searches.

All physical access is scoped to the same published snapshot. Prepared
queries resolve indexes and columns again for each execution. Bound incoming
expansion is limited and can fall back to the general evaluator. No public
query syntax or options change.

## Validation

The [unified search tests](../../test/jank/unified_search.jank) compare
general and prepared queries, grouped counts, explain plans, correlated
matches and retained snapshots. Existing [hybrid](../../test/jank/search_hybrid.jank)
and [group access](../../test/jank/group_access.jank) tests cover ranked
limits, reference access and fallback behavior.

The [M32 study](../../benchmarks/analytics/M32.md) records the measured
workloads and costs.

## Results

Twelve trials passed 2,964 timed-result checks against the fixture oracle.
At 5,000 films, broad document grouping fell from 196.835 to 87.918 ms.
Three-search grouping fell from 275.667 to 27.386 ms for one film and two
credits. Text/document and vector/document grouping rose from 2.080 to
22.992 ms and 5.972 to 31.388 ms. Sampled sealed process footprint rose
from 208.1 to 256.9 MiB.

The grouped path prepares a typed column view before probing even a small
candidate set. The fixture's document and vector additions can also require
replacement inspection during column preparation. These are possible
contributors to the regressions. The study measured whole-query latency
and access paths without timing individual stages.

After a separate untimed vector replacement, Datalevin's approximate
neighbors differed from the exact oracle in four query shapes. Both
Javelin versions passed the exact and retained-snapshot checks.
