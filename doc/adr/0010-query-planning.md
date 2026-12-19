# ADR-0010 · Use one planner for execution and explanation

**Accepted · Current design** · [Decision records](README.md)

## Context

An ordinary snapshot can refer to a store with typed columns. A plan
chosen solely from query shape could silently read a newer revision
or scan millions of rows for a selective lookup.

## Current decision

[The planner](../../src/javelin/query/planner.jank) considers prepared
projections, indexed probes, typed minimum or count plans and general
evaluation. A supported query may borrow columns when the supplied
snapshot matches the published view and pinned store header.
[The lease](../../src/javelin/store.jank) covers execution and releases
native resources before a fallback runs.

A retained or simulated value keeps its own data. A selective probe can
stay on AVE. `d/explain` reports the selected plan and, when applicable,
`:typed-fallback-reason`. [ADR-0049](0049-costed-search-access.md)
describes decisions deferred until search returns its candidates and
the optional execution report from `d/explain {:run? true}`.

## Consequences

The dispatcher protects snapshot identity. Combining an index probe and
a typed join inside one plan still requires a shared visibility check.

[Planner tests](../../test/jank/query_planner.jank) exercise selection
and fallback. On a [compacted STATS-CEB store](../../benchmarks/stats-ceb/results/2026-12-13/planner/README.md)
the median automatic-to-explicit time ratio was 1.003× across 72 pairs.
This excludes opening the connection and covers a clean base.
