# IMDb Join Order Benchmark

Javelin runs the 113 Datalog translations of the [Join Order Benchmark](https://github.com/gregrahn/join-order-benchmark)
on a read-only IMDb snapshot. The [original SQL queries](https://github.com/harismh/javelin/tree/d522c76d2cec89e24234f416a3f610a5a3343642/benchmarks/JOB-bench/queries)
come from the workload described by Viktor Leis et al. in
[How Good Are Query Optimizers, Really?](https://www.vldb.org/pvldb/vol9/p204-leis.pdf).

- [Integer decoding on IMDb](results/job-encoding/README.md) compares
  raw and compressed copies of the same 277,878,454 facts. Each build
  runs the same 113 queries on both copies.
- The [parallel scan study](results/M45/README.md#final-relational-regression-check)
  checks JOB with compressed columns and STATS-CEB with raw columns.
- [Column compression](results/M44/README.md#real-job-and-compatibility-controls)
  measures the size and query costs of a fresh IMDb import.
- The [scan window study](results/M43/README.md) includes IMDb
  and STATS-CEB as controls for changes to large scans.
- [Scans of data larger than RAM](results/M42/README.md) compares M41
  and M42 on the same 85.10 GiB synthetic database. It measures
  read-ahead and join block size, checks both IMDb layouts and runs
  the synthetic joins in DuckDB with and without compression.
- [Query locality](results/M41/README.md) compares M40 and M41 on all
  113 IMDb queries with both storage layouts. A separate 85.10 GiB
  synthetic store tests segment pruning and joins with 152 million
  entities on each side.
- [Segment traversal](results/M40/README.md) compares M39 and M40 on
  the same two IMDb files. Separate runs alternate builds on a fixed
  file to measure how switching layouts affects the comparison.
- [Segmented columns](results/M39/README.md) compares the original and
  segmented IMDb layouts on all 113 queries. A separate synthetic test
  exercises columns larger than one DLMDB value.
- [The compiled-count build](results/2026-12-13-branches/README.md) reran
  all 113 JOB queries and compares them with the archived Datalevin JVM.
- [Javelin and PostgreSQL 18.6](results/2026-12-12-paired/README.md) compares
  eight measured passes per engine under two run orders. The
  [family](results/2026-12-12-paired/job-family-latency.svg) and
  [per-query](results/2026-12-12-paired/job-query-latency.svg) charts include
  the saved results for Datalevin and SQLite.
- [SIMD results](results/2026-12-12-jank-simd/README.md) compare three
  jank builds to isolate the effect of vectorized filters and joins.
- [First jank measurements](results/2026-12-12-jank/README.md) trace the
  effect of pruning candidates before decoding strings.
- [Archived controls](results/2026-12-07-job-range-scans/README.md) include
  the earlier measurements, query order and reference answers.

The reports include commands to verify the saved runs offline.
For a small correctness check, run [`script/test-jank`](../../script/test-jank)
from the repository root. It uses [local fixtures](../../test/reference/job/fixtures.edn).

## IMDb snapshot

A full run requires an external copy of the original transactional DLMDB
store. The 21 tables from the [May 2013 IMDb dataset](https://event.cwi.nl/da/job/imdb.tgz)
were loaded in separate transactions, yielding **277,878,454 facts at
revision 21**. The [historical loader instructions](https://github.com/harismh/javelin/blob/d522c76d2cec89e24234f416a3f610a5a3343642/benchmarks/jolt/parity/transactional-job/README.md)
document the import. The [collector](jank/benchmark.py) checks the exact
`data.mdb` SHA-256 before and after the run. A fresh import can have
the same data with a different file hash.

```text
c94f406b3eba212ad1da900b839ccb7f8ad980f336034dd7e13a9364716645b4
```

## Run Javelin and PostgreSQL

The [paired benchmark instructions](results/2026-12-12-paired/README.md#rerun-the-comparison)
cover the private PostgreSQL cluster, query verification and the shared
100 ms memory sampler.

## Run Javelin alone

The [runner](jank/job_bench.jank) prepares one temporary copy of the
archived database before timing starts. It replaces the store header and
the 21 column catalog identifiers, leaving all column values, bitmaps and
string pools intact. Allow 3.3 GiB of temporary disk space. The collector
checks both file hashes before and after the timed passes and records the
copy's hash as `prepared_sha256`.

Follow the [build guide](../../examples/jank/README.md) and set `JOB_STORE`
to the directory containing the matching `data.mdb`. Run from the repository
root with a new output directory.

```sh
script/build-jank-dlmdb
script/build-jank-job
out=$(mktemp -d)/job
python3 benchmarks/JOB-bench/jank/benchmark.py "$out" \
  --store "$JOB_STORE" --binary target/jank/job/job-bench --runs 8 --prime
```

The runner times each query through collection of its rows. The collector
checks the priming pass and every timed answer against the archive. The
`fc56446e_ms` column is the per-query median for the original Datalevin JVM
build. If the output directory contains a `baseline/` set of earlier
Javelin passes, `--summarize` also writes `tuning.csv`. It ranks queries
by the time Javelin took over Datalevin, with the largest gaps first.

The charts include Datalevin, SQLite and the single archived PostgreSQL pass.
To draw the charts with Matplotlib, run
`python3 benchmarks/JOB-bench/jank/render.py "$out"`.

To reproduce the [project README chart](../figures/job-compressed.svg),
run `python3 benchmarks/JOB-bench/jank/render.py --readme "$out"` with
an existing output directory. It combines Javelin’s [six warm passes on
compressed columns](results/job-encoding/evidence/four-arm-pairs.json)
with the [archived timings for the other engines](results/2026-12-12-paired/per-query.csv).
The bars sum per-query medians within each family. Javelin’s legend
shows the median time for the entire suite.
