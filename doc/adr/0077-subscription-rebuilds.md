# ADR-0077 · Rebuild subscription state in one pass

**Experiment · [M64](../../ROADMAP.md#m64-rebuild-subscription-state-in-one-pass)** · [Decision records](README.md)

## The same badge, a different reason

A marketplace shows a badge if a listing or its seller supplies it.
Listing 10 and its seller both supply the `"local"` badge.

```clojure
[:find ?listing ?badge
 :where [?listing :listing/seller ?seller]
        (or-join [?listing ?badge]
          [?listing :listing/badge ?badge]
          (and [?listing :listing/seller ?s]
               [?s :seller/badge ?badge]))]
```

| Edit | Matches for `[10 "local"]` | What a subscriber sees |
| --- | ---: | --- |
| Initial data | 2 | One row |
| The seller switches to a different badge | 1 | The row stays |
| The listing loses its own badge | 0 | The row disappears |

A reader that rebuilds after the first edit has to remember that one
match remains. Keeping the original support count of two would leave a
stale row after the second edit. A card that also displays the seller’s
badge changes at the first edit, even though the listing still qualifies.

These are three uses of the same [provenance model](0065-factorized-provenance.md).
The query tests membership. A maintained view counts the ways each row
can match. A [nested projection](0076-incremental-pull-projections.md)
also tracks the reference paths to the fields it displays. The
[subscription](0075-pull-based-subscriptions.md) keeps just the state
it needs for the next refresh. Keeping a proof for each fact or a
durable history of every edit remains [optional](0071-history-policy.md).

## When to start again

A small edit can use the retained [contributions of each entity](0064-incremental-positive-queries.md).
A change to a popular seller can touch most listings. A reader can
also skip enough commits that the store no longer covers the interval.
In both cases the reader can rebuild from the target snapshot. It must
compare with its own last answer, even when a different subscriber has
already seen some of the changes.

In the three [M63 runs](../../benchmarks/subscriptions/M63/README.md#selective-updates-membership-and-rebuilds)
with four readers and 1,024 posts, 192 of 2,160 polls rebuilt their
state. Those polls accounted for 91.8% of the time spent refreshing.
The two union readers alone spent 78.3% of total refresh time rebuilding.
These shares sum the individual poll durations and exclude writes.

## Decision

Previously each branch produced a set of all distinct bindings.
The reader then grouped the set by entity and traversed the groups
again to compute totals. The full set could be much larger than the
answer, especially for a scalar count.

During a rebuild, [the reader](../../src/javelin/query/maintenance.jank)
asks the [query engine](../../src/javelin/query.jank) for one complete
binding at a time. For each branch it chooses the lookup order once,
favoring patterns with a known entity or value. It uses the same
variable binding checks as an ordinary query, including repeated
variables and values supplied through `:in`.

It records how many times each entity supports an output key and how
many matches support that key across all entities. Both indexes grow
during the same traversal. Once the branches finish, the reader
freezes its private working collections. The previous result stays
readable throughout.

The key depends on the question the application asks.

| Query | Key to count or return |
| --- | --- |
| `:find ?listing ?badge` | One row per listing and badge |
| `:find (count ?badge) .` | One per distinct badge across listings |
| `:find (count ?badge) . :with ?listing` | One per distinct badge and listing |

A count measures the number of distinct keys with support. Summing
the weights would count the same badge twice when both the seller
and the listing supplied it. A nested pull uses the same maintenance
path to find the matching entities. It still needs to order those IDs
and [render the projected rows](../../src/javelin/subscription_projection_result.jank).

The single pass covers the matches of each branch. A relation still
needs an immutable answer and a comparison with the previous answer
to report additions and removals. Two readers of the same query keep
separate state. Rebuilds impose no new work on writers and use the
existing [change window](0063-committed-changes.md).

## What can a projection keep?

When the seller changes badges, every card can change even though
the same listings qualify in the same order. If the complete set of
base tuples is equal, the [projection reader](../../src/javelin/subscription_projection.jank)
can reuse the map from entity IDs to tuples and their positions.
It still renders every affected card against the target snapshot.
Even after the change window expires, the reader can establish this
equality by comparing the new base result with the previous one.

For a small edit that changes membership, sort the edits and merge
them with the ordered IDs. A single traversal builds the new row
vector and positions, copying references to untouched tuples.
Inserting the first row can still shift every position. The cost
grows with the size of the result even if only one card needs rendering.

## When does a binding appear once?

In a positive branch with fixed attributes and every value named
or fixed, assigning all variables determines the fact that satisfies
each pattern. Since the store holds unique facts, the branch can
stream each complete binding once. A variable local to an `or-join`
arm still distinguishes matches, even if the answer omits it.

With `[?listing :listing/badge _]`, two badges can produce the
same binding for `?listing`. A wildcard hides the difference. Use the
ordinary distinct query projection in that case before updating
support. Each branch contributes independently, so overlapping
branches can still support the same key.

## Verification

The [binding tests](../../test/jank/subscription_rebuild.jank) check
how many matches each branch contributes. The [listing scenario](../../test/jank/subscription_rebuild_traces.jank)
compares a model with fresh queries and complete refresh reports.
It checks that an early reader and a late reader both catch up after
33 commits. It then retracts a badge, empties the result and restores
one listing. Old answers remain readable after the readers close.

The [result index tests](../../test/jank/subscription_projection_result.jank)
check every pair of subsets of four entity IDs in ascending, descending
and unordered queries. The 768 transitions include duplicate projections,
missing values and simultaneous edits to membership and values.

## What the measurements show

The [matched runs](../../benchmarks/subscriptions/M64/README.md)
used the same benchmark driver on both source trees. An earlier
comparison used a different executable for the new build. In that
comparison the standalone 8,192-post pull trace took twice as long.
Running the same first implementation through the original entry
point brought one run back to 1.54 seconds. The first measurements
cannot separate the effect of the implementation from the effect
of the executable.

With the final changes, total time for writes and all four readers
fell by 61.5% on 1,024 posts and 62.3% on 8,192. The first answer
also arrived sooner. On the smaller workload, setting up all four
readers and returning their first answers took 49 ms at the median,
down from 126 ms. On the larger one, removing one post from a
standalone ordered result took 1.93 ms, down from 102 ms.

Large changes still dominate. In the 8,192-post mixed workload,
rebuilds accounted for 97.8% of M64 refresh time. The workload
deliberately changes every owner’s category and includes a gap of 33
commits. The benefit for another application depends on how often
it refreshes and how many rows each edit can affect.

During a dense change at that size, one union reader allocated
333 MiB to refresh, down from 1,110 MiB. Those bytes accumulate
over the call. Peak process footprint depends on how much memory
is live at once and when the collector runs. At 1,024 posts the
four-reader median peak actually rose from 103 to 120 MiB.

Across 48 subscribe, refresh and close cycles, the store released
its exact change history every time the last reader closed. Heap
size after collection varied substantially between cycles. Six
cycles per process are too few to establish a long-term bound.
