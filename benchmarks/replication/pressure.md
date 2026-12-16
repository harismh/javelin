# Can a replica pause before its map fills?

**Keep the threshold opt-in.** It gave callers 11–39 transfers of
warning while two long reads pinned the map. In a separate experiment,
replacing a long read with short reads let DLMDB reuse pages.
All 530 transfers that the threshold refused in that phase succeeded
on immediate retry with the same reader pinned.

## How much warning did the caller get?

For each map size, we set the guard to one quarter of the initial map.
Both replicas borrowed the same two revisions. At the first transfer
below that threshold, one replica paused. The other kept going until
DLMDB could no longer allocate a page span.

| Map | Threshold | Writes served at pause | Writes served before failure | More successful transfers | Time to failing transfer |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 8 MiB | 2 MiB | 1,088 | 1,440 | 11 | 35.2 ms |
| 16 MiB | 4 MiB | 2,208 | 2,944 | 23 | 76.6 ms |
| 32 MiB | 8 MiB | 4,320 | 5,568 | 39 | 136.8 ms |

Each transfer carries 32 user writes and any compaction at the end
of that batch. The last column measures the interval **on the control**
from the start of its first transfer below the threshold to the start
of its failed transfer. The journal was already complete and the replica
replayed it without pacing. A caller polling once a second could miss
the entire interval. An in-transfer check gives it time to act.

All three guarded replicas resumed on the same connection. The three
controls hit `MDB_MAP_FULL` after journal append and had to reopen.
Both paths caught up to the same 8,192 writes and eight compactions.
Their original immutable snapshots remained readable.

[Summary](results/pressure/summary.csv) ·
[All 558 attempts while readers held pages](results/pressure/attempts.csv)

## Why the second reader matters

The first reader borrowed revision 258 at the checkpoint. The second
borrowed revision 770 after 512 more writes. On the 8 MiB replica, the
first pause reported 1,998,848 unused bytes. Ending the older read
advanced the oldest native transaction from 2 to 34. The unused tail
stayed the same, and the second view still held addresses in the map.
Retrying immediately produced a second pause.

After both callbacks returned, the same request succeeded. All guarded
replicas finished on their original mapping sizes. Reusing existing
pages was enough. An ordinary snapshot at revision 258 stayed alive
throughout, including after close.

The unguarded 8 MiB replica illustrates the cost of failure. The
transfer synced through journal position 1,731. DLMDB committed through
1,715. Readers continued seeing 1,699, the last complete publication.
Reopening applied the remaining durable entries before the next pull.
The guarded path left all three positions at 1,347 during both pauses.

## When the check pauses too early

The [page reuse trial](reuse_pressure_bench.jank) asks how much of the
unused tail a transfer actually needs. One replica held its initial
reader until the tail fell below 25%. It then released that reader and
borrowed the latest revision for each subsequent transfer. A second
replica borrowed a fresh view per transfer from the start.

| Map | Writes at release | Eligible pages on first retry | Refusals | Successful retries | High-water growth |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 8 MiB | 1,088 | 351 | 222 | 222 | 0 pages |
| 16 MiB | 2,208 | 731 | 187 | 187 | 0 pages |
| 32 MiB | 4,320 | 1,492 | 121 | 121 | 0 pages |

The first inventory runs after the replacement reader opens, before
the next write. The [sampler](retention.md#counting-pages) classifies
pages against that reader's transaction ID.

After each refusal the driver retried **the same transfer under the
same read transaction**, setting the minimum to zero. Each retry took
at least one previously free page back into use, potentially for free
list maintenance. No retry extended the committed address range. The
530 retries included 17 batches with a compaction. All 768 transfers
on the replicas using short reads throughout passed the original check.

This deliberately recreates an unfavorable case for a fixed threshold.
The numbers apply to this journal and these reader lifetimes. A larger
allocation may still need a contiguous span that the free list cannot
supply. The trial disables the guard to measure what fits. A caller
handling live traffic should finish the borrowed reads before retrying.

[Summary](results/reuse-pressure/summary.csv) ·
[Transfer attempts](results/reuse-pressure/steps.csv) ·
[Native page inventories](results/reuse-pressure/inventory.csv)

## When the check misses a failure

The [boundary tests](../../test/jank/replica_pressure_limits.jank) leave
four appendable pages on a fresh, idle replica by reducing its local
mapping for the test. Each page was 16 KiB on this machine. Both cases
start at journal position 2.

| Transfer | Why the replica admitted it | What happened |
| --- | --- | --- |
| One compaction | A pinned reader held the map. The 64 KiB tail exceeded the 16 KiB minimum. | The new string pool alone needed just over 1 MiB. The journal reached position 3. |
| Compaction and an edit | No reader held the map when the replica checked it. | A reader arrived after append and before journal sync. It prevented resizing during replay. The journal reached position 4. |

For the second transfer, the same minimum of 65,537 bytes rejected
the request when a reader was present from the start. Both admitted
transfers hit `MDB_MAP_FULL`. The old snapshot stayed readable at
position 2. Finishing the callbacks freed the pins, but the replica
already had a durable suffix. Reopening brought its rows, indexes and
query answers into agreement with the primary.

The [crash tests](../recovery/README.md#what-survived-a-restart) cover
a different failure point. More than 25% of the map was unused when
the check ran. A first batch of 16 commits succeeded, then a single
large value exhausted the map. Both live and sealed transfers
recovered from the persisted marker without duplicating the first batch.

## Using the check

```clojure
(d/storage-stats reader)
(d/sync-replica! reader primary
  {:max-commits 32 :min-map-headroom-bytes (* 2 1024 1024)})
```

With `:op :replica-map-pressure` in the exception data, let the column
callbacks finish and retry. On a real replay failure check
`:recovery-required?` in `(d/replica-status reader)` before continuing.
The [API guide](../../examples/jank/README.md#local-read-replicas)
also covers sealed transfers.

The default threshold is zero. The 25% setting is an experiment.
[`d/storage-stats`](../../examples/jank/README.md#storage-diagnostics)
counts unused whole pages above the committed high-water mark, excluding
the final boundary page. [Reusable pages](retention.md#counting-pages)
below that mark can make the check conservative. A large commit can
exhaust the map in a single transfer, and a new reader can start after
the check. The caller gets no reservation or guaranteed warning time.

## Reproduce

The [original driver](pressure_bench.jank) uses the [mixed workload](refresh.md)
with 8,192 imported rows, 256 warm-up writes and a checkpoint. The
primary changes a score and a parent per write, changes a full-text term
every 1,024 writes and compacts at each term change. Each map size runs
in a fresh process, first the control and then the guarded replica,
from the same checkpoint and journal. We recorded one pair per size.

The [runner](pressure.py) compares native transaction IDs and remaining
bytes through the first pause. The driver checks the two retained sums,
journal size and publication on refusal, recovery after failure, and
current sums and full-text hits and misses after resumption. It compares
entities and indexes with the primary before and after a final reopen.
The clock times include the driver's checks and sampling between pulls.

We used the M8 changes on top of Javelin `3f90dac0`, jank 0.1-alpha at
`-O 3` and stock synchronous DLMDB with 16 KiB pages on an Apple M4 Pro
with 24 GiB of memory running macOS 27.0.1.
The [reuse experiment](reuse_pressure.py) uses the same engine at
`d040a863` and the same workload, page size and build settings. It runs
one pair per map size, alternating between the two replicas on each
batch. The driver checks the borrowed sum before and after each retry,
then verifies both replicas against the primary before and after reopen.
We repeated all three pairs. Both runs produced identical page inventories
and transfer outcomes. The linked data records the second run.
The [original](results/pressure/hashes.json) and
[reuse](results/reuse-pressure/hashes.json) build fingerprints follow
the [M6 convention](coordination.md#how-we-measured).

```sh
script/build-jank-dlmdb
work=$(mktemp -d)
script/build-jank-benchmark pressure src "$work/bin"
python3 -B benchmarks/replication/pressure.py "$work/bin/pressure-bench" "$work/results"
script/build-jank-benchmark reuse-pressure src "$work/bin"
python3 -B benchmarks/replication/reuse_pressure.py "$work/bin/reuse-pressure-bench" "$work/reuse"
python3 -B -m unittest discover -s benchmarks/replication
```

Run the boundary tests and crash harness with the [regression suite](../../script/test-jank).

```sh
script/build-jank-benchmark recovery
script/test-jank --recovery-binary target/jank/recovery/recovery-driver
```
