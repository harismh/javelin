# ADR-0075 · Refresh a subscribed query on demand

**Accepted interface · [M62](../../ROADMAP.md#m62-pull-based-subscriptions)** · [Decision records](README.md)

The [current contract](README.md#accepted-interfaces) covers manual
refresh, the last immutable result and a private cursor per reader.
The [change tracking strategy](0092-subscription-resources.md) and
[aggregate plans](0088-subscription-aggregates.md) have since evolved.

## What should a screen show after three writes?

A reader sees an order for 42. The next three transactions change the
total to 50, correct it back to 42 and edit an unrelated customer. The
reader refreshes once. The revision has advanced by three, the answer
is unchanged and the report contains no added or removed rows. The
intermediate correction matters to an audit log. It has no effect on
the screen.

## Decision

Let the reader choose when to refresh. Keep the query, inputs and last
answer together in a closeable [subscription](../../src/javelin/subscription.jank).
The [public API](../../examples/jank/README.md#query-subscriptions)
adds two functions to [`javelin.core`](../../src/javelin/core.jank).

| Operation | Effect |
| --- | --- |
| `(d/subscribe form conn & inputs)` | Evaluate the query at one committed snapshot. |
| `@sub` | Return the last published answer without probing the store. |
| `(d/refresh! sub)` | Choose a committed snapshot and return the net change since the last successful read. |
| `(d/close sub)` | Release retained state. Closing the parent connection does this too. |

Each report includes `:from`, `:to`, `:changed?` and `:result`.
Plain unordered relations add `:added` and `:removed` row sets.
For other shapes the full result preserves order, multiplicity,
labels and scalar values. For example, two entities can project to
identical maps in a `pull` expression. Removing one still changes the
answer. A comparison of sets would miss that change.

An update to a related entity can change a nested projection without
touching any fact on the root entity. Evaluate `pull` inside the query
against the same snapshot. Keep `d/pull` as the single-snapshot lookup.

## What work is retained?

These are the M62 execution paths. [M63](0076-incremental-pull-projections.md)
adds incremental refresh for eligible nested pull queries.

* For a supported positive query, the [maintenance plan](0064-incremental-positive-queries.md)
  holds its previous immutable snapshot and counts the matches supporting
  each output. It can revisit the affected roots after a sparse change.
  A dense change can make rebuilding cheaper. A gap in the
  [committed change window](0063-committed-changes.md) requires a rebuild.
* During an incremental update, each affected root contributes its
  old and new output keys. Compare membership for just those keys
  before and after the entire update. Losing one of two matches for
  a row leaves it in the result. Losing the last match removes it.
  A rebuild compares the complete sets instead.
* Other queries run through `d/q` when the revision advances. These
  readers keep the answer and query inputs and need no exact change
  records. A poll at the same revision reuses the cached answer.
* Writers publish ordinary commits. While a maintained reader exists
  they also record bounded exact changes once per store. Each reader
  pays for its own derived state. The last tracked reader to close
  releases the shared exact records, even if other connections stay open.

The change window covers at most 32 revisions and can expire earlier
under its size limits. A subscription can retain an older snapshot for
longer than that. Close idle handles to release this memory. A result
subscription needs neither a [packed proof graph](0074-packed-proof-memory.md)
nor a [permanent history](0071-history-policy.md). After reopening a
store, subscribe again to start at the current revision.

## Concurrency and lifetime

Each subscription advances independently. Two refreshes on the same
handle serialize. The second starts from the first successful publication.
A commit during evaluation can be picked up by the next refresh. A failed
query leaves the previous answer available for retry. Closing a handle
is idempotent and prevents an unfinished query from republishing its
answer. Results already returned remain ordinary immutable values.

M62 accepted one local, unfiltered primary connection.
[M66](0079-shared-subscriptions.md) adds live policy filters and
specifies how to refresh when a reader loses access.
[M67](0080-subscription-delivery.md) lets a listener take over refresh.
Transactions may abort and remain ineligible. Durable offsets and
replay of every intermediate event are outside this API.

## Evidence

The [query checks](../../test/jank/subscriptions.jank) compare cached
results with fresh queries and force change-window expiry. The
[lifecycle checks](../../test/jank/subscription_lifecycle.jank) cover
two handles on one store, rollback, reverse references, disk-backed
rows, concurrent refreshes, failed evaluation and close during a read.
The [benchmark](../../benchmarks/subscriptions/M62/README.md) compares
subscriptions with direct and prepared queries over the same writes.

On the [1,024-post workload](../../benchmarks/README.md#query-subscriptions),
subscriptions reduced total measured write and read time from 7.83 to
0.93 seconds for the union. They also raised peak physical footprint
from 69.7 to 86.8 MiB and increased the 99th-percentile read from
50.9 to 55.0 ms compared with prepared queries. Use a subscription
when repeated reads justify keeping that state alive. For an occasional
lookup, `d/q` needs no cleanup.
