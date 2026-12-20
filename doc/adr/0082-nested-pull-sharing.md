# ADR-0082 · Reuse unchanged children in a nested pull

**Experiment · [M69](../../ROADMAP.md#m69-reuse-unchanged-children-in-a-nested-pull)** · [Decision records](README.md)

## One root can contain a whole screen

A [customer card](../../examples/jank/README.md#a-composed-pull-for-a-screen)
contains a list of orders. With [one row per customer](0076-incremental-pull-projections.md),
changing an order lets us skip every other customer. A screen displaying
one customer with 10,000 orders has only one root to revisit. Reading all
10,000 orders again to change one price would waste most of that work.

Keep the query, the shape of the answer and the subscription API the
same. An application can assemble a literal pull pattern from smaller
patterns before calling `d/subscribe`. It can still compare the whole
value to a fresh `d/q` at the same revision.

## Which parts can change?

The [projection planner](../../src/javelin/subscription_projection.jank)
first maintains the matching root IDs. For an eligible scalar result
with a single root and a nested pattern, the [pull tree](../../src/javelin/subscription_pull.jank)
records the paths to each field. Each edge keeps child IDs in pull
order, the projected children and positions in the displayed vector.
An empty child may have no displayed position. Its ID still matters
if a later transaction adds a visible field.

| Change | How to refresh the answer |
| --- | --- |
| One order changes price | Locate the order through the indexes, replace its map and copy the path back to the customer. Sibling maps keep their identity. |
| An order moves | Check the previous and current targets of the reference. Reconcile membership and order for the affected lists, reusing surviving children. |
| Two same-price orders trade places | Update the internal IDs even if the displayed list of prices is equal. Suppress the callback when the answer is unchanged. |
| A child gains its first projected field or loses its last | Update the list positions to account for the map appearing or disappearing. |

A price edit can update a slot directly. M69 sorted and rebuilt the
affected vector on a membership change. [M72](0085-ordered-pull-membership.md)
updates the ordered IDs and values for small changes. When a child occurs
on two paths, each path uses its own pattern. The tree holds immutable
values and indexes for the current answer. It needs no chain of prior
trees or of transaction receipts.

## Falling back

The [committed summary](0063-committed-changes.md) supplies candidate
entities and attributes. Rebuild when it no longer covers the interval
or the change is too broad. If the query loses its unique root, ordinary
projection or query execution can still produce the answer. A supported
root that disappears and later returns can use the tree again.

The [tests](../../test/jank/subscription_nested.jank) compare every
refresh with a fresh query, hold an old answer across edits and check
object identity for unchanged siblings. The [measurements](../../benchmarks/subscriptions/M69/README.md)
separate initialization, changing one field, moving a child, dense
updates and keeping earlier answers alive.
