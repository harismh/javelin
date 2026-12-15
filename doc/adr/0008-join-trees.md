# ADR-0008 · Reduce join trees before computing minima and counts

**Accepted · Current design** · [Decision records](README.md)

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
Simple reference cycles can use a separate [intersection operator](0017-compiled-operators.md#reference-cycles).
Other unsupported projections and join graphs use the general evaluator.

The executors budget memory by entity ID **span**, including holes.
The count planner caps the sum of real node spans at 16,777,216 IDs
and checks each reference column against that limit. It checks the
total again after resolving synthetic nodes. The minimum planner allows
536,870,912 IDs across resolved nodes for plans that require masks.
Single-column signed minima and eligible filtered pairs can scan
overlapping physical intervals directly, including sparse edited pages.
Exceeding a mask budget sends the query to the general evaluator.

The [block execution proposal](0017-compiled-operators.md) must bound
parent weights and masks across the join before these guards can change.

[Count tests](../../test/jank/count_tree.jank) exercise multiplicity
and overflow. The [SIMD comparison](../../benchmarks/JOB-bench/results/2026-12-12-jank-simd/README.md)
and [STATS-CEB count definition](../../benchmarks/stats-ceb/README.md#what-the-count-means)
document the workloads where these choices were measured.
