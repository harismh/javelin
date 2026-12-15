# TPC-H and LDBC SNB pilot

Javelin and [Datalevin](https://github.com/datalevin/datalevin/tree/fc56446e29e0384e4ce5e373c29b6c524c263255)
matched SQLite on all eight queries. Javelin was faster on the two person
reads. Datalevin was faster on Q4 and Q6, which still use Javelin's general
evaluator. The next compilation targets are Q4's existence test with a
comparison between two dates and Q6's filtered sum of products.

These are local, unaudited measurements of two queries from each workload
and four additional operator checks. The sample covers one set of TPC-H
parameters and one person on a small graph. It cannot establish performance
across either suite.

## Results on December 16, 2026

Times are **median milliseconds (minimum–maximum)** from three measured
passes per engine after a separate warm-up. Each pass reopened its store
in a fresh process. [Raw timings](results.csv) include the warm-ups and
the additional Javelin runs below. The machine was a 14-core Apple M4 Pro
with 24 GiB on macOS 27.0.1. Javelin used jank 0.1-alpha compiled ahead
of time at `-O 3`. Datalevin used OpenJDK 25.0.2 with a 5 GiB heap limit.

| Query | Rows | Javelin (ms) | Datalevin (ms) |
| --- | ---: | ---: | ---: |
| TPC-H Q4 · order priorities | 5 | 5,541.814 (3,459.475–5,597.866) | 77.052 (75.001–145.840) |
| TPC-H Q6 · discounted revenue | 1 | 7,398.278 (5,606.063–8,640.637) | 29.905 (29.631–33.597) |
| SNB IS1 · person profile | 1 | 0.306 (0.287–0.331) | 7.315 (6.817–8.731) |
| SNB IS3 · friends | 12 | 0.731 (0.618–0.818) | 10.485 (8.511–25.109) |
| Paged minimum | 1 | 1.806 (1.624–2.424) | 30.975 (30.840–36.580) |
| Top customers by orders | 10 | 4.935 (4.657–592.361) | 24.600 (22.370–29.387) |
| Top people by degree | 10 | 2.602 (2.106–3.415) | 23.471 (22.757–23.541) |
| Top triangle counts by lowest ID | 10 | 782.533 (611.120–1,460.195) | 292.069 (266.344–311.536) |

**Timing variance matters.** The first measured Javelin pass took 592.361 ms
for the orders ranking. The next two took under 5 ms. The cause is
unresolved. The triangle query also varied substantially across passes.

### Forced spill

The default 16 MiB buffer per aggregation stage held every group in this
sample. We ran just `orders` and `triangles` in a fresh Javelin process
for each budget. Both runs returned the same ordered answers as SQLite.
With 32 KiB per stage and a merge fan-in of four, Javelin wrote 15 sorted
runs including intermediate merges. These single observations check the
disk path. The timing variation precludes a conclusion about spill overhead.

| Query | Default (ms) | 32 KiB (ms) | Runs written | Bytes written |
| --- | ---: | ---: | ---: | ---: |
| Orders | 7.945 | 53.008 | 8 | 69,027 |
| Triangles | 2,900.790 | 227.047 | 7 | 66,466 |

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

All four workload queries selected `:indexed-probe` in the general evaluator.
For Q4, `d/explain` reported `:unsupported-group-tree`. Q6 reported
`:unsupported-query-shape`. The person lookups reported `:unsupported-inputs`.
The four additional queries and the forced spill run exercise the new
operators on the same data.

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
sampling. Each pass starts a new process and executes the queries once in
file order. Later queries share the runtime state from earlier ones.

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

Continue in the same shell. The drivers print the query ID,
elapsed nanoseconds and row count. Javelin also prints the number of
runs written to disk and their total size in bytes. Expect eight rows per
full pass and two for the forced spill check. To reproduce the separate
isolation check, copy just the `:orders` and `:triangles` entries into an
EDN vector and pass that file in place of `workload.edn` with phase `isolated`.

```sh
for phase in load warmup first second third
do
  target/jank/analytics/analytics-bench "$data" "$bench/workload.edn" "$phase"
  (cd "$work/datalevin" && clojure -J-Xmx5g -M:dev "$bench/datalevin.clj" "$data" "$bench/workload.edn" "$phase")
done
target/jank/analytics/analytics-bench "$data" "$bench/workload.edn" spill
```
