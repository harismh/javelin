# Javelin benchmark guide

[Project overview](../README.md) · [Performance summary](../README.md#performance)

Use the reports below to reproduce a result or choose a workload for
your application. They cover different builds on a 14-core Apple M4 Pro
with 24 GiB of RAM. Each comparison uses the controls from its own study.
Query timings generally exclude import. The load studies measure that
cost separately.

- [IMDb joins](#imdb-joins) compares Javelin with PostgreSQL, Datalevin and SQLite.
- [Capacity and disk traffic](#capacity-and-disk-traffic) covers large synthetic joins and DuckDB.
- [Record access and writes](#record-access-and-writes) covers YCSB, contention and durability.
- [Authorized reads](#authorized-reads) compares access policies and the cost of maintaining visible facts.
- [Query maintenance](#query-maintenance) compares updating a result with rerunning the query.
- [Factorized provenance](#factorized-provenance) measures the cost of keeping the facts behind an answer.
- [Query subscriptions](#query-subscriptions) compares direct queries, prepared queries, manual refresh and automatic delivery.
- [Analytics and graphs](#analytics-and-graphs) covers join counts, updates, graph traversals and disk spilling.
- [Catalog search](#catalog-search) covers ingestion, text, documents, vector recall and reopening.
- [Recovery and replication](#recovery-and-replication) covers backups, replay lag and compaction.
- [Regression test timings](testing/M50/README.md) show how compilation and caching affect local test runs.

The reports distinguish a process’s physical footprint from its resident
memory. On macOS the footprint can exclude clean file-backed pages.
For data larger than RAM, check resident memory and disk traffic too.

## IMDb joins

The [Join Order Benchmark](JOB-bench/README.md) runs 113 queries
over 277,878,454 IMDb facts. In the [M42 layout comparison](JOB-bench/results/M42/README.md#job-regression),
segmented columns with statistics took **3.983 s** and the original
layout took **4.112 s**. Those are medians of two timed passes after
warm-up. Both layouts matched every expected answer. Their median
peak physical footprints were 233.4 and 215.6 MiB respectively.

The [earlier eight-pass comparison](JOB-bench/results/2026-12-12-paired/README.md)
timed planning through result collection on the same 113 JOB queries.
The store was already open and the typed columns already built.

| Engine | Time for 113 queries | Peak physical footprint |
| --- | ---: | ---: |
| Javelin | 3.977 s | 201.0 MiB |
| Datalevin | 49.081 s | 2,446.0 MiB |
| PostgreSQL 18.6 | 109.386 s | 1,019.0 MiB |
| SQLite 3.51.1 | ≥ 846.094 s | 115.7 MiB |

![Query times by IMDb join family for Javelin, Datalevin, PostgreSQL and SQLite](JOB-bench/results/2026-12-12-paired/job-family-latency.svg)

Javelin took 96.4% less time than PostgreSQL in consecutive passes.
[Alternating the engines](JOB-bench/results/2026-12-12-paired/README.md#run-order)
changed their medians to 6.830 s and 103.040 s. The 100 ms memory
sampler included PostgreSQL’s client, server and workers.

[Datalevin and SQLite](JOB-bench/results/2026-12-07-job-range-scans/README.md)
ran earlier on the same machine. Nine SQLite queries timed out and
nine other answers differed under SQLite’s default `LIKE` semantics.
The [layout experiment](JOB-bench/results/M40/README.md)
measures the effect of switching between the two IMDb files.

### Filtering compressed integers

The [M45 build](JOB-bench/results/M45/README.md#final-relational-regression-check)
matched all 113 JOB answers in 4.26 s and all 146 STATS-CEB answers
in 0.506 s at the median. The compressed JOB run took 10.6% longer
than the earlier M43 raw run. Those measurements came from separate
sessions.

The [JOB follow-up](JOB-bench/results/job-encoding/README.md) traced
most of the gap to filters on production years. It tested each build
on both layouts in six rounds, reversing the order each round. Each
cell shows the median time for all 113 queries after warm-up.

| Numeric filter | Raw integers | Compressed integers |
| --- | ---: | ---: |
| Compare decoded values | 3.912 s | 4.251 s |
| Compare packed offsets where available | 3.908 s | 3.816 s |

The compressed file was 8.0% smaller. With the new filter, the suite
finished 69–126 ms sooner on that file in every round. On 25 of the
113 queries the raw layout still had a lower median.

## Capacity and disk traffic

The [capacity study](JOB-bench/results/M39/README.md)
installed 2.17 billion prebuilt facts in two stages totaling 58.25 s.
The [large join study](JOB-bench/results/M41/README.md)
scaled to 152 million entities per side. With shuffled references,
reusing the target selection cut a broad count from 7.94 s to 546 ms.

The [64-column test](JOB-bench/results/M42/README.md)
counted 144,875,020 matches on every run. The two Javelin builds read
the same 85.10 GiB file. Larger blocks and selective read-ahead cut
the time from 281.00 s to 62.08 s with almost identical disk traffic.

![Single-threaded join times for Javelin and DuckDB with and without compression](figures/wide-join.svg)

| Engine and storage | Threads | Elapsed | Disk reads | Peak footprint | Peak resident |
| --- | ---: | ---: | ---: | ---: | ---: |
| Javelin M41 | 1 | 281.00 s | 73.09 GiB | 128.4 MiB | 5.71 GiB |
| Javelin M42 | 1 | 62.08 s | 73.06 GiB | 128.0 MiB | 6.36 GiB |
| DuckDB default | 1 | 51.87 s | 19.67 GiB | 16.23 GiB | 4.91 GiB |
| DuckDB default | 14 | 23.00 s | 19.72 GiB | 16.23 GiB | 4.82 GiB |
| DuckDB uncompressed | 1 | 193.19 s | 79.27 GiB | 17.91 GiB | 5.40 GiB |
| DuckDB uncompressed | 14 | 44.83 s | 78.69 GiB | 18.51 GiB | 5.24 GiB |

Each row is one observation. M41 took 418 s in the original study.
DuckDB’s default bit packing worked particularly well because payload
values repeat every 1,024 rows. Its tables occupied 21.67 GiB with
compression and 89.12 GiB without it.

The [M43 scan study](JOB-bench/results/M43/README.md) isolates each
side of that join. Changing the window size cut the source count from
100.53 s to 31.25 s at nearly identical disk traffic. A 13-column
variation took 34.18 s and 12.60 s respectively, measured as the
median of two passes. The packed join kept its own block size.

The [M44 encoding study](JOB-bench/results/M44/README.md) compares
fresh imports of the same facts. The 85.10 GiB synthetic store shrank
to 21.76 GiB. Its 64-column join took 56.50 s on raw values and
39.15 s on encoded values in a new pair. The IMDb file shrank by
8.0%. Its 113 queries took 3.85 s and 4.34 s respectively once the
data was in memory. The distribution of values and the cost of
decoding both matter.

The [M45 worker comparison](JOB-bench/results/M45/README.md#final-four-budget-worker-sweep)
times one query over 13 encoded columns. With the data in memory,
the median fell from 4.95 s on one worker to 0.685 s on eight.
Each pass counted 150,070,318 matches. For the larger raw scan,
the [planner](../doc/adr/0057-parallel-scans.md) kept the windowed
column loop because the input was still large after pruning.

## Record access and writes

The [YCSB suite](ycsb/README.md) covers both Datalog records
and named key-value stores. Each record holds ten 100-byte fields.
These Datalog results use eight workers.

| Workload | Javelin requests/s | Datalevin requests/s |
| --- | ---: | ---: |
| [A · 50% updates](ycsb/pages.md) | 15,336–17,263 | 94,684–100,226 |
| [B · 5% updates](ycsb/pages.md) | 113,108–136,842 | 551,869–568,889 |
| [C · prepared reads](ycsb/m0.md#datalog-c) | 2,764,032 | 1,686,438 |
| [E · 95% scans, 5% inserts](ycsb/steady.md#datalog) | 3,709 | 48,742 |

A and B show the range over two passes. Both engines flushed the
journal. Javelin also waited for the [data file to sync](ycsb/sync.md#what-each-engine-syncs)
before acknowledging each group of writes.

C shows the mean of two runs returning all ten fields. Javelin’s
throughput fell at 14 workers and its p99 latency rose to 132–133 µs.
E comes from the earlier sustained run. The [snapshot comparison](ycsb/snapshots.md)
and [write traces](ycsb/io-stalls.md) separate reader
costs from journal and data-file stalls.

![Prepared ten-field reads at four, eight and fourteen workers](figures/point-reads.svg)

The [mixed workload](replication/results/M46/README.md) schedules 512
writes per second while a reader checks point lookups, sums and text
searches. With typed columns, Javelin completed 30,720 writes and 30
compactions in 60 seconds plus 44 ms to drain. A separate 30-second
test used the ordinary row store on each engine. Write acknowledgment
at p99 took 16.00 ms on Javelin and 0.55 ms on Datalevin. The report
also measures waiting time from each write's scheduled arrival.

### Single writes and batches

The [M58 write study](provenance/M58/README.md#longer-back-to-back-disk-follow-up)
uses one writer, 1,024 posts and synchronous disk commits with the
optional journal off. Each `d/transact!` returns a receipt. The drivers
checked 30,720 receipts across three pairs of runs per batch size. The
table uses the second half of each run to reduce the influence of JVM
warm-up.

| Score updates per transaction | Javelin updates/s | Datalevin updates/s | Javelin p99 per transaction | Datalevin p99 per transaction |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 4,733 | 4,106 | 1.268 ms | 1.308 ms |
| 32 | 41,858 | 67,075 | 4.976 ms | 1.265 ms |

Single updates cycled over 128 posts. Batches cycled over all 1,024.
The full runs gave the same ranking. The [separate tracking test](provenance/M58/README.md#write-study-results)
also times the work of a reader that refreshes a grouped report after
each commit. On Javelin, the median disk time for a 32-update batch
was 677 µs with ordinary row summaries and 833 µs with exact history.
Writing and refreshing the report together took 1,524 µs at the median.

## Authorized reads

The [M51 refresh study](authorization/M51/README.md) checks a live
reader after 1 to 33 commits. With two distinct entities edited over
32 commits, catching up took **1.54 ms** at the median. Rebuilding the
2,560 visible entities took **96.75 ms** on the previous build. At 33
commits the history had expired and both builds took about 95 ms.
Keeping the history reduced plain write throughput by 8.4% in a
separate single-writer test. The [write measurements](authorization/M51/README.md#write-overhead-and-retained-history)
also cover an idle reader and optional tracking of exact changes.

The [M49 study](authorization/M49/README.md) measures how much work
two [live readers](../examples/jank/README.md#authorized-reads) can
share on one connection. Both builds read the same 46,360 source facts.
All 17,346 answers in the main comparison matched the reference stores.

Each time below includes binding a reader and making the first point
lookup after opening the store. The second reader has a different
identity and equivalent permissions. Times are medians in milliseconds
across two runs in opposite order.

| Policy | Visible facts | First reader M48 | First reader M49 | Second reader M48 | Second reader M49 |
| --- | ---: | ---: | ---: | ---: | ---: |
| One group | 172 | 122.39 | 0.88 | 121.18 | 0.32 |
| 128 groups | 22,784 | 893.69 | 67.84 | 893.55 | 0.78 |
| One group with tag restrictions | 136 | 178.21 | 0.91 | 169.44 | 0.32 |

For 128 groups, a warm pass over 14 queries took 101.42 ms on M49,
104.00 ms on M48 and 104.29 ms on a separate store of visible facts.
The extra reader added 8.61 MiB of retained heap on M48. Its M49
increment was within measurement noise. The [M48 study](authorization/M48/README.md)
also compares live filters with a predicate over a fixed snapshot.

The earlier [M47 authorization study](authorization/README.md) runs 12
queries on a larger fixture with full access, selected attributes and
two different sets of visible entities. It checks results against
separate stores that contain only the allowed facts. The study measures the first read,
reuse by another reader with the same grant, and the first read after
a transaction changes membership.

On 540,672 facts, the first point lookup with full access took
0.17 ms, about the same as a direct read. Hiding two attributes
across the whole store took 1.26 s on first use. A second reader
with the same grant reused the indexes and took 0.14 ms. These
times exclude opening the store.

On the narrow grant, 16 of 50 warm passes over 12 queries took
more than 30 ms. The median was 13.8 ms. On a separate database
containing only those 320 visible entities, the median was 16.4 ms
and the slowest pass took 18.7 ms. The protected process kept the
whole source store open. The cause of the periodic pauses is unknown.

## Query maintenance

The [M52 study](query-maintenance/M52/README.md) compares a fresh
`d/q`, a reusable prepared query and an internal plan that retains
the current answer and the number of ways to derive each key.
It tests an overlapping union, a join and counts with and without
`:with`. All three paths read the same snapshot after each edit.
The timings separate initial construction from subsequent reads.

With 1,024 posts, maintaining the union took **0.244 ms** at the
median over a sequence of small edits, including some with no effect.
Repeating the prepared query took **36.487 ms**. When a single commit
affected all 1,024 posts, updating the union took **67.96 ms** and a
fresh query took **47.64 ms**. The number of posts reachable from a
changed fact matters more here than the number of commits.

The [adaptive comparison](query-maintenance/adaptive/README.md)
times two ways to produce the same answer and the support counts
needed for the next edit. When all 1,024 posts were affected, switching
to a rebuild cut the median from **65.545 to 47.571 ms** for the union
and **27.689 to 9.844 ms** for the join. For the small-edit sequence,
the union took **0.228 ms** with automatic selection and **0.161 ms**
with incremental updates forced. The sequence includes edits that
leave the answer unchanged. Timing order also affected short reads.

Across the full sequence of edits to 1,024 posts, automatic selection
saved **28–31%** for joins and counts and **4.8%** for the union.
With 128 posts, the union took **4.8% longer**. Each percentage is
the median change across three paired runs.

## Factorized provenance

The [M53 experiment](provenance/M53/README.md) asks whether the
same plan can compute an answer, count its derivations and explain
which facts contributed. The [prototype](../doc/adr/0065-factorized-provenance.md)
runs separately from the public planner.

With 1,024 posts, eight tags per post and 16 badges per owner, there
were 131,072 matching combinations. The query asked for each post once.
Keeping the two choices separate reduced median time from **856.06 ms**
for ordinary `d/q` to **28.63 ms**. On a simpler join the same approach
took **10.49 ms** against **6.65 ms** for `d/q`.

For the tag and badge query, packing the explanations reduced the
estimated extra heap in use after collection from **22.60 to 12.90 MiB**.
Peak physical footprint rose from **90.97 to 107.44 MiB** across the
isolated runs. Both representations keep their state in memory.

In M53 only five of the 146 STATS-CEB counts compiled. All five reused the
existing weighted tree and stayed within 5% of ordinary and prepared
execution. The four accepted [M24](relations/composition.md) and
[M27](relations/distinct-aggregation.md) queries used the prototype's
row evaluator and took **72–115 times** as long as ordinary `d/q`. The
compiler declined all 113 original JOB queries. The separate example
on the small JOB fixture measures one join from that workload.

### Sharing the join graph

[M54](provenance/M54/README.md) reused the planner's reference joins
and typed operators. All **146 STATS-CEB counts** compiled and returned
the expected answers through the weighted tree. The four previously slow
M24 and M27 queries ran as fused projections or grouped aggregates.

| Warm answer time | Ordinary `d/q` | Prepared | M54 |
| --- | ---: | ---: | ---: |
| STATS-CEB, 146 counts | 488.60 ms | 483.89 ms | 479.52 ms |
| M24, one projection | 3.69 ms | 3.76 ms | 3.97 ms |
| M27, three grouped queries | 11.88 ms | 11.79 ms | 11.70 ms |

Each cell is the median of 18 sums of individual query times. Calls
were interleaved and verified. Plan construction and explanation
retention are separate. **149 of 150** accepted queries took at most
5% longer than either baseline. The M24 projection missed that target
in the main run and met it in all five follow-up runs.

Preparing all 146 STATS queries cost **96–100 ms** for the experimental
plans and **5.7–6.1 ms** for ordinary `d/prepare-q`. The experiment builds
the graph and checks the distinct basis up front, even for a caller that
only needs the answer. The prototype still declined all 113 JOB minima,
two M24 queries with negation and one M27 query with an arithmetic binding.

### Planning on demand

[M55](provenance/M55/README.md) reran both builds with the same driver.
The compiler prepared all 146 STATS-CEB counts in **24.2 ms**, down from
**84.4 ms** in that comparison. None of the counts built instructions
for walking individual facts.

| STATS-CEB, 146 counts | M54 | M55 | Ordinary prepared queries on M55 |
| --- | ---: | ---: | ---: |
| Initial preparation | 84.38 ms | 24.16 ms | 4.98 ms |
| Preparation and first execution | 566.36 ms | 501.17 ms | 491.63 ms |
| Warm execution | 462.20 ms | 465.40 ms | 465.27 ms |

Each row reports a separate median of suite totals. The first two
include six passes with the starting order balanced across paths.
The warm row covers 18 repetitions. The two experimental builds
accepted the same 150 queries and both met the 5% warm target on 149.
The [M24 projection](relations/composition.md) missed the target in
both primary runs. In a longer follow-up it took 6.7% more time than
prepared execution on M55. The [report](provenance/M55/README.md)
also measures explanation and retention costs.

### Explaining minima

[M56](provenance/M56/README.md) added all **113 JOB queries** to
the experimental compiler. Across the four suites, it now accepts
**263 of 266** queries. Every accepted query ran natively and its
median warm time was within the 5% overhead target against both
baselines. This comparison has six warm samples per case, fewer
than M55's 18.

| Full JOB database, 113 queries | Ordinary `d/q` | Prepared | M56 |
| --- | ---: | ---: | ---: |
| Plan construction | Included in call | 5.42 ms | 66.24 ms |
| First call including setup | 3,812.10 ms | 3,784.97 ms | 3,875.01 ms |
| Warm execution | 3,762.38 ms | 3,759.51 ms | 3,758.26 ms |

These medians measure answers only. All three paths checked their
results against saved Datalevin answers. They share the page cache,
which affected the first pass. The
[explanation experiment](../doc/adr/0068-minimum-witnesses.md)
uses smaller databases. With 1,024 posts, removing one of four proofs
of the minimum score left the score unchanged. Updating its packed
explanation took **1.50 ms** against **35.80 ms** to rebuild it.

### Updating aggregates across revisions

[M57](provenance/M57/README.md) tracks when a distinct combination
of values gains its first proof or loses its last. The table shows
median refresh time over three paired runs with 1,024 posts. Both
versions retained the same answers and explanations.

| Edit | Query and storage | M56 | M57 |
| --- | --- | ---: | ---: |
| Change an unrelated attribute | Packed minima | 1.306 ms | 0.030 ms |
| Remove one of four proofs of the minimum | Packed minima | 1.497 ms | 0.057 ms |
| Remove the final proofs of the minimum | Packed minima | 1.549 ms | 0.086 ms |
| Change one score | Grouped count and sum, proof graph | 0.776 ms | 0.102 ms |
| Change half the scores | Grouped count and sum, proof graph | 9.528 ms | 10.745 ms |

The [aggregate index](../doc/adr/0069-incremental-aggregates.md)
helps most with small edits. Maintaining it also costs space. At
16,384 posts, the grouped count and sum workload used **276 MiB**
of process footprint against **259 MiB** for M56. These are the
midpoints of two runs per version.

For queries that only return answers, the compiler still ran **263 of
266** queries natively. In the first run, 262 met the 5% warm time
target against both ordinary and prepared execution. STATS-CEB query 23
missed it, then met it in all six follow-up runs with nine warm samples
per path in each run.

### Building aggregate indexes in one pass

[M58](provenance/M58/README.md#retained-construction-and-refresh)
builds group totals directly from the proof counts. The table shows
median times for complete sequences of updates on 1,024 posts. Each
sequence includes a rebuild after a gap in the change history. The
comparison reran M57 and M58 in three matched pairs.

| Retained query | M57 | M58 | Time saved |
| --- | ---: | ---: | ---: |
| Grouped count and sum, varying batch sizes | 87.515 ms | 67.969 ms | 22.3% |
| Grouped count and sum, many values on one entity | 56.531 ms | 38.218 ms | 32.4% |
| Minima with ties and retractions, proof graph | 28.756 ms | 24.476 ms | 14.9% |

For grouped counts and sums at 16,384 posts, median process footprint
fell from **276 to 242 MiB**. Small edits could still cost more.
Changing one score took 111 µs against 101 µs on M57. The
[design record](../doc/adr/0070-aggregate-builders.md) explains which
work a reader can skip and which work a writer must do.

### Explaining a change between snapshots

In [M59](provenance/M59/README.md), changing one customer's region
moved eight of 1,024 invoices between groups. The explanation traced
all eight moves to one retracted fact and one new fact. The table shows
median reader time across four runs with the execution order rotated.

| Work requested | Without exact tracking | With exact tracking |
| --- | ---: | ---: |
| Run the ordinary query twice | 25.1 ms | 24.6 ms |
| Build and compare both explanations, including planning | 58.0 ms | 59.9 ms |
| Refresh an existing in-memory proof graph and compare | 44.7 ms | 16.1 ms |
| Include planning and building that first graph too | 59.2 ms | 30.3 ms |

The reader reused 1,016 roots with tracking. Without it, the reader
rebuilt the second graph. Refreshing and comparing **packed** proofs
took 94.7 ms even with tracking. The [design record](../doc/adr/0072-differential-provenance.md)
explains why unchanged proofs still cost time. These timings exclude
the writes and the [cost of recording exact changes](provenance/M58/README.md#write-study-results).

### Reusing proofs across small edits

[M60](provenance/M60/README.md) reran M59 with the same driver as
the new build. One customer changed regions, moving eight invoices.
The table gives median time to refresh an existing state and explain
the change with exact tracking available. The last column includes
planning and building the initial state and index.

| Invoices and proof format | M59 | M60 without index | M60 with index | Indexed, including setup |
| --- | ---: | ---: | ---: | ---: |
| 1,024 in memory | 19.80 ms | 18.87 ms | 0.49 ms | 23.75 ms |
| 4,096 in memory | 99.76 ms | 106.64 ms | 0.52 ms | 117.60 ms |
| 4,096 packed | 462.34 ms | 432.04 ms | 1.33 ms | 337.87 ms |

The [reader](../doc/adr/0073-reuse-unchanged-proofs.md) decoded 16
packed proofs on that refresh. Its initial index cost 203 ms and
the process used 245 MiB, up from 229 MiB without the index and
197 MiB on M59. When every invoice moved or the change window
expired, rebuilding the index made comparisons slower.

### Memory during packed comparisons

[M61](provenance/M61/README.md) repeated the eight-invoice change
on a report with 4,096 invoices. The [reader](../doc/adr/0074-packed-proof-memory.md)
can now read contributing facts from unchanged packages without
rebuilding the expressions.

| Packed proofs | M60 time | M61 time | M60 footprint | M61 footprint |
| --- | ---: | ---: | ---: | ---: |
| Compare independent snapshots | 930 ms | 478 ms | 232 MiB | 146 MiB |
| Compare and rebuild the target index | 1,146 ms | 678 ms | 250 MiB | 180 MiB |
| Refresh and compare without an index | 424 ms | 221 ms | 145 MiB | 128 MiB |
| Refresh and compare with an index | 1.26 ms | 1.43 ms | 110 MiB | 128 MiB |

Times are medians of four runs with the initial state available.
Footprints are whole-process medians from three separate runs sampled
after comparison, before building the reference answers. For the
indexed refresh the difference was already present after setup. Both
versions saw zero median footprint growth during the comparison.

Including planning and initial preparation, the unindexed refresh
fell from 541 to 381 ms. The indexed refresh rose from 352 to 361 ms.

## Query subscriptions

[M62](subscriptions/M62/README.md) measures how long it takes a reader
to catch up after a series of commits. A [subscription](../examples/jank/README.md#query-subscriptions)
returns the new answer, its revision and whether the answer changed.
For the union query it also reports which rows appeared or disappeared.
One interval changes every owner. Others leave the answer unchanged
or let the reader fall behind by 32 or 33 commits.

The table gives median total time across three runs on **1,024 posts**.
Each run sums 472 in-memory writes and 180 polling intervals after setup.
The mixed case polls four readers in sequence at each interval. Direct
and prepared queries return answers only. Subscription times include
the refresh report.

| Workload | Direct | Prepared | Subscription |
| --- | ---: | ---: | ---: |
| Union with overlapping matches | 8.131 s | 7.825 s | **0.931 s** |
| Scalar count | 0.548 s | 0.547 s | **0.138 s** |
| Ordered nested `pull` | 3.235 s | 3.318 s | **2.510 s** |
| Two unions, one count and one `pull` | 21.317 s | 20.955 s | **5.044 s** |

An incremental union refresh can compare just the rows affected by
the edits. That cut the median for small edits from 1.466 to 0.211 ms
versus comparing the complete sets. Large edits and expired change
records still required rebuilds. The union’s 99th-percentile refresh
took 55.0 ms, compared with 50.9 ms for a prepared query. Median write
time rose from 41 to 45 µs. In M62, nested `pull` reran the query whenever
the revision advanced and saved work on polls with no intervening commit.

In three separate runs, median peak physical footprint for the union
was 69.7 MiB with a prepared query and 86.8 MiB with a subscription.
Both mixed workloads peaked near 104 MiB. These are whole-process
measurements, including the driver and its reference answers.

On a separate **128-post disk** trace, original Datalevin answered a
fresh union query in 1.175 ms at the median, compared with 5.83 ms
for direct Javelin queries. Refreshing a Javelin subscription took
0.227 ms at the median and 7.642 ms at the 99th percentile. Datalevin’s
99th percentile was 1.918 ms. The [study](subscriptions/M62/README.md)
details the different startup, durability and result contracts.

### Updating nested pull results

[M63](subscriptions/M63/README.md) reran the M62 subscription binary
alongside the new build. The query returns each post and its owner’s
category in post ID order. Editing one category can change eight posts
without changing which posts match the query. The reader follows the
references to those posts and [updates their projections](../doc/adr/0076-incremental-pull-projections.md).

On 1,024 posts in memory, the median refresh after a small edit fell
from **16.04 ms to 0.106 ms**. Counting only the 144 small edits that
changed the answer, the median fell from **15.965 ms to 0.611 ms**.
After one owner changed category, the reader reused all 1,016 unaffected
tuples and refreshed the result in 0.125 ms. Dropping a post from the
result took 2.75 ms because the reader rebuilt the row positions.

| In-memory workload | M62 subscription | M63 subscription | M63 prepared query |
| --- | ---: | ---: | ---: |
| Ordered nested `pull` | 2.385 s | **0.328 s** | 3.109 s |
| Two unions, one count and one `pull` | 4.804 s | **2.554 s** | 20.003 s |

Each cell is the median of three runs, summing 472 writes and 180
polls per reader. A subscription returns a refresh report. A prepared
query returns the answer alone. The refresh medians above pool
individual calls across runs.

After 33 commits, the oldest edit had fallen outside the summary
window. Rebuilding the pull result took 19.23 ms, up from 16.01 ms.
Across all polls the 99th percentile stayed near 19.2 ms.

Median peak process footprint rose from 68.9 to 84.8 MiB for the single
pull reader. Both mixed workloads peaked near 104 MiB. The single
reader allocated 61% fewer bytes over the run, including validation,
while keeping more data live between polls.

On the **1,024-post disk** workload, a fresh `d/q` took 7.72 ms in
original Datalevin and 17.60 ms in Javelin at the median. Refreshing
Javelin’s existing subscription took 0.127 ms. Its 99th percentile
was 19.10 ms, compared with 11.59 ms for Datalevin’s fresh query.

### Rebuilding a subscription

[M64](subscriptions/M64/README.md) tested what happens when many rows
change at once or the reader misses more than 32 commits. In M63,
these rebuilds accounted for 9% of polls and 92% of refresh time
with four readers. M64 [counts matches as the query runs](../doc/adr/0077-subscription-rebuilds.md).
When a nested query returns the same base rows, the reader can keep
their positions and render the cards in that order.

| Posts | Subscribed queries | M63 | M64 | Time saved |
| ---: | --- | ---: | ---: | ---: |
| 1,024 | Nested pull | 355 ms | 228 ms | 36% |
| 1,024 | Two unions, a count and a pull | 2.946 s | 1.134 s | **61.5%** |
| 8,192 | Nested pull | 1.575 s | 0.504 s | 68% |
| 8,192 | Two unions, a count and a pull | 7.136 s | 2.689 s | **62.3%** |

The table shows median time spent on writes and refreshes in three
in-memory runs per build, excluding setup. Both builds ran the same
driver. Compare across each row. The smaller dataset used 472 writes
and 180 polls per reader. The larger one used 118 writes and 45 polls
per reader.

For the single reader, a small edit that changed the answer took
0.307 ms to refresh at the median on 1,024 posts and 1.72 ms on
8,192. On the larger mixed workload, the median step after 33
commits fell from 1,658 to 633 ms. The 99th percentile for an
individual write rose from 20.34 to 21.61 ms.

All four workloads allocated fewer bytes over the trace. At 1,024
posts, median peak footprint fell from 85 to 68 MiB for one reader
and rose from 103 to 120 MiB for four readers across three paired
runs. At 8,192 posts the four-reader peak fell from 556 to 539 MiB
in a single pair of runs.

In one disk replay with 8,192 posts and four readers, Javelin took
2.70 s for writes and subscription refreshes. Datalevin took 3.58 s
for the same writes and fresh queries, excluding the separate cost
of computing changes between answers. Including preparation and the
first answers narrowed the gap to 3.55 s versus 3.72 s. Datalevin
also had a lower 99th percentile for individual reads, 70 ms versus
257 ms. The frequency of refreshes matters when choosing between
maintaining a result and querying again.

### Indexed joins during rebuilds

[M65](subscriptions/M65/README.md) reran the M64 build alongside
the new build. Both used the same driver and change window. When
the reader has to rebuild, it [looks up matches directly](../doc/adr/0078-subscription-probes.md)
in the snapshot’s indexes and collects the rows that entered or left
the result. Posts with the same owner can reuse that owner’s nested
projection during the refresh.

| Posts | Subscribed queries | M64 rerun | M65 | Time saved |
| ---: | --- | ---: | ---: | ---: |
| 1,024 | Nested pull | 203 ms | 147 ms | 27.4% |
| 1,024 | Two unions, a count and a pull | 1,004 ms | 586 ms | **41.6%** |
| 8,192 | Nested pull | 705 ms | 269 ms | 61.9% |
| 8,192 | Two unions, a count and a pull | 2,291 ms | 1,231 ms | **46.3%** |

Each time is the median of three runs in fresh processes. The clock
includes writes and refreshes and excludes setup. On 8,192 posts
with four readers, the median time to change every owner’s category
and refresh all four answers fell from 582 to 300 ms. A step with
a 33-commit gap fell from 531 to 261 ms. Single-reader times varied
more, ranging from 423 to 740 ms for M64 and 259 to 396 ms for M65.

On 1,024 posts the median union refresh after a small edit that
changed the answer rose from 0.401 to 0.528 ms. The 99th percentile
for those 288 refreshes per build rose from 0.81 to 4.43 ms. Across
all four readers and all edits, it fell from 20.07 to 10.62 ms.

At 8,192 posts a union refresh after a dense edit allocated 137 MiB
at the median, down from 333 MiB. The peak footprint of the entire
four-reader process fell from 607 to 538 MiB in one large pair.
In both pairs at 1,024 posts it rose from 103 to 120 MiB. M64 had
already shown peaks near both values in the earlier study.

One 8,192-post disk replay with four readers took 2.41 s on M64
and 1.39 s on M65. Including setup, M65 took 1.92 s against 3.72 s
for [the earlier Datalevin run](subscriptions/M64/README.md#file-backed-comparison-with-original-datalevin)
using fresh queries. Datalevin had the lower read p99 at 70 ms
versus 127 ms. Write p99 rose from 21 ms on M64 to 39 ms on M65.
In each Javelin run, the three transactions that changed every
owner’s category were the three slowest of 118 writes.

### Sharing a subscription result

[M66](subscriptions/M66/README.md) lets the two union readers in the
mixed workload [reuse one immutable answer](../doc/adr/0079-shared-subscriptions.md).
The count and nested pull still run separately. Each row below shows
the median time spent writing and refreshing, excluding setup, over
three pairs of fresh processes. The 1,024-post case runs 12 cycles
and the 8,192-post case runs three.

| Posts | Readers | M65 rerun | M66 | Change in time |
| ---: | --- | ---: | ---: | ---: |
| 1,024 | Two unions, a count and a pull | 572 ms | 450 ms | **−21.4%** |
| 8,192 | Two unions, a count and a pull | 1,242 ms | 886 ms | **−28.7%** |
| 1,024 | One nested pull | 140 ms | 142 ms | +0.9% |
| 8,192 | One nested pull | 393 ms | 434 ms | +10.5% |

All six mixed pairs improved. At 8,192 posts the second union reader
took 17.8 ms at the median after a dense edit, down from 106.5 ms.
After a 33-commit gap it took 20.8 ms, down from 100.0 ms. Comparing
whole answers after a small edit proved expensive in the first version.
Readers that started from the same answer at the same revision now
reuse small sets of changes. For edits that changed the answer, the
second reader’s median sparse refresh fell from 486 to 40 µs. The
first reader’s rose from 516 to 542 µs.

One pull reader has nobody to share with. Its large runs varied from
267 to 472 ms for M65 and 259 to 481 ms for M66. The 99th percentile
of write latency in that control rose from 30.7 to 36.2 ms.

In a separate trace, every reader followed the same union. These are
medians from two pairs per case, with readers refreshed in sequence.
On the staggered schedule, half the readers skipped selected polls
and caught up on a later revision.

| Posts | Readers | M65 | M66 | Time saved |
| ---: | --- | ---: | ---: | ---: |
| 1,024 | 4 in step | 201 ms | 80 ms | 60.2% |
| 1,024 | 8 in step | 437 ms | 113 ms | 74.1% |
| 8,192 | 4 in step | 807 ms | 339 ms | 58.0% |
| 8,192 | 4 staggered | 898 ms | 338 ms | 62.4% |

In one separate memory run with four readers in step at 8,192 posts,
peak physical footprint fell from 514 to 376 MiB. The
[full report](subscriptions/M66/README.md) includes allocation counts,
heap after close and the earlier version that slowed down small edits.

With four [live filters](../examples/jank/README.md#authorized-reads)
on 1,024 posts, the readers shared 60 of 120 refreshes across two runs.
The trace changes both assignments and data. Median time for writes,
reads and replacement reports was 205 ms with M66 subscriptions,
289 ms with fresh M66 queries and 283 ms with fresh M65 queries.
M65 supported filtered queries but could only subscribe to a primary
connection.

### Automatic delivery

[M67](subscriptions/M67/README.md) adds [`d/listen!`](../examples/jank/README.md#listening-for-changes).
How long does a write and the resulting update take with four readers?
These are median totals for two runs per case. The manual driver
refreshes readers in sequence. The automatic driver waits for the
last expected callback to receive its report before the next write.
The clock excludes setup and work inside the callback.

| Four readers | Writes per run | M66 manual | M67 manual | M67 automatic |
| --- | ---: | ---: | ---: | ---: |
| Same query, 1,024 posts | 40 | 81.6 ms | 87.7 ms | 94.4 ms |
| Same query, 8,192 posts | 20 | 449.9 ms | 332.5 ms | 363.9 ms |
| Live policy filters, 1,024 posts | 18 | 321.0 ms | 324.2 ms | 1,173.3 ms |

Four listeners initially repeated the same work. [Sharing a refresh
in progress](../doc/adr/0080-subscription-delivery.md#sharing-work-in-progress)
reduced the first two automatic totals from 531 and 1,546 ms. They
still took 7.6% and 9.5% longer than manual refresh on M67. With
four live policy handles, automatic delivery took 3.6 times as long.
Each run delivered exactly the 49 expected replacements. Changes
hidden from an individual reader produced no report for that reader.

In a separate burst, the writer finished all 128 commits while one
reader was paused in its first callback. That reader received just
one more report. All four caught up within 2.4 ms of release in both
runs. Other readers processed intermediate answers, and write p99
rose to 0.52–0.55 ms from 0.08–0.09 ms with two manual refreshes per
reader. With 32 idle listeners, the process went from 14 to 46 native
threads and back to 14 on close.

With **no subscriptions**, the 1,024-post write totals were within
1% of each other. At 8,192 posts, M67 took 54.0 ms against 24.9 ms
on M66. Five more pairs yielded medians of 72.5 and 41.8 ms. M67
took longer in three of those pairs. The two dense writes in each
run account for most of the time.

### Sharing filtered snapshots

[M68](subscriptions/M68/README.md) reran the four-reader filter trace
on both builds. The table gives medians of three runs with 1,024 posts,
18 writes and 49 visible updates per run. The last column measures
the delay from the start of a write until the last expected listener
received its answer, pooled across the three runs.

| Build | Manual total | Automatic total | Automatic p99 to last answer |
| --- | ---: | ---: | ---: |
| M67 | 310.1 ms | 1,097.5 ms | 123.8 ms |
| M68 | 311.3 ms | 356.3 ms | 44.8 ms |

Automatic delivery took **67.5% less time** and remained 14.5% slower
than manual refresh. In a separate trace, [sharing the projection](../doc/adr/0081-shared-policy-projections.md)
reduced the number of filtered snapshots from 73 to 38. All 76 checks
of the readers' policy bindings still ran.

With no listeners, extending the 8,192-post test to 100 writes per run
gave median totals of 327.6 ms on M66 and 306.1 ms on M67. Results
varied widely. The median dense write took 34.1 and 33.9 ms respectively.
In a separate M67 profile, notification took 12 microseconds in total
over 50 writes. Some slow writes coincided with garbage collection.
These measurements leave the short-run difference unresolved. M68
keeps the writer unchanged.

### One root with many children

[M69](subscriptions/M69/README.md) follows one nested pull. One child
near the end of the list changes, then another near the middle. The
second child moves away and back. A bulk edit ends each cycle. Each
result is checked against the expected value and a fresh `d/q`. The table gives **M68
followed by M69**, in milliseconds. Setup and individual refreshes are
medians. The last column includes writes and manual refreshes across
four measured cycles per run at the two smaller sizes and three at
10,000 children.

| Children | Subscribe | Edit near end | Move out | Bulk edit | Mixed total |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 0.88 → 1.12 | 0.87 → 0.045 | 0.80 → 0.12 | 1.46 → 0.87 | 34.3 → 13.7 |
| 1,000 | 9.58 → 12.92 | 12.36 → 0.071 | 11.58 → 3.32 | 22.12 → 15.66 | 357 → 159 |
| 10,000 | 239 → 905 | 276 → 0.092 | 294 → 330 | 268 → 447 | 4,714 → 4,479 |

At 10,000 children, the edit near the end reused 9,999 child maps.
Median allocation during that refresh fell from 1.04 GiB to 82 KiB. The extra
indexes cost memory at startup. In one paired memory run with 10,000
children, the active heap grew from 114.6 to 132.0 MiB. Keeping eight
earlier answers brought those totals to 137.9 and 132.2 MiB. Peak
physical footprint was 245.3 and 260.2 MiB respectively.

### Nested pulls through a policy filter

[M70](subscriptions/M70/README.md) follows the same kind of screen
through a live `d/filter`. The reader can see one group. A change in
another group leaves the answer and its private version untouched.
Transferring a child across the boundary changes which children appear.

Each cell shows **M69 followed by M70**, in milliseconds. Individual
columns measure median manual refresh time. The total includes writes
and refreshes for three cycles of nine changes at 100 and 1,000 visible
children and two cycles at 10,000. The largest case has two paired runs.

| Visible children | Visible edit | Hidden edit | Transfer out | Restore access | Mixed total |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 0.93 → 0.17 | 0.93 → 0.11 | 0.92 → 0.24 | 3.47 → 3.85 | 47.9 → 38.4 |
| 1,000 | 14.49 → 0.23 | 13.85 → 0.14 | 13.70 → 1.67 | 36.57 → 38.16 | 585 → 357 |
| 10,000 | 805 → 0.31 | 721 → 0.16 | 744 → 397 | 862 → 1,004 | 13,839 → 8,140 |

With automatic delivery at 1,000 children, median time from the start
of a visible edit to the callback fell from 14.34 to 0.43 ms. Restoring
access took longer, as did bulk edits. In the 10,000-child memory pair,
peak physical footprint rose from 283 to 386 MiB. The processes also
started with different heap sizes before subscribing, so this pair
cannot isolate how much memory the extra indexes cost.

### Delivering a change to many listeners

[M71](subscriptions/M71/README.md) shares four workers and one waiter
per active store. Each listener subscribes to the same eight-row query.
The writer waits for every callback before starting the next write.
The table shows median time in milliseconds from write start to the
last callback, alongside the time for the write itself to return.

| Listeners | Last callback, M70 | Last callback, M71 | Write, M70 | Write, M71 |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 0.090 | 0.163 | 0.036 | 0.052 |
| 4 | 0.163 | 0.203 | 0.043 | 0.043 |
| 32 | 1.593 | 0.865 | 0.080 | 0.053 |
| 64 | 3.441 | 2.061 | 0.121 | 0.078 |
| 512 | — | 13.763 | — | 0.109 |
| 2,048 | — | 57.358 | — | 0.116 |

Two runs per version measured 23 writes each through 64 listeners.
M70 used one thread per listener, so only M71 ran the two larger cases,
with seven measured writes per run. At 2,048 listeners an earlier
M71 queue took 447 ms to reach the last callback. The [final queue](../doc/adr/0084-listener-scheduling.md)
keeps the first and last IDs and updates only neighboring links on removal.

In separate bursts of 16 and 128 writes, one callback waited while all
2,047 peers reached the final revision. That reader saw just two reports
in each burst, including the one after release. With 2,048 idle listeners
the process used 19 threads, returning to 14 on close. Peak physical
footprint was 85.8 MiB in that single run. Each listener still needs its
own cursor and a reference to its answer.

### Moving a child in a large pull

[M72](subscriptions/M72/README.md) compares the [ordered child lists](../doc/adr/0085-ordered-pull-membership.md)
with a fresh build of M71 on the same workloads. Each card starts with
10,000 visible children reached by an incoming reference. A move changes
one child's parent. A transfer changes which group can see that child.

The table gives **M71 followed by M72**, in milliseconds, across three
alternating pairs. Individual edits show median manual refresh time.
The mixed total covers writes and refreshes for two cycles of five
changes on the plain card or nine on the filtered card.

| Card | Move out | Move back | Transfer out | Bulk refresh | Mixed total |
| --- | ---: | ---: | ---: | ---: | ---: |
| Plain | 159 → 0.325 | 172 → 0.330 | — | 348 → 521 | 1,846 → 1,705 |
| Filtered | 176 → 0.494 | 170 → 0.534 | 176 → 0.520 | 782 → 696 | 4,715 → 3,160 |

Moving one child out of the plain card reused all 9,999 unchanged maps.
Allocation during that refresh fell from 791 MiB to 205 KiB. Initial
subscription time rose from 265 to 1,022 ms. The whole plain run,
including setup, warmup and fresh queries to verify the answers, took
17.03 s, up from 9.54 s. The same clock for the filtered card fell
from 17.84 to 15.65 s. Individual runs varied widely. The [report](subscriptions/M72/README.md)
shows each pair and separates the verification cost.

In a separate test that kept twelve earlier answers, a plain M72
removal took 0.564 ms near the front, 0.305 ms near the middle and
0.075 ms near the tail. Earlier positions leave more entries to shift.
These measurements cover incoming references. On a forward reference
with many targets, identifying which IDs changed can still require
scanning both sets.

**Memory depends on the workload.** Starting heaps varied even when
the driver made no edits. The table gives median heap growth in MiB
after collection. Each row compares checkpoints in the same process.

| Change | Pairs | Plain, M71 → M72 | Filtered, M71 → M72 |
| --- | ---: | ---: | ---: |
| Open the subscription in the no-edit control | 2 | 27.39 → 19.72 | 72.04 → 71.07 |
| Open the subscription in the field edit test | 3 | 20.19 → 24.89 | 73.69 → 71.28 |
| Keep twelve earlier answers and reference models during moves | 2 | 1.13 → 0.69 | 1.93 → 0.59 |

In the field edit test, median peak physical footprint went from 244 to
191 MiB for the plain card and stayed near 386 MiB for the filtered card.
After repeated moves on the plain card, the heap remaining above the
initial measurement after release rose from 0.41 to 16.23 MiB. These
small samples show no consistent reduction in process memory.

### Maintaining live reports

The following studies compare successive native builds of Javelin on
one Apple M4 Pro. Each row measures the time spent writing and manually
refreshing one report across the scored edits. Startup, validation and
fresh queries are separate. The values are median totals from two
alternating process pairs per workload. The query and number of edits
vary across rows, so compare the two columns within a row.

| Comparison | Workload | Before (ms) | After (ms) |
| --- | --- | ---: | ---: |
| [M72 → M73](subscriptions/M73/README.md) | Filtered relation, 10,000 posts | 1,131 | 605 |
| [M72 → M73](subscriptions/M73/README.md) | Filtered count, 10,000 posts | 908 | 598 |
| [M73 → M74](subscriptions/M74/README.md) | Incoming references, 8,192 orders | 1,642 | 220 |
| [M73 → M74](subscriptions/M74/README.md) | Filtered incoming references, 8,192 orders | 1,755 | 311 |
| [M74 → M75](subscriptions/M75/README.md) | Filtered counts and sums, 8,192 rows | 1,296 | 380 |
| [M74 → M75](subscriptions/M75/README.md) | Filtered minima, 8,192 rows | 910 | 374 |
| [M74 → M75](subscriptions/M75/README.md) | Distinct count, 8,192 rows | 416 | 231 |
| [M74 → M75](subscriptions/M75/README.md) | Integer sum, 8,192 rows | 534 | 221 |

Small edits saw the largest gains. Changing one visible post took
42.27 → 0.32 ms to refresh its filtered relation. A dense edit or a
change to the whole permission scope could still require rebuilding.
The M73 relation's writer p99 rose from 232 to 262 ms. In the separate
memory check the count reader's active heap above the loaded database
grew from 2.13 to 4.63 MiB. Neither measurement establishes a trend.

The [nested pull comparison](subscriptions/M74/README.md) spans M72 to
M74. A 10,000-child card used about 96 MiB less allocation to open.
The plain card opened faster. The filtered card and its fresh query
control both took longer in the first two pairs. A follow-up pair in
reverse order gave 2,017 → 461 ms for filtered startup. Allocation
fell consistently, but the timings do not establish a reliable speedup.

### Work per change

[M76](subscriptions/M76/README.md) asks how much work a small answer
can hide. One entity has 300 values on each of two independent
attributes. Its 90,000 combinations yield a single matching entity.
Over four writes and refreshes, counting the matching entities took
2,496 → 41 ms. Returning their IDs took 2,580 → 42 ms. A new value
added 300 combinations without changing either answer. A query that
returns the pairs themselves still has to produce every pair.

In a separate pair of processes the count workload's peak physical
footprint fell from 85.81 to 52.42 MiB. On the ordinary 8,192-row sum
control, opening the subscription took 10.01 → 12.41 ms even though
the total for writes and refreshes fell from 244 to 176 ms.

[M77](subscriptions/M77/README.md) sent 40 unrelated writes to a store
with 128 listeners. Previously all 128 advanced their cursors. With
attribute routing, none did. Both builds stayed silent until the
relevant edit and then delivered the right answer to all 128. Process
allocation during unrelated writes fell from 179 to 5 MiB. The last
listener reached its callback in 9.55 ms, up from 2.65 ms. The skipped
interval exceeded the 32-revision window. Filtered listeners still
checked for permission changes on each wakeup.

### Paged rows and retained state

[M78](subscriptions/M78/README.md) compared two durable stores with
1,024 rows. Each process ran nine warmup edits and nine scored edits.
The plain report on paged rows took
73.82 → 32.39 ms across writes and refreshes. A single visible edit
refreshed in 6.10 → 0.05 ms. Writer p99 rose from 18.21 to 24.86 ms.
Keeping the rows in memory gave 24.47 → 25.87 ms across the same
edits. Filtered reports on the new build took 30.98 ms in memory
and 34.87 ms on paged rows. The earlier build could only run the
filtered case with rows in memory.

[M79](subscriptions/M79/README.md) compared 16 writes of 512 updates
each while 32 plain subscribers waited to refresh. The writer total
fell from 284 to 134 ms, and refreshing all 32 took 36.43 → 24.57 ms.
The store retained row and attribute summaries and needed zero bytes
of exact changes, down from about 1 MiB. With no readers it collected
zero summary IDs. The no-reader writer total rose from 104 to 222 ms.
Four extra pairs still showed a higher median, 102 → 187 ms, with
wide variation between processes.

In a separate test, 32 readers each requested all 8,192 rows. The
shared cache kept 18 results instead of 32. Every reader still had its
own complete result and received the right update. Peak physical
footprint rose from 389 to 407 MiB in this pair. The
[cache budget](../doc/adr/0092-subscription-resources.md) limits shared
entries. It cannot bound the memory held by live readers.

## Analytics and graphs

[STATS-CEB](stats-ceb/README.md) checks 146 exact counts across 58 join
patterns. The [compiled count comparison](stats-ceb/README.md#compiled-count-branches)
used Javelin’s median of eight passes (0.544 s) and Datalevin’s earlier
warm JVM result with plan reuse (6.081 s).

In the [transactional comparison](stats-ceb/transactions.md#ordinary-connection-results),
the timer included opening a fresh view after 257,460 entities changed.
Javelin took 0.550 s and Datalevin took 5.290 s to open the view and
run the counts. A [separate replay](stats-ceb/paged-queries.md) took
530 ms after edits to 25% of rows and 524 ms after compaction.

![Time to open one view and run all 146 counts after updates](stats-ceb/results/2026-12-13/transactions/read-times.svg)

- The [analytics pilot](analytics/README.md) covers selected
  TPC-H and LDBC SNB queries. The [80-pass comparison](analytics/heap.md)
  uses Q1, Q3 and three graph traversals. Javelin took 3.66 s and
  Datalevin took 16.04 s. Datalevin was slightly faster on Q3. Javelin
  led on the other four. Holding one column view for the workload cut
  Javelin’s total to 2.36 s.
- The [relation tests](relations/README.md) follow projections,
  negation, disjunctions and distinct aggregates. At one million
  readings a [distinct aggregation that spilled to disk](relations/typed-spilling.md)
  took 896 ms in Javelin and 1,512 ms in Datalevin. The [bounded execution
  study](bounded/README.md) tests ordering and skewed joins on in-memory
  inputs. Datalevin led on the 30,000-row top-k query at 24.6 ms against
  191.3 ms on Javelin’s default path.

![Cumulative query time over 80 passes of the five analytical and graph queries](analytics/heap.svg)

## Catalog search

In the [5,000-film comparison](analytics/M38.md#results),
the query totals sum the warmed median of each query. Loading includes
55,016 facts and building the search indexes.

| Operation | Javelin | Datalevin |
| --- | ---: | ---: |
| Load and index | 2.96 s | 0.84 s |
| Peak load footprint | 203 MiB | 799 MiB |
| 14 document and text queries | 27.56 ms | 40.78 ms |
| 5 queries involving vectors | 19.75 ms | 12.13 ms |

![Loading time and physical footprint for films and search indexes](analytics/m38-load.svg)

Javelin used exact search and Datalevin used approximate search on
two-dimensional vectors. Both matched the timed answers. After a
separate vector replacement, Datalevin found 12 of the 24 exact
neighbors.

The [document suite](idoc/README.md) and [search joins](analytics/M34-M37.md)
cover nested fields, wildcards and grouped results after edits.
In the [encoded search follow-up](JOB-bench/results/M45/gather-repair.md),
the fused reader combined document hits with ratings and studio names
on 5,000 films. Avoiding individual lookups cut the median from 15.28 ms
to 3.68 ms before edits and from 211.96 ms to 4.11 ms after edits.
These are six-call medians from separate warmed JIT processes.

[Saving indexes](search/README.md) cut the median reopen
time for 1,024 vectors from 1.61 s to 16.49 ms and increased storage
by 51%. Datalevin reopened in 89.90 ms. The [graph maintenance study](search/vector-replay.md)
measures the cost of repairing and reopening a saved graph.

## Recovery and replication

- Both [checkpoint formats](recovery/README.md) restored
  all 16,384 facts, including 256 updates after capture. [Sharing
  unchanged files](recovery/follow-up.md) saved 49.3%
  across two sparse backups. Compact copies restored faster.
- At 1,024 scheduled writes/s, the [replica](replication/coordination.md)
  stayed within 80 acknowledged commits over three one-minute trials.
  The primary still had up to 5,075 writes awaiting acknowledgement.
- With readers checking old and new snapshots, the [compaction study](replication/refresh.md)
  ran 120 compactions across two trials without rebuilding the replica.
  The five-query reader check took 24.9–26.5 ms at p99.

![Scheduled writes still missing from the replica during sustained writes](replication/results/coordination/queues.svg)
