# Reducing allocation on Datalog reads

The [follow-up experiment](identity.md) isolates the cost of the
identity lookup and of preparing inputs for the column planner.

Eight workers reading a pinned snapshot went from **56,934 to 382,760 reads/s**
after two changes to tuple construction and query dispatch. The median p99
fell from **535 to 209 µs**. Snapshot publication, locking, storage and the
installed jank runtime stayed the same.

## One query, three ways to read a snapshot

![Median Datalog reads per second at one, two, four and eight workers. Javelin peaks at four workers on pinned and published reads and at two on fresh reads.](results/2026-12-13/allocations/scaling.svg)

Each request calls `(d/q query view key)` on a database of 10,000 records.
The query returns all ten 100-byte fields. Only the expression for `view`
changes. Pinned reads keep the same value, published reads dereference
`@conn`, and fresh reads call `(d/db conn)`. Javelin checks DLMDB for
external commits on that last path. At the tested revision, Datalevin's
`d/db` dereferences the connection. The store is unchanged throughout.

| Engine | View | 1 worker | 2 workers | 4 workers | 8 workers | p99 at 8 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Javelin | Pinned | 311,472 | 499,550 | 642,209 | 382,760 | 209 µs |
| Javelin | Published | 300,580 | 524,056 | 614,912 | 352,537 | 217 µs |
| Javelin | Fresh | 233,545 | 279,021 | 238,707 | 205,287 | 195 µs |
| Datalevin | Pinned | 55,718 | 105,989 | 209,985 | 356,673 | 56 µs |
| Datalevin | Published | 55,649 | 107,771 | 204,767 | 338,939 | 63 µs |
| Datalevin | Fresh | 55,441 | 108,806 | 206,989 | 358,264 | 55 µs |

Javelin led on throughput through four workers. At eight, the pinned and
published medians were close to Datalevin's and the ranges overlapped.
Datalevin led on fresh throughput and had lower p99 latency on all three
paths at eight workers. Javelin's peak physical footprint was **276.4 MiB**,
up from **265.7 MiB** before the changes. Datalevin peaked at **1,149.5 MiB**.

[All percentiles](results/2026-12-13/allocations/snapshots/summary.csv) ·
[Individual rounds](results/2026-12-13/allocations/snapshots/rounds.csv) ·
[Latencies and footprint samples](results/2026-12-13/allocations/snapshots)

## Isolating the changes

The [earlier experiment](snapshots.md) found that many workers waited
inside the allocator even with a pinned database. We rebuilt two parts of
the read path separately, using [141e39a2](https://github.com/harismh/javelin/commit/141e39a2cb4acb68261744f39fc4d3ae20e49147)
as the baseline. All four builds use the same immutable snapshots.

| View | Workers | Before | Projection only | Dispatch only | Both | Both / before |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Pinned | 1 | 143,555 | 269,630 | 148,831 | 311,472 | 2.17× |
| Pinned | 8 | 56,934 | 191,601 | 66,952 | 382,760 | 6.72× |
| Published | 1 | 143,794 | 270,301 | 148,678 | 300,580 | 2.09× |
| Published | 8 | 57,400 | 189,497 | 67,310 | 352,537 | 6.14× |
| Fresh | 1 | 123,364 | 206,112 | 127,493 | 233,545 | 1.89× |
| Fresh | 8 | 57,045 | 205,906 | 68,605 | 205,287 | 3.60× |

**[Projection](../../src/javelin/query/projection.jank)** previously checked
every required field and then looked up the projected fields a second time.
The plan now stores a function that reads each distinct output field once
and stops at a missing value. It checks required fields outside the output
separately. A singleton hash set yields its value directly. For up to 16
distinct fields, a jank macro generates a vector literal for each width at
build time. Wide or repeated fields use a transient vector. Range scans
also accumulate their pages in a transient. Only persistent results escape.

**[Dispatch](../../src/javelin/query/planner.jank)** now checks for an
eligible projection before building an input vector or fallback closures.
A point lookup passes the current view and key to the immutable plan.
Only an explanation needs the public estimate map. Range scans keep their
per-call revision checks and can fall back to general evaluation.

Projection gave the larger gain alone. With projection in place, direct
dispatch nearly doubled pinned throughput again at eight workers. It
provided no measurable gain on the fresh path at that width. Every fresh
read still checks the current transaction ID.

## Prepared requests and key-value operations

The second experiment used the [original YCSB driver](ycsb_bench.cljc).
Datalog uses `prepare-q` and `execute-prepared`. Javelin checks the current
snapshot for each prepared point read. The KV cases serve as a control
because they bypass the Datalog planner. Each read materializes all ten
fields. A mixes reads with single-field updates, C reads records, and E
mixes ordered scans with inserts.

The table shows median requests per second and median p99 latency in
microseconds across three fresh processes per engine. The p99 columns
include all operations in a workload. The multiplier compares Javelin
with its own baseline. All engines use the same trace files.

| API | Workload | Workers | Before | Javelin | Datalevin | Gain | p99 before | p99 Javelin | p99 Datalevin |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Datalog | A | 1 | 4,165 | 4,739 | 10,220 | 1.14× | 521 | 512 | 382 |
| Datalog | A | 8 | 4,810 | 4,579 | 39,366 | 0.95× | 12,385 | 12,382 | 615 |
| Datalog | C | 1 | 109,121 | 218,322 | 226,071 | 2.00× | 12 | 7 | 7 |
| Datalog | C | 8 | 50,554 | 127,408 | 1,061,834 | 2.52× | 654 | 272 | 19 |
| Datalog | E | 1 | 1,192 | 1,649 | 7,238 | 1.38× | 10,603 | 1,246 | 528 |
| Datalog | E | 8 | 1,153 | 1,530 | 38,121 | 1.33× | 18,691 | 15,819 | 833 |
| KV | A | 1 | 6,214 | 6,225 | 16,126 | 1.00× | 382 | 329 | 266 |
| KV | A | 8 | 5,802 | 6,234 | 53,422 | 1.07× | 5,914 | 5,769 | 438 |
| KV | C | 1 | 27,760 | 27,537 | 697,741 | 0.99× | 53 | 56 | 2 |
| KV | C | 8 | 19,681 | 20,061 | 2,392,798 | 1.02× | 1,484 | 1,615 | 6 |
| KV | E | 1 | 1,249 | 1,254 | 21,802 | 1.00× | 5,196 | 5,302 | 249 |
| KV | E | 8 | 488 | 485 | 89,079 | 0.99× | 35,947 | 36,448 | 767 |

Prepared Datalog reads improved **2.00×** at one worker and **2.52×** at
eight. Workload E gained **38%** and **33%** respectively. Workload A
gained 14% at one worker and lost 4.8% at eight. The eight-worker rates
ranged from 4,664 to 4,824 before and 4,411 to 5,026 after. The overlap
and the changes on the KV control make that small drop hard to attribute
to the planner. Datalevin led all 12 prepared comparisons by median rate.

The largest sampled process footprints across the three runs were
**415.4 MiB** before, **381.1 MiB** for Javelin and **1,125.8 MiB** for
Datalevin. These runs include updates, scans and inserts as well as reads.
The shortest phase lasted 3.87 ms. Treat these rates as a short replay.

Each process ran 12 cases. Each case used separate 1,000-request warm-up
and 10,000-request measured phases on newly loaded stores. This gives
360,000 timed requests per engine. Latencies cover each call, result
materialization and shape checks. The full record audit and journal
checks run outside the timer. The
[original method](README.md#measurement-and-checks) describes the write ordering and scan checks.

The prepared runner times every request and uses a separate trace for
each width. The snapshot driver samples every 17th request and shares the
one-worker key trace across widths. Compare rates within each experiment.

[Workloads and hashes](results/2026-12-13/allocations/prepared/manifest.json) ·
[Per-operation results](results/2026-12-13/allocations/prepared/summary.csv) ·
[All rounds](results/2026-12-13/allocations/prepared/rounds.csv) ·
[Raw recordings](results/2026-12-13/allocations/prepared)

## Where the workers waited

We profiled eight pinned readers for two seconds per native build in
separate processes after warm-up. The percentages use all worker stack
samples as the denominator. A worker can be in `projected` and waiting
inside the allocator at the same time.

| Build | Worker samples | In `projected` | Waiting on an allocator mutex | Both |
| --- | ---: | ---: | ---: | ---: |
| Before | 5,080 | 69.0% | 86.9% | 60.3% |
| Projection only | 4,320 | 18.4% | 81.1% | 12.4% |
| Dispatch only | 4,280 | 82.7% | 85.4% | 71.8% |
| Both changes | 4,840 | 34.2% | 68.7% | 22.6% |

The combined build exceeded the pinned throughput targets of 150,000 reads/s
at one worker and 300,000 at eight, and stayed below 300 MiB. The target of
fewer than 20% of worker samples waiting inside the allocator remains open.
The combined profile had 3,323 such samples. Of these, 1,094 included
`projected` and 1,012 were inside `lookup-prepared` outside `projected`.
A useful next experiment is to measure the cost of building the temporary
`[attribute key]` vector for each identity lookup. Stack samples alone
cannot tell us how many allocations it accounts for.

The [profiler](profile_snapshots.py) counts `__psynch_mutexwait` beneath
`GC_malloc*` or `GC_generic_malloc*` and checks for eight readers in the
trace. It excludes the main and collector threads. The
[counts](results/2026-12-13/allocations/profiles.csv) describe a single
sample window per build. They include the driver and result checks in
the worker stacks. The [allocator probe](allocator/README.md) checks
thread registration and compares allocation APIs independently.

## Measurement method

We ran the [snapshot driver](snapshot_bench.cljc) on December 13, 2026, on
a 14-core Apple M4 Pro with 24 GiB of memory and macOS 27.0.1. Javelin used
jank 0.1-alpha at `-O 3`. Original Datalevin
[fc56446e](https://github.com/datalevin/datalevin/commit/fc56446e29e0384e4ce5e373c29b6c524c263255)
used Clojure 1.12.6 and GraalVM Community JDK 25.0.2 with a 4 GiB heap.
Each build ran separately. We sampled macOS physical footprint every
100 ms from startup through verification. A process peak includes setup
and all cases, so it cannot be attributed to one path.

- Reuse the same query object and seed-17 workload C trace at every width.
  After 10,000 warm-up reads per combination, run three rounds of 120,000
  reads each. Rotate path order and alternate worker counts as in the
  [original method](snapshots.md#method). Each build completed **4.32 million
  timed reads**. The shortest measured phase took 183 ms.
- Throughput includes checking each tuple against the expected values.
  Time acquisition and lookup every 17th request per worker, excluding the
  result check. Report the median rate and median nearest-rank p99 across
  the three rounds. The chart shows the minimum and maximum rates.
- The snapshot experiment measures repeated queries on a read-only workload.
  Changing query forms, schemas or records can change cache reuse and cost.
  It cannot establish sustained throughput under writes.

## Reproduce

Use the [YCSB setup](README.md#reproduce) through the JVM compilation step.
Keep its `work` and `tree` variables. Run from this experiment's revision.
The [control builder](results/2026-12-13/allocations/controls.py) checks the
source digests of all four native variants. The smaller A/C/E manifest
contains the same base and workload C files as the original suite.

```sh
suite=benchmarks/ycsb
saved="$suite/results/2026-12-13/allocations"
prep="$work/prepared"
snap="$work/snapshots"
python3 -B "$suite/benchmark.py" prepare "$prep" --tree "$tree" \
  --workloads a c e --rounds 3 --baseline
mkdir "$work/before" "$work/original"
git archive 141e39a2 src | tar -xf - -C "$work/before"
git archive 9bf542c6 src | tar -xf - -C "$work/original"
patch -s -p1 -d "$work/original" < "$saved/../scaling/previous.patch"
patch -s -p1 -d "$work/original" < "$saved/../identity/previous.patch"
python3 -B "$saved/controls.py" "$work/before/src" "$work/original/src" "$work"
for build in before projection dispatch; do
  script/build-jank-benchmark snapshots "$work/$build/src" "$work/$build"
done
script/build-jank-benchmark snapshots "$work/original/src" "$work/javelin"
script/build-jank-benchmark ycsb "$work/before/src" "$work/before"
script/build-jank-benchmark ycsb "$work/original/src" "$work/javelin"

for engine in before datalevin projection dispatch javelin; do
  if [ "$engine" = datalevin ]; then
    set -- --tree "$tree"
  else
    set -- --binary "$work/$engine/snapshot-bench"
  fi
  python3 -B "$suite/snapshots.py" "$engine" "$snap" --widths 1 2 4 8 --inputs "$prep/inputs" --repeats 12 "$@"
done
python3 -B "$suite/snapshots.py" verify "$snap" --engines before projection dispatch javelin datalevin
python3 -B "$suite/benchmark.py" before "$prep" --binary "$work/before/ycsb-bench"
python3 -B "$suite/benchmark.py" datalevin "$prep" --tree "$tree"
python3 -B "$suite/benchmark.py" javelin "$prep" --binary "$work/javelin/ycsb-bench"
python3 -B "$suite/benchmark.py" verify "$prep"
```

Profile the native builds separately on macOS. The diagnostic replay
repeats the trace enough times to fit the full sample inside the pinned
phase, then stops after that phase. Timed runs all used 12 repeats.

```sh
for engine in before projection dispatch javelin; do
  case "$engine" in
    before) repeats=30 ;;
    projection) repeats=100 ;;
    dispatch) repeats=35 ;;
    javelin) repeats=225 ;;
  esac
  python3 -B "$suite/profile_snapshots.py" "$work/$engine/snapshot-bench" \
    "$prep/inputs" "$work/profiles/$engine" --repeats "$repeats"
done
```

To rebuild the published tables offline, run the two verifiers on the
recordings. The chart is optional and requires Matplotlib.

```sh
saved=benchmarks/ycsb/results/2026-12-13/allocations
python3 -B benchmarks/ycsb/snapshots.py verify "$saved/snapshots" \
  --engines before projection dispatch javelin datalevin
python3 -B benchmarks/ycsb/benchmark.py verify "$saved/prepared"
python3 -B "$saved/plot.py"
```
