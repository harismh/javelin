# M16 spill execution follow-up

The original [M16 benchmark](README.md) established the cost of bounded
execution before this optimization. The follow-up keeps ordinary `d/q`
and combines full-column ordering and distinct into one run pipeline for
eligible scalar rows. Short integer and string records use compact binary
frames, and the merge updates only the winner's path in a private
tournament tree. Ordered fixed-width integer rows use a direct slot
comparator. Generic comparisons and encoding remain available for other
eligible values.

The initial sorted-run target is 256 KiB. The 16 MiB default admission
estimate and eight-reader merge fan-in are unchanged. Shorter runs can
write more bytes in intermediate merges, trading file work for a smaller
allocation working set.

## Method

Matched AOT jank 0.1-alpha `-O 3` builds on Apple M4 Pro (Mac16,8, 24 GB,
macOS 27.0.1) compare M15 at `7ff5fc25`, the frozen pre-optimization
M16, and the optimized tree. Original Datalevin is `fc56446e` with
GraalVM OpenJDK 25.0.2. All engines receive the same in-memory datoms
and forms. Inputs and verification are outside the timed interval. The
JVM arm realizes the ordered result vector inside it.

Two trials used fresh processes, each with one warm-up and one measured
query, with arms in reverse order in trial two. In trial one the order was
M15, frozen M16, optimized M16, frozen forced and optimized forced on the
applicable cases, then original Datalevin. Forced arms bound an internal
64 KiB budget with fan-in four. The driver independently checks every row
and verifies that scratch is empty on exit. The duplicate workload repeats
each of 12,500 distinct rank/entity pairs eight times. Strict ordering,
membership and cardinality verify that each pair appears once. The skewed
join's 33,244 rows include 32,400 distinct pairs for its hot key.

The reported peak is process physical footprint sampled during the query,
including resident inputs and materialized results. Spill bytes are
cumulative writes including intermediate output subsequently removed.
Stage memory columns are estimates for the bounded buffers, separate
from process memory.

## Tuning checks

The [pilot traces](results/2026-12-17-optimized/pilots.csv) are single-process
diagnostics. Sampling the frozen sort showed garbage collector marking and
vector comparison and sequence construction. Fusing full-order distinct
and shortening the vectors and merge paths addressed these costs together.
A separate packed-row experiment wrote fewer bytes than direct comparison
but took 3.43 s warm at 100,000 rows, compared with 2.99 s for the direct
comparator, and was dropped.

With the same direct comparator and compact size estimate, reducing the
run target from 1 MiB to 256 KiB took the 100,000-row pilot from 2.92 s to
1.44 s warm. Cumulative writes increased from 9.48 MB to 12.73 MB across
more runs. The skewed join went from 208 ms to 185 ms. The matched trials
below use the smaller target.

## Results

Each cell gives median elapsed time in milliseconds and median sampled
peak footprint in MiB. The main trials covered seven workloads. A
separate confirmation repeated the 100,000-row ordered query in the
same forward and reverse order, giving four measurements for that row
and two for the other rows.

| Workload | M15 ms / MiB | Frozen M16 ms / MiB | Optimized M16 ms / MiB | Original Datalevin ms / MiB |
| --- | ---: | ---: | ---: | ---: |
| Small, 1,024 | 6.8 / 50.9 | 6.8 / 51.0 | 7.2 / 51.0 | 3.8 / 767.2 |
| Top-k, 30,000 | 189.6 / 86.0 | 192.0 / 86.1 | 196.1 / 86.0 | 31.8 / 776.1 |
| Sort, 30,000 | 399.8 / 137.1 | 406.9 / 137.0 | 405.9 / 137.8 | 34.9 / 770.5 |
| Skew, 33,244 results | 916.6 / 181.6 | 815.5 / 75.6 | 162.0 / 51.8 | 25.0 / 796.1 |
| Ordered, 75,000 | 1,053.0 / 283.9 | 4,007.0 / 186.9 | 989.6 / 158.1 | 71.8 / 781.9 |
| Ordered, 100,000 | 1,576.2 / 354.7 | 7,176.1 / 208.7 | 1,441.7 / 193.2 | 101.9 / 773.9 |
| Duplicates, 100,000 inputs | 1,069.4 / 226.4 | 4,376.6 / 208.5 | 1,473.3 / 193.2 | 34.3 / 784.6 |

The optimized 100,000-row query cut median process footprint by **45.5%**
and elapsed time by **8.5%** against M15. It cut writes by 64% and elapsed
time by 80% against frozen M16. The four optimized cold passes also
finished within two seconds, ranging from 1.744 to 1.932 s. The warmed
ranges include the slower 8.370 s and 8.616 s frozen observations from
the main and confirmation rounds.

| 100,000-row arm | Warm time range | Peak footprint range |
| --- | ---: | ---: |
| M15 | 1.438–1.622 s | 344.8–380.9 MiB |
| Frozen M16 | 5.785–8.616 s | 207.9–224.2 MiB |
| Optimized M16 | 1.238–1.477 s | 193.2–227.9 MiB |
| Original Datalevin | 0.095–0.109 s | 751.8–800.4 MiB |

Small, Top-k and default Sort opened no scratch files on either M16
build. The duplicate case reduced frozen M16 latency by 66%, but remained
38% slower than M15 and lowered its process footprint by 15%. Its
repeated IDs land in separate initial runs, then collapse in the merges.
Original Datalevin was faster across these forms and used more process
footprint.

| Spill workload | Frozen M16 written | Optimized M16 written | Optimized runs / intermediate outputs | Optimized join blocks / replays |
| --- | ---: | ---: | ---: | ---: |
| 30,000 forced | 18.66 MB | 4.87 MB | 354 / 88 | 0 / 0 |
| Skew default | 9.70 MB | 3.18 MB | 84 / 10 | 1 / 1 |
| Skew forced | 23.29 MB | 6.31 MB | 393 / 98 | 11 / 11 |
| 75,000 default | 24.70 MB | 9.27 MB | 189 / 24 | 0 / 0 |
| 100,000 default | 35.28 MB | 12.73 MB | 252 / 32 | 0 / 0 |
| 100,000 duplicate inputs | 17.88 MB | 8.61 MB | 252 / 32 | 0 / 0 |

Forced 30,000-row latency went from 1,305 to 338 ms, with sampled
footprint medians of 86.3 and 94.8 MiB. Forced skew went from 1,068 to
232 ms and 67.6 to 51.7 MiB. Both forced skew builds performed 11
right-spool replays. Stage traces show a single `ordered-distinct` phase
on the optimized ordered paths and separate `distinct` and `sort` phases
on frozen M16. The optimized 100,000-row stage used a peak initial-run
estimate of 262,080 bytes and at most eight input runs per merge.

All 144 passes, including warm-ups, returned the expected ordered
results and cleared scratch. See the [main run rows](results/2026-12-17-optimized/runs.csv),
[main stage trace](results/2026-12-17-optimized/stages.csv),
[confirmation run rows](results/2026-12-17-optimized/confirmation-runs.csv)
and [confirmation stage trace](results/2026-12-17-optimized/confirmation-stages.csv).

## Reproduce

From the repository root with jank, DLMDB, Clojure CLI and a JDK:

```sh
work="$PWD/target/jank/bounded-followup"
mkdir -p "$work/m15-src" "$work/datalevin"
git archive 7ff5fc25 src | tar -xf - -C "$work/m15-src"
git archive fc56446e29e0384e4ce5e373c29b6c524c263255 | tar -xf - -C "$work/datalevin"

script/build-jank-benchmark bounded "$work/m15-src/src" "$work/m15"
script/build-jank-benchmark bounded "$PWD/src" "$work/m16"
python3 -B benchmarks/bounded/run.py \
  --baseline "$work/m15/bounded-bench" --candidate "$work/m16/bounded-bench" \
  --datalevin "$work/datalevin" --output "$work/results" --iterations 1
```

The scored run also supplied `--frozen` with a separately built binary from
the uncommitted pre-optimization M16 source snapshot. For that snapshot,
the SHA-256 of the per-file manifest filtered to `src/` was
`67f202cc989770e5213180395f9aa5790604cac88876423f8742d058a4a7e4fd`.
The final candidate manifest used paths relative to `src/`
and had SHA-256
`4c19f231509a924b12447b91324e2c0de362598f9b23ab23f3b550362df8039f`.
The default command uses reproducible committed M15 and current M16 sources.
Repeat with `--cases automatic` and a fresh output directory for the
confirmation. The [build identities](results/2026-12-17-optimized/identities.txt)
include the measured native binary hashes.
