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

Start with a grouped count over a film join, which has the same shape
as the [Pokémon and item pairings](../../README.md#grouped-counts-across-blocks).
Two directors and 20 actors contribute 40 pairs but only one distinct
film. Prove which variables determine multiplicity before reusing
branch weights. Then test three extensions.

1. Choose a selective AVE seek or dense scan using cardinality estimates.
   Share the revision and candidate IDs across both operators.
2. Compare intersecting sorted postings with ordinary join plans for
   triangles over multivalued references.
3. Push down ordering and limits only when collation and distinctness
   allow it. Bound intermediate memory and spill partitions when needed.

## Grouped count prototype

The [planner](../../src/javelin/query/group_plan.jank) accepts one
`count` or `count-distinct` over an entity variable. Group keys must
come from a single root. The planner starts with the group keys, counted
entity and, for `count`, the `:with` variables. It follows cardinality-one
references from each known entity. If the resulting subtree is connected
and determines the root and all required values, the remaining branches
only test existence. Otherwise the general evaluator deduplicates tuples.

[Generated loops](../../src/javelin/query/count_kernel.jank) read incoming
reference leaves with an optional presence field and an optional signed
integer upper bound. The shape includes reference width and predicate.
Prepared queries cache scalar binding slots. Each invocation obtains the
columns, cutoff and any ranked root IDs from the requested revision.
Dynamic runtimes can use `(d/prepare-q db form {:compile :jit})` to compile
the loop on demand. The default implementation selects an ahead-of-time
loop generated from the same form.

The [block reducer](../../src/javelin/query/block_counts.jank) visits up to
4,096 positions per batch and sums incoming contributions in a sparse map
per branch. Independent branches multiply only after all their batches
finish. Counts promote beyond 64 bits. [Grouping](../../src/javelin/query/grouped.jank)
compares decoded strings across pools. Ordering, offsets and limits apply
after grouping.

`d/explain` reports `:grouped-count`, the chosen branches and their cache
state, existence checks, search indexes and execution limits. Planning
failures carry `:typed-fallback-reason`. At runtime, exceeding 1,048,576
live parent entries, 1,048,576 candidate IDs or 67,108,864 scanned
positions discards partial results and retries in the general evaluator.
These limits cover the join reducer. Search hits, results and the general
evaluator can still grow with the data.

## Choosing probes or scans

The [access planner](../../src/javelin/query/group_access.jank) makes a
fresh decision for each incoming leaf directly attached to the grouping
root. It uses ranked hits, the smallest required equality in the published
AVE index, or a bounded pass over root masks. Ranked hits can also be
intersected with an equality. The mask pass considers at most 1,048,576
physical positions. It buffers up to 16,384 matching IDs for count-only
VAE lookups and up to 8,192 for other probes. Gaps between pages cost no
positions. Only a completed mask pass proves that every selected root
satisfies all root predicates.

[Probes](../../src/javelin/query/probe_leaf.jank) require exact incoming
references from the same revision. Transactional reads borrow the
published VAE with the columns. Bulk reads can use a prepared reference
file after validating its contents against the column on first use. An
absent or invalid file leaves the scan available. Planning a grouped query
never builds a new reverse index.

For an unrestricted reference leaf, the posting count gives the weight.
Additional predicates or presence checks require reading children. Estimate
the work in sequential reference rows and scan once it reaches the size of
the reference column. The initial weights are 4 per VAE lookup, 9 per
mapped count, 24 per filtered mapped lookup and 12 per child inspected.
These are heuristics from the [STATS-CEB sweep](../../benchmarks/stats-ceb/README.md#probes-and-scans-for-grouped-counts).
They exclude first-use validation and garbage collection.

`d/explain` shows the candidate source in `:root-access` and the choice
for each leaf in `:leaf-access`. It reports `:adaptive` when the decision
depends on running a search or a mask pass. The [differential tests](../../test/jank/group_access.jank)
compare the resolved choices with forced probes, forced scans and the
general evaluator.

## Grouped counts on multivalued attributes

The [packed count operator](../../src/javelin/query/many_count.jank)
accepts up to 12 patterns on one entity or one incoming multivalued
reference and its target. Group keys belong to the target in a join.
For a single unfiltered pattern grouped by entity, the operator can
subtract adjacent offsets to count values. This shortcut excludes doubles.
`d/explain` reports `:strategy :packed-many` and `:offset-count?`.

Other eligible counts visit the bindings and deduplicate across pages.
For `count`, retain the group key, counted value and `:with` variables.
For `count-distinct`, retain just the group key and counted value.
If the packed operator visits more than 67,108,864 entities and values,
it discards partial counts and retries in the general evaluator. Direct
offset counts skip the distinct table and emit one count per owner.

## Group memory and ordered limits

The [external reducer](../../src/javelin/query/spill.jank) combines equal
keys in memory, then flushes sorted runs to a private scratch directory.
It merges runs in batches, adding integer weights exactly. A distinct
count first combines its full projected bindings across runs. Only then
does each unique binding contribute one to its group. The two stages can
spill independently. Reducer completion, early termination and exceptions
all release the scratch directory.

The default budget is 16 MiB of estimated records **per stage** with up
to eight merge inputs. Each input also holds one pending record. Sort
scratch, runtime allocations, join state and the returned relation cost
additional memory. A single record larger than its budget raises an
error. Tests force [multi-pass merges](../../test/jank/spill.jank) and
check [distinct counts across runs](../../test/jank/group_spill.jank).

For a positive ordered limit, a [max heap](../../src/javelin/query/top_k.jank)
retains the first `offset + limit` tuples according to the query comparator.
Encounter order breaks ties. A plain variable projection tracks duplicates
only among retained tuples. An evicted tuple cannot beat the new cutoff.
Expressions, `:with` and `:having` retain their projection semantics before
windowing. Typed groups enter the heap as their counts become final.

## Filtered arithmetic and existence

The [sum operator](../../src/javelin/query/filtered_sum.jank) accepts a
single entity with scalar long attributes, literal comparison bounds and
one binary `+`, `-` or `*` expression. Requiring exactly the entity in
`:with` preserves equal results from distinct entities. A mask covers
at most 65,536 positions. The loop reads both operands only where their
physical slices overlap and the required values are present. A subtotal
overflow retries that slice with arbitrary precision. If the individual
binary operation can overflow the evaluator's integer width, the operator
defers the query to the general evaluator to preserve its semantics.

The [existence operator](../../src/javelin/query/group_exists.jank)
compares two scalar long attributes on a child with one reference to a
parent. For eligible predicates and a parent span of at most 1,048,576 IDs,
it filters a parent mask, then marks surviving parents from every matching
child block. Only after the last block does each marked parent contribute
one to its group. Larger spans and additional child predicates use the
spillable distinct basis. A scan above 536,870,912 positions retries in
the general evaluator. `d/explain` reports `:strategy :cross-column-exists`
with `:existence :root-mask` or `:existence :distinct-basis`.

## Composing a row source and an aggregate

The [planner](../../src/javelin/query/planner.jank) keeps a successful
specialized plan. Before returning to the evaluator it can connect a
[typed row source](../../src/javelin/query/row_source.jank) to an
[aggregate](../../src/javelin/query/aggregate.jank). A prepared
[template](../../src/javelin/query/pipeline.jank) separates patterns,
predicates and arithmetic bindings. Each call substitutes scalar inputs
and borrows only the referenced columns from the requested revision.
The physical plan lives inside that read. Explain reports the source,
its root, the row basis, arithmetic bindings, aggregate functions and
ordered limit.

The source requires one directed tree with at most 24 patterns. It
assigns a slot to each binding, pushes eligible scalar filters into
4,096-position masks and checks other comparisons as soon as their
inputs are bound. A selective downstream predicate can build a set of
at most 65,536 eligible IDs. Each reference step hands the next step an
immutable vector. Siblings share their parent's bindings. An unbound
multivalued destination extends the unique row key. A literal or wildcard
only tests membership or presence.

The aggregate compiles slot readers and chains of binary integer
operations into jank functions. Ordinary arithmetic follows the evaluator.
The promoting operators `+'`, `-'` and `*'` preserve wide intermediate
values. Multiple sums, means, minima, maxima and counts share the stream.
If the projection and `:with` retain the unique row key, each group can
merge partial states. Otherwise the spill reducer first deduplicates
the projected basis across runs. Averages divide the merged sum by
the merged count. Completed groups feed the existing result window.
Explicit ordering takes precedence over group keys used to break ties.

Cycles, repeated field bindings, unsupported expressions and `:having`
remain with other operators or the evaluator.

## Fusing arithmetic and aggregation

The [batch planner](../../src/javelin/query/fusion.jank) checks whether
the projected basis preserves every row. It then asks both the source
and the aggregate to lower their operations to typed slots. A successful
plan reports `:kernel :fused-batch` in `d/explain`. The planner still uses
the row path for distinct projection, extrema and unsupported predicates.

The [scan](../../src/javelin/query/fused_rows.jank) walks a directed
reference tree, checking filters when their operands are available.
Each matching binding occupies a row in a reusable batch of up to 4,096
rows. Integer and reference slots contain their values. String slots
point to length-prefixed bytes in the current snapshot. The read lease
covers the last group emitted, so string keys remain valid after the
reader recycles a batch. Returned strings own their bytes.

The [reducer](../../src/javelin/query/fused_aggregate.jank) executes
arithmetic and updates group state in one pass over each batch. A sum
and an average of the same expression share a total. The group table
uses open addressing and compares strings by content. The aggregate
budget covers the table, its occupied bucket list and the arithmetic
workspace. The scan buffer and returned relation are separate.

For a bounded ordering on integer keys, counts and sums, the reducer
ranks occupied buckets before building result rows. It resolves the same
output columns and tie breakers as the [row window](../../src/javelin/query.jank).
Each heap entry is an index into the first-seen list. The reducer charges
the ordering descriptors and up to 8,192 indices to the aggregate
budget. Only the rows after the offset and within the limit need boxing.
Text or average sort keys and larger windows use the existing row window.
[Window tests](../../test/jank/fused_aggregate.jank) compare both paths.

If a calculation needs wider arithmetic or the group table exceeds its
load limit, the reducer discards the entire attempt. The row path restarts
on the same revision and can spill groups or promote integers. Other
errors propagate. [Integration tests](../../test/jank/pipeline.jank)
force a retry after accepting the last batch, run prepared queries across
revisions and check results after compaction.

## Reference cycles

The [cycle planner](../../src/javelin/query/cyclic.jank) recognizes a single
ring of three to eight reference patterns with optional ID comparisons.
It prefers a bound start, then an available closing intersection, then
a packed count if eligible, then the smaller starting column. It evaluates
each comparison when its operands become available. The final step
intersects two neighbor lists or tests membership in the snapshot's
VAE set. When the closing reverse index is missing the operator can
probe a forward edge. It never assumes that a reference is symmetric.

Up to 4,096 decoded neighborhoods totaling at most 65,536 IDs can be
reused during one traversal. Live adjacency lists, including a large hub,
are separate from the aggregate budget. [Cycle tests](../../test/jank/cyclic.jank)
cover incoming and outgoing edges, projection, optional reverse files,
prepared queries, retained snapshots and compaction.

For a [directed triangle](../../src/javelin/query/triangle.jank) with a
count grouped by the first vertex, the planner checks that all three
variables belong to the projected basis. It accepts an ascending chain
of ID comparisons or no comparisons. The first two edges must be packed
multivalued references. The closing edge needs a reverse index and a
source span of at most 1,048,576 IDs. A query-local array uses the first
vertex ID to mark its incoming neighbors, so the next vertex can reuse
the same array without clearing it. The inner loop reads 32- or 64-bit
references directly. Up to 4,096 owner ranges can point into the pinned
pages until the read ends. Other cycle shapes retain the usual traversal.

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
