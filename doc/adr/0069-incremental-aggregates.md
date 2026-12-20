# ADR-0069 · Maintain aggregates across revisions

**Experiment · [M57](../../ROADMAP.md#m57-maintain-aggregates)** · [Decision records](README.md)

[M58](0070-aggregate-builders.md) changes how the engine builds these
indexes and separates the cost of a transaction from the work a reader
does after it commits.

## Two drivers trade scores

Consider two reports over the same ratings.

```clojure
[:find (count ?score) (sum ?score)
 :where [?driver :driver/rating ?score]]

[:find (min ?score)
 :where [?driver :driver/rating ?score]]
```

With these projections each distinct score contributes once. Including
`:with ?driver` in the first query would count each driver separately.

| Revision | Driver 40 | Driver 41 | Count | Sum | Minimum | Who holds the minimum? |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| A | 1 | 2 | 2 | 3 | 1 | 40 |
| B | 2 | 2 | 1 | 2 | 2 | 40 and 41 |
| C | 2 | 1 | 2 | 3 | 1 | 41 |

A reader advancing from A to B loses the last proof of 1. The score 2
gains a second proof and still contributes once. A reader going directly
from A to C can reuse both results. It must replace both proofs, or it
will attribute the minimum to the wrong driver. The [test](../../test/jank/provenance_witnesses.jank)
checks both routes and reads the earlier snapshots again.

## What changes on a write

[M56](0068-minimum-witnesses.md) updated the affected roots of the join
graph, then scanned every surviving combination to compute the result
and the winners. That last step ran even for an edit to an unrelated
attribute.

The [retained query](../../src/javelin/query/provenance_storage.jank)
keeps three related pieces of state for a revision.

| State | What an edit can change |
| --- | --- |
| Proofs by root | Replace the expressions that point to changed facts. |
| Support by distinct combination | Subtract old proof counts and add new ones across all affected roots. Remove entries whose count reaches zero. |
| Aggregates by group | Add a combination when its first proof appears. Remove it when its last proof disappears. |

The combination, also called the distinct basis, contains the group
keys, aggregate inputs and `:with` variables. Combining all changes
before updating a group avoids a temporary deletion when one root
loses a proof and another gains it. A change in a positive count alone
can reuse the aggregate state, including the sets of tied winners.

## Updating one group

The [aggregate index](../../src/javelin/query/provenance_aggregate.jank)
keeps a membership count per group. The count supplies `count` and
tells the query when to remove the group. Integer sums add or subtract
the value once per combination. For floating-point sums, subtraction
can lose information. Adding 1.0 to 10¹⁶ rounds back to 10¹⁶. Removing
the larger value must leave 1.0. The engine therefore uses the reference
reduction over the current inputs when a nonintegral sum changes.

Each minimum has a persistent AVL tree ordered by the query's comparison
rules. A node holds the distinct combinations that tie at its value.
Removing the final combination at that value deletes the node. The
leftmost node gives the next winner, with SQL nulls ordered after
present values. An empty group has no winner. Updating a tree copies
the affected paths and shares the remaining subtrees with older readers.

The index stores one result tuple per group. An unordered result can
replace a changed tuple at its existing position. Removing a group
moves the last tuple into the vacant position. An explicit `:order-by`
still requires ordering the output if a tuple changes. The cost of
that step depends on the number of output groups.

## When to rebuild

The [change history](0063-committed-changes.md) has to cover the
requested interval in the same store and lineage. A gap or a new
source forces a rebuild. A schema change also requires recompilation.
For a covered edit, the [policy](../../src/javelin/query/provenance_strategy.jank)
makes two decisions.

1. **Which roots need new proofs?** Follow references back to roots on
   both snapshots. Limit the number of index probes and matching facts
   visited. An incomplete search forces a full rebuild. A complete
   search can also justify rebuilding when most roots changed.
2. **How many combinations entered or left?** After updating the
   affected roots, compare the number of additions and removals with
   the size of the new support map. One entity with many values can
   justify rebuilding the aggregates while keeping the other roots.

The thresholds are estimates. Each decision uses a different measure
of work. The benchmarks force each alternative independently to
measure where the estimates miss.

| Decision | Automatic policy |
| --- | --- |
| Stop tracing references | Allow eight visits or probes per previously retained root, with a minimum budget of 256. Rebuild if that budget runs out before the search finishes. |
| Rebuild all proofs | Rebuild if the affected root count exceeds both 32 and three quarters of the previous root count. |
| Rebuild just the aggregates | Rebuild if the total additions and removals exceed both 32 and two thirds of the new number of distinct combinations. |

## Evidence and limits

The [strategy checks](../../test/jank/provenance_strategy.jank) cover
the cutoffs and the handling of an incomplete search. The
[aggregate checks](../../test/jank/provenance_aggregates.jank) cover
string order, ties, retractions and floating-point cancellation. The
[witness checks](../../test/jank/provenance_witnesses.jank) compare
five queries across all 64 subsets of six tag facts. The expected
proof counts come directly from those facts.

In the [M56 and M57 comparison](../../benchmarks/provenance/M57/README.md),
removing one of four proofs of a minimum took 0.057 ms to update a
packed explanation on 1,024 posts, down from 1.497 ms. Removing the
last proofs promoted the next candidate in 0.086 ms, down from
1.549 ms. A change to an unrelated attribute took 0.030 ms against
1.306 ms. Each figure is the median of three runs.

The cost of changing a single entity depends on how many values it
owns. In one case, changing its group removed 1,024 combinations
and added 1,024 others. M57 rebuilt the aggregate index and took
12.459 ms against 9.648 ms for M56. Forcing incremental updates in
separate runs was faster at that size. A smaller, single-run check
favored a rebuild. The number of changes alone does not reliably
predict the cheaper choice.

## Decision

Keep the indexes in the experimental retained query path. They
reduce the cost of small edits and increase the work required to
build a result. For grouped counts and sums over 16,384 posts,
the process footprint rose from 259 to 276 MiB across two runs
per version. Applications that only need one answer can still use
`d/q` or `d/prepare-q` without retaining these indexes. The public
query API is unchanged.
