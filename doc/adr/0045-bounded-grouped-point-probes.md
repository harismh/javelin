# ADR-0045 · Bound selective grouped counts

**[M33](../../ROADMAP.md#m33-bounded-selective-grouped-counts)** · [Decision records](README.md)

## Decision

For search-selected roots with one incoming reference leaf, try a bounded
point-probe reduction before preparing a full typed overlay. Reuse the
grouped planner's tree and count-basis proof. Read required scalar cells
through the current snapshot's scoped probes and use the checked
publication's exact incoming postings. A replacement shadows the whole
base row, including removed attributes and entities beyond the base bounds.

Limit the path to 512 selected IDs and 8,192 incoming children, or 2,048
when child predicates require individual reads. Check fan-out before
emitting any contributions. Count-only leaves use posting cardinalities.
Unsupported predicates, missing indexes, unavailable snapshots and excess
fan-out return to the existing overlay and block path. Broad document roots
continue through the block path. Search windows, count bases and result
windows retain their usual semantics.

Explain reports the conditional path and its limits without executing the
search. Execution traces report the path actually used. No query syntax,
storage format or public options change.

## Validation

The [unified-search tests](../../test/jank/unified_search.jank) compare
point results with general evaluation and forced scans, including count
distinct, result windows, replacement-only IDs, retained snapshots, a
forged caller index, fan-out fallback and a transition to broad roots.
The tests also check that the sparse path avoids preparing the full overlay.
The full correctness inventory passed 115 calls over 109 Jank test files.
The six- and 100-case property sweeps covered 37 compiler families, and
the recovery suite verified 96 abrupt exits and repeated restores.

The M32 stage profile identified replacement inspection and patch derivation
as the dominant costs for selective groups. In the clean-column crossover,
512 roots took 3.269 ms with point probes and 3.692 ms with adaptive
execution for count-only leaves. Filtered leaves took 6.500 and 8.885 ms.
At 768 roots filtered point probes took 11.319 ms against 10.291 ms for
adaptive execution. These measurements inform conservative limits and are
specific to the tested fixture and machine. The [M33 study](../../benchmarks/analytics/M33.md)
records the stage profile and matched comparison.

The matched comparison passed 2,964 timed-result checks. At 5,000 films,
text/document grouping fell from 21.422 to 1.491 ms and filtered
vector/document grouping from 28.954 to 4.766 ms. Ranked grouping fell
from 21.273 to 1.529 ms, three-search grouping from 25.991 to 4.344 ms,
and selective document grouping from 23.068 to 7.104 ms. Broad grouping
used the existing block path and measured 86.445 and 78.671 ms. At 1,000
films it measured 8.399 and 8.523 ms. Sampled sealed process footprint at
5,000 films measured 256.6 and 257.1 MiB.

In a separate untimed vector replacement, Datalevin's approximate results
differed from the exact oracle in four query shapes. Javelin's exact and
retained-snapshot checks passed.
