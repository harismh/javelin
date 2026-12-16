# TPC-H and LDBC SNB pilot

Javelin and [Datalevin](https://github.com/datalevin/datalevin/tree/fc56446e29e0384e4ce5e373c29b6c524c263255)
matched SQLite on all eight queries. Compiling Q6 cut Javelin's median
from **7.40 seconds to 1.80 ms**. Counting triangles directly from packed
references cut the graph check from **783 ms to 11.50 ms**. Q4 improved
by a factor of 12, but still took 459 ms to Datalevin's 72 ms when it ran
first in a fresh process.

These local, unaudited results cover two TPC-H queries at SF 0.01, two
LDBC SNB Interactive queries for one person at SF 0.1 and four additional
operator checks. The triangle ranking is one of those extra checks.
The sample cannot establish performance across either suite.

The [composition experiment](composition.md) used the engine at
`5203daff` to compare Q1, Q3 and multihop graph queries with and
without composition. The [operator fusion comparison](fusion.md) reruns
those queries and the eight cases below against Datalevin. The
[longer comparison](heap.md) measures repeated query time, collection
latency and memory retained by the open snapshot.

## Results on December 16, 2026

Times are **median milliseconds** from three measured passes per engine.
Ranges show the minimum and maximum in this run. Each pass reopened its
store in a fresh process and ran the queries once in [file order](workload.edn).
A separate warm-up primed the filesystem cache. The Javelin baseline
comes from [the earlier run at `01407a2a`](baseline.csv) on identical
input. Both current columns come from [this run](results.csv).

| Query | Rows | Javelin before (ms) | Javelin now (ms) | Datalevin (ms) |
| --- | ---: | ---: | ---: | ---: |
| TPC-H Q4 · order priorities | 5 | 5,541.814 | 458.666 (298.981–476.354) | 72.228 (71.896–75.665) |
| TPC-H Q6 · discounted revenue | 1 | 7,398.278 | 1.800 (1.748–1.828) | 29.018 (27.605–31.544) |
| SNB IS1 · person profile | 1 | 0.306 | 0.318 (0.308–0.377) | 7.074 (7.046–7.182) |
| SNB IS3 · friends | 12 | 0.731 | 0.747 (0.735–0.970) | 8.527 (8.415–8.604) |
| Paged minimum | 1 | 1.806 | 1.845 (1.838–1.918) | 30.612 (30.152–39.434) |
| Top customers by orders | 10 | 4.935 | 5.455 (5.000–5.463) | 20.930 (20.892–21.232) |
| Top people by degree | 10 | 2.602 | 2.224 (2.212–2.365) | 22.692 (21.028–23.613) |
| Top triangle counts by lowest ID | 10 | 782.533 | 11.500 (11.413–11.596) | 274.673 (264.772–291.652) |

The machine was a 14-core Apple M4 Pro with 24 GiB on macOS 27.0.1.
Javelin used jank 0.1-alpha compiled ahead of time at `-O 3`. Datalevin
used OpenJDK 25.0.2 with a 5 GiB heap limit.

### First call and repeated calls

Q4 ran first and triangles ran last in every full pass. Javelin recorded
a garbage collection during each measured Q4 call and none during the
triangle calls. To check how query order affects the comparison, we also
ran each query five times in its own fresh process on both engines. These
calls are excluded from the main table.

| Query | Engine | First (ms) | Median of calls 2–5 (ms) | Median allocated per call | Collections per call |
| --- | --- | ---: | ---: | ---: | --- |
| Q4 | Javelin | 30.453 | 4.740 | 13.78 MB | 1, 0, 0, 0, 0 |
| Q4 | Datalevin | 71.402 | 7.536 | — | — |
| Triangles | Javelin `01407a2a` | 2,665.179 | 1,424.990 | 637.02 MB | 4, 3, 2, 2, 2 |
| Triangles | Javelin | 592.786 | 11.397 | 14.56 MB | 1, 0, 0, 0, 0 |
| Triangles | Datalevin | 336.356 | 90.027 | — | — |

Javelin's first Q4 call varied from 30 ms in the separate process to
299–476 ms in the three full passes. Triangles also took 593 ms when
run first. The collection counter shows when a collection occurred.
It does not measure pause time or establish what caused the variability.

The [triangle operator](../../src/javelin/query/triangle.jank) marks the
neighbors that can close a cycle for a given starting vertex. For each
increasing first edge, it scans the next vertex's packed neighbor IDs
and checks the marks. The graph has 855,871 candidate IDs across those
scans. The operator combines 23,286 matching triples into 854 counts,
one per contributing starting vertex, before calling the group reducer.

For the triangle control we compiled the same driver against `01407a2a`
and used the same store. Median managed allocation per call fell **97.7%**.
The driver samples `GC_get_total_bytes` and `GC_get_gc_no` outside the
timer. Allocation is the median of all five byte deltas in decimal MB.
It excludes native scratch space such as the marker array and does not
measure resident or peak memory. We collected these counters only on Javelin.

### Forced spill

The default 16 MiB buffer per aggregation stage held every group in this
sample. We ran just `orders` and `triangles` in a fresh Javelin process
for each budget. With 32 KiB per stage and a merge fan-in of four, Javelin
wrote 15 sorted runs including intermediate merges. Both budgets returned
the same ordered answers as SQLite. Each forced-spill call overlapped a
collection. With one sample per budget, the timings cannot isolate disk cost.

| Query | Default (ms) | 32 KiB (ms) | Runs written | Bytes written |
| --- | ---: | ---: | ---: | ---: |
| Orders | 4.974 | 718.054 | 8 | 69,027 |
| Triangles | 13.131 | 379.540 | 7 | 66,466 |

The [memory budget](../../doc/adr/0017-compiled-operators.md#group-memory-and-ordered-limits)
covers estimated buffered records per stage. Additional memory goes to
merge inputs, sorting, join state, the runtime and the result. The
[spill tests](../../test/jank/group_spill.jank) also check that duplicate
bindings in separate runs contribute only once.

## What the queries measure

Both engines read [the same Datalog forms](workload.edn). [Preparation](prepare.py)
also builds SQLite tables directly from the input files and computes all
eight reference answers. Both drivers compare every cell and the order of
the rows after the timer stops. The [Javelin driver](analytics_bench.jank)
also checks the selected operators and the planned capacity of the top-k heap.

The two TPC-H queries used the general evaluator in the previous run.
The new driver requires Q4 to select `:cross-column-exists` with the
`:root-mask` strategy for tracking orders and Q6 to select
`:compiled-filtered-sum`. It also checks that the triangle query uses
`:packed-triangle-count` with a posting intersection. IS1 and IS3 still
use indexed probes in the general evaluator.

- **TPC-H SF 0.01** uses 1,500 customers, 15,000 orders and 60,175 line items.
  Q4 counts each qualifying order once even when several lines arrive late.
  Q6 keeps the line ID in `:with` so equal revenue amounts still contribute
  separately. Dates use YYYYMMDD, prices use cents and discounts use hundredths.
  Q6 returns 11,930,532,253 in units of 0.0001. This check exposed a 32-bit
  wraparound in the general evaluator. Integer `sum` and `avg` now promote
  the accumulator as needed.
- **[LDBC SNB Interactive v1](https://ldbcouncil.org/benchmarks/snb/datasets/) SF 0.1**
  uses 1,528 people and 14,073 friendships. Both stores represent each
  friendship in both directions as a multivalued reference and as a dated
  relation. IS1 reads the city ID directly from the person. IS3 returns
  12 friends ordered by friendship date and ID. Both use person
  `15393162790472`, the middle person when sorted by positive degree and ID.
- **Four additional queries** exercise operators outside those benchmark
  queries. `minimum` finds the least extended price among lines with quantity
  at least 30. `orders` groups by customer. `degree` counts neighbors using
  packed offsets. `triangles` intersects reference postings and counts each
  triangle once for its lowest ID. Internal person IDs preserve the original
  ordering. All three rankings retain ten rows and break ties by ID.

Both stores load 609,060 facts and transact one withheld line price. Javelin
then compacts its columns so the minimum crosses page boundaries on reopen.
This gives both engines the same 609,061 facts. The timed interval covers
`d/q` through realization of the result vector. It excludes data loading,
compaction, opening the store, checks and plan inspection. The
[Datalevin driver](datalevin.clj) disables query caching and background
sampling. Later queries in a pass share the runtime state from earlier ones.

## Reproduce

Start at the repository root with the [jank toolchain](../../README.md#run-locally),
Python 3, JDK 21 or newer, the Clojure CLI and a tar build with Zstandard
support. Use a fresh output directory for each load. The pinned Datalevin
source includes the generator script for uniform TPC-H data.

```sh
set -eu
bench="$PWD/benchmarks/analytics"
work=$(mktemp -d)
data="$work/data"
mkdir "$work/datalevin" "$work/snb"
git archive fc56446e29e0384e4ce5e373c29b6c524c263255 | tar -xf - -C "$work/datalevin"
TPCH_WORKLOAD=tpch DBGEN_DIR="$work/dbgen" TPCH_DATA_DIR="$work/tbl" \
  "$work/datalevin/benchmarks/tpch-bench/scripts/generate-data.sh" 0.01

name=social_network-sf0.1-CsvCompositeMergeForeign-LongDateFormatter
curl -fsSL "https://datasets.ldbcouncil.org/snb-interactive-v1/$name.tar.zst" -o "$work/snb.tar.zst"
echo "96e86d1435f9ab44837c0919ac717112c1634be12118b1f423573389e9619b86  $work/snb.tar.zst" | shasum -a 256 -c -
tar -xf "$work/snb.tar.zst" -C "$work/snb" --strip-components 2 \
  "$name/dynamic/person_0_0.csv" "$name/dynamic/person_knows_person_0_0.csv"
python3 "$bench/prepare.py" "$work/tbl" "$work/snb" "$data"
echo "3b8c12cf62443ac2dad574cd3e53e8c024405f7359ee733d7178b0e0a3b90655  $data/facts.bin" | shasum -a 256 -c -

script/build-jank-dlmdb
script/build-jank-benchmark analytics
(cd "$work/datalevin" && clojure -T:build compile-java)
```

Continue in the same shell to build the earlier engine with the current
driver and [run the comparison](benchmark.py). Omit the control build and
`--control` to skip the five earlier-engine triangle measurements.

```sh
mkdir "$work/control"
git archive 01407a2a src | tar -xf - -C "$work/control"
script/build-jank-benchmark analytics "$work/control/src" "$work/control/bin"
python3 "$bench/benchmark.py" "$data" "$work/datalevin" "$work/results.csv" \
  --control "$work/control/bin/analytics-bench"
```

The runner loads both stores, alternates engines across passes and prints
only the three-pass medians. It checks the sequence of query IDs, result
counts, timing records and forced spills before accepting each pass.
Use a new output file and freshly prepared data for each run.
