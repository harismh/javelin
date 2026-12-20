# ADR-0083 · Maintain pulls on authorized views

**Experiment · [M70](../../ROADMAP.md#m70-maintain-pulls-on-authorized-views)** · [Decision records](README.md)

## A link can disappear without a write to its owner

Jo may read the East branch's orders and sales reps. A rep moves to
West. The order still belongs to East, but its link to that rep
must disappear from Jo's card. The primary write names only the rep.
The [filtered database](0060-filtered-databases.md) also changes the
order when it prunes the reference.

Use the visible rows before and after filtering to decide which parts
of the card to update. The [policy evaluator](../../src/javelin/filter/policy.jank)
still resolves every reader independently. Readers with the same
bindings can [share a projection](0081-shared-policy-projections.md)
after that check.

## Proving the starting point

Suppose Jo's subscription holds view A. A query through the same
handle reads view B, and another transaction produces C. The change
from B to C alone cannot bring A up to date. Two different filtered
views can also have the same numeric revision.

The [detached view](../../src/javelin/detached_view.jank) carries opaque
tokens for its lineage and current endpoint. A successor keeps the token
of its immediate predecessor and a summary of the IDs and attributes
that changed in the visible rows. The tokens hold no database values.
The [index update](../../src/javelin/auth/projection.jank) compares field
values so that rewriting the index entries for an order does not by
itself imply the order moved.

| Condition | Action |
| --- | --- |
| The visible rows did not change | Keep the current view and answer. |
| The schema, lineage and predecessor match | Use the visible summary to update root membership and the [nested pull](0082-nested-pull-sharing.md). |
| The scope changes, a predecessor is missing, or too many facts changed | Rebuild from the current authorized view. |
| The query has no supported incremental plan | Run the ordinary query on the authorized view. |

The [query engine](../../src/javelin/query/maintenance.jank) checks the
transition before using it. It needs no principal, policy or access to
the primary journal. The summary is internal. A filtered listener still
receives only a [complete replacement](0080-subscription-delivery.md#authorization-and-cancellation)
when the visible answer changes. A retry after a concurrent write starts
from the last published answer. A lost identity closes the subscription.

## Evidence

The [filtered card tests](../../test/jank/subscription_nested_filters.jank)
check a price, a pruned reference, two readers at different positions,
an intervening query, loss and restoration of a grant and a gap in
transaction coverage. They compare each report with both an explicit
expected value and a fresh query. The [measurements](../../benchmarks/subscriptions/M70/README.md)
separate edits within a scope from transfers and revocations.
