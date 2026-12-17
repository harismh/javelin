# M21 bulk projection experiment

The baseline is Javelin M20 at `400a4aea`. Its source and previously
scored binary match the archived identities. The queries and input sizes
reuse the M20 relation study. [M20 results](result-materialization.md)

## Where M20 spent time

A private instrumentation build of M20 split each 4,096-row batch into
owning the tuples and inserting them into the standard transient set.
It measured wall time, BDWGC allocation, and collection counts before
and after each phase. Insertion includes tuple hashing, equality, and
set-node allocation. The two-phase diagnostic retains one extra batch
of owned references, which changes locality and GC timing. It verifies
the complete public result but its timings are diagnostic only.

All 15 invocations matched the independent oracle. Each case has one
first invocation and four warm invocations. The table reports warm
medians. Bytes are decimal MB.

| Million-reading query | Tuple time (ms) | Insert time (ms) | Tuple MB | Insert MB | Whole query MB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Projection | 20.8 | 173.2 | 90.94 | 97.77 | 195.50 |
| Filtered join | 7.2 | 40.7 | 27.82 | 23.77 | 53.62 |
| Held-out chain | 66.5 | 130.8 | 72.67 | 66.60 | 144.40 |

Projection is a useful target. Insertion accounted for about half of
its managed allocation and was the largest measured timed phase. To
cut whole-query projection allocation by 30%, a replacement needs to
avoid roughly 59 MB of allocation after including its own staging.
Collection pauses enter the phase where the runtime triggers them.
[Phase counters](results/2026-12-18/m21/m20-phases.csv)

## Pilot selection

The first matched 1,000,000-reading pilot used four warm calls per engine.
M21 completed bulk construction on all three unique streams. Projection
improved from 292.7 to 97.1 ms, filtered join from 129.9 to 88.2 ms, and
the held-out chain from 279.8 to 148.5 ms. A separate 512-reading repeat
returned 323 rows and stayed on the ordinary stream path. Its medians
were 0.1535 and 0.1555 ms. [First paired pilot](results/2026-12-18/m21/first-pilot.csv)
· [Tiny pilot](results/2026-12-18/m21/tiny-pilot.csv)

The initial cutoff staged a full first batch and waited for 8,192 total
rows before building a bulk set. The partial drain was roughly even with
M20 on the 4,773-row filtered join at 32,768 readings, at 3.1495 and
3.1635 ms respectively. [Partial-drain pilot](results/2026-12-18/m21/partial-drain-pilot.csv)

On the same filtered join, a separate two-trial cutoff check found that
allowing bulk construction for streams with at least 4,096 rows reduced the
median from **3.1205 to 2.7895 ms**, about **10.6%**. Each cutoff had
40 warm observations. The 8,192 cutoff drained to the ordinary transient
and the 4,096 cutoff completed bulk construction. The improvement repeated
in both engine orders. All answers and both routes were verified.
[Cutoff observations](results/2026-12-18/m21/cutoff-pilot.csv)

The strict benchmark route check covers the listed fixtures through
1,000,000 input readings and the separate 512-reading control. These
streams fit the default heap staging limit of 1,044,480 output rows.
Streams beyond the limit can drain their staged rows into the ordinary
transient set and continue. The public API does not require a route.

## Matched latency and footprint

The comparison used a Mac16,8 with Apple M4 Pro, 24 GiB RAM, and macOS
27.0.1 (26A434). The Javelin builds used jank 0.1-alpha and `-O 3`.
We rebuilt the verified M20 source with the same post-timing route observer
as M21. Original Datalevin at `fc56446e` used GraalVM CE 25.0.2.
The native queries used identical imported columns, except the indexed
point control used a Javelin row store. Datalevin used its ordinary
indexed disk store with query caching and background sampling disabled.

Each engine, case, mode, and trial ran in a fresh process. The two trials
used opposite engine order. Each process timed its first invocation,
then two warm invocations at 32,768 and 100,000 readings, or four at
1,000,000. Timing excludes store setup, verification, startup, and the
route check. Preparation is timed separately. The filesystem cache
remains in place. Footprint is active process memory sampled at
invocation boundaries and every 10 ms. It includes the runtime, storage,
results, and any retained heap from setup or earlier work.

All **420 invocations** matched the independent oracle. M21 completed bulk
construction in all **22 main unique-stream processes**. The other 14
compiled M21 processes completed their ordinary fused operators. Both
engines retained the indexed and unsupported control paths.

At one million readings, M21 projection improved **310.4 to 101.0 ms**
warm, **3.07×**, passing the **203 ms** target. Filtered join improved
**1.44×** and the held-out chain **1.90×**. For the largest projection,
the warm ranges were **267.8–406.3 ms** on M20 and **100.1–184.7 ms**
on M21. Original Datalevin remained faster on that warm projection. M21
had lower warm medians on the other four million-reading cases.

Each three-value cell lists **M20 / M21 / original Datalevin**. First
medians use two calls per arm. Warm and warm peak footprint medians use
four calls at the smaller scales and eight at one million.

| Readings | Query and mode | Result rows | First (ms) | Warm (ms) | Warm M20/M21 | Warm peak (MiB) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 32,768 | Projection direct | 20,678 | 5.4 / 4.0 / 45.2 | 4.3 / 3.4 / 6.7 | 1.25× | 96.2 / 91.0 / 742.6 |
| 32,768 | Projection prepared | 20,678 | 4.6 / 6.7 / 39.9 | 4.1 / 3.3 / 7.2 | 1.26× | 95.2 / 87.1 / 770.1 |
| 32,768 | Duplicates direct | 19 | 2.6 / 2.3 / 79.3 | 2.0 / 2.0 / 17.9 | 1.02× | 39.8 / 39.9 / 749.0 |
| 32,768 | Filtered join direct | 4,773 | 3.9 / 3.1 / 78.0 | 3.0 / 3.0 / 14.6 | 1.00× | 48.9 / 46.6 / 750.7 |
| 32,768 | Filtered join prepared | 4,773 | 3.2 / 3.1 / 76.7 | 3.1 / 2.9 / 16.8 | 1.09× | 48.9 / 47.5 / 744.4 |
| 32,768 | Join window direct | 128 | 2.6 / 2.6 / 113.7 | 2.4 / 2.4 / 35.0 | 0.99× | 39.8 / 39.8 / 760.7 |
| 32,768 | Join window prepared | 128 | 2.5 / 2.5 / 111.4 | 2.4 / 2.4 / 36.6 | 0.96× | 39.8 / 39.9 / 749.0 |
| 32,768 | Held-out chain direct | 14,877 | 5.2 / 3.9 / 100.9 | 4.5 / 3.7 / 22.5 | 1.22× | 73.5 / 74.6 / 761.2 |
| 32,768 | Indexed point direct | 1 | 0.066 / 0.065 / 21.236 | 0.003 / 0.003 / 0.855 | 0.83× | 407.9 / 406.0 / 715.9 |
| 32,768 | Negation direct | 2,296 | 634.2 / 635.8 / 143.0 | 639.6 / 641.9 / 47.8 | 1.00× | 52.2 / 52.1 / 761.5 |
| 100,000 | Projection direct | 63,106 | 23.3 / 13.7 / 66.9 | 19.6 / 11.2 / 10.3 | 1.74× | 192.0 / 182.8 / 755.3 |
| 100,000 | Duplicates direct | 19 | 7.5 / 5.6 / 131.6 | 5.7 / 5.7 / 32.1 | 1.00× | 39.9 / 39.9 / 769.3 |
| 100,000 | Filtered join direct | 14,563 | 10.1 / 8.8 / 110.6 | 8.9 / 8.3 / 24.1 | 1.07× | 73.3 / 74.2 / 742.6 |
| 100,000 | Join window direct | 128 | 6.7 / 6.7 / 173.2 | 6.7 / 6.3 / 61.0 | 1.06× | 39.9 / 39.9 / 772.8 |
| 100,000 | Held-out chain direct | 45,400 | 15.4 / 11.3 / 160.3 | 17.6 / 13.9 / 46.3 | 1.27× | 154.9 / 154.9 / 757.1 |
| 1,000,000 | Projection direct | 631,067 | 268.4 / 110.3 / 186.9 | 310.4 / 101.0 / 39.6 | 3.07× | 1,261.0 / 1,228.1 / 864.6 |
| 1,000,000 | Duplicates direct | 19 | 65.1 / 67.5 / 702.2 | 55.2 / 55.9 / 256.2 | 0.99× | 40.0 / 40.0 / 757.0 |
| 1,000,000 | Filtered join direct | 145,632 | 129.3 / 93.6 / 336.7 | 128.4 / 88.9 / 143.9 | 1.44× | 381.8 / 376.0 / 730.7 |
| 1,000,000 | Join window direct | 128 | 63.2 / 63.5 / 701.1 | 64.1 / 66.1 / 408.2 | 0.97× | 40.0 / 40.0 / 1,013.3 |
| 1,000,000 | Held-out chain direct | 453,973 | 243.5 / 110.1 / 738.9 | 296.9 / 156.3 / 286.6 | 1.90× | 1,018.9 / 1,010.9 / 1,020.9 |

At 32,768 readings, preparation medians in the same engine order were
0.066 / 0.056 / 3.576 ms for projection, 0.064 / 0.084 / 3.965 ms for
filtered join, and 0.060 / 0.063 / 4.769 ms for the ordered window.

The largest projection's median sampled footprint fell from 1,261.0
to 1,228.1 MiB. The allocation reduction is much larger than the
footprint reduction. Bulk construction keeps staging references
alongside the same owned output and runtime heap. A few smaller
cases show slight footprint increases as well. The indexed point
control runs in a few microseconds, with coarse boundary-only samples.

[Latency and footprint](results/2026-12-18/m21/latency.csv)
· [Build identities](results/2026-12-18/m21/builds.csv)
· [Corpus checksums](results/2026-12-18/m21/corpus.SHA256SUMS)
· [Reused store checksums](results/2026-12-18/m21/stores.SHA256SUMS)
· [Driver checksums](results/2026-12-18/m21/drivers.SHA256SUMS)

## Managed allocation

A separate native-only pass verified all **110 invocations**. It ran one
process per engine, case, and scale, with two warm calls at the smaller
sizes and four at one million. The table lists warm medians as
**M20 / M21**. At one million readings, projection fell from **195.50 to
122.74 MB**, a **37.22% reduction** that includes the managed staging
allocations. Filtered join fell **33.12%**, and the held-out chain fell
**34.08%**. BDWGC counts allocated bytes and collections in the process
during the call. It excludes untracked native allocations, mapped
storage, and stack space.

| Readings | Query | Allocated MB (decimal) | Collections |
| ---: | --- | ---: | ---: |
| 32,768 | Projection | 6.76 / 4.45 | 0.0 / 0.0 |
| 32,768 | Duplicates | 0.84 / 0.84 | 0.0 / 0.0 |
| 32,768 | Filtered join | 2.27 / 1.81 | 0.0 / 0.0 |
| 32,768 | Join window | 1.01 / 1.01 | 0.0 / 0.0 |
| 32,768 | Held-out chain | 5.19 / 3.63 | 0.5 / 0.0 |
| 100,000 | Projection | 21.89 / 12.93 | 0.5 / 0.0 |
| 100,000 | Duplicates | 1.26 / 1.26 | 0.0 / 0.0 |
| 100,000 | Filtered join | 5.60 / 4.10 | 0.0 / 0.0 |
| 100,000 | Join window | 1.43 / 1.43 | 0.0 / 0.0 |
| 100,000 | Held-out chain | 16.54 / 10.29 | 0.5 / 0.5 |
| 1,000,000 | Projection | 195.50 / 122.74 | 0.5 / 0.0 |
| 1,000,000 | Duplicates | 7.04 / 7.03 | 0.0 / 0.0 |
| 1,000,000 | Filtered join | 53.63 / 35.87 | 1.0 / 0.5 |
| 1,000,000 | Join window | 7.29 / 7.29 | 0.0 / 0.0 |
| 1,000,000 | Held-out chain | 144.40 / 95.20 | 1.0 / 0.5 |

[Allocation and collection counts](results/2026-12-18/m21/allocation.csv)

## Prepared-route and small-result checks

Seven supplemental M21 prepared processes covered the remaining unique
query and scale pairs beyond the matched matrix. All **14 invocations**
matched the oracle, and every process completed bulk construction. Along
with the main score, this covers direct and prepared execution for
projection, filtered join, and the held-out chain at all three scales.
[Prepared route checks](results/2026-12-18/m21/additional-prepared-checks.csv)

The 512-reading fixture measured the same projection query with 323
results, below one full batch. The small-result follow-up repeated cases
whose primary medians moved by more than 2%. Each comparison used two
opposite-order processes per engine and 20 warm calls per process. All
**252 invocations** matched the oracle. The medians and observed ranges
are in milliseconds.

| Readings | Query and mode | M20 median (range) | M21 median (range) | Latency change |
| ---: | --- | ---: | ---: | ---: |
| 512 | Projection direct | 0.1565 (0.136–1.498) | 0.1615 (0.134–1.705) | +3.2% |
| 32,768 | Join window prepared | 2.3440 (2.216–4.281) | 2.4605 (2.260–3.999) | +5.0% |
| 1,000,000 | Join window direct | 63.7295 (61.149–65.894) | 63.9625 (62.046–72.736) | +0.4% |

The tiny projection stayed on the original stream builder and moved by
5 μs at the pooled median. Its per-trial changes had opposite signs.
The 1,000,000-reading window varied by trial. Warm medians were
63.65 → 63.18 ms when M20 ran first and 63.79 → 70.83 ms when M21
ran first. The 32,768-reading prepared window's **5.0% regression**
repeated in both trial orders, about 0.12 ms at the pooled median.
It retained the same top-k route. This repeat does not identify the
cause. The 1,000,000-reading
duplicate query changed by only 1.3% in the primary matrix and was
outside the follow-up criterion.

[Tiny stream](results/2026-12-18/m21/tiny-stream.csv)
· [Window repeats](results/2026-12-18/m21/small-result-repeat.csv)

A final stability check ran the 32,768-reading prepared window in four
alternating pairs of fresh processes with 50 warm invocations each.
Across 200 warm calls per engine, the medians were **2.4005 ms** for M20
and **2.4050 ms** for M21, a **0.19%** difference. The per-trial medians
were 2.3320 → 2.4560, 2.4310 → 2.3895, 2.4170 → 2.3785, and
2.4125 → 2.3870 ms. The ranges overlapped (2.211–3.818 and 2.176–4.128
ms). All 408 results matched the oracle. The post-run probes observed
the existing fused window route in each process.
The earlier slowdown did not persist in the longer check.
[Prepared-window stability](results/2026-12-18/m21/prepared-window-stability.csv)

## Compiler verification

The public golden fixture observed bulk completion in direct and prepared
execution for a typed query containing two unequal tuples with the same
runtime hash. The same fixture used the transient drain at a smaller
budget and preserved exact set membership. A deliberately wrong plan
failed with the expected field-level mismatch.

All 100 all-disk seeds from 5000 through 5099 passed. A separate replay of
seed 5008 passed. The added generated string join emits 5,176 independently
expected tuples and completed bulk construction in direct and prepared
execution. Existing small-seed shrinking and replay remain available.

All four registered regression shards passed. This included 100 direct
jank regression files, the AOT signed-bounds check, 96 abrupt exits,
remote queries, and all 113 bundled JOB queries including overlay checks.

## Reproduce the M20 phase diagnostic

Run from the repository root after preparing the million-reading fixture
and DLMDB as described in the M20 report. The patch applies only to a
disposable copy.

```sh
root="$PWD"
work="$root/target/jank/relations-m21"
fixture="$root/target/jank/relations-m20/data-1000000"
mkdir -p "$work/phases" "$work/out"
git archive 400a4aea src benchmarks/relations | tar -xf - -C "$work/phases"
(cd "$work/phases" && patch -p1 < "$root/benchmarks/relations/m20-set-phases.patch")

jank -O 3 --module-path "$work/phases/src:$work/phases/benchmarks/relations" \
  --build-dir "$work/phases/build" --target-dir "$work/phases/bin" \
  -I "$root/target/jank/dlmdb/libraries/liblmdb" -L "$root/target/jank" -l dlmdb -l z \
  --name query-bench compile query-bench

for study_case in projection filtered-join heldout-chain; do
  mkdir "$work/out/$study_case"
  "$work/phases/bin/query-bench" "$fixture" "$root/benchmarks/relations/workload.edn" \
    "$study_case" direct 4 "$work/out/$study_case" allocation > "$work/$study_case.phases.log"
done
```

## Reproduce the matched comparison

Use the three datasets and original Datalevin checkout prepared by the
M20 reproduction steps. Start a fresh output directory and build both
native binaries with the same current benchmark driver. [M20 setup](result-materialization.md#reproduce)

```sh
root="$PWD"
fixtures="$root/target/jank/relations-m20"
work="$root/target/jank/relations-m21-score"
mkdir -p "$work/m20" "$work/m21"
git archive 400a4aea src | tar -xf - -C "$work/m20"
git archive 57231f49 src | tar -xf - -C "$work/m21"
script/build-jank-benchmark relations "$work/m20/src" "$work/m20-bin"
script/build-jank-benchmark relations "$work/m21/src" "$work/m21-bin"

run_relation_comparison() {
  input_size=$1 label=$2 data_dir=$3
  shift 3
  python3 -B benchmarks/relations/run.py \
    --baseline "$work/m20-bin/query-bench" --candidate "$work/m21-bin/query-bench" \
    --baseline-label m20 --candidate-label m21 --datalevin "$fixtures/datalevin" \
    --scale "$input_size" --data "$data_dir" --output "$work/$label-$input_size" "$@"
}
run_relation_comparison 32768 score "$fixtures/data-32768"
for scale in 100000 1000000; do
  warm=2
  if [ "$scale" -eq 1000000 ]; then warm=4; fi
  run_relation_comparison "$scale" score "$fixtures/data-$scale" --modes direct --iterations "$warm" \
    --cases projection duplicates filtered-join join-window heldout-chain
done
for scale in 32768 100000 1000000; do
  warm=2
  if [ "$scale" -eq 1000000 ]; then warm=4; fi
  run_relation_comparison "$scale" allocation "$fixtures/data-$scale" --allocation \
    --trials 1 --modes direct --iterations "$warm" \
    --cases projection duplicates filtered-join join-window heldout-chain
done

python3 -B benchmarks/relations/prepare.py "$work/data-512" --rows 512
(cd "$work" &&
  shasum -a 256 -c "$root/benchmarks/relations/results/2026-12-18/m21/tiny-corpus.SHA256SUMS")
script/jank-import "$work/data-512/facts.bin" "$work/data-512/schema.tsv" "$work/data-512/columns"
run_relation_comparison 512 tiny "$work/data-512" --cases projection \
  --modes direct --arms m20 m21 --iterations 20

run_relation_comparison 32768 repeat "$fixtures/data-32768" --cases join-window \
  --modes prepared --arms m20 m21 --iterations 20
run_relation_comparison 1000000 repeat "$fixtures/data-1000000" --cases join-window \
  --modes direct --arms m20 m21 --iterations 20
run_relation_comparison 32768 stability "$fixtures/data-32768" --cases join-window \
  --modes prepared --arms m20 m21 --trials 4 --iterations 50

run_relation_comparison 32768 prepared-check "$fixtures/data-32768" --cases heldout-chain \
  --modes prepared --all-prepared --arms m21 --trials 1 --iterations 1
for scale in 100000 1000000; do
  run_relation_comparison "$scale" prepared-check "$fixtures/data-$scale" \
    --cases projection filtered-join heldout-chain --modes prepared --all-prepared \
    --arms m21 --trials 1 --iterations 1
done
```

Run the all-disk differential checks separately from timing.

```sh
scratch=$(mktemp -d "$PWD/target/jank/m21-properties.XXXXXX")
script/jank -O 3 run test/jank/compiler_properties.jank -- \
  "$scratch" all-disk 5000 100 "$scratch/failure.edn"
```
