# ADR-0084 · Share delivery workers across listeners

**Experiment · [M71](../../ROADMAP.md#m71-share-delivery-workers-across-listeners)** · [Decision records](README.md)

## One cursor per screen

[M77](0090-listener-dependencies.md) keeps this worker pool and
narrows the set of listeners queued after each publication.

A screen can hold a [subscription](0080-subscription-delivery.md) for
hours between updates. In M67 each listener occupied a thread for that
whole interval. The work that must stay private is the reader's cursor,
its access checks and its last delivered answer. A free worker can pick
up the next refresh.

Give each [local store](../../src/javelin/store.jank) with listeners
one waiter for its commit signal and four workers. Connections to the
same store share this pool. A writer publishes the new snapshot and
wakes the waiter. The writer never walks the listener list, evaluates
a query or invokes a callback.

## How a delivery catches up

1. Register the listener and queue an initial refresh. This covers
   commits between `d/subscribe` and `d/listen!`. An unchanged answer
   produces no callback.
2. On wakeup, the waiter captures the next signal before dispatching.
   A commit during dispatch therefore signals the next pass.
3. The [scheduler](../../src/javelin/listener_scheduler.jank) advances
   its generation and adds ready listeners to a queue. Each listener
   has at most one queued or running task.
4. A worker records the generation and claims one task. It runs the
   [refresh and callback](../../src/javelin/subscription.jank) outside
   the queue update. If the generation advanced while the worker was
   busy, the listener gets one more turn at the back of the queue.

The generation is a wakeup counter. The subscription still computes
its own report against its previous answer. Ten writes during one
callback may yield just one more report. A filtered subscription keeps
its [private version and replacement semantics](0083-detached-view-transitions.md).
There is no ordering guarantee across different listeners.

The queue stores each ready listener's previous and next IDs in an
immutable map. Adding to the tail, taking from the head or cancelling
a task in the middle changes only the affected links. The waiter
still scans the live registrations on a wakeup. If a worker claims a
task while the waiter builds a new queue, the waiter may have to retry.

## Lifetime and limits

Closing a listener drops its queued work. A callback already running
can finish. Closing the last listener retires the pool, wakes idle
workers and releases the store signal. A new registration can start
another pool while an old callback returns. Closing the connection
that first enrolled a listener leaves other connections' listeners
in place.

One blocked callback occupies one worker. If all four block, delivery
waits until one returns. Keep callbacks short and avoid waiting for
another listener in the same pool. A publication can still cause work
proportional to the listener count, including queries whose answers
stay the same. The pool limits concurrent work and the queue coalesces
commits. Neither bounds the size of the answers applications keep.

The [scheduling checks](../../test/jank/subscription_scheduling.jank)
exercise a stalled reader, cancellation during a burst and immediate
re-enrollment. The [delivery checks](../../test/jank/subscription_delivery.jank)
cover sibling connections and callbacks that transact or close.
The [measurements](../../benchmarks/subscriptions/M71/README.md)
separate writer latency, time to the last reader and idle resources.
