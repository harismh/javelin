# ADR-0070 · Build aggregate indexes in one pass

**Experiment · [M58](../../ROADMAP.md#m58-build-aggregate-indexes-in-one-pass)** · [Decision records](README.md)

[ADR-0071](0071-history-policy.md) sets the retention policy for
snapshots, query explanations and durable history.

## A reader skips a batch

East and West both sell items priced from 1 to 48. East has two sales
at each price. West has one. A report asks for each store's count and
sum of **distinct** prices.

```clojure
[:find ?store (count ?amount) (sum ?amount)
 :where [?s :sale/store ?store]
        [?s :sale/amount ?amount]
 :order-by ?store]
```

Move 48 sales from East to West, one at each price. Do it again.

| Revision | Proofs per price at East | Proofs per price at West | Result |
| --- | ---: | ---: | --- |
| Initial | 2 | 1 | East and West each have 48 prices totaling 1,176 |
| First move | 1 | 2 | Same totals, different sales |
| Second move | 0 | 3 | Only West remains, with 48 prices totaling 1,176 |

After the first move the reader can reuse the result. It must still
update the sales that support each price. A reader that skips directly
to the last revision needs to remove East once, even though 96 sales
moved. The [storage test](../../test/jank/provenance_storage.jank)
checks both routes, including the facts that explain the final answer.

## Where temporary data lives

[M57](0069-incremental-aggregates.md) already decides when to update
an index and when to rebuild it. A rebuild turned the entire set of
distinct combinations into a vector of additions, then grouped those
additions before computing totals. Those temporary collections grew
with the number of distinct inputs, even for a report with two groups.

The [aggregate builder](../../src/javelin/query/provenance_aggregate.jank)
now reads the support map directly. Each positive key represents one
distinct input, regardless of how many proofs it has. For counts and
integer sums, a touched group gets a private vector of accumulators.
The same code can start from an existing group's values when several
inputs change. A minimum still needs its ordered tree of candidates
so a retraction can expose the next winning value.

The [proof store](../../src/javelin/query/provenance_storage.jank)
can accumulate support as it packages each root. During an update it
combines additions and removals before deciding which inputs entered
or left the result. If a root's proof changes but its support counts
stay the same, the reader replaces the proof and skips the arithmetic.

Only the current call owns the transient collections. It freezes them
before returning a new state. Previous readers keep their original
proofs, counts and results. The [aggregate tests](../../test/jank/provenance_aggregates.jank)
check that an earlier state still answers correctly after a large edit.
They also check overflow and the recomputation of floating-point sums.

## What the writer pays for

The [store](../../src/javelin/store.jank) records a bounded summary of
affected rows and attributes on ordinary writes. While a consumer
requests [exact changes](0063-committed-changes.md), the writer also
collects the effective retractions and assertions, accounts for their
size and stages them for publication. Several readers can share this
history.

The reader decides when to advance. It can use the database value in
the transaction receipt immediately or catch up across several commits.
If the history no longer covers that interval, it rebuilds from its
target snapshot. No transaction has to update every retained query.
Both the public query interface and the on-disk format stay unchanged.

The [write study](../../benchmarks/provenance/M58/README.md) times
`d/transact!` through receipt delivery. It also measures the additional
time to refresh a retained report after each successful transaction.

## Decision

Keep the builders private to the experimental retained query path.
Keep M57's thresholds for deciding whether to rebuild. Using the same
decisions on both builds let us compare the cost of doing the same work.

In three [paired runs](../../benchmarks/provenance/M58/README.md#retained-construction-and-refresh)
on 1,024 posts, moving 1,024 values between groups took 7.50 ms at
the median, down from 13.31 ms. Updating one score took 111 µs, up
from 101 µs. The 16,384-post grouped report took 453 ms to build,
down from 551 ms. Median physical footprint fell by 34 MiB while the
estimated increase in live heap during construction rose from 72 to
79 MiB. These measurements cover different costs. We cannot infer the
size of the retained index from either measurement alone.

The writer still pays for exact change history. In the
[separate file-backed test](../../benchmarks/provenance/M58/README.md#write-study-results)
with 32 updates per transaction, the median write took 677 µs with
ordinary summaries and 833 µs with exact history. In a third run mode
a reader refreshed its report after each commit. That refresh alone
took 580 µs at the median. The combined median was 1,524 µs.

The [back-to-back comparison](../../benchmarks/provenance/M58/README.md#longer-back-to-back-disk-follow-up)
also found a batch cost with exact history disabled. In the second
half of each run, Javelin's median for 32 updates was 623 µs and
Datalevin's was 407 µs. Investigate transaction processing and
commit waits separately before changing the reader's policy.
