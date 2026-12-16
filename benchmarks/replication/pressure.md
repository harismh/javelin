# Can a replica pause before its map fills?

**All three replicas that paused resumed on the same connection.** With
the check disabled, all three hit `MDB_MAP_FULL` after writing new
journal frames and had to reopen. Both paths caught up to the same
8,192 writes and eight compactions. Their original immutable snapshots
remained readable.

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

The [driver](pressure_bench.jank) uses the [mixed workload](refresh.md)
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
[Build fingerprints](results/pressure/hashes.json) follow the
[M6 convention](coordination.md#how-we-measured).

```sh
script/build-jank-dlmdb
work=$(mktemp -d)
script/build-jank-benchmark pressure src "$work/bin"
python3 -B benchmarks/replication/pressure.py "$work/bin/pressure-bench" "$work/results"
python3 -B -m unittest discover -s benchmarks/replication
```
