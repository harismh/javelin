# ADR-0092 · Bound shared state

**Experiment · [M79](../../ROADMAP.md#m79-bound-shared-state)** · [Decision records](README.md)

Thirty-two small answers and thirty-two copies of a large report can
have very different costs. Cache admission needs to account for the
size of each entry. A reader also needs to know which roots to revisit,
even if no consumer needs the previous values of changed facts.

Local maintained subscriptions, pull projections and bound readers lease the
[store's summaries](../../src/javelin/store.jank). A summary identifies
changed rows and attributes. A reader checks its lineage, narrows the
attributes and can revisit extra rows. If coverage runs out or the work
is too large, it rebuilds from the pinned target. Explicit consumers
of exact changes still opt in separately. A commit without an active
reader skips collecting IDs and attributes. It marks a gap in the
bounded window. A later reader cannot infer that nothing changed in
that interval. Releasing a handle or closing its connection releases
the lease even if the application keeps an old immutable result.

The [query cache](../../src/javelin/subscription_cache.jank) and
[policy cache](../../src/javelin/filter/cache.jank) each allow at most
32 entries. The experimental limits are 524,288 estimated slots per
entry and 1,048,576 per cache. Estimate cost from collection sizes,
including support or grant rows and the top level of an answer.
Charge the fact count of a detached view when available. Ordinary
row snapshots share a primary database that lacks a stored fact
count. Admission does not scan its postings to estimate that cost.
Skip oversized entries and evict older ones when necessary. Readers
can still compute a complete answer independently.

The estimates do not measure physical bytes or recursively count
nested values. Readers can keep their own snapshots and results alive
after eviction. The [resource tests](../../test/jank/subscription_resources.jank)
cover admission, eviction and release. Measure retained memory and
writer latency separately from cache counters.
