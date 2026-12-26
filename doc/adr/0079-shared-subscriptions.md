# ADR-0079 · Share immutable subscription results

**Experiment · [M66](../../ROADMAP.md#m66-share-immutable-subscription-results)** · [Decision records](README.md)

## One answer, two refresh reports

Since this experiment, [filtered reports](0086-filtered-reports.md)
can also maintain visible matches. [M79](0092-subscription-resources.md)
adds a size limit to the entry limit described below.

An order total changes from 42 to 50 and back to 42. A dashboard
refreshes after each edit. A second dashboard misses the first edit.
Both now show 42, but only the first should report a change.

| Reader | Last total | New total | Removed | Added |
| --- | ---: | ---: | --- | --- |
| First | 50 | 42 | 50 | 42 |
| Second | 42 | 42 | ∅ | ∅ |

In [M65](0078-subscription-probes.md), two subscribers could build
the same answer twice. Let the second reader reuse the first reader's
immutable answer and the state that supports it. Keep the revision,
last delivered value, change tracking and close hooks on each
[subscription](../../src/javelin/subscription.jank).

## What a reader can reuse

The first reader at a snapshot updates the affected roots or rebuilds
the answer. Another reader with the same query and inputs on that
snapshot can adopt the result, including the per-root counts that let
future retractions remove a row only when its last match disappears.
For a [nested pull](0076-incremental-pull-projections.md) the reader
can also reuse the root index and projected rows.

### When two readers can share a change

The [first version](../../benchmarks/subscriptions/M66/README.md#first-cut-pilot-and-regression-diagnosis)
compared whole results when a reader reused a changed answer. On
8,192 posts a small edit took the second union reader 8.1 ms at the
median, up from 0.5 ms when it processed the edit independently.
The mixed workload took 6.3% longer overall.

For a maintained set of tuples, give each published answer a unique
token. During an incremental update the first reader already computes
which rows entered or left the set. Keep that difference for one step
when it contains at most 1,024 rows, along with the starting token and
revision. The token carries no reference to the previous database or
answer. A second reader can reuse the difference only if it starts
from that exact token and revision and reaches the same cached answer.

A reader that skipped an edit, or rebuilt independently after eviction,
compares against its own previous answer. So does a reader following
a large change. A pull subscriber ignores the first reader's change
flag. Two entities can project to the same map, so an unordered
projection still has to account for duplicate rows.

### Cache lifetime

The [connection cache](../../src/javelin/subscription_cache.jank)
keeps up to 32 entries at the latest source revision it has accepted.
Lookup checks the exact snapshot object, source kind, query syntax
and input values. A list and a vector can mean different things in a
query. Preserve that distinction in the key. Skip sharing when
constructing a bounded key would require keeping a function or other
opaque input. An ordinary primary query outside maintenance and pull
projection continues to execute independently.

Manual readers publish completed entries. Two concurrent misses can
both do the work. [M67 listeners](0080-subscription-delivery.md#sharing-work-in-progress)
can also join a refresh in progress. A late completion from an older
revision cannot evict a newer entry. Eviction leaves existing readers
intact. Closing the last subscription or its primary connection
empties the cache. A slow subscriber can still retain an older snapshot
until it advances or closes. The entry limit leaves the size of each
answer unbounded.

## Following a live policy

Pass a live `d/filter` handle to `d/subscribe` in place of the primary
connection. In the [sales example](../../examples/jank/README.md#authorized-reads),
Jo's branch assignment and the order totals can change together.
Every initial read and refresh checks the identity on one committed
snapshot and resolves the [visible facts](0060-filtered-databases.md)
before looking for a shared answer.

Two principals can share when [M49](0061-policy-reuse.md) supplies
the same indexed selection. Equal role names or equal revision numbers
alone cannot establish this. A newly materialized filtered database
can start from revision zero, even if it represents a different branch.
The underlying commit orders cache entries. Each selection's identity
determines which entries the reader can use.

Filtered subscriptions evaluate `d/q` on that selection. Eligible
positive patterns, projections and built-in aggregates can reuse a
completed answer. A miss runs the query over the authorized database.
Applying raw transaction deltas to filtered state would miss changes
such as a branch transfer that alters access to every order without
editing any of them. Filtered reads acquire no exact change history
on the primary. The planner and query operators see ordinary indexes.

Each filtered report contains `:result`, `:changed?`, `:from` and `:to`.
The two positions count observed changes to this answer, starting at
zero. A hidden write that leaves the answer unchanged advances neither.
Return the full replacement even for a relation. Sending removed rows
could repeat information that is now outside the reader's permissions.

## Authorization and lifetime

* Keep the handle in trusted code. `@sub` returns the last delivered
  value without consulting the store. Call `d/refresh!` before serving
  another request. A transaction cannot recall values already delivered.
* A change in permissions can yield a different result or an empty one.
  A missing or reassigned principal identity denies the refresh, closes
  the subscription and clears its cached answer.
* Closing the live filter closes its subscriptions, including a refresh
  still running. Other sessions can keep using their own handles.
  Closing the primary closes every subscription on that connection.
* A predicate on a fixed snapshot, a resolver supplied to `auth/bind`,
  a transaction and a remote connection remain outside this API.
  M66 leaves refresh timing to the reader.

### Automatic delivery

[M67](0080-subscription-delivery.md) lets several commits wake a single
refresh in the trusted application. Even an empty notification sent to
the user could reveal activity in another branch. The listener receives
only a changed, authorized result. Closing a session cancels pending
delivery.

## Verification

The [sharing checks](../../test/jank/subscription_sharing.jank)
compare staggered readers with fresh queries and cover separate stores,
mutable callbacks and eviction. The [listing trace](../../test/jank/subscription_rebuild_traces.jank)
forces the first reader past the change window and checks the second
reader's net change against a separate model.

The [filter tests](../../test/jank/subscription_filters.jank) exercise
overlapping scopes, per-value restrictions, reassignment, aggregation,
pull and identity loss. The [lifecycle tests](../../test/jank/subscription_lifecycle.jank)
race two independent readers and close a filter during evaluation.
The [benchmark report](../../benchmarks/subscriptions/M66/README.md)
compares aligned and staggered readers, individual subscriptions and
the cost of following a live filter.

Reusing small changes brought that second reader's median down to
40 µs. The mixed workload took 28.7% less time than M65 across three
paired runs at 8,192 posts. The single pull control took 10.5% more
time at the median, with substantial variation. In a [four-reader
policy test](../../benchmarks/subscriptions/M66/README.md#filtered-policy-scope-controls),
60 of 120 refreshes reused an authorized answer. None reused a
primary connection's change report.
