# Prepared YCSB at 1, 2, 4 and 8 workers

**The largest gains were on scans.** At eight workers, Javelin handled
**1.71×** as many Datalog requests and **3.84×** as many KV requests as
the previous build on workload E. At every worker count, all three E
runs beat the fastest previous run for the same API and worker count.

Javelin led original Datalevin on read-only Datalog C at one and two
workers. Datalevin led the other 30 of 32 comparisons. Javelin's Datalog
C peaked at **488,329 requests/s** with two workers and fell to
**153,069** with eight. Datalevin rose from 435,598 to 1,200,156 over
the same interval.

![Median throughput and run ranges by API, mix and worker count for both Javelin builds and Datalevin](results/2026-12-13/projections/throughput.svg)

[All recordings](results/2026-12-13/projections) ·
[Per-run results](results/2026-12-13/projections/rounds.csv) ·
[Median throughput and latency](results/2026-12-13/projections/summary.csv)

## What the measurements tell us

- **KV improved in all 16 cases.** At one worker, workload E went from
  1,276 to 6,787 requests/s. Adding workers still reduced scan throughput.
- **Datalog point reads showed no clear gain.** C medians were 0.8–6.3%
  below the previous build. The observed ranges overlap at all four
  counts. They also overlap on Datalog A and B. The replay measures
  the combined changes and cannot isolate the compiler's contribution.
- **The scaling problem remains.** From four to eight workers, Datalog C
  fell 62.2% and Datalog E fell 39.6%. Both workloads scaled up on
  Datalevin on the same machine. These runs leave open how much time
  Javelin spends waiting on reader setup, allocation or scheduling.
  The [longer comparison](steady.md) measures those worker counts on
  warm stores and includes separate allocation and contention profiles.

The driver checked **2,880,000 timed requests** across 288 measured
phases and ran 288 warmups. The shortest measured phase lasted just
2 ms. These are short, fixed traces. The chart shows the minimum and
maximum of three observations.

## Requests per second

A and B update one field on 50% and 5% of requests, respectively.
C reads whole records. E mixes 95% ordered scans of 1–100 records
with 5% inserts. Each scan counts as one request regardless of length.
The tables show medians over three runs. Change is relative to the
preceding build. The last column gives Javelin's throughput as a
percentage of Datalevin's on the same trace.

### Datalog

| Mix | Workers | Previous Javelin | Javelin | Change | Datalevin | Javelin / Datalevin |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 1 | 4,736 | 5,114 | +8.0% | 12,814 | 39.91% |
| A | 2 | 5,466 | 5,083 | −7.0% | 22,154 | 22.95% |
| A | 4 | 8,110 | 8,785 | +8.3% | 36,400 | 24.14% |
| A | 8 | 11,290 | 12,153 | +7.6% | 64,796 | 18.76% |
| B | 1 | 40,325 | 45,362 | +12.5% | 99,939 | 45.39% |
| B | 2 | 49,302 | 48,123 | −2.4% | 164,394 | 29.27% |
| B | 4 | 54,488 | 62,869 | +15.4% | 271,813 | 23.13% |
| B | 8 | 80,069 | 78,686 | −1.7% | 426,514 | 18.45% |
| C | 1 | 304,155 | 295,884 | −2.7% | 244,738 | 120.90% |
| C | 2 | 492,490 | 488,329 | −0.8% | 435,598 | 112.11% |
| C | 4 | 431,630 | 404,563 | −6.3% | 720,589 | 56.14% |
| C | 8 | 154,780 | 153,069 | −1.1% | 1,200,156 | 12.75% |
| E | 1 | 1,698 | 4,616 | +171.8% | 7,773 | 59.39% |
| E | 2 | 1,638 | 5,995 | +266.1% | 16,109 | 37.22% |
| E | 4 | 1,681 | 4,734 | +181.6% | 25,404 | 18.63% |
| E | 8 | 1,674 | 2,859 | +70.8% | 42,712 | 6.69% |

### Key-value

| Mix | Workers | Previous Javelin | Javelin | Change | Datalevin | Javelin / Datalevin |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 1 | 6,360 | 7,059 | +11.0% | 19,523 | 36.16% |
| A | 2 | 5,651 | 6,770 | +19.8% | 32,798 | 20.64% |
| A | 4 | 7,105 | 7,802 | +9.8% | 53,913 | 14.47% |
| A | 8 | 9,021 | 10,511 | +16.5% | 79,671 | 13.19% |
| B | 1 | 20,386 | 27,928 | +37.0% | 195,018 | 14.32% |
| B | 2 | 19,551 | 26,771 | +36.9% | 257,128 | 10.41% |
| B | 4 | 18,502 | 26,203 | +41.6% | 405,928 | 6.45% |
| B | 8 | 18,090 | 25,199 | +39.3% | 405,302 | 6.22% |
| C | 1 | 27,801 | 44,611 | +60.5% | 780,290 | 5.72% |
| C | 2 | 27,274 | 40,425 | +48.2% | 1,014,212 | 3.99% |
| C | 4 | 26,070 | 36,736 | +40.9% | 2,088,500 | 1.76% |
| C | 8 | 25,720 | 36,698 | +42.7% | 3,619,254 | 1.01% |
| E | 1 | 1,276 | 6,787 | +431.7% | 23,710 | 28.63% |
| E | 2 | 1,444 | 5,654 | +291.7% | 42,889 | 13.18% |
| E | 4 | 1,142 | 3,493 | +205.9% | 64,560 | 5.41% |
| E | 8 | 551 | 2,120 | +284.4% | 108,242 | 1.96% |

## Tail latency at eight workers

Each entry is the median of three per-run 99th percentiles for the
named operation. KV scan p99 fell from 32.9 to 11.3 ms. Datalog
scan p99 fell from 15.5 to 14.4 ms. KV updates on the read-heavy B
mix took slightly longer at the tail.

| API | Mix | Operation | Previous p99 | Javelin p99 | Datalevin p99 |
| --- | --- | --- | ---: | ---: | ---: |
| Datalog | A | Update | 11,336.0 µs | 10,895.0 µs | 1,901.2 µs |
| Datalog | B | Read | 763.0 µs | 747.0 µs | 25.2 µs |
| Datalog | B | Update | 10,378.0 µs | 10,240.0 µs | 530.5 µs |
| Datalog | C | Read | 251.0 µs | 238.0 µs | 14.0 µs |
| Datalog | E | Scan | 15,515.0 µs | 14,413.0 µs | 442.7 µs |
| Datalog | E | Insert | 16,864.0 µs | 11,611.0 µs | 4,327.0 µs |
| KV | A | Update | 5,290.0 µs | 4,422.0 µs | 346.2 µs |
| KV | B | Read | 4,092.0 µs | 1,187.0 µs | 4.9 µs |
| KV | B | Update | 4,214.0 µs | 4,352.0 µs | 3,397.2 µs |
| KV | C | Read | 1,349.0 µs | 975.0 µs | 3.3 µs |
| KV | E | Scan | 32,870.0 µs | 11,318.0 µs | 220.0 µs |
| KV | E | Insert | 7,172.0 µs | 6,021.0 µs | 2,465.6 µs |

## Loading 10,000 records

These are median load times over the 48 measured stores per API and
build. Each load includes the final count check. The request timer
starts afterwards.

| API | Previous Javelin | Javelin | Change in time | Datalevin |
| --- | ---: | ---: | ---: | ---: |
| Datalog | 1,451.4 ms | 1,471.0 ms | +1.4% | 88.7 ms |
| KV | 444.0 ms | 258.1 ms | −41.9% | 155.7 ms |

## Peak physical footprint

The runner sampled each whole process every 100 ms, including startup,
loading, warmups and audits. The median peak was **15.4% lower** than
the previous build and **70.1% lower** than Datalevin. These peaks
include the driver and runtime. They cannot isolate a worker count,
operation or database cache, and short spikes can fall between samples.

| Build | First run | Second run | Third run | Median |
| --- | ---: | ---: | ---: | ---: |
| Previous Javelin | 397.0 MiB | 411.4 MiB | 394.0 MiB | 397.0 MiB |
| Javelin | 335.9 MiB | 335.9 MiB | 336.0 MiB | 335.9 MiB |
| Datalevin | 1,191.0 MiB | 1,106.1 MiB | 1,124.7 MiB | 1,124.7 MiB |

## What changed

### Datalog

The [projection compiler](../../src/javelin/query/projection.jank) selects
the executor, binds output attributes and specializes the checks for
unprojected clauses during preparation. It reuses the existing generated
tuple constructors for one to sixteen distinct fields. The generated
lookups test each field's set before unwrapping its value, so a stored
`false` survives and a missing field rejects the row. A point lookup
takes its key and entity map from the current snapshot. The plan never
caches a query result.

A prepared scan pins the [immutable view and DLMDB transaction](../../src/javelin/store.jank)
at the same revision. The lifecycle lock still protects starting and
ending the transaction. The cursor walks outside that lock. Each AVE key
ends in a 20-digit entity ID, so the scan can fetch the row without
parsing the EDN triple stored as the index value. Only complete rows
count toward the limit. An incompatible string ordering sends the query
back to the generic evaluator on the same snapshot.

A [concurrency test](../../test/jank/range_concurrency.jank) pauses a
cursor between records. A writer and a second reader must finish before
that cursor resumes. The test also checks stale views, an external commit,
close and reopen, and map growth while a reader is active.

### Key-value

The [codec](../../src/javelin/kv_codec.jank) uses tagged binary values for
common scalars and vectors of strings. Other values use EDN. The vector
decoder reads the field lengths and constructs the result in one pass.
All ten fields still reach the driver. A one-field update still decodes
and rewrites the whole vector. The format adds a header and four bytes
per field, so a record can be larger than its EDN representation.

The [KV tests](../../test/jank/kv_codec.jank) cover embedded NULs, Unicode,
truncated fields, type mismatches, legacy EDN values, updates and journal
reopen. The [compiled integer tests](../../test/jank/signed_bounds.jank)
also cover the signed key encoding used by both APIs. While testing
key-only scans we found that the older native build could emit a decimal
point in the key suffix. Javelin now flips the sign bit and formats the
unsigned integer directly. Rebuild any pre-release stores with malformed
numeric keys before using this build.

## Measurement

We ran [the preceding Javelin build](https://github.com/harismh/javelin/commit/ea35f4b3ffee58b96b4fd34491423a5466bb7aa3),
this build and [original Datalevin 1.2.11](https://github.com/datalevin/datalevin/tree/fc56446e29e0384e4ce5e373c29b6c524c263255)
on the same 14-core M4 Pro with 24 GiB and macOS 27.0.1. Both Javelin
builds used jank 0.1-alpha at `-O 3` with synchronous WAL. Datalevin
used strict WAL, Clojure 1.12.6 and GraalVM Community JDK 25.0.2 with
`-Xmx4g`, result caching and background sampling disabled.

Each of the three rounds ran one process per engine, one at a time.
The order rotated so each build ran first, second and last once. Every
process replayed the four mixes at 1, 2, 4 and 8 workers through both
APIs. For each case, a 1,000-request warmup and a 10,000-request
measurement used separate stores, each loaded with 10,000 records in
batches of 100. Each record has ten 100-byte fields. The Datalog path
uses ordinary transactions and no imported columns.

The [manifest](results/2026-12-13/projections/manifest.json) includes the
worker counts and input checksums. All 16 traces at one and eight
workers, the initial records and the generator match the
[batching replay](batching.md). The two- and four-worker inputs were
generated with the same seed. Traces differ across worker counts. At a
given count every engine and round gets exactly the same trace.
[Source hashes](results/2026-12-13/projections/source-sha256.csv)
cover the concatenated `.jank` files under `src` in sorted path order.

[The driver](ycsb_bench.cljc) times from worker release to completion,
including result materialization and shape checks. Loading, preparation
and [final audits](README.md#measurement-and-checks) are outside that
interval. The audits check every final field, record count, ordered scan
membership and durable journal position. For concurrent updates to a
field, a participating worker's last write is an acceptable final value.
This check cannot establish linearizability.

### Reproduction

Follow the [setup steps](README.md#reproduce) through JVM compilation.
Keep `$work` and `$tree` and allow about 24 GiB for scratch databases
and builds. From the repository root, run the following commands.

```sh
suite=benchmarks/ycsb
mkdir "$work/before" "$work/javelin"
git archive ea35f4b3 src | tar -xf - -C "$work/before"
script/build-jank-benchmark ycsb "$work/before/src" "$work/before"
script/build-jank-benchmark ycsb "$PWD/src" "$work/javelin"
python3 -B "$suite/benchmark.py" prepare "$work/prepared" --tree "$tree" \
  --workloads a b c e --widths 1 2 4 8 --rounds 3 --baseline
python3 -B "$suite/benchmark.py" compare "$work/prepared" --tree "$tree" \
  --binary "$work/javelin/ycsb-bench" --before-binary "$work/before/ycsb-bench"
```

To verify the recordings and regenerate the chart offline, run the
commands below. Only the second command requires Matplotlib.

```sh
results=benchmarks/ycsb/results/2026-12-13/projections
python3 -B benchmarks/ycsb/benchmark.py verify "$results"
python3 -B "$results/plot.py"
```
