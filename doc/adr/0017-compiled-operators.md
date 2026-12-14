# ADR-0017 · Compile more operators directly to jank

**Draft · Proposal for [M4](../../ROADMAP.md#m4-compile-more-datalog-to-jank)** · [Decision records](README.md)

## Context

[Current kernels](0009-jank-compilation.md) already reuse generated
code across columns and parameter values. The next question is where
combining operators saves enough execution time to pay for compilation
and intermediate storage.

## Proposal

Keep the planner responsible for semantics and access paths. Generate
jank forms from validated physical operators. Supply values, column
blocks and index candidates from the [execution snapshot](0014-revision-bound-storage.md)
at call time. Key compiled functions by shape, types, widths and relevant
semantics. Keep an ahead-of-time or general path for a cold, unsupported
or incompatible plan.

Start with a grouped count over the [film join](../../README.md#query-planner).
Two directors and 20 actors contribute 40 pairs but only one distinct
film. Prove which variables determine multiplicity before reusing
branch weights. Then test three extensions.

1. Choose a selective AVE seek or dense scan using cardinality estimates.
   Share the revision and candidate IDs across both operators.
2. Use offsets and packed values for `:db.cardinality/many`. Compare
   intersecting sorted postings with ordinary join plans for triangles.
3. Push down ordering and limits only when collation and distinctness
   allow it. Bound intermediate memory and spill partitions when needed.

## Acceptance

Compare with the evaluator on small generated datasets and independent
answers on the [M4 workloads](../../ROADMAP.md#m4-compile-more-datalog-to-jank).
Cover missing fields, duplicates after projection, empty groups,
overflow, skew, cancellation and spill cleanup. Show selected operators
and reasons for fallback in `d/explain`.

Measure cold compilation and warm execution separately. Report how many
executions repay compilation, plus memory, spill bytes and plan reuse.
A separate intermediate language would need a demonstrated limitation
of direct jank generation.
