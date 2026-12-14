# ADR-0008 · Reduce join trees before computing minima and counts

**Draft · Current design** · [Decision records](README.md)

## Context

A movie with 20 matching actors and two matching directors contributes
40 combinations. To compute a minimum title, seeing that both groups
exist is enough. To count the full join, each group size matters.

## Current decision

For supported acyclic queries over cardinality-one typed columns, the
[semijoin reducer](../../src/javelin/query/reduce_tree.jank) maintains
candidate masks per entity variable. It passes restrictions through the
tree and evaluates minima on surviving rows. [Mask operations](../../src/javelin/query/masks.jank)
use SIMD where the layout permits it.

The [count executor](../../src/javelin/query/count_tree.jank) propagates
branch weights, multiplies independent contributions and sums at the
root. Checked integer overflow triggers arbitrary-precision evaluation.

## Consequences

Counting every entity variable avoids materializing the join. Dropping
variables may collapse several matches into one distinct result.
Unsupported projections and cyclic joins use the general evaluator.

[Count tests](../../test/jank/count_tree.jank) exercise multiplicity
and overflow. The [SIMD comparison](../../benchmarks/JOB-bench/results/2026-12-12-jank-simd/README.md)
and [STATS-CEB count definition](../../benchmarks/stats-ceb/README.md#what-the-count-means)
document the workloads where these choices were measured.
