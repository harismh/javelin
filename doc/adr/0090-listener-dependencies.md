# ADR-0090 · Route listener wakeups

**Experiment · [M77](../../ROADMAP.md#m77-route-listener-wakeups)** · [Decision records](README.md)

An order total depends on prices and quantities. A nested receipt
can also depend on the buyer's name. A grant can change the visible
receipt without changing any of those facts.

The [store](../../src/javelin/store.jank) still sends one coalesced
signal. The [scheduler](../../src/javelin/listener_scheduler.jank)
indexes listeners by the attributes in their maintenance and pull
plans. Its waiter captures the next signal before reading the latest
summary. It unions the attributes across all covered revisions and
enqueues each affected listener once. A change that arrives while a
listener runs schedules another pass after the current callback.

Always schedule filtered readers and readers whose dependencies are
unknown. A gap, different lineage or changed schema wakes everyone.
Enrolling a new listener also queues a check so a commit between
subscription and registration cannot be lost. A wakeup only requests
a refresh. Readers deliver an answer only after checking for a change
and, for filtered readers, rechecking access.

The [routing checks](../../test/jank/subscription_resources.jank)
count runs after the queue drains. The [delivery tests](../../test/jank/subscription_delivery_filters.jank)
change access while a callback is pending.
