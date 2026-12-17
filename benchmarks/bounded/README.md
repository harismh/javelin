# Bounded Datalog execution

The [spill execution follow-up](optimization.md) contains the current
benchmark results. This page preserves the pre-optimization M16 runs.

Javelin can automatically select a block-hash join and external ordering for
eligible Datalog queries. Queries use the ordinary `d/q` entry point. This
benchmark measures the cost of using private scratch files, tests selection
with the default planner settings, and checks the ordered answer against an
independent oracle on every pass.

## Workloads

All engines receive the same in-memory collections of datoms and Datalog
forms. Setup and the result oracle are outside the timed interval. The
ordered relation sorts integer scores descending and uses the unique entity
ID as its final tie-breaker. The join uses two data sources and a shared
integer key. Its skewed key occurs 180 times on both sides, producing 32,400
of the 33,244 returned pairs.

| Workload | Input | Result |
| --- | --- | ---: |
| Small | 1,024 rank datoms | 1,024 |
| Top-k | 30,000 rank datoms, offset 17 and limit 32 | 32 |
| Sort | 30,000 rank datoms | 30,000 |
| Skew | 1,024 datoms per side | 33,244 |
| Automatic | 100,000 rank datoms | 100,000 |

M15 is Javelin at `7ff5fc25`. The candidate uses the same jank 0.1-alpha
and DLMDB with `-O 3`. The original Datalevin comparison uses `fc56446e`
with GraalVM OpenJDK 25.0.2 and the original public `q`. The JVM adapter
realizes the result as a vector within the measured interval. These
in-memory input workloads exercise Datalog rather than named indexes or
column kernels. Run on a Mac16,8, Apple M4 Pro, 24 GB, macOS 27.0.1.

Each trial starts a new process for each arm, warms up with one full query
and measures two subsequent queries. The order is M15, M16, forced M16
where applicable, then Datalevin, and reversed for the second trial.
Forced M16 binds an internal 64 KiB stage estimate and merge fan-in of four.
The archived M16 build used a 16 MiB stage estimate and fan-in of eight.
Its sorter targeted 1 MiB per initial run within that budget, with room
for larger individual records within the merge admission limit. The harness samples
physical footprint approximately every 10 ms during each query, including
the process, resident inputs and materialized output. The opt-in observer
used for the measurements records stage statistics and emits a CSV marker.

Only eligible intermediate stages are bounded. Resident input collections,
the public result, runtime allocation and filesystem caching have separate
costs. When a shape or row cannot use the spill codec, the ordinary plan
continues to handle it. Default query selection uses an estimated row
count and can choose this path even when the final answer is small.

## Results

Times and peak sampled process footprint are medians of four measured
passes per arm. All 102 passes, including warm-ups, verified exact ordered
output and empty scratch on completion.

| Workload | M15 ms / MiB | M16 default ms / MiB | M16 forced ms / MiB | Original Datalevin ms / MiB |
| --- | ---: | ---: | ---: | ---: |
| Small | 6.7 / 51.0 | 7.0 / 51.0 | — | 4.1 / 764.4 |
| Top-k | 190.1 / 86.1 | 191.3 / 86.2 | — | 24.6 / 789.9 |
| Sort | 409.6 / 137.6 | 430.2 / 137.8 | 1,264.2 / 94.9 | 31.5 / 783.0 |
| Skew | 893.9 / 156.7 | 832.7 / 67.1 | 1,121.6 / 67.7 | 23.8 / 796.9 |
| Automatic | 1,565.2 / 375.9 | 5,791.8 / 216.4 | — | 94.5 / 746.4 |

The archived default M16 opened spill files for Skew and Automatic. Small, Top-k and
the 30,000-row Sort used the existing in-memory paths. On Skew, automatic
selection reduced measured footprint by 57% and elapsed time by 7%
against M15. With 11 join blocks at the forced budget, the same query took
1.12 s. The 100,000-row automatic sort cut footprint by 42% while taking
3.7× as long as M15. Forcing the 30,000-row sort cut footprint by 31%
relative to M16 default and took 2.9× as long. Original Datalevin had
the shortest query times and the largest process footprint in this
in-memory workload.

| Spill workload | Hash blocks / right replays | Sort and distinct runs | Intermediate merge outputs | Cumulative spill written | Largest estimated stage buffer |
| --- | ---: | ---: | ---: | ---: | ---: |
| Sort, forced | 0 / 0 | 925 | 230 | 18.66 MB | 63.9 KiB |
| Skew, default | 1 / 1 | 55 | 6 | 9.70 MB | 1.00 MiB |
| Skew, forced | 11 / 11 | 1,023 | 255 | 23.29 MB | 64.0 KiB |
| Automatic, default | 0 / 0 | 165 | 20 | 35.28 MB | 1.00 MiB |

Cumulative bytes include all run and join spool writes, including files
subsequently removed. Run totals include intermediate merge outputs.
The maximum concurrently open input run count was four in the forced
arms and eight in the automatic arms. The [raw runs](results/2026-12-17/runs.csv)
include warm-up, elapsed time and sample counts. The
[stage trace](results/2026-12-17/stages.csv) includes merge estimates
and per-stage work.

## Codec diagnostics

The [cold diagnostic passes](results/2026-12-17/diagnostic.csv) used
separate AOT processes before the scoring runs. At 30,000 ordered rows and
a forced 64 KiB estimate, length-prefixed binary spill records reduced
elapsed time from 6.33 s to 1.41 s. Both variants produced 571 distinct
runs and 354 order runs with identical output. The binary variant wrote
18.66 MB across all passes, compared with 15.96 MB for EDN records.
The same change at 100,000 rows with the original 16 MiB run target
reduced elapsed time from 19.98 s to 17.16 s. M15 took 2.02 s for the
same query. The archived scored build used binary framing and a 1 MiB
run target. Its two cold passes took 5.71 s and 5.86 s.

## Run the current benchmark

These commands build and run the current tree. The optimized run target,
stage counts and spill bytes differ from the archived results above. See
the [current reproduction notes](optimization.md#reproduce) for the optional
frozen comparison.

From the repository root with jank, the DLMDB build, Clojure CLI and a JDK:

```sh
work="$PWD/target/jank/bounded-repro"
mkdir -p "$work/m15-src" "$work/datalevin"
git archive 7ff5fc25 src | tar -xf - -C "$work/m15-src"
git archive fc56446e29e0384e4ce5e373c29b6c524c263255 | tar -xf - -C "$work/datalevin"

script/build-jank-benchmark bounded "$work/m15-src/src" "$work/m15"
script/build-jank-benchmark bounded "$PWD/src" "$work/m16"
python3 -B benchmarks/bounded/run.py \
  --baseline "$work/m15/bounded-bench" --candidate "$work/m16/bounded-bench" \
  --datalevin "$work/datalevin" --output "$work/results"
```

The synchronous internal reduction below runs the current bounded operator
with the same ordered input and a constant-size verification state and checks
every emitted row. The archived 1,500-row run wrote 503,068 bytes across
28 distinct runs and 18 order runs, including intermediates, and cleared
its scratch directory. The current operator may use a different run layout.

```sh
mkdir -p "$work/scratch"
JANK_MODULE_PATH="$PWD/benchmarks/bounded" \
  script/jank -O 3 run benchmarks/bounded/reduce_demo.jank -- 1500 "$work/scratch"
```
