# M20 result materialization

The comparison reuses the five M19 Datalog forms and datasets. It compares
Javelin M19 at `0e56b488`, M20, and original Datalevin at
`fc56446e`, at 32,768, 100,000, and 1,000,000 readings. The 32,768-reading
matrix also covers three prepared forms and the existing indexed point
and negation controls. [M19 workload](late-materialization.md)

The frozen M19 native binary and its source and the canonical facts and
oracle files match their archived checksums. Both Javelin versions share
the same immutable typed columns. The point control uses a Javelin
in-memory row store. Original Datalevin uses ordinary indexed disk stores
seeded with the same facts, with query caching and background sampling
disabled. Both native builds use jank 0.1-alpha at `-O 3`.
The host is a Mac16,8 with an Apple M4 Pro, 24 GiB RAM, and macOS
27.0.1 (26A434). Datalevin uses GraalVM CE 25.0.2.

Each engine, case, mode, and trial starts a fresh process. Trial one
runs M19, M20, and Datalevin, and trial two reverses the order. Each
process records a first invocation and two warm invocations at the
smaller sizes, or four warm invocations at one million readings. This
gives eight warm measurements per engine and case at the largest scale.
Preparation is measured separately. Timings exclude process startup,
store setup, oracle loading, verification, and route diagnostics. The OS
filesystem cache stays in place.

Every invocation verifies all rows against the independent oracle,
including cardinality, distinctness, and exact order for the window.
A separate verified invocation records the executed Javelin operator
and checks scratch cleanup. Active footprint samples the process at query
boundaries and every 10 ms. It includes the runtime, resident storage and
results, and heap retained from setup, oracle loading, and earlier calls.
The separate allocation diagnostic records cumulative BDWGC allocation
and collection counts for Javelin. Its byte counts exclude allocations
from the native hash table and mapped storage.

## What M19 spent time on

Two one-second macOS samples began at the first warmed public query on the
million-reading fixture. The projection had 40 of 50 main-thread samples
inside `_jank_vec`, and 7 inside transient set insertion. The held-out chain
had 103 of 153 in vector construction and 32 inside set insertion. Almost
all sampled vector construction frames descended into BDWGC allocation
and sometimes collection. Explicit vector hashing was visible in one
held-out insertion sample. Most sampled set insertion frames instead
descended into set-node construction and copying. Standalone value
boxing was sparse in these two samples. The counts overlap with their
parent frames and do not establish a standalone cost per operation.

The profiler perturbed observed latency. The two profiled calls took 2.19
and 1.26 seconds, and their following unprofiled calls took 0.40 and
0.44 seconds. The samples guide attribution only.
[Profile counts](results/2026-12-18/m20/profile.csv)

A first M20 implementation used an owned vector leaf and dense distinct
entries with growing buckets. A separate million-reading projection
sample found 21 of 31 main-thread samples inside set insertion and one in
owned tuple creation.
That interval crossed two warm query calls. A paired diagnostic with four
warm calls per arm measured 477.4 → 353.0 ms for projection,
156.1 → 131.4 ms for filtered join, and 344.9 → 325.9 ms for the
held-out chain. These measurements preceded the final batch insertion
change and are separate from the scoring runs.
[Pre-tuning observations](results/2026-12-18/m20/pre-tune-diagnostic.csv)

We tested a batch loop in jank and a direct native transient-set loop.
The latter was selected for the final build. It avoided per-row
offset boxing and invocation overhead while retaining the ordinary
immutable result set. The owned string cache is local to one batch.
The Jank batch pilot had one candidate process per query. The native
pilot paired one frozen M19 process with one M20 process before the
batch test hook was added, with four warm observations each. Neither
pilot is pooled with scored data.
[Jank batch pilot](results/2026-12-18/m20/jank-batch-pilot.csv)
· [Native batch pilot](results/2026-12-18/m20/native-pilot.csv)

A post-score sample of the final million-reading projection caught 24
of 48 main-thread samples inside the public query. Of those 24, 18 were
under transient set insertion, 12 of them under BDWGC allocation. Three
were in owned tuple construction. The profiler also sampled verification
and other work outside the query. The profiled warm call took 1.04 s
and the next unprofiled call 0.31 s. The sample still points to set
construction as a large residual cost.
[Final and earlier profile counts](results/2026-12-18/m20/profile.csv)

## Latency and footprint

All **420 timed invocations** matched the oracle. Both Javelin versions
completed fused projection in all 36 eligible processes. The two controls
kept unique lookup and general evaluation. M20's warm medians at one
million readings improved **1.24–1.41×** across the three large-output
queries, short of the 2–4× target. The 100,000-reading projection improved
2.06×, and the million-reading projection's first call improved 2.28×.
Original Datalevin retained a large warm advantage on the largest
projection. M20 had faster warm medians on the million-reading duplicate
projection, filtered join, and ordered window.

Each three-value cell lists **M19 / M20 / original Datalevin**. First
medians use two calls per arm. Warm latency and warm peak footprint
medians use four calls at the smaller scales and eight at one million.

| Readings | Query and mode | Result rows | First (ms) | Warm (ms) | Warm M19/M20 | Warm peak (MiB) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 32,768 | Projection direct | 20,678 | 11.2 / 6.6 / 46.3 | 6.7 / 4.3 / 8.1 | 1.56× | 95.2 / 98.6 / 746.0 |
| 32,768 | Projection prepared | 20,678 | 6.8 / 5.1 / 42.2 | 8.5 / 4.5 / 7.8 | 1.87× | 98.4 / 97.7 / 755.7 |
| 32,768 | Duplicates direct | 19 | 3.6 / 2.7 / 79.1 | 2.4 / 2.0 / 16.3 | 1.19× | 51.9 / 39.8 / 759.2 |
| 32,768 | Filtered join direct | 4,773 | 4.7 / 4.0 / 81.2 | 4.5 / 3.1 / 14.4 | 1.44× | 50.3 / 47.1 / 766.8 |
| 32,768 | Filtered join prepared | 4,773 | 3.7 / 3.2 / 75.6 | 4.4 / 3.2 / 14.2 | 1.37× | 50.4 / 47.1 / 761.8 |
| 32,768 | Join window direct | 128 | 2.5 / 2.6 / 117.2 | 2.3 / 2.5 / 32.0 | 0.93× | 39.8 / 39.9 / 752.7 |
| 32,768 | Join window prepared | 128 | 2.4 / 2.6 / 111.2 | 2.3 / 2.5 / 34.1 | 0.89× | 39.9 / 40.0 / 760.9 |
| 32,768 | Held-out chain direct | 14,877 | 9.3 / 5.1 / 100.6 | 6.8 / 4.5 / 20.6 | 1.52× | 77.9 / 75.0 / 743.9 |
| 32,768 | Indexed point direct | 1 | 0.247 / 0.235 / 21.776 | 0.003 / 0.006 / 1.042 | 0.50× | 406.1 / 418.2 / 757.2 |
| 32,768 | Negation direct | 2,296 | 619.4 / 629.2 / 163.0 | 628.1 / 628.4 / 47.5 | 1.00× | 52.2 / 51.8 / 768.2 |
| 100,000 | Projection direct | 63,106 | 36.6 / 23.4 / 70.9 | 35.7 / 17.3 / 8.2 | 2.06× | 195.2 / 188.0 / 759.9 |
| 100,000 | Duplicates direct | 19 | 7.4 / 7.5 / 139.8 | 6.1 / 5.8 / 33.1 | 1.06× | 51.9 / 39.8 / 748.7 |
| 100,000 | Filtered join direct | 14,563 | 13.4 / 9.7 / 127.8 | 10.9 / 9.1 / 28.6 | 1.20× | 77.0 / 73.3 / 781.1 |
| 100,000 | Join window direct | 128 | 7.4 / 9.1 / 218.0 | 8.8 / 7.3 / 75.5 | 1.20× | 39.8 / 39.9 / 761.1 |
| 100,000 | Held-out chain direct | 45,400 | 34.5 / 19.3 / 171.0 | 32.3 / 22.0 / 49.8 | 1.47× | 160.7 / 155.0 / 779.5 |
| 1,000,000 | Projection direct | 631,067 | 576.4 / 252.8 / 158.4 | 431.0 / 304.9 / 44.2 | 1.41× | 1,568.4 / 1,258.5 / 946.5 |
| 1,000,000 | Duplicates direct | 19 | 65.2 / 65.1 / 644.2 | 54.6 / 57.0 / 265.2 | 0.96× | 51.9 / 40.0 / 782.2 |
| 1,000,000 | Filtered join direct | 145,632 | 149.8 / 114.0 / 297.1 | 160.3 / 125.6 / 133.3 | 1.28× | 418.8 / 383.9 / 790.4 |
| 1,000,000 | Join window direct | 128 | 66.9 / 65.1 / 684.4 | 63.7 / 66.0 / 408.7 | 0.97× | 40.0 / 40.0 / 1,020.2 |
| 1,000,000 | Held-out chain direct | 453,973 | 380.6 / 214.8 / 558.4 | 346.1 / 279.1 / 273.5 | 1.24× | 1,243.6 / 1,018.7 / 976.7 |

At 32,768 readings, public preparation medians in the same engine order
were 0.054 / 0.197 / 4.032 ms for projection, 0.059 / 0.064 / 4.374 ms
for filtered join, and 0.067 / 0.063 / 5.012 ms for the window.

The million-reading projection emitted 631,067 rows. M19 warm times
spanned **331.2–1,737.1 ms** and M20 **259.3–379.2 ms**. M19's first warm
call was the slowest in both processes, at 1.53 and 1.74 s. Its other warm
calls took 331–457 ms. The historical M19 report used two warm calls per
process, so the slow first warm call had more weight in its median. This
comparison remeasures both builds with the same four-warm protocol.
The samples describe observed variation and do not estimate tail
percentiles.

The 19-row duplicate projection lost its roughly 12 MiB footprint
penalty at all three scales. M20 still reserves a budget-limited native
slab. It initializes and rehashes only active buckets, and appends
distinct entries densely. The 19 distinct values fit the initial
32 buckets without growing. The million-reading projection and chain
still use more active footprint than Datalevin. The 32,768-reading indexed
control operates in a few microseconds, with coarse boundary-only
footprint sampling. The unsupported negation control stayed near 628 ms.

[Per-invocation latency and footprint](results/2026-12-18/m20/latency.csv)
· [Build identities](results/2026-12-18/m20/builds.csv)
· [Input checksums](results/2026-12-18/m20/corpus.SHA256SUMS)
· [Reused store checksums](results/2026-12-18/m20/stores.SHA256SUMS)
· [Driver checksums](results/2026-12-18/m20/drivers.SHA256SUMS)

## Managed allocation

A separate diagnostic ran one verified native process per engine, case,
and scale, with two warm invocations at the smaller sizes and four at one
million. All **110 invocations** matched the oracle. The table lists warm
medians as **M19 / M20**. At one million readings, managed allocation fell
46.7% for projection, 44.0% for filtered join, and 50.1% for the held-out
chain. The 50% goal was reached on the chain at that scale.

| Readings | Query | Allocated MB (decimal) | Collections |
| ---: | --- | ---: | ---: |
| 32,768 | Projection | 12.35 / 6.76 | 0.5 / 0.0 |
| 32,768 | Duplicates | 0.81 / 0.84 | 0.0 / 0.0 |
| 32,768 | Filtered join | 3.61 / 2.27 | 0.5 / 0.0 |
| 32,768 | Join window | 1.01 / 1.02 | 0.0 / 0.0 |
| 32,768 | Held-out chain | 9.91 / 5.19 | 0.0 / 0.0 |
| 100,000 | Projection | 39.01 / 21.89 | 0.5 / 0.5 |
| 100,000 | Duplicates | 1.22 / 1.26 | 0.0 / 0.0 |
| 100,000 | Filtered join | 9.77 / 5.60 | 0.5 / 0.0 |
| 100,000 | Join window | 1.42 / 1.43 | 0.0 / 0.0 |
| 100,000 | Held-out chain | 31.02 / 16.53 | 0.5 / 0.5 |
| 1,000,000 | Projection | 367.09 / 195.50 | 1.0 / 0.5 |
| 1,000,000 | Duplicates | 6.99 / 7.03 | 0.0 / 0.0 |
| 1,000,000 | Filtered join | 95.68 / 53.62 | 1.0 / 1.0 |
| 1,000,000 | Join window | 7.28 / 7.28 | 0.0 / 0.0 |
| 1,000,000 | Held-out chain | 289.60 / 144.40 | 0.5 / 1.0 |

[Per-invocation managed allocation and collections](results/2026-12-18/m20/allocation.csv)

## Small-result repeat

The primary matrix showed slight regressions for some small-result
queries. A separate check used 20 warm calls per process and two
opposite-order processes per engine and case. All **336 invocations**
matched the oracle. The warm median and observed range are in milliseconds.

| Readings | Query and mode | M19 median (range) | M20 median (range) | Latency change |
| ---: | --- | ---: | ---: | ---: |
| 32,768 | Join window direct | 2.414 (2.213–4.251) | 2.401 (2.290–3.774) | −0.5% |
| 32,768 | Join window prepared | 2.348 (2.186–3.747) | 2.398 (2.216–4.141) | +2.1% |
| 1,000,000 | Duplicates direct | 53.653 (52.725–55.607) | 55.903 (53.927–58.085) | +4.2% |
| 1,000,000 | Join window direct | 62.700 (60.844–65.155) | 64.417 (62.418–67.512) | +2.7% |

The initial 32,768-reading direct window slowdown did not repeat. The
prepared window and the two million-reading cases were slower in both
trial orders, by less than 2.3 ms at the medians. The ranges overlap.
The repeat does not isolate which small-result implementation detail
accounts for these differences. The primary matrix stays separate.
[Small-result measurements](results/2026-12-18/m20/small-result-repeat.csv)

## Generated verification

All 100 all-disk differential seeds from 5000 through 5099 passed.
Ninety-four seeds completed at least one fused query. The retained seed
5008 case from M19 also passed a separate replay. Execution checks
observed native batch insertion, the text-enabled batch for a repeated
label, and the ordinary reader for 33 output slots. A deliberately
incorrect fused text plan exited with a field-level diff.

All four shards of the registered regression runner passed. This covered
100 direct jank regression files, the AOT signed-bounds check, 96 abrupt
exits, remote queries, and all 113 bundled JOB queries including overlay
checks.

## Reproduce

Use a fresh scratch directory from the repository root. Have jank, DLMDB,
Clojure CLI, and a JDK available.

```sh
root="$PWD"
work="$root/target/jank/relations-m20"
mkdir -p "$work/m19" "$work/m20" "$work/datalevin"
git archive 0e56b488 src | tar -xf - -C "$work/m19"
git archive 400a4aea src | tar -xf - -C "$work/m20"
git archive fc56446e29e0384e4ce5e373c29b6c524c263255 | tar -xf - -C "$work/datalevin"
(cd "$work/datalevin" && clojure -T:build compile-java)

for scale in 32768 100000 1000000; do
  data="$work/data-$scale"
  python3 -B benchmarks/relations/prepare.py "$data" --rows "$scale"
  script/jank-import "$data/facts.bin" "$data/schema.tsv" "$data/columns"
  (cd "$work/datalevin" &&
    clojure -M:dev "$root/benchmarks/relations/datalevin.clj" load "$data" "$data/datalevin")
done
(cd "$work" &&
  shasum -a 256 -c "$root/benchmarks/relations/results/2026-12-18/m20/corpus.SHA256SUMS")

script/build-jank-benchmark relations "$work/m19/src" "$work/m19-bin"
script/build-jank-benchmark relations "$work/m20/src" "$work/m20-bin"

run_relation_comparison() {
  input_size=$1 output=$2
  shift 2
  python3 -B benchmarks/relations/run.py \
    --baseline "$work/m19-bin/query-bench" --candidate "$work/m20-bin/query-bench" \
    --baseline-label m19 --candidate-label m20 --datalevin "$work/datalevin" \
    --scale "$input_size" --data "$work/data-$input_size" --output "$work/$output-$input_size" "$@"
}

run_relation_comparison 32768 score
for scale in 100000 1000000; do
  warm=2
  if [ "$scale" -eq 1000000 ]; then warm=4; fi
  run_relation_comparison "$scale" score --modes direct --iterations "$warm" \
    --cases projection duplicates filtered-join join-window heldout-chain
done

for scale in 32768 100000 1000000; do
  warm=2
  if [ "$scale" -eq 1000000 ]; then warm=4; fi
  run_relation_comparison "$scale" allocation --allocation --trials 1 --modes direct --iterations "$warm" \
    --cases projection duplicates filtered-join join-window heldout-chain
done
```

The longer small-result run is separate from both comparisons.

```sh
run_relation_comparison 32768 repeat --cases join-window --arms m19 m20 --iterations 20
run_relation_comparison 1000000 repeat --cases duplicates join-window \
  --modes direct --arms m19 m20 --iterations 20
```

Use separate processes to sample warmed queries on macOS.

```sh
python3 -B benchmarks/relations/profile.py "$work/m19-bin/query-bench" \
  "$work/data-1000000" projection "$work/m19-projection.txt" 1
python3 -B benchmarks/relations/profile.py "$work/m19-bin/query-bench" \
  "$work/data-1000000" heldout-chain "$work/m19-heldout-chain.txt" 1
python3 -B benchmarks/relations/profile.py "$work/m20-bin/query-bench" \
  "$work/data-1000000" projection "$work/m20-projection.txt" 1
```

Run the all-disk differential check in its own scratch directory.

```sh
scratch=$(mktemp -d "$PWD/target/jank/m20-properties.XXXXXX")
script/jank -O 3 run test/jank/compiler_properties.jank -- \
  "$scratch" all-disk 5000 100 "$scratch/failure.edn"
```
