# ADR-0086 · Maintain filtered reports

**Experiment · [M73](../../ROADMAP.md#m73-maintain-filtered-reports)** · [Decision records](README.md)

Jo can see three orders for 5, 5 and 7. One of the orders for 5 moves
to another branch. The list changes and the order count drops to two.
The count of distinct amounts stays at two. If the other order for 5
leaves later, that count must fall to one.

The [subscription](../../src/javelin/subscription.jank) keeps the support
for each eligible relation or scalar count in the visible database.
It consumes a [detached transition](0083-detached-view-transitions.md)
only when its own previous view is the recorded predecessor. A different
lineage, a changed schema or an intervening read can require rebuilding.
A large summary also triggers rebuilding. An unsupported query can
always run against the new authorized view.

Sharing a calculated answer saves work. The reader still compares it
with its own previous value. Publish a complete replacement with private
version numbers only when that value changes. No primary revision, exact
transaction log, removed row or previous permission scope belongs in a
filtered report. A failure to resolve the identity closes the handle.

Background delivery still closes one subscription on an uncaught error.
Internal diagnostics distinguish callback, refresh and authorization
failures using keywords. They retain no exception text, values or stack
traces. Applications that want to recover inside a callback can catch
their own errors there.

The [reader checks](../../test/jank/subscription_parity.jank) cover
duplicates, an intervening query, hidden writes and two cursors that
reach the same view at different times. The [delivery checks](../../test/jank/subscription_delivery_filters.jank)
exercise a grant change during refresh.
