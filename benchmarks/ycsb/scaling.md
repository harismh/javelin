# Where point reads stop scaling

The [follow-up experiment](reader-reuse.md) tests reader-slot reuse
against this build at one through eight workers.

Javelin passed **one million checked reads per second** at four and
five workers on an unchanged database. Each query returned a persistent
vector of ten 100-byte strings. All readers saw the same revision.
This experiment measures access to that revision. It creates no new
snapshots during the timed reads.

![Median point throughput and range at each worker count](results/2026-12-13/scaling/scaling.svg)

The [driver](snapshot_bench.cljc) changes only how it obtains the database
passed to `d/q`. **Pinned** shares one value for the entire run.
**Published** reads `@conn` on every request. **Fresh** calls `(d/db conn)`
on every request. Javelin checks DLMDB for external commits on the fresh
path. Original Datalevin dereferences the connection there. Rates are
median reads per second across six passes.

| Workers | Javelin pinned | Javelin published | Javelin fresh | Datalevin pinned | Datalevin published | Datalevin fresh |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 371,703 | 373,216 | 249,276 | 54,550 | 53,980 | 53,985 |
| 4 | 1,044,844 | **1,076,771** | **368,108** | 203,108 | 202,126 | 193,603 |
| 5 | **1,068,978** | 1,062,447 | 344,137 | 242,041 | 245,213 | 244,470 |
| 8 | 726,830 | 711,192 | 270,621 | 356,180 | 362,943 | 364,374 |
| 14 | 570,738 | 566,026 | 206,400 | 398,644 | 411,069 | 408,727 |

At 14 workers, Javelin still led on pinned and published throughput.
Datalevin had lower p99 latency on all three paths and led on fresh
throughput from seven workers onward. The same machine kept scaling on
Datalevin well past five workers. The profiles below show where Javelin
workers waited. They cannot isolate the effect of scheduling or memory bandwidth.

![Median p99 and range across six rounds](results/2026-12-13/scaling/latency.svg)

[All medians](results/2026-12-13/scaling/snapshots/summary.csv) ·
[Individual rounds](results/2026-12-13/scaling/snapshots/rounds.csv) ·
[Forward run](results/2026-12-13/scaling/snapshots/forward) ·
[Reverse run](results/2026-12-13/scaling/snapshots/reverse)

## Two sources of contention

The [previous build](identity.md) already looked up the unique key in
the snapshot's AVE index. The new [tuple builder](../../src/javelin/query/projection.jank)
allocates an exact-size leaf for small, distinct projections. It fills
that leaf with references to existing immutable values and returns an ordinary
jank vector. This saves the spare capacity and owner token of a transient.
A [single-worker probe](allocator/lookup_probe.jank) read the collector's
cumulative byte counter around three rotated passes of 10,000 checked reads.
[Median allocation](results/2026-12-13/scaling/lookup-bytes.csv) fell from
416 to 208 bytes per direct lookup and from **800 to 592 bytes** per
public query, a **26% reduction**. The loop control allocated zero bytes.

The [fresh reader](../../src/javelin/lmdb.jank) now pins the environment
under the lifecycle lock, then opens and aborts a read transaction outside
that lock. It checks the ID against the published view under the lock before
releasing the pin. This lets probes overlap. DLMDB still has to claim a
reader slot for each new transaction with `MDB_NOTLS`.

| Workers | Pinned allocator waits | Fresh Javelin lock waits | Fresh DLMDB reader semaphore |
| ---: | ---: | ---: | ---: |
| 4 | 14.3% → 9.9% | 50.5% → 15.2% | 8.0% → 35.2% |
| 8 | 32.8% → 23.7% | 70.4% → 20.4% | 4.2% → 47.5% |
| 14 | 52.7% → 20.0% | 83.0% → 10.9% | 2.2% → 71.9% |

Each cell shows the previous and current share of [worker stack samples](results/2026-12-13/scaling/profiles.csv).
We ran macOS `sample` for two seconds at 1 ms intervals in separate replays
of each path. The [parser](profile_snapshots.py) identifies mutex waits
under allocator calls or Javelin's lock and `semop` under `mdb_txn_renew0`.
These shares describe the stacks observed across workers. They do not
measure elapsed time or total garbage collection time.

At 14 workers the combined build gained **20.2%** on pinned reads and
**18.3%** on published reads over the previous build. The projection-only
build achieved 473,472 pinned reads/s there, close to the previous 474,781.
Neither pinned nor published requests call the revision probe. Differences
between these builds on those paths can reflect process history and run
variation. The experiment cannot attribute the full gain to either change.

Fresh throughput rose **33.9%** at four workers and **12.7%** at eight,
then fell **11.3%** at fourteen, from 232,826 to 206,400 reads/s. The
next experiment should test whether a reader can reuse its native slot
while still observing external commits and allowing safe close and resize.

## Should we change the allocator?

**Keep the default.** Almost all sampled allocator waits in the 14-worker
pinned run involved `GC_generic_malloc_many` refilling a list (2,260 of
2,302). We tested two alternatives for the ten-field vector leaf alone.
The [scratch builds](allocator/leaf_controls.py) use either the global
free list or a worker-owned list obtained from `GC_malloc_many`. The
latter keeps the unused chain reachable from that worker's stack.

![Pinned, published and fresh reads with three leaf allocation strategies](results/2026-12-13/scaling/allocators.svg)

| Pinned reads/s | Default | Global list | Worker list |
| ---: | ---: | ---: | ---: |
| 4 | 1,044,844 | 987,058 | 1,115,667 |
| 5 | 1,068,978 | 921,067 | 1,162,353 |
| 8 | 726,830 | 641,141 | 720,435 |
| 14 | 570,738 | 402,804 | 524,187 |

The worker list gained 8.7% at five workers and lost 8.2% at fourteen.
The global list lost 29.4% at fourteen even though it won the
[isolated allocation test](results/2026-12-13/scaling/matrix.csv) there,
at 23.72 million allocations/s versus 8.51 million by default and 8.95
million with the worker list. That [probe](allocator/allocator_probe.jank)
requests 100,000 scanned 88-byte objects per worker without retaining
results. Three runs per strategy and width used 126 separate processes
in rotating order. [Raw output](results/2026-12-13/scaling/matrix.ednl)
includes worker registration and collector settings. No application-wide
allocator setting changed.

## Measurement

On December 13, 2026, we ran on a 14-core M4 Pro (10 performance cores,
4 efficiency cores), 24 GiB, macOS 27.0.1. Javelin used jank 0.1-alpha
at `-O 3`. [Datalevin 1.2.11](https://github.com/datalevin/datalevin/tree/fc56446e29e0384e4ce5e373c29b6c524c263255)
used Clojure 1.12.6 and GraalVM Community JDK 25.0.2 with `-Xmx4g`.
Peak physical footprint across both processes per build was 295.3 MiB
before, 278.8 MiB for Javelin and 1,333.1 MiB for Datalevin. We took the
highest 100 ms sample from either run, including load and verification.

- Each process loaded the same 10,000 records using ordinary transactions.
  We reused one query form and disabled Datalevin's result cache. The
  [seed-17 workload C trace](results/2026-12-13/manifest.json) contains
  10,000 skewed key lookups. No writes ran alongside reads.
- Each path and width had one warm-up trace and three timed passes of
  12 traces each. Workers took every Nth request across the concatenated
  trace, including the remainder. We rotated paths and alternated worker
  order. A second process per build reversed the order of the six builds.
  The two runs give six measurements per cell and **181,440,000 checked
  reads** overall. The shortest timed pass lasted about 99 ms.
- Throughput includes releasing the workers, validating all ten fields
  and collecting results. Each worker timed the first request and every
  17th thereafter through view acquisition and query return. We report
  medians of pass rates and of per-pass nearest-rank percentiles. Bars
  span the full range. Formatting samples happens after timing.
- The driver checked record counts and durable WAL positions before and
  after the replay. A separate [prepared replay](identity.md#prepared-ycsb)
  covers mixed operations. These short read-only runs cannot predict
  sustained throughput under writes.

## Reproduce

The commands here explicitly select the historical 14-worker sweep. New
snapshot and allocator runs default to one through eight workers.

Follow the [setup](README.md#reproduce) through JVM compilation. Keep
`work` and `tree` and run from the repository root. The [patch](results/2026-12-13/scaling/previous.patch)
reconstructs the earlier source in a scratch copy. The [digests](results/2026-12-13/scaling/source-sha256.csv)
cover concatenated `.jank` files under each source root in sorted path order.

```sh
suite=benchmarks/ycsb
saved="$suite/results/2026-12-13/scaling"
python3 -B "$suite/benchmark.py" prepare "$work/prepared" --tree "$tree" \
  --workloads a c e --rounds 3 --baseline
inputs="$work/prepared/inputs"
mkdir "$work/before" "$work/projection" "$work/javelin"
git archive 9bf542c6 src | tar -xf - -C "$work/javelin"
cp -R "$work/javelin/src" "$work/before/"
patch -s -p1 -d "$work/before" < "$saved/previous.patch"
cp -R "$work/before/src" "$work/projection/"
cp "$work/javelin/src/javelin/query/projection.jank" "$work/projection/src/javelin/query/"
python3 -B "$suite/allocator/leaf_controls.py" "$work/javelin/src" "$work"
for engine in before projection javelin global; do
  script/build-jank-benchmark snapshots "$work/$engine/src" "$work/$engine"
done
JAVELIN_SNAPSHOT_BENCH="$work/local/bench" \
  script/build-jank-benchmark snapshots "$work/local/src" "$work/local"
for order in forward reverse; do
  if [ "$order" = forward ]; then
    set -- datalevin before projection javelin global local
  else
    set -- local global javelin projection before datalevin
  fi
  for engine in "$@"; do
    if [ "$engine" = datalevin ]; then
      set -- --tree "$tree"
    else
      set -- --binary "$work/$engine/snapshot-bench"
    fi
    python3 -B "$suite/snapshots.py" "$engine" "$work/snapshots/$order" \
      --inputs "$inputs" --repeats 12 --widths 1 2 3 4 5 6 7 8 9 10 11 12 13 14 "$@"
  done
done
```

Collect allocation and stack diagnostics separately. Increase the repeat
count if a pass ends before sampling finishes.

```sh
for engine in javelin before; do
  build="$work/$engine"
  script/build-jank-benchmark lookup "$build/src" "$build"
  "$build/allocator.lookup-probe" "$inputs" "$build/probe-db" > "$build/bytes.csv"
  for n in 4 8 14; do
    case "$n" in 4) reps=360 ;; 8) reps=270 ;; 14) reps=230 ;; esac
    python3 -B "$suite/profile_snapshots.py" "$build/snapshot-bench" \
      "$inputs" "$work/profiles/$engine-$n" --workers "$n" \
      --paths pinned published fresh --repeats "$reps"
  done
done
script/build-jank-benchmark allocator
python3 -B "$suite/allocator/matrix.py" "$work/matrix.ednl" \
  --binary target/jank/allocator/allocator.allocator-probe --max-workers 14
```

Verify the saved recordings offline and regenerate the charts with
Matplotlib. Set `saved="$work"` to analyze a new run instead.

```sh
suite=benchmarks/ycsb
saved="$suite/results/2026-12-13/scaling"
python3 -B "$suite/snapshots.py" verify "$saved/snapshots" \
  --engines before projection javelin global local datalevin --orders forward reverse
python3 -B "$suite/allocator/matrix.py" "$saved/matrix.ednl"
python3 -B "$suite/results/2026-12-13/allocations/plot.py" --results "$saved"
python3 -B "$suite/results/2026-12-13/allocations/plot.py" --results "$saved" --allocators
python3 -B "$suite/results/2026-12-13/allocations/plot.py" --results "$saved" --latency
```
