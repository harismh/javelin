# ADR-0081 · Share policy projections during delivery

**Experiment · [M68](../../ROADMAP.md#m68-share-policy-projections-during-delivery)** · [Decision records](README.md)

## Why did four listeners build 73 snapshots?

Jo and Kai can both see East orders. After a price change, their
[listeners](0080-subscription-delivery.md) wake together. Each finds
the [policy cache](0061-policy-reuse.md) empty for the new revision.
Each constructs a filtered database, including indexes. The two
databases contain the same facts but have separate identities. The
[query cache](0079-shared-subscriptions.md) requires the same snapshot
object, so the listeners can repeat the query too.

In the [instrumented comparison](../../benchmarks/subscriptions/M68/README.md),
four handles needed 38 distinct selections across the initial read and
18 writes. The instrumented runs counted each stage separately.

| Work across four handles | M67 automatic | M68 automatic | M68 manual |
| --- | ---: | ---: | ---: |
| Resolve a reader's policy bindings | 76 | 76 | 76 |
| Build a filtered snapshot from scratch | 26 | 14 | 14 |
| Update a previous filtered snapshot | 47 | 24 | 24 |
| Revision and scope pairs with duplicate snapshots | 23 | 0 | 0 |
| Visible replacements that reused a query answer | 1 of 49 | 24 of 49 | 25 of 49 |

The automatic readers now build as many snapshots as the sequential
readers. Scheduling still affects which answers a reader finds ready.

## Two independent decisions

1. **Can we reuse the visible database?** Each [live handle](../../src/javelin/core.jank)
   verifies its original identity against the pinned revision and
   resolves the bindings for every policy. On the same connection,
   the revision, schema, policies and full bindings must match. When
   the evaluator cannot derive an exact scope, only the same verified
   principal can share that selection.
2. **Can we reuse the answer?** Once two readers have the same
   immutable view, the ordinary subscription cache still checks the
   query and inputs. Jo can ask for totals and Kai for a count. They
   can share indexes and compute different answers.

An automatic reader that misses the [selection cache](../../src/javelin/filter/cache.jank)
can reserve that key. A matching reader waits for the selection.
The owner computes grants, prunes references and builds or updates
indexes outside the cache update. No application callback or grant
resolver runs under the reservation. Initial reads, manual refreshes
and ordinary queries can reuse published entries without waiting.

## A transfer during refresh

If Kai moves to West while Jo is preparing the East view, both workers
may finish evaluating the earlier revision. Before publishing, each
[worker](../../src/javelin/subscription.jank) compares the source revision
with the current revision. A mismatch discards the candidate and starts
again from that reader's last answer. Kai's next report contains West
orders. Each reader keeps a private version counter, and only a change
to the visible answer advances it.

[M70](0083-detached-view-transitions.md) also lets a reader update a
nested pull from changes to the shared view when the reader holds its
immediate predecessor.

## Lifetime and limits

The connection tracks up to 32 projections in progress alongside the
32 completed selections for the most recent revision. When all slots
are occupied a new scope can compute independently. A failed build
releases its slot and lets waiting readers retry. Closing one filter
cancels its deliveries while a peer can still use the projection.
Closing the last filter or the connection wakes waiters and clears the
cache. A late builder can publish only while it still owns that slot.

The [delivery checks](../../test/jank/subscription_delivery_filters.jank)
pause East while West advances, then exercise success, failure, a
transfer and closing the first reader. They also follow a [customer
card](../../examples/jank/README.md#a-composed-pull-for-a-screen) as an order
leaves the visible set and one reader loses access to the card.
The [cache checks](../../test/jank/filtered_policy_reuse.jank)
cover a full cache and a new handle arriving after the last one closed.
