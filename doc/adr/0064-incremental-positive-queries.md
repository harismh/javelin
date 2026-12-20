# ADR-0064 · Maintain a positive query across revisions

**[M52](../../ROADMAP.md#m52-maintain-positive-query-results)** · [Decision records](README.md)

## When does a row disappear?

Consider the [overlapping union](../../test/reference/compiler-plans/scenarios.edn)
from the compiler tests. Every post must have an owner. Either a tag
on the post or the owner's category can supply the label.

```clojure
[:find ?p ?label
 :where [?p :post/owner ?owner]
        (or-join [?p ?label]
          [?p :post/tag ?label]
          (and [?p :post/owner ?who] [?who :person/kind ?label]))]
```

Post 10 has tag `"x"` and its owner belongs to category `"x"`. A
fresh query can stop looking for another way to produce `[10 "x"]`
once it knows that row belongs to the result. A plan that maintains
the result needs to know what survives a retraction.

| Edit | Support for `[10 "x"]` | Result |
| --- | ---: | --- |
| Start with both matches | 2 | Present once |
| Remove the tag | 1 | Still present |
| Change the owner's category to `"z"` | 0 | Absent |

The [provenance semiring model](https://www.cs.ucdavis.edu/~green/papers/pods07.pdf)
gives us a small independent test. Let `o`, `t` and `k` denote the
owner link, tag and category facts. The two derivations give
`o × t + o × o × k`. The second arm uses the same owner link twice.
Assign 1 to each present fact and 0 to each absent one. The sum gives
the support count, and a positive count means the row is present.

## Decision

Keep support in an [internal query plan](../../src/javelin/query/maintenance.jank).
The plan retains the last database value, the contributions of each
root entity, totals by output key and an immutable result. The caller
opts into [exact changes](0063-committed-changes.md) for the lifetime
of the plan. Ordinary reads, fact storage and the public `d/q` interface
need no provenance fields or execution hints.

Each branch produces distinct bindings for all its variables, including
variables local to an `or-join` arm. Group them by root and add one
unit of support for every binding that produces the same key. For a
relation the key is the projected row. For a scalar `count` the key is
the [distinct aggregate basis](0039-distinct-aggregation.md), including
the variables named in `:with`. Count the keys with positive support.
Summing their weights would overcount repeated values.

## Advance to a new revision

1. Check the store, schema, revision chain and starting token. Rebuild
   from the requested snapshot if any link or exact payload is missing.
2. At preparation time the plan records the reference paths for each
   attribute. Follow them backwards from each changed entity through
   indexed postings in both snapshots. Removing a link can make a root
   unreachable in the new snapshot. Adding one can make it reachable
   for the first time. Look up each entity and attribute pair once,
   even when several transactions replaced the same value.
3. Collect the affected roots until the [recheck budget](#choosing-a-refresh-route)
   is exceeded. If that happens, discard the partial set and run every
   branch over the target snapshot. Rebuild the contributions, support
   totals and answer together. The next edit can use them immediately.
4. Otherwise, skip query execution for an empty set, bind a single root
   as a scalar or supply several through one collection input per branch,
   such as `[?p ...]`. Replace each root's contributions with its matches
   at the target revision. Rechecking a root once handles changes to
   both sides of a join in one commit.
5. Update membership for the touched keys and return the new state.
   Replacing one derivation with another in the same interval never
   exposes an intermediate removal. A reader holding the previous
   result can continue using it.

## Choosing a refresh route

A change to one owner can affect one post or thousands. The decision
depends on how many posts the plan needs to revisit. A complete
refresh must produce the support needed for the next edit. Timing an
ordinary `d/q` measures only the cost of returning today's answer.

The selector estimates the size of a full refresh from the number
of roots that contributed to the previous result. For a single branch
it allows a recheck of up to one third of that count. For multiple
branches it allows three quarters. Round down, with a minimum of one.
The ratios approximate the relative costs of the two ways to produce
the same maintained state. The plan makes a new choice each time
it advances. Applications supply no hints.

A posting whose length alone exceeds the budget can end the search
without copying its IDs. For smaller postings the plan checks the
number of distinct IDs as it combines them. This also bounds each
intermediate set along a path with several references. A large
intermediate set can lead to a rebuild even if few posts would
remain at the end of that path. Likewise, a highly selective query
can have few contributing roots in a large store. These estimates
affect execution cost. Both routes use the same logical revision.

The internal tests can force a recheck or a full refresh for comparison.
Neither control bypasses the history, schema or lineage checks. An
expired interval requires a fresh plan even for a single changed fact.

## Scope and costs

The first plans cover local in-memory row snapshots, indexed attributes
and positive branches connected by a tree of references. The first
projected variable identifies the root. For a scalar count, the first
pattern supplies the root. The planner expands at most 64 alternatives
and preserves scalar inputs and required bindings across branches.
It rejects unsupported shapes. Negation, recursion, ranked search and
live delivery require separate semantics. Support says how many
bindings remain. It cannot identify the original source of a fact or
explain an answer to an untrusted caller.

Retaining a result costs space proportional to the supported keys and
their contributions across roots, in addition to the prior snapshot.
One change to a popular owner can reach most of the posts. A bounded
change window limits the history cost, while the cost of revisiting
those posts still depends on the data.

## Checks

The [independent test](../../test/jank/incremental_witnesses.jank)
enumerates all 128 subsets of seven facts. At each of the 448 possible
single retractions and its inverse it compares the model with direct,
prepared and maintained results. It checks the internal support map
as well. Of the 448 retractions, 232 change the answer, 32 change only
the support and 184 change neither. The middle group catches a bug
that comparing visible rows alone would miss. Each transition runs
with automatic selection and with forced incremental execution.

A second test changes the category shared by 96 posts that already
have both labels. All their counts change while every visible row
stays the same. Removing a tag from one post then checks that the
incremental route uses the counts from the rebuild. A two-role join
checks that an early decision to rebuild survives a second reference
path to the same attribute.

The [plan tests](../../test/jank/query_maintenance.jank) exercise counts
with and without `:with`, scalar inputs inside union arms and changes to
two levels of references. They also check separate stores at the same
revision and a revision number reused after an abort.

## When to keep a result

In the [maintenance experiment](../../benchmarks/query-maintenance/M52/README.md)
with 1,024 posts, the median update to the union took 0.244 ms during
the sequence of small edits. Repeating the prepared query took 36.487 ms.
That sequence included edits with no effect on the answer. Rechecking
eight or nine posts took 0.648 ms.

Passing a collection of affected IDs to each branch reduced repeated
planning work. Even so, when every post was affected, updating the
union took 67.96 ms and a fresh query took 47.64 ms. The scalar count
without `:with` took 24.94 ms to update and 3.38 ms to recompute.
Rebuilding support after a gap also costs more than computing the
answer alone. These results motivated the [adaptive comparison](../../benchmarks/query-maintenance/adaptive/README.md),
which measures the cost of choosing a route and preparing for the
next edit.

In that comparison, changing every owner's category reached all
1,024 posts. The join took 9.844 ms with automatic selection and
27.689 ms with incremental updates forced. The union illustrates
where the estimate can miss. With exactly 768 posts affected, the
selector stayed within its three-quarter budget and took 47.758 ms.
Forcing a rebuild took 44.969 ms. These are medians over three runs
on this fixture. The budgets are heuristics, and a caller that needs
only one answer can still save work by using an ordinary query.
