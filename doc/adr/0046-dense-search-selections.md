# ADR-0046 · Select dense search joins in bounded blocks

**[M34](../../ROADMAP.md#m34-dense-search-selections)** · [Decision records](README.md)

## Decision

Represent dense, bounded sets of search-selected entity IDs with query-local
byte masks. Limit the span to 65,536 IDs and require at least one selected ID
per eight positions. Apply required attribute presence and supported local
predicates to the mask before following forward references. Materialize
bindings only for surviving rows. Sparse or widely separated IDs retain the
point-probe path. Forward joins also retain point probes through 512
candidates. On dirty snapshots without a current fixed-width delta, require
at least one quarter of the smallest required root attribute's base
population. Missing or nonpositive population statistics retain probes.
Clean snapshots and current fixed-width deltas retain the bounded selection
rule without this additional coverage check.

The same scoped selection primitive supports typed block scans and dense
grouped reductions. For eligible grouped queries, scan incoming references in
bounded blocks and accumulate counts by selected root before reading group
keys. Preserve the grouped planner's proof of the count basis. The caller
holds the immutable column read scope until all masks and counters have been
consumed and released.

Search ranking finishes at its original scope before membership tests.
Expressions with user functions remain in ordinary evaluation. Unsupported
bindings, incomplete column views, result windows and unbounded domains use
the existing paths. Conditional explain information describes eligibility
without executing a search. Execution traces identify the route actually used.

No query syntax, storage format or public hint changes are required.

## Validation

The dense forward and grouped tests compare against general evaluation and
forced scans, exercise prepared inputs, different densities, edits and retained
snapshots, and inspect actual route traces. The full regression inventory
includes the all-disk compiler property sweep and recovery tests.

A provisional alternating same-process crossover study on the dirty fixture
measured 35.700 ms for dense selection and 28.312 ms for point probes at 768 roots
out of 5,000. At 1,024 roots the paths tied at 36.820 and 36.987 ms.
The final guarded run measured 36.855 and 40.409 ms at 1,280 roots,
and 6.816 and 20.404 ms for 924 of 1,000 roots. These observations informed
the conservative quarter-coverage rule. The [M34 evidence](../../benchmarks/analytics/results-m34/)
contains the crossover records.

The initial full regression passed 117 calls over 111 Jank files, the
100-case all-disk sweep and recovery checks. The final routing guard was
checked with focused dense, sparse, search, grouped and planner tests.
The [initial](../../benchmarks/analytics/results-m34/qa-initial/) and
[final](../../benchmarks/analytics/results-m34/qa-final/) records identify
the tested source and test revisions.

## Scored comparison

At 5,000 films, broad forward joins measured 136.341 ms on M33 and
51.718 ms on M34. Broad grouping measured 84.888 and 31.371 ms.
Datalevin measured 8.780 and 9.538 ms respectively, and remains faster
on both shapes. Broad document search alone changed from 17.419 to
18.286 ms. Sealed process peak fell from 256.704 to 206.290 MiB, compared
with 862.330 MiB for Datalevin. The
[M34 study](../../benchmarks/analytics/M34.md) records the complete
comparison, validation and process footprint.
