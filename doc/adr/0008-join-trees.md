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
On the original layout the count planner checks the sum of real node
spans and each reference column against a limit of 16,777,216 IDs. It
checks the total again after resolving synthetic nodes. The minimum
planner allows 536,870,912 IDs across resolved nodes for a single set
of masks. Eligible signed minima can scan overlapping intervals directly.

On [segmented columns](0051-segmented-columns.md#bound-work-in-the-tree-operators),
eligible trees can split the work into disjoint windows. The count
executor shares a budget of 16,777,216 IDs across the aliases in one
window. The minimum executor uses 134,217,728 IDs. A window can cross
several [physical intervals](0052-segment-traversal.md), including
pages from later transactions. When a single reference connects two
large domains, a [packed selection](0053-query-locality.md) can let
every source window share one set of eligible targets. Trees outside
the supported bounds fall back to the general evaluator.

[Count tests](../../test/jank/count_tree.jank) exercise multiplicity
and overflow. The [SIMD comparison](../../benchmarks/JOB-bench/results/2026-12-12-jank-simd/README.md)
and [STATS-CEB count definition](../../benchmarks/stats-ceb/README.md#what-the-count-means)
document the workloads where these choices were measured.
