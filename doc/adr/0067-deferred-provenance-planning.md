# ADR-0067 · Defer explanation planning

**Experiment · [M55](../../ROADMAP.md#m55-defer-explanation-planning)** · [Decision records](README.md)

[M56](0068-minimum-witnesses.md) applies the same split to reports
where several facts can tie for a minimum.

## What does a count need?

How many post and badge pairs share an author?

```clojure
[:find (count ?post) .
 :with ?badge
 :where [?post :post/author ?author]
        [?badge :badge/user ?author]]
```

Suppose each post has one author and each badge belongs to one user.
An author with 20 posts and 10 badges contributes 200 pairs. A
[weighted tree](0008-join-trees.md) can multiply the counts for each
author and sum the products. Remove `:with ?badge` and that author's
contribution drops to 20. Multiplication would now overcount. The
compiler has to settle that question before it selects an operator.

An explanation has another job. It can show the two facts that connect
a particular post and badge. Keeping the explanation current after a
badge changes owners also requires a way to find the posts associated
with either owner. A reader asking for a count from columns may never
need either operation.

[M54](0066-shared-join-graph.md) built the instructions for both jobs
on every compilation. Its native counts ran about as fast as ordinary
prepared queries, but preparing 146 STATS-CEB counts took 96–100 ms,
compared with about 6 ms for `d/prepare-q`.

## What the compiler shares

The [experimental compiler](../../src/javelin/query/provenance.jank)
checks the query shape, scalar inputs, predicates, projection and
reference graph before returning a plan. It keeps the original patterns
and the join directions. The distinct basis determines whether a count
can use all assignments. Disjunctions still go through the ordinary
query validator to check variable scope across arms.

| Request | Work performed on demand |
| --- | --- |
| Count on eligible columns | Check the current view and run the weighted tree. |
| Grouped or fused answer | Prepare the applicable typed operator and check its eligibility on this snapshot. |
| Logical fallback, support count or explanation | Turn the validated branches into a walk over facts. |
| Retained explanation | Keep the plan and the contributions of each root for this revision. |

The plan shares instructions across executions. The
[retained state](../../src/javelin/query/provenance_storage.jank) owns the
snapshot and its answers. Two readers can therefore use the same plan
and see different facts. The public `d/q` and `d/prepare-q` entry
points continue to use the ordinary planner.

## What changes on first use?

Each plan has three independent delays. One holds the instructions for
walking facts and tracing affected roots. The other two hold the
grouped count and fused pipeline templates. For the post and badge
count, a successful weighted tree leaves all three untouched.

The internal `upgrade` function returns a plan with the walk and update
paths attached. Asking again shares the same branches. Calling it on
an upgraded plan returns that plan unchanged. When a typed operator
declines, the logical evaluator uses the same mechanism. The first
such call pays for the walk. Subsequent calls can reuse it.

All three delays depend only on logical data. The compiler binds
scalar inputs at preparation, so changing a value requires a new
experimental plan. Each invocation checks its source and borrows the
current column buffers during execution. Retained results keep the
upgraded plan across ordinary edits. A schema change requires a fresh
plan before rebuilding the result.

## Correctness checks

The [planning test](../../test/jank/provenance_planning.jank) checks
when each delay runs, repeated upgrades and invalid forms. The
[column test](../../test/jank/provenance_native.jank) counts three
distinct ranks across five entities. Knowing a rank does not identify
its owner, so this query cannot count all five assignments. The fast
check requires every subject to appear in the basis. Each value must
be constant, present in the basis or determined by a single-valued
attribute. Other cases use the full dependency check from
[M54](0066-shared-join-graph.md#choose-the-work-the-answer-requires).

The [witness oracle](../../test/jank/provenance_witnesses.jank) checks
which facts each proof uses and how often. The
[retention tests](../../test/jank/provenance_storage.jank) replay edits
and check that an old snapshot still explains its original answer.

## Decision

Keep the split in the experimental compiler. In a separate profile,
ordinary query validation consumed 39.13 ms of the 80.00 ms spent
preparing 146 STATS-CEB counts in M54. Building the tree, including
the reference graph and update paths, took 14.74 ms. Deferring only
the update paths would have saved little. The new compiler also avoids
a second pass through the general validator for simple conjunctions.

The [paired benchmark](../../benchmarks/provenance/M55/README.md) ran
both versions without those profiling clocks. Initial preparation
fell from 84.38 to 24.16 ms. Including the first execution, the suite
took 501.17 ms against 566.36 ms on M54 and 491.63 ms with ordinary
prepared queries. Warm execution took 465.40 ms against 465.27 ms for
ordinary prepared queries. The planning improvement survives first use.
The native loops themselves run at about the same speed.

All 900 first answers from M55 across six passes used typed operators
and left the logical walk unbuilt. The compiler still accepts 150 of
266 forms. Both builds met the 5% warm target on 149 of them. In a
longer check of the one miss, the M24 projection, M55 took 3.687 ms
against 3.455 ms for ordinary prepared execution, a gap of 6.7%.

Asking for explanations changes the cost. The [shared owner query](../../benchmarks/provenance/M54/tools/shared_bench.jank)
matches each post with tags on posts by the same owner. On 128 posts,
M55 found 2,048 proofs for 256 distinct post and tag pairs. Moving
one post to another owner revisited 16 roots and shared the other
112 in both retained representations. Building the packed state took
22.40 ms on first use, compared with 10.06 ms for the in-memory graph.
Keep retention optional.
