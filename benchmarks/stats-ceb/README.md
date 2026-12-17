# STATS-CEB

STATS-CEB checks the exact size of a join. Javelin runs 146 Datalog
queries covering 58 join patterns over 1,029,842 rows from eight tables.
The [upstream workload](https://github.com/Nathaniel-Han/End-to-End-CardEst-Benchmark/blob/670cb8d4bf4cbfa32f94fdf17f33973d3fd67d1b/workloads/stats_CEB/stats_CEB.sql)
provides both the SQL and the expected count for each query.

The [transactional experiment](transactions.md) repeats all 146 counts
after cumulative writes to both Javelin and Datalevin. It reports the
cost of opening each fresh view alongside the query times. The
[column writer replay](transactions.md#column-writer) measures the same
edits with only the affected entities in memory. The
[page experiment](pages.md) varies block size across a dense edit,
three sparse attributes and a small set of typed fixture values. The
[paged query comparison](paged-queries.md) measures how much time the
same scans and joins take on contiguous and paged columns. The
[column writer comparison](column-writes.md) separates the cost of
finding rows, applying edits and allocating private pages. A
[planner check](results/2026-12-13/planner/README.md) compares ordinary
snapshots and explicit column reads on the compacted database.
The [filtered minimum experiment](#compiled-filtered-minima) uses the same
columns for four additional queries outside the count suite.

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

## Grouped counts

The [grouped driver](grouped_counts.jank) turns each join into a count by
parent ID. It counts the first projected entity and puts the remaining
entities in `:with`, excluding the grouping key. This preserves the original
join multiplicity. It checks that the planner selects `:grouped-count`,
each key occurs once and the sum matches the independent SQL count.

After [preparing the data](#run-javelin), run the four examples or the
whole workload from the repository root.

```sh
script/jank run benchmarks/stats-ceb/grouped_counts.jank -- target/jank/stats-ceb
script/jank run benchmarks/stats-ceb/grouped_counts.jank -- target/jank/stats-ceb --all
```

All 146 totals matched. The default cases cover a direct parent, a shared
reference key, a high fan-out join and a parent with an outgoing reference.

| Query | Groups | Sum of counts |
| ---: | ---: | ---: |
| 1 | 25,078 | 79,851 |
| 2 | 12,047 | 10,220,614 |
| 58 | 824 | 17,849,233,970 |
| 146 | 4,683 | 1,570,429 |

The [SQLite check](check_groups.py) rebuilds the tables in memory from
`facts.bin` and checks every key and count in these four queries. All
**42,632 groups** matched. Query 58 aggregates each branch in SQL before
joining the counts. [Small fixtures](../../test/jank/group_count.jank)
also compare individual groups with the general evaluator.

```sh
python3 benchmarks/stats-ceb/check_groups.py
```

### Compilation and reuse on query 2

The [reuse driver](grouped_reuse.jank) counts each user's pairs of
zero-score comments and badges awarded by a cutoff date. It varies
only how Javelin reads the filtered badge branch. All three paths
returned the same 12,047 groups on every call.

```sh
script/jank -O 3 --eager run benchmarks/stats-ceb/grouped_reuse.jank -- target/jank/stats-ceb
```

In one [local run on December 15, 2026](results/2026-12-15/grouped/reuse.ednl),
each implementation ran once with a fresh branch cache, then nine more
times in rotating order. The timers cover the prepared call including
result construction. The first call includes loop selection or compilation.
The database was already open. Verification ran outside the timers.

| Badge branch | First call | Loop setup within first call | Warm median |
| --- | ---: | ---: | ---: |
| Block masks | 191.5 ms | — | 190.8 ms |
| Generated ahead of time | 166.3 ms | 0.002 ms | 148.2 ms |
| Generated at runtime | 271.4 ms | 109.4 ms | 146.6 ms |

Each generated path reused its loop on all nine warm calls. The
ahead-of-time loop saved **22%** of warm query time against masks. The
two generated paths had overlapping warm times. This single query gives
little reason to pay the extra compilation cost by default. The full
STATS-CEB timings elsewhere on this page use ungrouped counts.

### Probes and scans for grouped counts

How many badges did each selected user earn? The [driver](grouped_access.jank)
varies a cutoff on `:users/Id` to select 8 to 40,325 users. The first
query can read a count from the reverse index on `:badges/UserId`. The
second keeps badges with `:badges/Date <= 1410445986`, so a probe must
look up individual dates. Both use the same 79,851 badge references.
A user without a qualifying badge contributes no group.

```sh
script/jank -O 3 --eager run benchmarks/stats-ceb/grouped_access.jank -- target/jank/stats-ceb 9
script/jank -O 3 --eager run benchmarks/stats-ceb/grouped_access.jank -- target/jank/stats-ceb 9 --transactional
```

The [bulk run](results/2026-12-16/grouped-access/bulk.ednl) uses the
prepared reference file. The [transactional run](results/2026-12-16/grouped-access/transactional.ednl)
imports just the three attributes into a fresh DLMDB store with a published
VAE index. Each ran separately on the M4 Pro on December 16, 2026.
Import, index construction and query preparation took place before timing.

For each cutoff, the driver rotates forced probes, forced scans and the
automatic planner in one process. It checks every group and count across
all three paths outside the timer. A separate SQLite check on `facts.bin`
matched the number of groups and the sum of counts for both queries at
all ten cutoffs on each store. The table shows selected warm medians
from nine calls per path after one warm-up. Each call includes access
selection and result construction. The two stores have different working
sets, so compare paths within each store.

| Store | Badges | Users | Forced probe | Forced scan | Automatic | Choice |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| Bulk | All | 8 | 0.82 ms | 27.36 ms | 0.72 ms | Probe |
| Bulk | All | 8,192 | 32.83 ms | 37.98 ms | 33.00 ms | Probe |
| Bulk | All | 16,384 | 61.78 ms | 42.78 ms | 43.11 ms | Scan |
| Bulk | All | 40,325 | 140.99 ms | 62.57 ms | 63.37 ms | Scan |
| Bulk | By date | 256 | 15.17 ms | 21.13 ms | 14.66 ms | Probe |
| Bulk | By date | 512 | 22.37 ms | 21.77 ms | 23.35 ms | Scan |
| Bulk | By date | 1,024 | 37.68 ms | 22.17 ms | 24.79 ms | Scan |
| Bulk | By date | 4,096 | 97.02 ms | 26.78 ms | 27.54 ms | Scan |
| Transactional | All | 8 | 1.26 ms | 24.80 ms | 1.15 ms | Probe |
| Transactional | All | 8,192 | 218.29 ms | 233.55 ms | 17.23 ms | Probe |
| Transactional | All | 16,384 | 225.25 ms | 231.39 ms | 30.98 ms | Probe |
| Transactional | All | 40,325 | 283.22 ms | 268.82 ms | 273.28 ms | Scan |
| Transactional | By date | 256 | 14.99 ms | 21.86 ms | 14.90 ms | Probe |
| Transactional | By date | 512 | 21.55 ms | 22.66 ms | 22.14 ms | Probe |
| Transactional | By date | 1,024 | 276.08 ms | 21.59 ms | 22.53 ms | Scan |
| Transactional | By date | 4,096 | 307.33 ms | 31.79 ms | 252.71 ms | Scan |

The first eight-user probe took **32.50 ms** on the bulk snapshot,
including validation of the prepared file. The first transactional probe
took **1.64 ms**. The planner estimates repeated access. It can spend
more time than a scan on a single cold query or when it has to estimate
the number of children before choosing a scan.

The raw files retain every timed call. `:allocated-bytes` records allocations
reported by the garbage collector, excluding native buffers. It does
not measure peak footprint. `:collections` counts collection cycles
during each call. At 16,384 users the automatic and forced transactional
probes each allocated about 68 MB per call, compared with 98 MB for a scan.
One of nine automatic calls and seven of nine forced probes included a
collection. The skew went the other way for 4,096 users with the date
filter. Both paths scanned, but eight automatic calls and four forced
scans included a collection. These medians are sensitive to when the
collector runs.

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

## Compiled filtered minima

How few views did a post with a score of at least five receive? A single
loop can check that both attributes exist, test the score and retain the
smallest view count. The [planner](../../src/javelin/query/reduce_tree.jank)
selects a [generated jank function](../../src/javelin/query/minimum.jank)
for one required signed minimum over one entity with one numeric filter.
The earlier build created a candidate mask and reduced it in a second step.

These four prepared queries use the STATS-CEB tables on the same M4 Pro.
They are separate from the 146 join counts. Times are median microseconds
per execution on December 13, 2026. Both columns have gaps in all three
two-attribute cases. The first query reads just one sparse column.

| Query | Answer | [Previous Javelin](https://github.com/harismh/javelin/commit/6d95a4205f4e314681d08ff3d587f7c0fc3a0242) | Javelin | Speedup |
| --- | ---: | ---: | ---: | ---: |
| Minimum post score ≥ 5 | 5 | 245.25 µs | 139.86 µs | 1.75× |
| Fewest views on posts scoring ≥ 5 | 17 | 260.54 µs | 96.24 µs | 2.71× |
| Earliest vote date with type ≥ 3 | 1279497600 | 759.08 µs | 551.18 µs | 1.38× |
| Earliest post link date with type ≥ 1 | 1279723653 | 841.65 µs | 91.54 µs | 9.19× |

Post links have 11,102 populated positions across 3,356,682 possible IDs.
The loop can skip 64 absent IDs at once by intersecting packed presence
bits. The size of that benefit depends on how sparse the IDs are.
These timings cover the two sparse loops. The
[planner tests](../../test/jank/query_planner.jank) also exercise dense columns.

The minimum and join count loops share the same bitmap code. We checked
all 146 standard counts on both builds with one warm-up and eight timed
passes each. All 2,336 timed answers matched. The median pass took
[0.560 s in Javelin](results/2026-12-13/minima/counts-javelin/summary.json)
and [0.567 s in the previous build](results/2026-12-13/minima/counts-before/summary.json).
This was a regression check. A [separate unprimed pass](results/2026-12-13/minima/counts-unprimed/summary.json)
took 1.517 s, so the warm medians only describe runs after the initial pass.

The [driver](minimum_bench.jank) prepares each query, warms it five times
and rotates the starting query across eight rounds of 40 executions.
Each build ran twice, reversing process order on the second pass. The
[summary](results/2026-12-13/minima/summary.csv) takes the median of
the 16 [batch means](results/2026-12-13/minima/rounds.csv) per query
and build. All 5,120 measured results passed. Timing includes binding
the cutoff, executing the prepared query and checking its result.
Compilation, opening the columns and preparing the query happen beforehand.

After [preparing the columns](#run-javelin), run from the repository root.

```sh
out=$(mktemp -d "$PWD/target/jank/minima.XXXXXX")
mkdir "$out/before" "$out/javelin"
git archive 6d95a420 src | tar -xf - -C "$out/before"
script/build-jank-benchmark minima "$out/before/src" "$out/before"
script/build-jank-benchmark minima "$PWD/src" "$out/javelin"
for run in before-1 javelin-1 javelin-2 before-2; do
  "$out/${run%-*}/minimum-bench" target/jank/stats-ceb/columns > "$out/$run.csv"
done
python3 -B benchmarks/stats-ceb/minima.py --collect "$out"
```

To check the saved batches and rebuild the table offline, run
`python3 -B benchmarks/stats-ceb/minima.py benchmarks/stats-ceb/results/2026-12-13/minima`.

## What the count means

For query 2, a user with three qualifying comments and two qualifying
badges contributes six rows. This is the translated query.

```clojure
(d/q
 '[:find (count ?row_c) .
   :with ?row_b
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
and timed each join count through the then-public `d/count-query` function
with a monotonic clock. The current driver expresses the same distinct
join basis with scalar `count` and `:with` in `d/q`.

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
