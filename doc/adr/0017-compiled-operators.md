# ADR-0017 · Compile more operators directly to jank

**Proposed · [M4](../../ROADMAP.md#m4-compile-more-datalog-to-jank)** · [Decision records](README.md)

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

## Execution across blocks

Pass a block's first entity ID, row count, presence bits and typed values
to each generated loop. Iterate populated ranges from the
[generation directory](0014-revision-bound-storage.md). Start with 65,536
IDs per storage block. Compare smaller execution batches within each
block and vary the storage size independently. At that starting size a
byte mask costs 64 KiB, a bitmap 8 KiB and a single array of 64-bit
weights 512 KiB. Measure the whole working set.

Child rows in different blocks can reference the same parent. Route
contributions to the parent's block and sum them per parent and branch
before multiplying independent branch weights. Keep overflow checks and
bound the number of resident parent blocks. For minima, propagate
candidate restrictions across block boundaries before reducing results.
Keep the [current span guards](0008-join-trees.md) until these paths
can bound memory and agree with the general evaluator.

For grouped strings, compare dictionary IDs with direct string comparisons.
Two blocks can assign the same ID to different strings. Translate local
IDs to shared keys or compare the underlying values before merging groups.

## Acceptance

Compare with the evaluator on small generated datasets and independent
answers on the [M4 workloads](../../ROADMAP.md#m4-compile-more-datalog-to-jank).
Cover missing fields, duplicates after projection, empty groups,
overflow, skew, cancellation and spill cleanup. Include sparse IDs above
the current span limits, a parent shared across blocks, groups that span
dictionaries and a partial final block. Show selected operators and
reasons for fallback in `d/explain`.

Measure cold compilation and warm execution separately. Report how many
executions repay compilation, plus memory, spill bytes and plan reuse.
A separate intermediate language would need a demonstrated limitation
of direct jank generation.
