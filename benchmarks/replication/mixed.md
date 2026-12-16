# Replication during column compaction

This is the original M6–M7 comparison. The [follow-up](refresh.md)
measures incremental refresh across compaction and times each reader query.

**With 2,048 and 8,192 imported rows, the replica finished each
one-minute trial within a batch of the primary.** We scheduled 1,024
writes/s and compacted every 1,024 writes. Quadrupling the row count
raised the peak backlog from 143 to 307 acknowledged writes. The primary
also paused, with up to 223 requests waiting for acknowledgement.

The change is in [snapshot refresh](../../doc/adr/0020-replica-columns.md).
M6 rebuilt the entire replica view after every transfer from a store
with imported columns. M7 reads complete replacements for the touched
entities and updates the affected indexes. At `7be9121f` a transfer
containing a compaction still rebuilt the view. Each reader could keep
using the revision it acquired.

## Paired comparison

Both builds ran the same driver on 2,048 rows for 12 seconds per trial. Rows follow
execution order. Each trial offered 12,288 writes and included 12
compactions. A batch normally arrived every 31.25 ms.

![Acknowledged backlog through both schedules and drains](results/mixed/backlog.svg)

| Round | Build | Full rebuilds | Ordinary sync p50 | Sync with compaction p50 | Lag p99 | Pending at 12 s | Backlog at 12 s | Drain |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | M6 | 384/384 | 47.9 ms | 18.0 ms | 8.14 s | 15 | 6,225 | 8.15 s |
| 1 | M7 | 12/384 | 4.0 ms | 36.9 ms | 114 ms | 4 | 28 | 71 ms |
| 2 | M7 | 12/384 | 3.9 ms | 37.9 ms | 105 ms | 0 | 32 | 73 ms |
| 2 | M6 | 384/384 | 50.7 ms | 30.0 ms | 8.62 s | 0 | 6,368 | 8.68 s |

M6 typically spent longer on an ordinary transfer than it took to
produce the next one. M7 avoided 372 rebuilds per run. Its transfers
containing a compaction actually took **longer** at the median.
The two replicas encountered different amounts of competing work.
M6 spent over eight seconds draining after the last acknowledgement.

[Trial metrics](results/mixed/paired/trials.csv) ·
[One-second windows](results/mixed/paired/windows.csv) ·
[Compaction boundaries](results/mixed/paired/compactions.csv)

## One-minute trials with 2,048 rows

Each M7 run scheduled 61,440 user writes. The replica read exactly
61,500 primary commits, including 60 compactions. Of 1,920 transfers,
1,860 refreshed incrementally. Every transfer with a compaction took
the full path.

| Run | Response p99 | Peak pending | Lag p99 | Peak backlog | Pending at 60 s | Backlog at 60 s | Drain | Read checks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 107 ms | 196 | 117 ms | 143 | 0 | 32 | 60 ms | 1,600 |
| 2 | 105 ms | 170 | 108 ms | 130 | 3 | 29 | 61 ms | 1,665 |
| 3 | 121 ms | 216 | 104 ms | 129 | 0 | 32 | 99 ms | 1,650 |

The primary spent a median 39–41 ms on each compaction. Ordinary
replica syncs took 4.3–4.7 ms at the median. Syncs containing a compaction
took 32–46 ms. A set of five reader queries and checks took 77–99 ms
at p99. Each run sampled more than 1,200 distinct replica snapshots.

[Trial metrics](results/mixed/minute/trials.csv) ·
[One-second windows](results/mixed/minute/windows.csv) ·
[Compaction boundaries](results/mixed/minute/compactions.csv)

## Scaling to 8,192 rows

We repeated the M7 schedule with four times as many entities, keeping
the write rate, transfer size, reader and compaction cadence fixed.
The three runs followed the 2,048-row trials.

| Run | Response p99 | Peak pending | Lag p99 | Peak backlog | Pending at 60 s | Backlog at 60 s | Drain | Read checks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 161 ms | 223 | 262 ms | 305 | 53 | 11 | 148 ms | 727 |
| 2 | 133 ms | 211 | 239 ms | 304 | 0 | 32 | 195 ms | 766 |
| 3 | 129 ms | 184 | 271 ms | 307 | 0 | 32 | 188 ms | 734 |

Ordinary syncs took about 8 ms at the median. The primary compacted in
47–48 ms, while replica syncs that crossed a compaction took **147–157 ms**
at the median. The five-query check took **322–331 ms** at p99, so the
reader also sampled fewer revisions. The first run ended with 64 scheduled
writes still missing from the replica. Only 11 had been acknowledged.
All runs drained and verified every write.

These timings cover the whole sync and the whole set of queries.
Separately timing page installation, index refresh and each query would
show where the added time went.

[Trial metrics](results/mixed/scale/trials.csv) ·
[One-second windows](results/mixed/scale/windows.csv) ·
[Compaction boundaries](results/mixed/scale/compactions.csv)

## What the clocks measure

- **Pending** counts scheduled requests awaiting a primary acknowledgement.
  **Response** runs from the absolute deadline to that acknowledgement.
  A late write stays in the queue. The service timer only covers the
  synchronous write call.
- **Backlog** counts acknowledged user writes the replica has yet to serve.
  **Lag** runs from acknowledgement to the return of the sync publishing
  that write. It includes waiting for a batch. **Drain** measures the
  interval from the final acknowledgement to the final sync return.
- **Compaction** starts on the writer after each 1,024th acknowledgement.
  It delays later requests. The replica waits for that maintenance commit
  before requesting the last batch of the interval. Sync duration starts
  at that request. The boundary write's lag includes both waits.
- [One-second windows](sustained.py) count events strictly before the end
  of the second. A compaction advances both revision and journal position.
  Only user writes enter the two queues.

## What the reader checks

The [driver](mixed_bench.jank) imports rows with an identity, score,
unit weight and parent reference. One row also has an indexed term.
After 256 warm-up writes, it compacts, checkpoints, rotates the primary
journal and bootstraps a local replica. It prepares all writes and warms
the queries before timing. The two stores and three tasks share a process.

1. The writer cycles through entity IDs, setting the score to the
   one-based request number and changing the parent. The last write before
   each compaction also toggles the searchable term on entity 1.
2. The follower pulls 32 user commits at a time, plus the maintenance
   commit when due. It checks the applied, durable and served positions,
   the exact number of journal entries scanned, the revision and a score.
3. One reader holds a scoped view of the initial column pages and an
   ordinary snapshot from that same revision until the follower finishes.
   It verifies the old weighted sum and old search hit. On a single fresh
   ordinary snapshot it checks the weighted sum and both a search hit and
   a miss. The expected sum comes from the consecutive score sequence
   implied by that revision. The reader sleeps 20 ms between checks and
   can skip intermediate revisions.

After drain, the driver compares all rows, identity, AVE and VAE indexes
with the primary and checks again after reopening the replica. It verifies
the last analytical and search results and every final primary row.

This is a local test with one reader, one searchable entity and a
fixed compaction cadence. It does not establish network throughput or
the cost of a large search corpus. The comparison uses the previous
Javelin version because it exercises Javelin's import, compaction and
local replica APIs together. The [Datalevin writer control](coordination.md)
covers a different workload.

## Reproduce

The runs used an Apple M4 Pro with 24 GiB of memory, macOS 27.0.1,
jank 0.1-alpha at `-O 3` and the same uninstrumented DLMDB library
with synchronous commits. M6 is `a4527d4e` and M7 is `7be9121f`.
The [SHA-256 digests](results/mixed/hashes.json)
cover both source trees, binaries, drivers and library using the
[M6 convention](coordination.md#how-we-measured). Run serially from
the repository root on an idle host.

```sh
script/build-jank-dlmdb
work=$(mktemp -d)
mkdir "$work/m6" "$work/m7"
git archive a4527d4e src | tar -xf - -C "$work/m6"
git archive 7be9121f src benchmarks/replication | tar -xf - -C "$work/m7"
bench="$work/m7/benchmarks/replication"
JAVELIN_REPLICATION_BENCH="$bench" script/build-jank-benchmark mixed "$work/m6/src" "$work/m6/bin"
JAVELIN_REPLICATION_BENCH="$bench" script/build-jank-benchmark mixed "$work/m7/src" "$work/m7/bin"
runner="$bench/mixed.py"
binary="$work/m7/bin/mixed-bench"
python3 "$runner" "$binary" "$work/paired" --previous "$work/m6/bin/mixed-bench" \
  --rows 2048 --rate 1024 --seconds 12 --every 1024 --batch 32 --rounds 2
python3 "$runner" "$binary" "$work/minute" \
  --rows 2048 --rate 1024 --seconds 60 --every 1024 --batch 32 --rounds 3
python3 "$runner" "$binary" "$work/scale" \
  --rows 8192 --rate 1024 --seconds 60 --every 1024 --batch 32 --rounds 3
```
