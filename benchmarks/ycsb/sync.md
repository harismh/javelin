# What does a DLMDB data sync cost?

**Page count predicts typical sync time. It does little to explain the
longest pauses.** Across two eight-worker YCSB runs, Javelin spent
34.6% of elapsed time on A and 25.5% on B inside the data-file `fsync`.
The [earlier B run](application.md#a-slow-window) spent 2.91 of 3.77 seconds
in DLMDB data sync in one window. That collapse did not recur.

## Throughput

Each cell shows **pass 1 / pass 2** on uninstrumented engines. Latency
samples include reads and writes. These are [whole-process results](results/2026-12-15/sync/summary.csv)
for ordinary Datalog transactions with synchronous journals.
The engines [sync their data files differently](#what-each-engine-syncs).

| Workload | Javelin req/s | Datalevin req/s | Javelin p99 (µs) | Datalevin p99 (µs) |
| --- | ---: | ---: | ---: | ---: |
| A · 50% updates | 19,000 / 18,615 | 110,895 / 107,678 | 1,081 / 1,092 | 217 / 217 |
| B · 5% updates | 151,250 / 144,138 | 683,908 / 692,433 | 984 / 1,001 | 175 / 174 |

Across those processes, [peak physical footprint](results/2026-12-15/sync/footprint.csv)
was 337–368 MiB for Javelin and 803–912 MiB for Datalevin. Including
the diagnostic processes, all 12 cases and [36 windows](results/2026-12-15/sync/windows.csv)
passed verification, covering 33,766,262 requests and 3,572,837 updates.

## Where the writer waited

The [instrumented Javelin runs](results/2026-12-15/sync/sync.csv)
recorded 106,599 data-file syncs. Each followed one physical group of
updates. The Spearman rank correlation between 16 KiB pages written
and sync time ranged from 0.898 to 0.905 across the four runs.

| Workload | Pass | Syncs | Mean pages | Median (µs) | p99 (µs) | Maximum (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 1 | 28,633 | 9.60 | 173 | 254 | 232.798 |
| A | 2 | 28,623 | 9.64 | 171 | 256 | 229.429 |
| B | 1 | 24,585 | 8.77 | 152 | 239 | 0.687 |
| B | 2 | 24,758 | 8.78 | 155 | 238 | 0.556 |

On A in pass 1, [5,099 batches wrote exactly 11 pages](results/2026-12-15/sync/sync-pages.csv).
The median sync was 198 µs, p99 was 250 µs and the slowest was 232,798 µs.
The other two syncs above 10 ms followed writes of 10 and 11 pages.
There were no spill writes.

The [standalone control](contention/sync-control.c) wrote scattered
16 KiB pages into a preallocated 16 MiB file on the same volume.
It exercised all six orderings of one, nine and sixteen pages, with
1,200 syncs per size before the matrix and another 1,200 after.
[Median sync times](results/2026-12-15/sync/control.csv) were 16 / 16 µs,
134 / 135 µs and 240 / 239 µs respectively. The longest was 419 µs.
These short controls establish the cost of changing volume in isolation.
They saw little of the sustained I/O load of the database runs.

**Eight measured I/O intervals exceeded 10 ms.** Three were DLMDB
data-file syncs and five were journal appends. Each [slow interval](results/2026-12-15/sync/slow-io.csv)
overlapped a gap of 173–318 ms in the disk samples. The separate
process-footprint sampler never went more than 105 ms between samples
in those runs. The disk sampler itself writes to the same volume.
A shared I/O delay is plausible, but a sampling gap cannot establish
device saturation or distinguish a filesystem pause from a slow drive.

## Where to focus next

Across both passes, [applying transactions](results/2026-12-15/sync/phase-windows.csv)
occupied 35.7% of measured time on A and 44.8% on B. Journal sync took
4.2% and 3.6%. Data-file sync alone cannot account for the throughput
gap. Measure how many pages each row, index and bookkeeping update
dirties, then test whether grouping writes to the same pages reduces
the work per logical update. Keep the journal and native sync settings
fixed and check retained snapshots and recovery after interrupted commits.

## What each engine syncs

The [driver](ycsb_bench.cljc) enables a write-ahead log (WAL) on both
engines and checks that each durable log position covers its last commit.
The two systems do different work before returning an acknowledgement.

- Javelin [flushes its journal](../../src/javelin/wal.jank#L193-L204)
  before native commit. Its [on-disk open flags](../../src/javelin/store.jank#L193-L200)
  keep DLMDB's [data sync](https://github.com/datalevin/dlmdb/blob/32c59dd6e8eae08a7dd17ed8c2f0fa0a022bbec5/libraries/liblmdb/mdb.c#L6676-L6698)
  and [synchronous metadata write](https://github.com/datalevin/dlmdb/blob/32c59dd6e8eae08a7dd17ed8c2f0fa0a022bbec5/libraries/liblmdb/mdb.c#L8318-L8331)
  enabled. Several logical updates can share that work.
- Datalevin 1.2.11 waits for [strict journal durability](https://github.com/datalevin/datalevin/blob/fc56446e29e0384e4ce5e373c29b6c524c263255/src/datalevin/txlog.clj#L1500-L1537)
  and [enables `:nosync` on the native store](https://github.com/datalevin/datalevin/blob/fc56446e29e0384e4ce5e373c29b6c524c263255/src/datalevin/kv/txlog.clj#L820-L828).
  A separate one-record probe using the same driver returned
  `#{:nordahead :nosync :notls}` from `get-env-flags`.

These runs compare the engines as configured. They do not isolate the
throughput effect of changing one flag or test sudden power loss.
Javelin's [live recovery](../../src/javelin/wal.jank#L57-L73) reads an
applied position from the database itself. If that marker survives and a
referenced page does not, replay from that position may miss the damage.
[ADR-0015](../../doc/adr/0015-checkpoints-and-recovery.md) describes why a
verified independent base matters before considering deferred data sync.

## Method

The [matrix](contention/sync_matrix.py) ran one fresh 10,000-record
Datalog store at a time on an M4 Pro with 24 GiB of memory and macOS
27.0.1. Each process used eight workers, five seconds of warmup and three
five-second measurement windows. A targets 50% updates and B targets 5%.
We ran Javelin at `209821ba`, a private trace build of the same source and
pinned Datalevin in that order for A, then in reverse order for B. Pass
two reversed the entire sequence. The [manifest](results/2026-12-15/sync/manifest.json)
records input and build hashes and the run order. The [steady driver](steady.py)
checks operation counts, latency sampling, final records and journal positions.

The [private DLMDB patch](contention/write-trace-sync.patch) counts
bytes written to data pages, including overflow and spill writes.
It excludes journal and metadata bytes. The [analysis](contention/sync_costs.py)
counts each physical batch once and checks that its single data-file
`fsync` falls inside the enclosing DLMDB sync interval. Distributions
use calls that start after warmup. Time totals per window clip calls at
both boundaries, including any call already underway. The
[phase summaries](results/2026-12-15/sync/phases.csv) include warmup.

The [disk sampler](contention/disk-sample.c) reads cumulative macOS
counters for the backing physical disk about every 100 ms. Each
[window](results/2026-12-15/sync/sync-windows.csv) includes the actual
span between the surrounding samples. Adjacent sample spans can overlap.
The counters include all processes, filesystem writes and delayed I/O.
They cannot identify another process as the cause of a pause.

## Reproduce

Use the [native prerequisites](../../README.md#run-locally), Clojure CLI
and Python 3.12 or later on macOS. Run from the repository root. Check
the APFS physical store with `diskutil info` and pass the corresponding
whole disk to the sampler. This machine used `disk0`.

```sh
script/build-jank-dlmdb
work=$(mktemp -d "$PWD/target/jank/sync.XXXXXX")
suite=benchmarks/ycsb
tools="$suite/contention"
mkdir "$work/drivers" "$work/datalevin" "$work/full"
cp "$suite/generate.clj" "$suite/ycsb_bench.cljc" "$suite/steady_bench.cljc" "$work/drivers/"
git archive fc56446e29e0384e4ce5e373c29b6c524c263255 src resources deps.edn build.clj project.clj |
  tar -x -C "$work/datalevin"
(cd "$work/datalevin" && clojure -T:build compile-java)
git archive 209821ba src | tar -x -C "$work/full"
python3 -B "$suite/steady.py" prepare "$work/fixture" \
  --tree "$work/datalevin" --drivers "$work/drivers" --pair datalog-b --widths 8
JAVELIN_YCSB_BENCH="$work/drivers" script/build-jank-benchmark steady \
  "$work/full/src" "$work/bin-full"
sh "$tools/build-write-trace" "$work" --sync
cc -O2 "$tools/sync-control.c" -o "$work/sync-control"
cc -O2 -framework CoreFoundation -framework IOKit "$tools/disk-sample.c" -o "$work/disk-sample"
python3 -B "$tools/sync_matrix.py" "$work" --device disk0
python3 -B "$tools/sync_matrix.py" "$work" --verify
python3 -B "$tools/sync_costs.py" "$work"
```
