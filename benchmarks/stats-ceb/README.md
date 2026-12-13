# STATS-CEB

STATS-CEB checks the exact size of a join. Javelin runs 146 Datalog
queries covering 58 join patterns over 1,029,842 rows from eight tables.
The [upstream workload](https://github.com/Nathaniel-Han/End-to-End-CardEst-Benchmark/blob/670cb8d4bf4cbfa32f94fdf17f33973d3fd67d1b/workloads/stats_CEB/stats_CEB.sql)
provides both the SQL and the expected count for each query.

The [transactional experiment](transactions.md) repeats all 146 counts
after cumulative writes to both Javelin and Datalevin. It reports the
cost of opening each fresh view alongside the query times. The
[column writer replay](transactions.md#column-writer) measures the same
edits with only the affected entities in memory. A
[planner check](results/2026-12-13/planner/README.md) compares ordinary
snapshots and explicit column reads on the compacted database.

## Results

Javelin and Datalevin 1.2.11 matched **all 4,672 timed counts**
with no timeouts. Each configuration ran one verified warm-up and eight
measured passes of 146 queries. Javelin had a lower median on every query
even when Datalevin could reuse plans across passes.

| Engine | Process and plans | Median suite time | Range across eight passes |
| --- | --- | ---: | ---: |
| **Javelin** | Fresh native process, fresh plans | **0.565 s** | 0.561–0.579 s |
| Datalevin | Fresh JVM, fresh plans | 7.710 s | 7.555–8.046 s |
| Datalevin | Warm JVM, fresh plans | 6.471 s | 6.355–6.605 s |
| Datalevin | Warm JVM, plan reuse enabled | 6.081 s | 5.753–6.956 s |

[Per-query medians](results/2026-12-12/datalevin/per-query.csv) ·
[Pass times](results/2026-12-12/datalevin/runs.csv) ·
[Javelin timings](results/2026-12-12/weighted/per-query.csv) ·
[Datalevin timings](results/2026-12-12/datalevin/observations.csv)

Query 58 produced the largest answer, **17,849,233,970**. Javelin counted
it in a median of **5.65 ms**. Datalevin took **25.36 ms** with a warm
JVM and plan reuse enabled. The query combines each qualifying user's
badges, votes and post history with links to their posts. Javelin
counts the matches on each branch before multiplying them for that user.

## Run Javelin

From the repository root, use Python 3.9 or newer and the
[jank toolchain](../../README.md#run-locally).

```sh
script/build-jank-dlmdb
python3 benchmarks/stats-ceb/prepare.py
script/build-jank-benchmark stats-ceb
python3 benchmarks/stats-ceb/benchmark.py target/jank/stats-check --prime --runs 8
```

[Preparation](prepare.py) downloads the pinned archive and checks all
eight CSVs and the SQL file against [their SHA-256 hashes](sources.json).
It imports 4,945,922 facts and prepares the reference indexes. To reuse
a local tarball, set `STATS_CEB_ARCHIVE` to its path.

The default data directory is `target/jank/stats-ceb`. Reuse it for
subsequent runs. To prepare another copy, set `STATS_OUT` to a fresh
directory and pass that directory to the runner with `--data`. The
generated `workload.json` pairs each SQL statement with its Datalog form,
join pattern and reference count.

The [runner](benchmark.py) writes `per-query.csv` and `summary.json` to a
new output directory. It fails on an incorrect count or an incomplete
pass. The summary also checks the answers in Datalevin's eight archived
warm JVM passes with plan reuse enabled and reports their median.
Omit `--prime --runs 8` for a single pass.

## Compiled count branches

On December 13, 2026, the native build finished the
[full 146-query workload](results/2026-12-13/compiled/summary.json) in
**0.544 s**. Datalevin's archived warm JVM with reusable plans took
**6.081 s**. One warm-up and eight timed passes on the same M4 Pro
verified [all 1,168 timed counts](results/2026-12-13/compiled/per-query.csv)
without timeouts. The December 12 results above use the earlier weighted
executor.

### Seventeen prepared queries

Seventeen queries have an upper bound on `:badges/Date`. The
[driver](branch_bench.jank) replaces the literal with `?cutoff` and runs
each prepared query with its original value. All 17 dates differ. Queries
41, 49 and 125 each have a second eligible branch on post links or votes,
giving 20 calls to one cached function per pass. The other 14 queries
isolate the effect of changing just the badges branch.

The SIMD path builds a candidate mask and weights before scattering counts.
The hand-written and generated loops both intersect up to 64 presence bits
at a time, visit the set bits, check the signed cutoff and increment the
parent's counter directly. Both use individual tests for the tail or
incompatible offsets. The hand-written function dispatches on reference
width at entry. The generator specializes the function for that width.

| Implementation | Standalone binary | Dynamic jank |
| --- | ---: | ---: |
| SIMD masks and weights | 61.37 ms | 70.68 ms |
| Hand-written fused loop | 57.18 ms | 65.15 ms |
| Generated at namespace compilation | **56.79 ms** | 65.81 ms |
| Generated on first use | Unavailable | 65.56 ms |

The standalone generated loop took **7.5% less time** than SIMD across
the 17 queries and won all 24 paired passes. For the 14 queries with
only the badges branch eligible, the median fell from 51.91 to 49.32 ms.
The two fused loops finished within 1% of each other in the standalone
binary. The gain comes from avoiding intermediate arrays and skipping
absent rows. These timings give little reason to prefer runtime compilation
when the same loop is already available.

The first runtime compilation and cache insertion took **223.71 ms**.
The median paired saving against SIMD in that process was **5.00 ms**
per batch. At that rate it would take about **45 batches** to recover
the cost. This estimate extrapolates from 24 measured passes. Each
implementation with a cache recorded one miss and 500 hits, including
the warm-up.

Datalevin took **1,308.21 ms** for the same 17 IDs in its archived
warm JVM passes. Those queries used literal cutoffs within the full
workload. The paired comparisons above use prepared Javelin queries
in a separate experiment.

[Standalone timings](results/2026-12-13/branches/aot.csv) ·
[Dynamic timings](results/2026-12-13/branches/dynamic.csv) ·
[Verified medians and setup times](results/2026-12-13/branches/summary.json)

### Reproducing the experiment

Each measurement times `d/execute-prepared` through the final count,
including parameter binding, planning and every other branch of the join.
Preparing the query and resolving one cold cache entry happen outside the
timer. The standalone build selects a function compiled into the binary.
The dynamic driver also measures generating and compiling that function
at runtime with eager compilation enabled. Each driver rotates the order
of its implementations after every pass, including the warm-up.

After preparing the data as above, run the two drivers separately.

```sh
script/build-jank-benchmark branches
data="$PWD/target/jank/stats-ceb"
out=$(mktemp -d)
"$data/branch-bench" "$data" 24 > "$out/aot.csv"
JANK_MODULE_PATH="$PWD/benchmarks/stats-ceb" script/jank -O 3 --eager \
  run-main branch-bench -- "$data" 24 > "$out/dynamic.csv"
python3 -B benchmarks/stats-ceb/branches.py "$out"
```

The [verifier](branches.py) checks the order, all answers and every cache
counter. It sums the 17 query times within each pass and takes the median
of 24 sums after one warm-up. It also reports the median of the paired
differences from SIMD. For Datalevin it sums those same 17 IDs within
each of the eight saved passes of the complete workload.
To check the saved measurements offline, run
`python3 -B benchmarks/stats-ceb/branches.py benchmarks/stats-ceb/results/2026-12-13/branches`.

## What the count means

For query 2, a user with three qualifying comments and two qualifying
badges contributes six rows. This is the translated query.

```clojure
(d/count-query
 '[:find ?row_c ?row_b
   :where [?row_c :comments/Id ?pk_c]
          [?row_b :badges/Id ?pk_b]
          [?row_c :comments/UserId ?join_c_UserId]
          [?row_b :badges/UserId ?join_c_UserId]
          [?row_c :comments/Score ?f_c_Score]
          [(= ?f_c_Score 0)]
          [?row_b :badges/Date ?f_b_Date]
          [(<= ?f_b_Date 1410445986)]]
 db)
;; 10220614
```

The [Datalevin translation](https://github.com/datalevin/datalevin/blob/fc56446e29e0384e4ce5e373c29b6c524c263255/benchmarks/stats-ceb/scripts/prepare.py)
projects one entity per table alias, keeping distinct row combinations
even when several rows have the same join key. Each table has a separate
64-bit entity ID range. SQL nulls become absent facts and timestamps use
UTC seconds.

A shared user ID here only has to match across comments and badges.
Joining the users table would also require a matching `:users/Id` fact.
The [planner](../../src/javelin/query/semijoin.jank) preserves that
distinction. The [count executor](../../src/javelin/query/count_tree.jank)
sums matching child counts by key, multiplies independent branch counts
and adds the root weights. It retries with arbitrary-precision integers
if a signed 64-bit operation overflows. Cyclic joins, projections that
drop an entity and very sparse ID ranges use the general evaluator.

## Measurement

On December 12, 2026, we measured the engines in separate sessions on a
14-core Apple M4 Pro with 24 GiB of RAM running macOS 27.0.1. We checked
the SQL, Datalog forms, reference counts and all 43 column counts against
the same [pinned inputs](sources.json). Both engines ran the queries in
published order with an eight-second limit per query.

Suite time sums the individual query calls in one pass. Each call includes
planning and execution. Process startup, data loading, opening the database,
reading EDN, clearing caches and checking answers fall outside the timer.
JVM compilation during a call counts toward its time. Run 0 in the
Datalevin files is the warm-up. All medians exclude warm-ups.

### Javelin

The [saved Javelin runs](results/2026-12-12/weighted/summary.json) used
jank 0.1-alpha compiled ahead of time at `-O 3`. Each pass started a fresh
[native process](stats_bench.jank), opened the memory-mapped columns once
and timed each public `d/count-query` call with a monotonic clock.

The default limit is eight seconds per query. After a timeout the runner
stops its child process, reopens the snapshot and resumes at the next query.
A timeout contributes eight seconds to the capped total. Its count and
elapsed time stay blank in the CSV. Use `--allow-timeouts` to record a
partial baseline. Incorrect answers still fail the run.

### Datalevin on the JVM

We built [Datalevin 1.2.11 at `fc56446e`](https://github.com/datalevin/datalevin/tree/fc56446e29e0384e4ce5e373c29b6c524c263255)
with `clojure -T:build compile-java` and used the
[upstream verifier](https://github.com/datalevin/datalevin/blob/fc56446e29e0384e4ce5e373c29b6c524c263255/benchmarks/stats-ceb/src/datalevin_stats_ceb/verify.clj)
to load 4,945,922 facts into Datalevin's standard indexed store. The timer
covered `(execute/count-plan* (cache/parsed-q form) [db])`. The
[JVM runs](results/2026-12-12/datalevin/summary.json) used Clojure 1.12.6,
GraalVM CE 25.0.2 and a 5 GiB maximum heap. We disabled result caching
and background sampling for all three runs. The reservoir sampling seed
was 396.

- **Fresh JVM** (`fresh_jvm`) reopened a populated store in a new JVM for
  each pass and cleared the parser and plan caches before every query.
- **Warm JVM, fresh plans** (`fresh_plans`) kept one JVM open across passes
  and cleared the same caches before every query.
- **Warm JVM, plan reuse enabled** (`retained_plans`) kept one JVM open
  and let both caches persist across queries and passes.

### Earlier Javelin build

Before weighted tree counts, Javelin [at `4cb616d1`](https://github.com/harismh/javelin/commit/4cb616d19ea1b49e12e94ce74219681b02ae96a2)
[finished 28 of 146 queries](results/2026-12-12/baseline/per-query.csv)
and timed out on 118. That [single pass](results/2026-12-12/baseline/summary.json)
ran alongside other builds and tests. Its capped time of **≥ 1,052.075 s**
is a lower bound.

To run that engine on the same data, compile this benchmark against
an export of the earlier sources. These commands leave the checkout
untouched.

```sh
base=$(mktemp -d "$PWD/target/jank/stats-before.XXXXXX")
git archive 4cb616d1 src | tar -xf - -C "$base"
script/build-jank-benchmark stats-ceb "$base/src" "$base"
python3 benchmarks/stats-ceb/benchmark.py "$base/measure" \
  --binary "$base/stats-bench" --allow-timeouts
```
