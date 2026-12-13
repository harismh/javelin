# Reusing a DLMDB reader slot for fresh snapshots

At eight workers, checking for external commits and reading ten fields
went from **276,000 to 666,080 reads/s**. The 99th percentile fell from
117 to 77.5 µs. The change helped at every worker count we tested.
Throughput peaked at five workers and still fell **12.1%** from four
to eight. The [previous experiment](scaling.md) saw a bottleneck in
DLMDB's reader table. This run tests the fix through eight workers.

![Point reads per second for all three snapshot paths](results/2026-12-13/reader-reuse/scaling.svg)

| Workers | Previous fresh reads/s | Javelin fresh reads/s | Datalevin fresh reads/s | Javelin p99 | Datalevin p99 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 256,400 | 343,112 | 54,013 | 4 µs | 32.8 µs |
| 2 | 337,625 | 546,095 | 105,306 | 12 µs | 31.9 µs |
| 3 | 373,116 | 694,011 | 155,069 | 17 µs | 31.4 µs |
| 4 | 367,741 | 757,519 | 203,845 | 22 µs | 30.8 µs |
| 5 | 356,157 | **797,995** | 249,201 | 29 µs | 28.2 µs |
| 6 | 317,974 | 745,633 | 284,678 | 45 µs | 34.0 µs |
| 7 | 298,311 | 717,824 | 322,386 | 57 µs | 41.4 µs |
| 8 | 276,000 | 666,080 | 343,809 | 77.5 µs | 58.7 µs |

Fresh reads call `(d/db conn)` for every request. Javelin checks the
native transaction ID. Datalevin dereferences the connection and had
lower p99 latency from five workers onward. All requests read an
unchanged database. The benchmark measures looking up a record in an
existing revision. It does not time creating or publishing new snapshots.

Pinned reads share one snapshot. Published reads dereference `@conn` on
each request. Both bypass the new probe. At eight workers their medians
fell 7.7% and 6.9% respectively against the previous build. These paths
also slowed beyond five workers, so reader slots explain only part of
the scaling problem.

![Median and range of per-pass p99 latency](results/2026-12-13/reader-reuse/latency.svg)

[All medians](results/2026-12-13/reader-reuse/snapshots/summary.csv) ·
[Individual rounds](results/2026-12-13/reader-reuse/snapshots/rounds.csv) ·
[Forward recordings](results/2026-12-13/reader-reuse/snapshots/forward) ·
[Reverse recordings](results/2026-12-13/reader-reuse/snapshots/reverse)

## What changed

1. The [DLMDB wrapper](../../src/javelin/lmdb.jank) keeps one read
   transaction per eligible environment for revision checks. With
   `MDB_NOTLS`, the reader slot belongs to the transaction and readers on
   different threads can take turns using it. Under the lifecycle lock,
   Javelin calls `mdb_txn_renew`, reads the new ID and calls
   `mdb_txn_reset`. Reset releases the revision immediately. The handle
   retains its slot without keeping old pages live.
2. The [store](../../src/javelin/store.jank) reads the immutable publication
   record before checking DLMDB. Once the lock is released, the reader
   takes its connection's own view and checks both the ID and the identity
   of the publication record. A mismatch enters the existing guarded
   refresh path. This preserves the connection metadata and handles a
   writer publishing between the ID check and the view lookup.

The slot is released on renewal failure, before changing named database
handles or growing the map, and on final close. An ordinary read that
hits a full reader table can reclaim the idle slot and retry. Environments
with thread-bound reader slots or `MDB_NOLOCK` use begin and abort.

A [separate control](results/2026-12-13/reader-reuse/validation/summary.csv)
kept the slot reuse code and varied the view lookup. At eight workers
the previous callback under the lock (`readers`) delivered 415,590 fresh
reads/s. Checking the publication outside the lock (`javelin`) delivered
666,103. This shorter comparison ran three passes per build in one order.
The main table compares six passes of each build against the previous
[Javelin revision](https://github.com/harismh/javelin/commit/9bf542c66e4d9a9240641662c62a161b3a78cfea)
and original Datalevin.

We also tested a [pool of four slots](results/2026-12-13/reader-reuse/pool.patch)
that allowed concurrent revision checks. Both builds validated the
publication outside the lock. The pool took the lock twice to borrow
and return a slot, tracking the active reader in between. The single
slot needed only one short critical section. In this
[six-pass comparison](results/2026-12-13/reader-reuse/pools/summary.csv),
the single slot led at all four worker counts. At eight workers it
delivered **670,169 reads/s** versus **451,007** for the pool, with
p99 of 72 µs versus 88.5 µs.

[Native reader tests](../../test/jank/lmdb_readers.jank) inspect reset
transaction IDs, fill the reader table on one thread and exercise map
growth, exclusive database changes and close. [Snapshot tests](../../test/jank/snapshot_concurrency.jank)
pause a reader after its ID check while another thread publishes a change
or closes the connection. They also verify visibility of external writes.

## Remaining contention

| Fresh path | DLMDB reader semaphore | Javelin lifecycle lock | Allocator mutex |
| --- | ---: | ---: | ---: |
| Previous, 4 workers | 33.4% | 15.6% | 6.1% |
| Current, 4 workers | 0% | 18.3% | 5.9% |
| Previous, 8 workers | 52.0% | 17.1% | 6.3% |
| Current, 8 workers | 0% | 32.8% | 14.6% |

These are [shares of sampled worker stacks](results/2026-12-13/reader-reuse/profiles.csv).
In separate replays, the [profiler](profile_snapshots.py) used macOS
`sample` for two seconds at 1 ms intervals. It found no reader semaphore
waits in the new build's windows. The lifecycle lock accounted for 2,070
of 6,304 samples at eight workers. These counts cannot be converted
directly into elapsed time saved. The next question is how much contention
comes from the shared lock and how much comes from allocating query results.

## Measurement

We ran the [same Datalog driver](snapshot_bench.cljc) on December 13,
2026 on a 14-core M4 Pro with 24 GiB of RAM and macOS 27.0.1.
Javelin used jank 0.1-alpha at `-O 3`. Datalevin 1.2.11 used Clojure
1.12.6 and GraalVM Community JDK 25.0.2 with `-Xmx4g` and no result cache.

- Each process loaded the same 10,000 records with WAL enabled and
  checked durable log positions before and after replay. All queries
  reused one form and returned ten 100-byte fields.
- Each path and worker count had a 10,000-read warm-up and three passes
  of 120,000 reads. Workers split the same repeated seed-17 workload C
  trace. Each worker took every Nth request, including the remainder.
  We rotated paths, alternated worker order and reversed build order in
  a second run. All **51,840,000 timed reads** matched the expected fields.
- Throughput includes worker release, results and validation. Each worker
  timed its first request and every 17th thereafter from view acquisition
  through query return. We report medians of rates and of per-pass
  nearest-rank percentiles. Bars show the full range. The shortest pass
  took 106 ms. The results do not establish sustained rates with writers.
- Peak physical footprint from 100 ms process samples over both runs
  was 294.9 MiB before, 276.6 MiB for Javelin and 1,169.1 MiB for Datalevin.

## Reproduce

Use the [YCSB setup](README.md#reproduce) through JVM compilation.
Keep `work` and `tree`. Run from the repository root. The
[engine digests](results/2026-12-13/reader-reuse/source-sha256.csv)
cover concatenated `.jank` sources in sorted path order.

```sh
suite=benchmarks/ycsb
python3 -B "$suite/benchmark.py" prepare "$work/prepared" --tree "$tree" \
  --workloads a c e --rounds 3 --baseline
inputs="$work/prepared/inputs"
mkdir "$work/before" "$work/javelin"
git archive 9bf542c6 src | tar -xf - -C "$work/before"
git archive eb6be0ff src | tar -xf - -C "$work/javelin"
for engine in before javelin; do
  script/build-jank-benchmark snapshots "$work/$engine/src" "$work/$engine"
done
for order in forward reverse; do
  if [ "$order" = forward ]; then
    set -- datalevin before javelin
  else
    set -- javelin before datalevin
  fi
  for engine in "$@"; do
    if [ "$engine" = datalevin ]; then
      set -- --tree "$tree"
    else
      set -- --binary "$work/$engine/snapshot-bench"
    fi
    python3 -B "$suite/snapshots.py" "$engine" "$work/snapshots/$order" \
      --inputs "$inputs" --repeats 12 --widths 1 2 3 4 5 6 7 8 "$@"
  done
done
```

Run the shorter validation and pool controls separately. Both use
100,000 reads per timed pass. Apply the pool patch only to a scratch copy.

```sh
mkdir "$work/readers"
cp -R "$work/before/src" "$work/readers/"
cp "$work/javelin/src/javelin/lmdb.jank" "$work/readers/src/javelin/"
script/build-jank-benchmark snapshots "$work/readers/src" "$work/readers"
for engine in javelin readers; do
  python3 -B "$suite/snapshots.py" "$engine" "$work/validation" \
    --binary "$work/$engine/snapshot-bench" --inputs "$inputs" --repeats 10 --widths 1 4 5 8
done
mkdir "$work/pool"
cp -R "$work/javelin/src" "$work/pool/"
patch -s -p1 -d "$work/pool" < "$suite/results/2026-12-13/reader-reuse/pool.patch"
script/build-jank-benchmark snapshots "$work/pool/src" "$work/pool"
for order in forward reverse; do
  if [ "$order" = forward ]; then set -- pool javelin; else set -- javelin pool; fi
  for engine in "$@"; do
    python3 -B "$suite/snapshots.py" "$engine" "$work/pools/$order" \
      --binary "$work/$engine/snapshot-bench" --inputs "$inputs" --repeats 10 --widths 1 4 5 8
  done
done
for engine in before javelin; do
  for n in 4 8; do
    python3 -B "$suite/profile_snapshots.py" "$work/$engine/snapshot-bench" \
      "$inputs" "$work/profiles/$engine-$n" --workers "$n" --paths fresh --repeats 330
  done
done
```

Verify the archived samples and regenerate the charts with Matplotlib.
Use `saved="$work"` for a new run.

```sh
suite=benchmarks/ycsb
saved="$suite/results/2026-12-13/reader-reuse"
python3 -B "$suite/snapshots.py" verify "$saved/snapshots" \
  --engines before javelin datalevin --orders forward reverse
python3 -B "$suite/snapshots.py" verify "$saved/validation" --engines readers javelin
python3 -B "$suite/snapshots.py" verify "$saved/pools" --engines pool javelin --orders forward reverse
plot="$suite/results/2026-12-13/allocations/plot.py"
python3 -B "$plot" --results "$saved"
python3 -B "$plot" --results "$saved" --latency
```
