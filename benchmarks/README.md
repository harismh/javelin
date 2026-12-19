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
- [Analytics and graphs](#analytics-and-graphs) covers join counts, updates, graph traversals and disk spilling.
- [Catalog search](#catalog-search) covers ingestion, text, documents, vector recall and reopening.
- [Recovery and replication](#recovery-and-replication) covers backups, replay lag and compaction.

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
