# Local replica lag and primary writes

## Long-lived readers

In the [small-map experiment](pressure.md), two overlapping column
readers prevented resizing. A check before journal append gave callers
**11 to 39 transfers** of warning on 8–32 MiB maps. After both readers
finished, the guarded replicas resumed without reopening.

The [reuse trial](pressure.md#when-the-check-pauses-too-early) shows
why that check stays optional. After a long reader finished, all
**530 refused transfers** fit when retried with the same short reader
and the check disabled. DLMDB reused existing pages in every case.

In the [native page experiment](retention.md), a column view held for
61,440 writes blocked reuse of **390.4 MiB**. A view renewed once per
compaction blocked **5.5 MiB** at the last boundary. An ordinary snapshot
held for the entire run blocked **zero native pages**.

![Releasing the oldest column view lets the replica reuse pages](results/retention/reuse.svg)

## Replication during compaction

The [follow-up comparison](refresh.md) tracks changes across compactions
and times five reader queries separately. On 8,192 imported rows the
replica refreshed all 120 compactions incrementally across two one-minute
runs at 1,024 scheduled writes/s. The [original M7 build](mixed.md)
rebuilt the snapshot on every compaction.

![Replica sync and reader latency at 2,048 and 8,192 rows](results/refresh/latency.svg)

## Independent stores

At **1,024 scheduled writes/s for one minute**, median p99 replica lag
fell from **16.52 s to 191 ms** across three rounds. The replica stayed
within 80 acknowledged commits throughout all three M6 runs. The
[comparison](coordination.md) separates delays before acknowledgement
from time spent waiting for the replica.
The [native commit probe](native/README.md) and [same-volume control](native/control.md)
measure stalls inside DLMDB with synchronous durability unchanged.

![Scheduled writes missing from the replica in each paired trial](results/coordination/queues.svg)

## M5 journal cursors

At **1,024 scheduled writes/s for 12 seconds**, the median number of
acknowledged commits awaiting publication at the end fell from **5,760
to 32**. A verified journal cursor lets a replica start each transfer
at its last proven position. One of four runs still stalled for seconds.
The [sustained benchmark](sustained.md) includes that run and longer
tests at five rates.

![Backlog and sync time with full journal scans and verified cursors](results/sustained/backlog.svg)

## The original 512-write burst

**Incremental refresh cut p99 replica lag from 2.31 s to 177 ms and
primary write p99 from 7.72 ms to 0.79 ms** in this 512-write burst.
The replica updated 32 rows per sync in a database of 8,192 rows.
Trimming its journal after every fourth sync cut the peak retained
length by 75%, with a write p99 of 1.03 ms.

[Replica API](../../examples/jank/README.md#local-read-replicas) ·
[Trials](results/trials.csv) · [Batches](results/batches.csv) ·
[Build hashes](results/hashes.json)

The burst results below use the drivers from commit `5f3e86ab`.
They predate the cursor optimization. The current driver can run the
same burst by leaving the optional write rate unset.

![Median and range of write and lag p99 over five trials for four replica configurations](results/latency.svg)

## How much work does the reader impose on the writer?

| Configuration | Primary writes/s | Write p50 | Write p99 | Lag p50 | Lag p99 | Time to drain |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Javelin primary alone | 2,728 | 0.350 ms | 0.482 ms | — | — | — |
| Datalevin primary alone | 2,991 | 0.300 ms | 0.807 ms | — | — | — |
| Full snapshot rebuild | 1,541 | 0.487 ms | 7.719 ms | 1,196 ms | 2,306 ms | 2,285 ms |
| Incremental refresh | 1,966 | 0.459 ms | 0.790 ms | 158 ms | 177 ms | 142 ms |
| Incremental with trimming | 1,933 | 0.418 ms | 1.031 ms | 165 ms | 193 ms | 156 ms |

Each cell is the median of five fresh processes. Each process measured
every write. We calculated nearest-rank percentiles within each process.
Throughput covers the interval from the first call to the last primary
acknowledgement. Drain time runs from that acknowledgement to the
return of the final replica sync. The replica continued working after the
writer finished.

Lag starts when `d/transact-ack!` returns and ends when `d/sync-replica!`
returns the snapshot position covering that write. This includes waiting
for the batch to fill, any backlog, journal capture, transfer, local sync,
replay and publication. All 32 writes in a batch share a visibility
timestamp. A single burst does not establish a sustainable ingest rate.

### Why lock scope matters

The [first experiment](results/batch-lock-trials.csv) kept the
process-wide lifecycle lock while applying a whole batch. Incremental
refresh reduced p99 lag to **46.5 ms**, but the writer could stall
behind all 32 native commits. Its p99 reached **9.325 ms**.
The [per-batch data](results/batch-lock-batches.csv) records the
publication times and journal sizes.

The M5 replay path reserved the replica's journal for one owner.
It held the lifecycle lock separately for each native commit. Another
database could write between those commits while the reader kept its
previous snapshot. In the second experiment
the primary completed 1,966 writes/s against 1,364 in the first.
Write p99 fell to **0.790 ms** and lag p99 rose to **177 ms**. A faster
producer and more interleaving leave more work queued for the replica.
The first experiment ran before the second, so compare their magnitudes
with that run order in mind.

Write p99 ranged from 0.784 to 0.984 ms with incremental refresh,
0.767 to 3.147 ms with trimming and 0.461 to 2.535 ms on the Javelin
primary alone. With 512 writes, the sixth slowest observation sets p99.
The two standalone controls have overlapping ranges.

### What trimming reclaims

| Replica | Peak journal | Final journal | Total sync time | Total trim time |
| --- | ---: | ---: | ---: | ---: |
| Full rebuild | 385,264 B | 385,264 B | 2,588 ms | — |
| Incremental | 385,275 B | 385,275 B | 389 ms | — |
| Incremental with trimming | 96,600 B | 152 B | 404 ms | 7.66 ms |

The explicit trim ran after every 128 writes, four times per process.
We sampled the replica WAL's logical length before and after each trim
and at every other sync. A trim replaces the journal with a verified
origin at the current LSN and checksum chain. The primary, its archive,
the follower data file, temporary files and filesystem allocation are
outside these lengths. Timing includes any earlier trims that delay
later batches. The last trim follows the last visibility timestamp.

## Experiment

The [shared writer](writes.cljc) loads a unique integer key, an indexed
score and a reference per entity, then issues 256 untimed score updates.
Each of the next 512 synchronous transactions changes one distinct
entity's score and parent. The [native driver](replication_driver.jank)
checkpoints and rotates the primary before timing, excluding the seed
history from the active journal scan. An independent writer runs without
waiting for the replica. The reader starts each sync when at least 32
more writes have been acknowledged. A sync publishes exactly 32 commits.

The [runner](benchmark.py) rotates the order of the five configurations
so each runs in each position once. It checks the count and order of
all samples, the selected refresh path, changed-row count and WAL
lengths. Each process verifies the durable primary position and checks
every resulting row against the expected values. Replicated runs also
check a pinned old value and compare complete entity, AVE, VAE and
identity maps before and after reopening the reader. These final audits
are outside the timing.

[Datalevin 1.2.11](https://github.com/datalevin/datalevin/tree/fc56446e29e0384e4ce5e373c29b6c524c263255)
runs the same synchronous writer on the JVM with strict WAL.
We disabled result caching and background sampling.
The [data sync policies](../ycsb/sync.md#what-each-engine-syncs) differ.
Datalevin's replica driver uses a remote source. These runs compare
embedded primary writes only across engines. All replica measurements
use the local Javelin API.

We used an Apple M4 Pro with 24 GiB on macOS 27.0.1, jank 0.1-alpha
compiled ahead of time with `-O 3` and OpenJDK 25.0.2 with a 5 GiB heap
limit. The two earlier Javelin builds were working snapshots. The
[hashes](results/hashes.json) identify their sources and binaries.
The full rebuild predates both incremental refresh and journal trimming.
The intermediate build adds both with a batch-wide lifecycle lock.

## Reproduce

From the repository root, use a fresh output directory for each run.

```sh
work=$(mktemp -d)
script/build-jank-dlmdb
script/build-jank-benchmark replication
mkdir "$work/datalevin"
git archive fc56446e29e0384e4ce5e373c29b6c524c263255 | tar -xf - -C "$work/datalevin"
(cd "$work/datalevin" && clojure -T:build compile-java)
python3 benchmarks/replication/benchmark.py target/jank/replication/replication-bench \
  "$work/results" --rounds 5 --datalevin "$work/datalevin"
```

Omit `--datalevin` to run the three current Javelin configurations alone.
With a saved pre-incremental `src` directory, build
`script/build-jank-benchmark replication-base /path/to/src` and add
`--base target/jank/replication-base/replication-base` to include the
historical full-rebuild control. The older binary uses the same workload
and a separate entry point that has no dependency on the trim API.
