# Replica refresh and reader latency during compaction

On 8,192 imported rows, **median replica sync time across compaction
fell from 174.9 to 10.9 ms**. The **five-query reader check fell from
397.7 to 25.7 ms at p99**. The new build handled all 120 compactions
across two one-minute trials without rebuilding the replica snapshot.

![Median time to sync across compaction and p99 time for a reader check](results/refresh/latency.svg)

## 8,192 rows for one minute

Each trial offered 61,440 writes at 1,024 writes/s and ran 1,920 syncs.
M7 at `7be9121f` rebuilt the replica at each of the 60 compactions.
The new build updated 33 rows at each of those boundaries and 32 rows
in each ordinary sync. The table follows execution order. All times
are in milliseconds.

| Round | Build | Ordinary sync p50 | Sync with compaction p50 | Reader p50 | Reader p99 | Lag p99 | Response p99 | Peak backlog | Read checks |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | M7 | 9.426 | 179.284 | 4.7 | 395.4 | 307.6 | 189.3 | 303 | 640 |
| 1 | New | 4.408 | 10.784 | 3.8 | 24.9 | 82.6 | 101.1 | 75 | 2,097 |
| 2 | New | 4.645 | 10.950 | 3.9 | 26.5 | 80.7 | 99.4 | 74 | 2,078 |
| 2 | M7 | 9.067 | 170.564 | 4.6 | 399.9 | 277.5 | 188.2 | 300 | 713 |

Replica lag fell from 292.6 to 81.7 ms at p99. All four trials had
32 scheduled writes left to publish at 60 seconds. In the last M7 trial,
six of those still awaited primary acknowledgement. The new build
drained the final batch in 61–65 ms after the last acknowledgement,
down from 190–210 ms.

**The primary still pauses.** Its own compaction took 47–48 ms at
the median in the new build, before the replica sync timer started.
The primary queue peaked at 173 and 205 scheduled writes, down from
321 and 246 in the corresponding M7 runs. Reducing replica work leaves
the cost of primary compaction and durable commits in the write path.

### Where the reader spent its time

The weighted sum on the current snapshot accounted for 98–99% of
reader time in M7 and 83–84% in the new build. The reader completed
about three times as many checks in the same minute. Each row below
shows the midpoint of the two trial p99 values. The five percentiles
can come from different checks and should not be added.

| Query | M7 p99 | New p99 |
| --- | ---: | ---: |
| Sum on the initial column pages | 10.03 ms | 4.05 ms |
| Search hit on the initial snapshot | 0.48 ms | 0.43 ms |
| Sum on the current snapshot | 396.64 ms | 24.64 ms |
| Search hit on the current snapshot | 0.49 ms | 0.44 ms |
| Search miss on the current snapshot | 0.38 ms | 0.34 ms |

[Trials](results/refresh/large/trials.csv) ·
[Reader queries](results/refresh/large/queries.csv) ·
[Compactions](results/refresh/large/compactions.csv) ·
[One-second windows](results/refresh/large/windows.csv)

## 2,048 rows for 12 seconds

Each trial offered 12,288 user writes. M7 rebuilt the replica at all 12
compactions. The new build refreshed all 384 batches incrementally.
Median sync time for a batch containing a compaction fell from 25.6 to
10.0 ms. The five-query reader check fell from 83.4 to 14.0 ms at p99.
The peak backlog fell from 123–125 to 60–72 acknowledged writes.

[Trials](results/refresh/small/trials.csv) ·
[Reader queries](results/refresh/small/queries.csv) ·
[Compactions](results/refresh/small/compactions.csv) ·
[One-second windows](results/refresh/small/windows.csv)

## What changed

In the [original mixed workload](mixed.md) a replica rebuilt all its
in-memory rows and indexes when the primary compacted. A reader could
also lose access to columns as soon as the replica started a transfer.
Then a sum on the previously published snapshot went through the
general Datalog evaluator.

The [new refresh path](../../doc/adr/0020-replica-columns.md) follows
the touched entities across recognized compactions. If compaction
folds an edit into the base, the replica fetches just the affected
IDs from those pages. Later replacement rows take precedence.
Readers see one publication after all indexes agree.

Queries can borrow the published column pages until the pinned
transaction's native ID changes. For eligible integer sums on a retained
revision the [query engine](../../src/javelin/query/filtered_sum.jank)
now reduces the immutable rows directly. The public query and replica
APIs, journal format, sync policy and publication boundary stay the same.
The comparison measures all these engine changes together.

## Measurement

Both builds used the [same driver](mixed_bench.jank), 256 warm-up
writes, 1,024 scheduled writes/s and one compaction every 1,024 writes.
Import, initial compaction, checkpoint, replica bootstrap, query warm-up
and preparing the requests took place before the timed schedule.
Each sync pulled 32 user commits and the compaction commit when due.
The primary acknowledged the last user write in each group of 1,024
before compacting. The next write and the last sync of the group both
waited for compaction to finish.

One reader held the initial native pages and the ordinary initial
snapshot for the whole trial. It acquired one current immutable snapshot
per check. The writer, follower and reader ran in one process on an
Apple M4 Pro with 24 GiB of memory and macOS 27.0.1. Both executables
used jank 0.1-alpha at `-O 3` and the same uninstrumented DLMDB library
with synchronous commits.

The driver timed the pinned sum, initial search, current sum, current
search hit and current search miss separately on a monotonic clock.
The complete reader interval also includes acquiring the snapshot and
checking the results. The reader slept 20 ms between checks. A faster
reader therefore performed more work. These percentiles describe a
single reader with that pause and one searchable entity.

The [runner](mixed.py) rejects a read that could not have observed the
reported revision, a wrong refresh path or an incorrect changed-row
count. A boundary batch can contain 33 distinct changed entities because
the term on entity 1 also changes. That row counts once if its score
already changed. Each trial verified the analytical and search results,
every final row, index parity, durable positions and reopen.

**Sync time** covers the whole replica call, including replay, refresh
and publication. **Lag** starts at a user write's acknowledgement and
ends when the sync serving it returns. It includes the wait for a batch.
**Response** runs from the scheduled deadline to acknowledgement.
**Backlog** includes only acknowledged writes. These measures follow the
[original clocks](mixed.md#what-the-clocks-measure). Each summary
compares the midpoints of two trial statistics per build. Each trial
has its own percentiles. The two sizes used different durations.
These runs test a fixed write rate on local replicas. They cannot
establish maximum throughput or predict network performance. The
baseline is Javelin at `7be9121f` because the workload combines its
column import, compaction and replica APIs. The [Datalevin writer
control](coordination.md) covers primary writes alone.

## Reproduce

Run from the repository root on an idle machine. The harness alternates
which build runs first. Each process creates fresh databases. The CSV
files label `7be9121f` as `previous` and `c0c6b3aa` as `mixed`.
[Build fingerprints](results/refresh/hashes.json) use the
[M6 digest convention](coordination.md#how-we-measured).

```sh
script/build-jank-dlmdb
work=$(mktemp -d)
mkdir "$work/previous" "$work/current"
git archive 7be9121f src | tar -xf - -C "$work/previous"
git archive c0c6b3aa src benchmarks/replication | tar -xf - -C "$work/current"
export JAVELIN_REPLICATION_BENCH="$work/current/benchmarks/replication"
script/build-jank-benchmark mixed "$work/previous/src" "$work/previous/bin"
script/build-jank-benchmark mixed "$work/current/src" "$work/current/bin"
runner="$JAVELIN_REPLICATION_BENCH/mixed.py"
binary="$work/current/bin/mixed-bench"
baseline="$work/previous/bin/mixed-bench"
python3 "$runner" "$binary" "$work/small" --previous "$baseline" \
  --rows 2048 --seconds 12 --rate 1024 --batch 32 --every 1024 --rounds 2
python3 "$runner" "$binary" "$work/large" --previous "$baseline" \
  --rows 8192 --seconds 60 --rate 1024 --batch 32 --every 1024 --rounds 2
```
