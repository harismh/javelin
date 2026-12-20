# ADR-0085 · Update ordered child lists

**Experiment · [M72](../../ROADMAP.md#m72-update-ordered-child-lists)** · [Decision records](README.md)

## When a child moves

Jo's [customer card](../../examples/jank/README.md#a-composed-pull-for-a-screen)
lists orders in entity ID order. The component asks only for totals.
Changing a price edits a single map. Moving an order to Kai's card
requires finding where the order leaves one list and enters the other.
[M69](0082-nested-pull-sharing.md) reused surviving maps but sorted the
members again and rebuilt the lookup from child ID to position.

Keep the children in order across revisions. Use the same mechanism for
an ordinary snapshot and a [filtered view](0083-detached-view-transitions.md)
with a verified predecessor. A transfer out of the reader's scope can
remove an order just as moving it to another customer can.

## Which IDs belong in the answer?

Suppose order 12 exists but has no total yet. Its reference matters
because a later transaction could add that field. A pull requesting
only totals omits its empty map.

| State | Referenced IDs | IDs with a projected value | Totals on Jo's card |
| --- | --- | --- | --- |
| Initial | 10, 12, 15 | 10, 15 | 42, 75 |
| Add a total to 12 | 10, 12, 15 | 10, 12, 15 | 42, 60, 75 |
| Transfer 10 to Kai | 12, 15 | 12, 15 | 60, 75 |
| Replace 15 with order 18 at the same price | 12, 18 | 12, 18 | 60, 75 |

The last row changes which orders Jo follows. It leaves the displayed
answer unchanged, so a [listener](0080-subscription-delivery.md) stays
silent. The next edit to 18 must still reach Jo.

## Finding and applying changes

The [pull tree](../../src/javelin/subscription_pull.jank) stores sorted
IDs for the references and for the values that made it into the result.
When every child contributes a value, these lists can share a vector.
A leaf lives directly in the result. Only children with deeper pull
patterns need a separate map of child nodes.

For example, the [plain fixture](../../benchmarks/subscriptions/M69/tools/m69_bench.jank)
starts with 10,000 children and 9,090 detail references. Every child
projects an ID. The root can reuse its sorted IDs for the visible list,
eliminating 10,000 position entries. Each detail is a leaf, so the tree
also drops 9,090 wrappers around detail maps. These counts describe the
data structures. The process footprint also includes the database,
runtime and memory reserved by the allocator.

* For an incoming reference such as `:order/_customer`, check which
  changed orders point at each affected customer. A move can affect
  both the old and new customer.
* For a forward reference, compare the target sets in the two
  snapshots. Discovering the difference can still scan a large set.
* Find each insertion or removal position by binary search. Apply
  removals first so a single-valued reference can change targets.
  Shift the suffix in a private transient vector and publish a
  persistent value. Earlier answers retain their original ordering.
* When the displayed length stays the same, compare values across
  the affected interval. Multiple changes can still require checking
  the complete answer.

Moving a child near the front can still shift nearly the whole vector.
More than 64 membership changes on a single edge abandon the sparse
update and use the existing projection fallback. The existing limits
on change coverage and dependency discovery still apply.

## Evidence

The [membership checks](../../test/jank/subscription_membership.jank)
compare each subscription report with an independent model and a fresh
query. They cover gaps in the displayed IDs, large IDs, swaps, empty
lists and replacing single references. The [filtered checks](../../test/jank/subscription_nested_filters.jank)
transfer two equal orders and edit the old and new targets separately.
The [benchmark](../../benchmarks/subscriptions/M72/README.md) separates
membership changes from price edits, startup, bulk updates and memory
retained while older answers are still reachable.
