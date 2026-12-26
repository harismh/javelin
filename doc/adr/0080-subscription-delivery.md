# ADR-0080 · Deliver changed subscription results

**Accepted interface · [M67](../../ROADMAP.md#m67-deliver-subscription-changes)** · [Decision records](README.md)

The [current contract](README.md#accepted-interfaces) covers ownership
of the cursor, coalescing, serial callbacks and close. The
[worker pool](0084-listener-scheduling.md), [wakeup rules](0090-listener-dependencies.md)
and [failure diagnostics](0086-filtered-reports.md) are implementation choices.

## What should a slow screen see?

A screen shows an order for 42. Its next redraw starts at 50. While
the callback is busy, the writer commits 60, 65 and 70. The next
redraw should show 70. For a plain relation the report removes 50
and adds 70. If the total returned to 50 before the callback finished,
the screen would already be up to date.

Keep [manual refresh](0075-pull-based-subscriptions.md) as the default.
For a live screen, [attach a listener](../../examples/jank/README.md#listening-for-changes)
to an existing subscription with `(d/listen! sub callback)`. The call
returns the same handle. The worker checks for changes since the initial
query or last successful refresh. This covers the gap between reading
`@sub` and registering the callback without replaying the initial answer.

## One cursor per reader

The [worker](../../src/javelin/subscription.jank) owns the cursor until
close. A second listener or a manual `d/refresh!` could consume a change
before the original listener saw it, so both calls fail on that handle.
Two consumers can open two subscriptions. They can [share completed
answers](0079-shared-subscriptions.md) and still see different changes.

The worker uses the same refresh and report code as a manual reader.
It advances through unchanged answers silently. On a primary, `:from`
can therefore be newer than the previous callback's `:to`. The old
answer is still the one that callback saw. For a maintained relation
that falls behind the [change window](0063-committed-changes.md),
refresh rebuilds or reuses the current answer and computes the net
difference from the reader's previous one.

## Waking the worker

This section describes the original M67 worker. [M71](0084-listener-scheduling.md)
keeps the store signal and shares workers across listeners.

The first listener installs one promise on the [local store](../../src/javelin/store.jank).
After publishing a new revision to its connections the writer replaces
that promise and wakes the waiters on the old one. The signal carries
no query, rows, principal or commit number. The writer runs no subscription
queries or delivery callbacks and keeps no list of pending deliveries.

1. The worker saves the current promise **before** refreshing.
2. It refreshes, publishes the new answer to `@sub` and calls the
   listener only if the answer changed.
3. It waits on the saved promise. If a write raced the query or
   callback, the promise is already fulfilled. The next iteration
   reads the latest snapshot even if several commits went by.

Closing a listener also wakes waiters. A peer checks again because a
commit may have followed that close while the peer was busy. The last
listener releases the signal. Stores without listeners allocate no
delivery signal on commit. A second connection to the same store in this process
can wake the reader. An external process alone cannot. A reader that
needs to detect external writes can call `d/refresh!` on a manual handle.

## Sharing work in progress

Waking every listener together exposed a weakness in the completed
answer cache. Four listeners all looked up the same answer before the
first had finished computing it. In a separate trace over 20 writes,
the first implementation reused zero of 80 answers. The database
repeated the same maintenance four times.

After resolving the source, a worker that misses the [connection
cache](../../src/javelin/subscription_cache.jank) can claim the computation
for that query, its inputs, the source revision and the exact snapshot
object. Another worker with the same key waits for the computation,
then looks up the completed answer. Each reader still compares against
its own last result. It can reuse the small set of added and removed
rows only if its starting revision and answer token match.

The worker releases its claim before invoking user code. If it fails
or closes, waiting readers can compute the answer themselves. A reader
that stops waiting cannot cancel another reader's work. Each connection
tracks at most 32 computations at once. When all slots are in use,
another distinct query can proceed independently. Manual refreshes and
queries with opaque inputs skip this coordination.

On the same trace, automatic delivery and sequential refresh now both
compute 20 answers and reuse 60. The workers revisit 2,192 roots in
total, down from 8,768. We measured elapsed time in separate runs
with this instrumentation disabled.

With a live filter, readers have to construct the authorized snapshot
before reaching the query cache. [M68](0081-shared-policy-projections.md)
also shares that construction when the readers have the same grants.

## Authorization and cancellation

For a [live filter](0060-filtered-databases.md), each attempt resolves
the bound identity and visible facts on one snapshot. After building
the report the worker checks the primary revision again. If the source
advanced, it discards the candidate and retries from the last published
answer. This also discards the candidate's private version increment.
Under sustained writes a slow filtered query can take several attempts
to observe a stable revision.

Only a changed visible answer reaches the callback. It receives a
complete replacement with private `:from` and `:to` positions. Removed
rows could repeat data the reader can no longer see. A hidden write
alone produces no callback. A grant change can clear the result.
If the principal disappears or its lookup ref identifies another
entity, the subscription closes.

Closing the subscription, filter or parent connection clears `@sub`
and cancels pending delivery. A callback that already claimed its
report can finish. User code runs outside the writer and can transact
or close its own subscription. An uncaught callback or refresh error
closes only that subscription. An application can use `d/closed?` to
detect closure and subscribe again. Values already delivered remain
ordinary immutable values. A new request requires a fresh authorized
read.

## Limits and evidence

M67 bounded pending work but kept one jank worker thread per listener.
[Sharing workers](0084-listener-scheduling.md) bounds the active pool.
Each listener still retains query state and a result. A store publication
can prompt a refresh even when the answer will stay unchanged. For
expensive queries that readers check infrequently, manual refresh can
be cheaper. There is no durable cursor or replay of every intermediate
change.

The [delivery tests](../../test/jank/subscription_delivery.jank) hold
one callback across 40 commits, exercise sibling connections and let
a callback write and close itself. They pause a shared computation
and check the waiting reader after success, failure and cancellation.
The [policy tests](../../test/jank/subscription_delivery_filters.jank)
move a reader between branches during evaluation and change the bound
identity during a callback. The [measurements](../../benchmarks/subscriptions/M67/README.md)
separate writer latency, time to the last answer, catch-up after a
blocked callback and the cost of idle listeners.
