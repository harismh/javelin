# Applying Datalog transactions

**Javelin used 14–46% less CPU time per request in all 12 paired
comparisons.** Throughput increased in nine. Datalevin led on throughput
in every case. A slow disk sync can hold up an entire group of writers
even when each transaction takes less CPU time to apply.

The [eight-worker write trace](../recovery/follow-up.md#writer-time)
found that applying transactions took more writer time than either journal
sync or native commit. We separated that interval into the work done once
per batch and the work repeated for each logical transaction.

## What changed

- A writer can start from the last published immutable snapshot when
  its DLMDB transaction ID immediately follows the published ID. A missing
  or mismatched ID forces a [header read](../../src/javelin/store.jank).
  This also covers an intervening commit from another writer.
- A [single scalar add or retraction](../../src/javelin/transaction.jank)
  can resolve a numeric entity ID or lookup reference directly. It uses
  the same row loading, value checks and report construction as the general
  path. Temporary IDs, unique or multivalued changes, references and
  derived tuples still go through the general planner.
- [AVE persistence](../../src/javelin/index.jank) encodes each indexed
  attribute prefix once per transaction. The [EDN writer](../../src/javelin/edn.jank)
  only runs the replacement step on records containing a NUL byte.

The [transaction tests](../../test/jank/transaction.jank) compare a vector
that qualifies for the shortcut with the same input as a list through
the general path. The [batch tests](../../test/jank/datalog_batch.jank)
exercise intervening commits, retained reports, failures within a group,
index reads and reopening a record containing a NUL.

## Throughput and latency

Each cell shows **requests/s in pass 1 and pass 2**, in that order.
Both passes used the same operation streams and synchronous journals.
The engines [sync their data files differently](sync.md#what-each-engine-syncs).
The [36 measurements](results/2026-12-15/application/summary.csv)
cover 24,731,327 requests, including 2,671,701 updates.

| Mix | Workers | Javelin before | Javelin after | Datalevin |
| --- | ---: | ---: | ---: | ---: |
| A · 50% updates | 2 | 5,376 / 1,977 | 7,967 / 1,772 | 29,028 / 28,683 |
| A | 4 | 8,817 / 2,724 | 12,338 / 3,527 | 65,526 / 27,550 |
| A | 8 | 12,336 / 4,662 | 16,813 / 4,655 | 106,592 / 37,984 |
| B · 5% updates | 2 | 29,524 / 17,317 | 71,736 / 39,492 | 164,176 / 121,035 |
| B | 4 | 43,921 / 41,494 | 91,759 / 18,550 | 253,959 / 183,860 |
| B | 8 | 76,460 / 30,681 | 124,745 / 42,455 | 552,933 / 480,423 |

The largest regression was four-worker B in pass 2. The optimized
build completed 55% fewer requests/s even though CPU time per request
fell 25%. Its [middle window](results/2026-12-15/application/windows.csv)
completed 6,752 requests in 3.70 seconds and used 0.03 CPU cores.
On eight-worker A, sampled p99 improved from 2.16 to 1.32 ms in pass 1
and worsened from 24.11 to 47.88 ms in pass 2. The variance makes a single
throughput multiplier or latency improvement unreliable.

Across the four processes per build, [peak physical footprint](results/2026-12-15/application/footprint.csv)
ranged from 318 to 369 MiB before the changes, 298 to 377 MiB after
and 824 to 862 MiB on Datalevin. The [manifest](results/2026-12-15/application/manifest.json)
records the source and binary hashes, input digests and exact run order.

## Where the writer spent time

The diagnostic runs used eight workers. For each physical batch we divided
each stage's elapsed time by the number of logical writes in the batch.
The table gives the median of those values in **µs per write**. Each row
has its own median. The total also includes work between the probes.

| Stage | A before | A after | B before | B after |
| --- | ---: | ---: | ---: | ---: |
| Batch setup | 17.50 | 0.50 | 47.75 | 1.00 |
| Schema and transaction changes | 21.00 | 9.00 | 21.50 | 20.40 |
| Snapshot and in-memory AVE | 5.67 | 5.33 | 5.67 | 9.50 |
| Persistent index processing | 0.88 | 0.86 | 1.00 | 1.00 |
| Row persistence | 14.67 | 14.00 | 14.80 | 19.40 |
| Header persistence | 2.00 | 2.00 | 2.25 | 2.67 |
| **Total application** | **63.80** | **33.73** | **96.80** | **63.50** |

Reusing the published snapshot removed most of the setup cost. Average
batch sizes stayed near 4.84 writes on A and 4.10 on B in both the
[baseline](results/2026-12-15/application/trace-base/application.csv)
and [optimized](results/2026-12-15/application/trace-optimized/application.csv)
traces. B spent more time updating the snapshot and persisting rows
after the changes. The ten updated fields have `:db/noindex true`,
so this workload cannot establish a gain from caching AVE key prefixes.

### A slow window

On [optimized B](results/2026-12-15/application/trace-optimized/windows.csv),
throughput fell from 92,126 to 2,834 requests/s and recovered to 103,783.
During the middle window, [DLMDB data sync](results/2026-12-15/application/trace-optimized/phase-windows.csv)
occupied 2.91 of 3.77 seconds. Journal sync took 485 ms and applying
transactions took 50 ms. The [slowest write](results/2026-12-15/application/trace-optimized/outliers.csv)
lasted 1.28 seconds, including 1.18 seconds inside DLMDB data sync.
The [baseline A trace](results/2026-12-15/application/trace-base/outliers.csv)
also recorded a 904 ms data sync inside a 952 ms write.

These measurements locate the delay in the traced processes. They
cannot identify the cause of every pause in the uninstrumented runs.
The [follow-up experiment](sync.md) measures actual data-file writes,
time inside `fsync` and whole-disk activity with both engines' settings
unchanged.

## Method

Each case used 10,000 entities with ten 100-byte fields and a unique
string key. The [shared driver](ycsb_bench.cljc) reads a prepared projection
or submits one acknowledged update by lookup reference. Both engines
use synchronous journaling. These are ordinary Datalog stores without a
column import. A targets 50% updates and B targets 5%. The [steady-state
harness](steady.py) checks the actual operation counts, final records and
durable log positions.

The [matrix](contention/matrix.py) ran one process at a time. We compared
Javelin at `a364e360`, the optimized working tree and Datalevin 1.2.11.
The first pass ran them in that order for A and the reverse order for B.
The second pass reversed the process sequence. Each worker count used a
new store, five seconds of warmup and three consecutive three-second
measurement windows. The driver sampled every 13th request on A and every
41st on B. Latencies include both reads and writes. Peak physical footprint
covers all three worker counts in a process and was sampled every 100 ms.

The separate eight-worker runs use a [private build](contention/build-write-trace)
with [extra timestamps](contention/write-trace-apply.patch). Each batch
leader records setup once, then schema processing and transaction changes,
snapshot and in-memory AVE work, index persistence and row persistence
for each logical write. Header persistence runs once per batch. Setup
includes acquiring the current snapshot and entering the first request.
The [analysis](contention/write_trace.py) checks the logical write count
against batch membership and excludes any application interval crossing
the warmup boundary. The timers measure elapsed time, including pauses.
Only the uninstrumented builds contribute to the engine comparison.

## Reproduce

Use the [native prerequisites](../../README.md#run-locally) and Clojure
CLI. Run from the repository root on macOS. The test machine was an
Apple M4 Pro with 24 GiB of memory running macOS 27.0.1, jank 0.1-alpha
at `-O 3` and DLMDB `32c59dd6`. The JVM used `-Xmx4g`.

```sh
script/build-jank-dlmdb
work=$(mktemp -d "$PWD/target/jank/apply.XXXXXX")
suite=benchmarks/ycsb
matrix="$suite/contention/matrix.py"
mkdir "$work/drivers" "$work/datalevin" "$work/base" "$work/optimized"
cp "$suite/generate.clj" "$suite/ycsb_bench.cljc" "$suite/steady_bench.cljc" "$work/drivers/"
git archive fc56446e29e0384e4ce5e373c29b6c524c263255 src resources deps.edn build.clj project.clj |
  tar -x -C "$work/datalevin"
(cd "$work/datalevin" && clojure -T:build compile-java)
git archive a364e360 src | tar -x -C "$work/base"
cp -R src "$work/optimized/"
python3 -B "$suite/steady.py" prepare "$work/fixture" \
  --tree "$work/datalevin" --drivers "$work/drivers" --pair datalog-b --widths 8
for build in base optimized
do
  JAVELIN_YCSB_BENCH="$work/drivers" script/build-jank-benchmark steady \
    "$work/$build/src" "$work/bin-$build"
  trace="$work/trace-$build"
  mkdir "$trace"
  ln -s "$work/$build" "$trace/full"
  for dir in drivers fixture datalevin
  do
    ln -s "$work/$dir" "$trace/$dir"
  done
  sh "$suite/contention/build-write-trace" "$trace" --application
done
python3 -B "$matrix" "$work" trials application base optimized datalevin --runs 2
for build in base optimized
do
  trace="$work/trace-$build"
  python3 -B "$matrix" "$trace" trials application trace --runs 1
  python3 -B "$suite/contention/write_trace.py" "$trace/trials"
done
```

The fixture generator produces all four operation streams. The matrix
sets the mix and widths for each process. To recheck the local recordings,
repeat the matrix commands with `--verify` and rerun the analysis.
