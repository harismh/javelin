# ADR-0078 · Use indexed joins for subscription rebuilds

**Experiment · [M65](../../ROADMAP.md#m65-indexed-joins-for-subscription-rebuilds)** · [Decision records](README.md)

## When the reader falls behind

A music catalog lists a track under a genre when at least one active
artist on the track also records in that genre.

```clojure
[:find ?track ?genre ?archived
 :in $ ?archived
 :where [?track :track/artists ?artist]
        [?track :track/genres ?genre]
        [?artist :artist/genres ?genre]
        [?artist :artist/archived ?archived]]
```

With `false` as the input, two active jazz artists can support one
row. If the first artist retires while the reader is offline, the
row stays visible. The reader still needs to know that just one match
remains. Otherwise the next retirement can leave a stale result.

[M64](0077-subscription-rebuilds.md) built both the support for each
row and the contributions of each entity in one pass. A rebuild still
constructed a sequence of facts for each lookup and a map of variable
bindings for each match. In an [instrumented M64 run](../../benchmarks/subscriptions/M65/README.md)
with 8,192 posts, one union reader took 246 ms to refresh after all
owners changed categories. Traversing the branches and updating
support took 177 ms. Even a diagnostic traversal that only counted
matches took 124 ms. Comparing the two answers cost a further 51 ms
in the full refresh.

## Decision

Keep the [existing planner](../../src/javelin/query.jank) responsible
for binding inputs, validating clauses and choosing the lookup order.
For each eligible branch the [maintenance code](../../src/javelin/query/maintenance.jank)
assigns each variable a position in a vector. A step records the
entity position, the fixed attribute and either a value position or
a literal. Every rebuild reads the indexes of the target snapshot.

| Already known | Lookup |
| --- | --- |
| Entity and value | Test whether the entity has that value for the attribute. |
| Entity | Visit its values for the attribute. |
| Value | Visit the entities indexed under that attribute and value. |
| Neither | Visit all values and their entities for the attribute. |

Each step binds a new variable or checks a previous binding. In the
catalog query both genre clauses use the same position. A track tagged
only as jazz and an artist tagged only as folk cannot produce a match.
Each complete assignment contributes to the same support counts as in
M64. The reader freezes the new state before publishing it.

The indexed path requires a local snapshot with entity and attribute
indexes, a connected positive query and fixed indexed attributes.
Wildcards can hide several matches behind one binding, so they still
use the distinct projection path. A `nil` input also uses that path.
The planner keeps a bound `false` distinct from an empty position.

## Reporting changes

After a rebuild the [subscription](../../src/javelin/subscription.jank)
visits each set of result rows and tests membership in the other.
It collects only the rows that entered or left. This still takes time
proportional to both answers, even when nothing changed. If a small
edit already supplied the changed rows through support counts, the
reader uses those directly.

Each subscriber compares against its own previous answer. Writers
maintain no additional state. The change window, the public query
forms and the refresh report stay the same.

## Reusing nested results within a snapshot

Several tracks can credit the same producer. When a reader builds
the entire list it can look up the producer once and reuse that
immutable map for other tracks. The lookup must include the selector.
If a producer also composed a track, the query may request a name
for the composer and an alias for the producer.

The [projection reader](../../src/javelin/subscription_projection.jank)
prepares each literal pull pattern once per rendering pass. It shares
[field selection](../../src/javelin/pull.jank) with ordinary pull.
Each prepared pattern keeps up to 256 nested results, keyed by the
nested pattern and entity ID. When full, the next insertion clears
the cache. This bounds the number of entries. Their size depends
on the fields and references the query requests.

The reader retains the answer and discards the temporary cache.
The next refresh reads its own snapshot. A small edit continues to
use ordinary pull for the affected rows.

## Verification

The [catalog test](../../test/jank/subscription_rebuild_joins.jank)
computes matches from a separate model, checks per-track and total
support with four clause orders and both Boolean inputs, then compares
refresh reports with fresh queries across 33-commit gaps and later edits.
The [probe tests](../../test/jank/subscription_rebuild.jank) also cover a
variable in both entity and value positions, overlapping branches,
wildcards and counts with `:with`.

The [credits test](../../test/jank/subscription_rebuild_pull.jank)
uses 265 people in both roles on 530 tracks. It crosses the cache
limit and checks reverse references, missing fields and an edit
after a rebuild against ordinary queries.

## What remains expensive

In the [matched runs](../../benchmarks/subscriptions/M65/README.md),
48 of 540 polls rebuilt state across three 8,192-post runs with four
readers. Those rebuilds took 3.21 s in total, down from 6.52 s in M64.
They still accounted for 95.5% of M65 refresh time, excluding writes.
The two identical union readers alone spent 2.55 s rebuilding.

Both readers can reach the same snapshot by different routes.
Sharing an immutable answer at that snapshot could save work, but
each subscriber would still have to compare the answer with its own
last revision. [M66](0079-shared-subscriptions.md) shares that work
and keeps the two readers' positions independent.
