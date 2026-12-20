# ADR-0068 · Explain minima and ties

**Experiment · [M56](../../ROADMAP.md#m56-explain-minima)** · [Decision records](README.md)

[M57](0069-incremental-aggregates.md) follows the winning values and
their proofs across transactions.

## One result can have several winners

[JOB query 13a](../../test/reference/job/expected.edn) asks for the
minimum release date, rating and title among movies that satisfy its
joins. Two films qualify in the [test database](../../test/reference/job/fixtures.edn).
The values in the first two columns are stored as strings.

| Release date | Rating | Title |
| --- | --- | --- |
| **2001** | 9.1 | Zulu |
| 2010 | **2.0** | **Alpha** |

The result is `["2001" "2.0" "Alpha"]`. No movie has that combination.
An explanation that picks a single winning row would give the wrong
source for at least one value. Each output needs its own witnesses.

Now give *Zulu* a rating of 2.0. The answer stays the same, but both
films support the minimum rating. Removing *Alpha* would change the
minimum title to *Zulu* while preserving the date and rating.

## Separate answers from explanations

The [compiler](../../src/javelin/query/provenance.jank) checks each
minimum query against the ordinary query grammar and the
[reference graph](0066-shared-join-graph.md). One plan can serve three
requests.

| Request | What runs |
| --- | --- |
| Minimum values | On eligible column snapshots the [native adapter](../../src/javelin/query/provenance_native.jank) runs the existing semijoin reduction. It can leave the [logical walk](0067-deferred-provenance-planning.md) unbuilt. |
| All tied winners | The logical walk counts the ways to produce each distinct combination of group keys, aggregate inputs and `:with` variables. Within each group, each minimum selects all combinations that tie for its value. |
| Supporting facts | Each combination points back to the roots that produced it. Within a root, multiplication joins facts and addition combines alternate derivations. |

The second request distinguishes a tie from a duplicate proof. If
two distinct films have the same release date, rating and title,
the query has one combination with two proofs. Including the film ID
in `:with` makes the combinations distinct. The minimum stays the
same either way.

The logical evaluator uses the ordinary [ordering
rules](../../src/javelin/query/expression.jank), including UTF-16
string order. For JOB's nullable `sql-min`, missing values can win
only if every candidate is null. The group then yields `nil` and
retains those candidates. An empty relation has no winning group.

## What a write invalidates

The [retained state](../../src/javelin/query/provenance_storage.jank)
keeps losing candidates too. Otherwise, deleting the last winner would
leave no way to identify its successor. For each covered change the
plan traces references in both revisions, replaces the affected roots
and updates the counts. The prior snapshot keeps its original proofs.
The current implementation scans the surviving combinations to select
the new winners. A small edit can still be expensive if there are many
distinct combinations.

An absent attribute has no fact to put in a proof. A top-level
`missing?` test registers a dependency on the attribute, so adding
it invalidates the match. An optional `get-else` also registers a
dependency. When the value exists, the proof includes its actual fact.
Nested absence checks and optional reads of multivalued attributes
are outside this experiment. A gap in the
[change history](0063-committed-changes.md) triggers a rebuild.

## Evidence and limits

The [JOB test](../../test/jank/provenance_job.jank) checks all 113
forms on empty and populated databases against stored Datalevin answers.
[Additional fixtures](../../test/reference/job/README.md) give at least
one nonempty answer in each of the 33 query families. The test follows
the edits to *Zulu* and *Alpha* above and checks which facts support
each combination. Separate tests cover [grouped minima and
retractions](../../test/jank/provenance_minima.jank) and the
[native operator](../../test/jank/provenance_native_minima.jank).

## Decision

Keep the answer path independent of witness retention. In the
[full JOB comparison](../../benchmarks/provenance/M56/README.md),
all 113 queries used the typed operator. Together they took 3.758 s
warm against 3.760 s for ordinary prepared execution. Preparing those
plans took 66.2 ms against 5.4 ms. That makes reuse important for
short queries. Full JOB timings cover only the values returned.

Retaining explanations paid off for small edits in the separate
1,024-post experiment. Removing one of four proofs of the best score
revisited one root and shared 1,023. The packed state advanced in
1.50 ms compared with 35.80 ms for a rebuild. An unrelated edit
revisited zero roots but still took 1.28 ms. Before adding an ordered
index for every group, measure how much work we can avoid by reusing
the previous result and winners when no candidate changed.

This remains an internal experiment. The public `d/q` and
`d/prepare-q` APIs are unchanged. A witness explains why a result
holds in one snapshot. It does not identify who wrote a fact or when.
