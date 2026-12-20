# ADR-0076 · Update nested pull results across revisions

**Experiment · [M63](../../ROADMAP.md#m63-incremental-pull-projections)** · [Decision records](README.md)

## An order changes hands

Jo and Kai each have a customer card. Moving an order from Jo to Kai
changes both cards. The transaction edits one fact on the order. Neither
customer changes name and both still satisfy the query.

```clojure
[:find (pull ?c [:customer/name {:order/_customer [:order/total]}]) .
 :in $ ?name
 :where [?c :customer/name ?name]]
```

The [subscription API](0075-pull-based-subscriptions.md) lets a caller
choose when to refresh. In [M62](../../benchmarks/subscriptions/M62/README.md#density-and-coverage)
the reader ran the entire query after any new commit. A small edit to
a 1,024-post dataset cost 16.85 ms at the median for the ordered pull
query. The reader needed a way to answer two questions separately.

1. Which entities match the query now?
2. Which of their projected values could have changed?

## Decision

Keep the public query and subscription APIs unchanged. For an eligible
query, maintain the matching entity IDs and compile the literal pull
pattern into dependencies. Each dependency records a field and the
reference path from the entity being projected to that field.

| Edit | Which projection needs a second look? |
| --- | --- |
| A customer changes name | Their own card and any orders that project that name |
| An order changes total | Every customer whose card includes that order |
| An order moves | Both the previous and current customer |
| An unrelated field changes | No card that depends only on the fields above |

For a forward reference, use the [attribute and value index](../../src/javelin/index.jank)
to find referring entities. For an incoming reference such as `:order/_customer`,
read the order’s outgoing link. Follow each path in the previous
snapshot and again in the target snapshot. Mixing edges from the two
revisions could combine links that never existed together. Collect
the affected IDs before projecting each surviving entity once at the
target revision.

## When can a reader use this plan?

The [planner](../../src/javelin/subscription_projection.jank) separates
the pull columns from an ordinary positive query. The
[existing maintenance engine](0064-incremental-positive-queries.md)
tracks membership and any other projected variables. All pull columns
must project the same root. Each root may produce at most one tuple.
An ordered query must sort by that root alone. A scalar may select
at most one root.

The reader checks these assumptions again when membership changes.
For example, a book with one author can gain a second author. A query
that returns a row per book and author now needs two rows for the same
book. The subscription runs the original query and keeps using that
path on later refreshes. This differs from a card with a nested list
of authors, which still has one row for the book.

The reader can rebuild a supported projection when many roots change
or the summary window expires. A later small edit can still use the
incremental path. Wildcards, input-supplied patterns and query shapes
outside the plan use ordinary query execution.

## Retained state and work

[M69](0082-nested-pull-sharing.md) extends this design inside a single
root. A change to one field can reuse the other children of the same
parent in an eligible scalar pull.

[The store](../../src/javelin/store.jank) already records a bounded
[summary](0063-committed-changes.md) of the entities and attributes
changed in each commit. A reader checks the source, schema and revision
tokens, including the parent token of the first entry. An aborted
transaction can have the same revision number as a later commit.
An unverified interval requires a fresh evaluation.

A summary can include several entities and attributes without saying
which attribute changed on which entity. It is safe to revisit extra
candidates. A pull subscription alone therefore needs no exact fact
history. It can still keep the previous snapshot alive, along with the
answer and the state needed to maintain it.

The [result index](../../src/javelin/subscription_projection_result.jank)
maps each entity ID to its position in a persistent vector. A changed
field can replace one tuple while sharing all untouched tuples. If an
entity enters or leaves, positions can shift. Reuse the existing tuples
when constructing the new order. Equal projected values can belong to
different entities, and a projected value can be `nil`. Both cases
must preserve the result of `d/q` and the meaning of `:changed?`.

## Evidence

* [Projection planning](../../test/jank/subscription_projections.jank)
  checks which queries use the incremental path and which rerun.
* [Result sharing](../../test/jank/subscription_projection_result.jank)
  checks duplicate values, missing values, ordering and old answers.
* [Two-hop queries](../../test/jank/subscription_projection_traces.jank)
  follow books, authors and agencies in both directions. Each poll
  compares the full report with fresh queries at the two endpoints.
* [Measurements](../../benchmarks/subscriptions/M63/README.md)
  compare the same edit sequences with M62 and include the time
  to prepare the reader, memory use and write latency.

On 1,024 posts, changing one owner’s category revisited eight posts
and reused the other 1,016 tuples. The median for that refresh fell
from 15.99 ms to 0.125 ms. The interval between refreshes also matters.
After 32 commits the reader could still follow the affected links
and refresh in 0.195 ms. After 33 commits it spent 19.23 ms rebuilding the
answer and its indexes, compared with 16.01 ms to rerun the original
query in M62.

The pull reader kept zero bytes of exact fact history throughout the
test. Its other state still has a cost. In three separate runs the
median heap in use after collection at the last poll rose from 36.26
to 40.54 MiB. These whole-process measurements include the driver,
the initial snapshot and the reference answers. Longer runs would
help distinguish delayed collection from growth across refreshes.
