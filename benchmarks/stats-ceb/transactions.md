# Transactional STATS-CEB

How much does a fresh read cost after a commit? The [read-only benchmark](README.md)
starts timing queries with columns already available. Here we charge each
pass for opening a fresh view once and running all 146 counts against it.
See the [M1 page experiment](pages.md) for results with the newer layout.

## Column writer

A separate replay used the [column writer](../../examples/jank/README.md#editing-a-large-import)
to update existing entities without building full entity or AVE maps.
Peak physical footprint fell **89.6%** relative to the ordinary Javelin
connection. The median full batch took 4.42 ms longer. Its 95th percentile
fell by 175.09 ms, and total commit time fell by 3.30 seconds.

| Measurement | Javelin column writer | Javelin ordinary connection | Datalevin |
| --- | ---: | ---: | ---: |
| Load prepared input | 0.298 s | 20.517 s | 5.140 s |
| Total time in 255 commits | 12.892 s | 16.192 s | 14.252 s |
| Median commit, 1,024 edits | 54.84 ms | 50.43 ms | 56.24 ms |
| 95th percentile commit, 1,024 edits | 61.47 ms | 236.57 ms | 61.49 ms |
| Peak process footprint through 25% | 308 MiB | 2,970 MiB | 3,793 MiB |
| Fresh view and 146 counts at 25% | 0.532 s | 0.550 s | 5.290 s |

We reused the original Datalevin and ordinary Javelin recordings below.
The new Javelin run used the same machine, data, queries and 255 batches.
The load timer includes `d/fill-columns-lazy!` and `d/open-column-writer`
on a pre-sized empty store. It excludes converting the original data to
columns. Datalevin starts from prepared binary facts and builds its indexes.

This run applied explicit scalar edits to existing IDs with journaling
disabled. The commit timer covers `d/transact-columns!`, which
returns an acknowledgement. Ordinary connections return full transaction
reports. We checked each new value or retraction from a fresh column view
after each checkpoint, outside the timers. All 2,628 timed counts and
all warm-ups agreed with Datalevin. Compaction took **144.92 ms** and
retired 257,460 entity records. All 438 additional timed counts matched.

[Summary](results/2026-12-13/transactions/column-writer/summary.csv) ·
[Compaction](results/2026-12-13/transactions/column-writer/compaction.csv) ·
[Metadata](results/2026-12-13/transactions/column-writer/javelin.json) ·
[Observations](results/2026-12-13/transactions/column-writer/javelin.csv) ·
[Footprint](results/2026-12-13/transactions/column-writer/javelin-memory.csv)

## Ordinary connection results

After changing one integer on each of **257,460 entities**, Javelin
opened a view and ran the suite in **0.550 seconds**. Datalevin 1.2.11
took **5.290 seconds**. We recorded both engines on the same cumulative
workload and kept the Datalevin run fixed when we changed Javelin.
All six checkpoints precede compaction.

![Time to open one view and run 146 counts in Javelin and Datalevin](results/2026-12-13/transactions/read-times.svg)

| Changed | Previous Javelin setup | Javelin setup | Javelin queries | Javelin total | Datalevin total |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0% | 2.47 ms | 2.65 ms | 0.728 s | **0.730 s** | 5.912 s |
| 0.1% | 54.76 ms | 3.72 ms | 0.731 s | **0.735 s** | 5.845 s |
| 1% | 927.96 ms | 3.55 ms | 0.714 s | **0.717 s** | 5.907 s |
| 5% | 4,782.68 ms | 4.68 ms | 0.541 s | **0.545 s** | 5.839 s |
| 10% | 8,391.84 ms | 5.17 ms | 0.552 s | **0.557 s** | 5.549 s |
| 25% | 24,902.28 ms | 7.36 ms | 0.542 s | **0.550 s** | 5.290 s |

Each table column reports its own median across three measured passes.
The chart labels setup for the pass with the median total. Datalevin
took less than 0.01 ms to acquire its view in every measured pass.
The [earlier Javelin run](results/2026-12-13/transactions/previous/read-times.svg)
spent 25.54 seconds on the final pass. Keeping a record of changed
cells brought that down to 0.55 seconds. The
[estimated base copy](overlay-analysis.md) remained 35.77 MiB per
changed view. At 0% and 0.1% the
earlier build finished faster. Individual calls over 100 ms affected
the query medians in this run.

Both engines agreed on **all 2,628 timed counts per engine** and all
warm-ups. The unchanged counts matched the published answers. At 25%,
121 of the 146 answers differed from the original. All 24 Javelin views
retained typed access. We also checked the binary facts against the
original columns and independently counted query 2 by grouping badges
and comments by user at each checkpoint.

### Loading, writes and memory

| Measurement | Previous Javelin | Javelin | Datalevin |
| --- | ---: | ---: | ---: |
| Initial load into a writable store, one run | 713.461 s | 20.517 s | 5.140 s |
| Total time in 255 commits | 19.891 s | 16.192 s | 14.252 s |
| Median full commit, 1,024 operations | 81.99 ms | 50.43 ms | 56.24 ms |
| 95th percentile full commit | 96.15 ms | 236.57 ms | 61.49 ms |
| Peak sampled process footprint through 25% | 6,745 MiB | 2,970 MiB | 3,793 MiB |

Load times start with **different prepared inputs**. Javelin builds
in-memory writer maps from typed columns. It now scans occupied slots
directly and builds those maps with transients. Datalevin streams binary
facts into its indexes. Both timers exclude the work to produce those
inputs. Two one-second diagnostic samples during the earlier 713-second
load caught garbage collection while reading entities. The new run
had no profiling enabled.

Javelin's median write improved, but its 95th percentile more than doubled.
In a [separate diagnostic replay](results/2026-12-13/transactions/gc-replay.csv)
with `GC_PRINT_STATS=1` and one timed pass, all 24 commits over 100 ms
had a collection logged since the previous event. The longest commit
without a collection in that interval was 62.08 ms. An interval can
include batch preparation and validation, so this check cannot attribute
every millisecond to the collector. The replay is excluded from the table.

### Compaction

After the six checkpoints, we called `d/compact-transactional-columns!`
once. It rewrote eight columns and retired 257,460 entity records in
**148.77 ms**. Median setup fell from **7.36 ms to 2.38 ms**. At that
rate, roughly **30 fresh views** of the same revision recover the cost of
compaction in setup time alone. This estimate assumes no more writes.
The [full pass](results/2026-12-13/transactions/compaction.csv) took
0.548 s after compaction. The 0.002 s difference in full-pass medians
is small compared with the variation among passes.

All **438 additional timed counts** matched the pre-compaction results.
We reopened the compacted store read-only and checked all 43 columns
against the input facts and changes. The 231,714 updates and 25,746
retractions left exactly 4,920,176 live facts. The peak footprint in
this additional stage was 2,985 MiB.

## Workload

Both engines start from the same 4,945,922 typed facts for 1,029,842
entities. Each receives the same 255 commits in the same order. The
[generator](transactions.py) samples 257,460 distinct rows without replacement
using seed 396. The checkpoints are cumulative prefixes of that sample.
Each transaction contains 1,024 operations, except the last transaction
at each checkpoint.

Each operation changes one existing cardinality-one integer on one
entity. Every tenth operation retracts the existing value. The rest
advance a date by 30 days or increment a numeric value by one. The eight
attributes are `:badges/Date`, `:comments/Score`, `:postHistory/CreationDate`,
`:postLinks/CreationDate`, `:posts/Score`, `:tags/Count`, `:users/Reputation`
and `:votes/CreationDate`. All eight appear in the first 1,030 changes.

This workload tests scattered edits to existing rows. It keeps references
and ID ranges stable. Changing additional wide columns can trigger a
different execution path. See the [copy analysis](overlay-analysis.md).
The benchmark alternates write batches with read checkpoints on a single
connection per engine. It does not measure concurrent clients.

## Measurement

We ran the engines sequentially on December 13, 2026 on one Apple M4 Pro
with 24 GiB of memory and macOS 27.0.1. The native benchmark used
jank 0.1-alpha compiled at `-O 3`. The earlier engine was `daf40f84`.
Datalevin used Clojure 1.12.6 and GraalVM Community JDK 25.0.2.

- **Load.** Javelin admits prebuilt typed columns into a fresh DLMDB store
  with `d/fill-transactional-columns!`. This includes materializing the
  writer's entity and AVE maps. Datalevin loads the canonical binary facts
  into its indexed store with `d/fill-db`. The two starting formats differ.
  Load time is recorded separately and excludes initial dataset preparation.
- **Write.** Both drivers time the public synchronous `d/transact!` call.
  Reading the EDN batches and checking the resulting changes happen outside
  the timer. Batch percentiles include only full 1,024-operation commits.
  The total write time at a checkpoint includes the partial commit as well.
- **View.** The [Javelin driver](transaction_bench.jank) starts timing before
  `d/with-transactional-columns` and stops at callback entry. This includes
  reading the changes and building the overlay. It fails if the snapshot
  loses typed access. The [Datalevin driver](transaction_datalevin.clj)
  dereferences its open connection. Datalevin maintains its indexes on
  writes and may do further work inside the query call.
- **Queries.** Each pass opens one fresh view, then runs 146 counts in
  published order. The archived Javelin runs called `d/count-query`. The current
  driver uses scalar `count` in `d/q`. Datalevin uses its own
  STATS-CEB count executor with result caching disabled, plan reuse enabled,
  background sampling disabled and reservoir seed 396. The JVM uses a
  5 GiB maximum heap. Drivers check results outside the query timers.
- **Memory.** A common sampler records each process's macOS physical
  footprint every 100 ms. Stage peaks include writes, warm-up, reads and
  memory retained from earlier stages. This measure generally excludes
  clean file-backed pages. A process exceeding 16 GiB stops the run.

At each checkpoint, one warm-up precedes three measured passes. Each pass
uses a fresh view of the same committed state. The combined read time is
the median of the three sums of view setup and 146 query calls. It excludes
printing, validation, view teardown and time between calls. View and query
medians are also reported independently and may not add to that total.

The [offline verifier](verify_transactions.py) checks the recorded input and
change hashes, commit sizes, revisions, remaining fact counts, query order, the
original 146 answers and agreement between engines at every checkpoint,
including warm-ups. A checkpoint means the same committed operations on
each engine. Their internal transaction numbers differ.

## Files

The [summary](results/2026-12-13/transactions/summary.csv) reports
milliseconds and MiB. The raw files contain nanoseconds, including the
warm-up pass numbered zero. Each `write` row gives the checkpoint,
batch number, operation count and duration. Each `view` gives the
checkpoint, pass, preparation time, fact count, revision and access path.
Each `query` gives the checkpoint, pass, query ID, answer and elapsed
time. In the memory samples, step −1 covers startup and loading. Step 6
is the additional Javelin compaction measurement. The `compact` row
records elapsed nanoseconds, columns rewritten and entities retired.

| Engine | Inputs | Raw timings and counts | Footprint samples |
| --- | --- | --- | --- |
| Javelin | [Metadata](results/2026-12-13/transactions/javelin.json) | [Observations](results/2026-12-13/transactions/javelin.csv) | [Memory](results/2026-12-13/transactions/javelin-memory.csv) |
| Datalevin | [Metadata](results/2026-12-13/transactions/datalevin.json) | [Observations](results/2026-12-13/transactions/datalevin.csv) | [Memory](results/2026-12-13/transactions/datalevin-memory.csv) |

The [earlier summary](results/2026-12-13/transactions/previous/summary.csv)
uses the same Datalevin observations and the previous Javelin
[metadata](results/2026-12-13/transactions/previous/javelin.json),
[timings](results/2026-12-13/transactions/previous/javelin.csv) and
[footprint](results/2026-12-13/transactions/previous/javelin-memory.csv).

## Reproduce

Use macOS and the [Javelin toolchain](../../examples/jank/README.md) plus
Clojure CLI and JDK 25. Run the commands at the repository root. Reuse
the [prepared STATS-CEB data](README.md#run-javelin) at
`target/jank/stats-ceb`. The commands below use an isolated export of
Datalevin 1.2.11 from the Git history.

```sh
script/build-jank-benchmark transactions
work=$(mktemp -d "$PWD/target/jank/stats-transactions.XXXXXX")
mkdir "$work/datalevin"
git archive fc56446e29e0384e4ce5e373c29b6c524c263255 \
  src resources deps.edn build.clj project.clj | tar -xf - -C "$work/datalevin"
(cd "$work/datalevin" && clojure -T:build compile-java)
driver=benchmarks/stats-ceb/transactions.py
python3 -B "$driver" prepare "$work"
python3 -B "$driver" javelin "$work"
python3 -B "$driver" datalevin "$work" --tree "$work/datalevin"
python3 -B benchmarks/stats-ceb/verify_transactions.py "$work"
```

To run the column writer with the same generated batches, use a fresh
directory and compare against the Datalevin pass from above.

```sh
writer=$(mktemp -d "$PWD/target/jank/stats-writer.XXXXXX")
python3 -B "$driver" prepare "$writer"
python3 -B "$driver" javelin "$writer" --lazy
python3 -B benchmarks/stats-ceb/verify_transactions.py "$writer" --datalevin "$work"
```

To check the published runs without a database, use the same verifier.

```sh
published=benchmarks/stats-ceb/results/2026-12-13/transactions
python3 -B benchmarks/stats-ceb/verify_transactions.py "$published"
python3 -B benchmarks/stats-ceb/verify_transactions.py "$published/column-writer" --datalevin "$published"
python3 -B benchmarks/stats-ceb/verify_transactions.py "$published/previous" --datalevin "$published"
```

With Matplotlib installed, append `--plot` to redraw the chart.
