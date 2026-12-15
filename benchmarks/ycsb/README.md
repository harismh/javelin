# Embedded YCSB workloads

This benchmark compares Javelin on jank and Datalevin 1.2.11 on the JVM.
Both run the same [driver](ycsb_bench.cljc) against local databases with
write-ahead logging enabled. The tests exercise individual records,
ordered scans and contention on a shared handle. The Datalog store starts
with ordinary transactions and uses no imported columns.

The [M0 contention experiments](m0.md) compare two changes to prepared
Datalog reads, bounded reader reuse for KV and the phases of a durable
write. The matched Datalog C comparison returns vectors on both engines.
Javelin's callback measurements are separate.

The [Datalog write comparison](application.md) repeats A and B with
2, 4 and 8 workers on two Javelin builds and Datalevin. A separate
trace measures the cost of resolving an update, maintaining indexes
and persisting a row within each write batch.

The [data-file sync experiment](sync.md) counts the pages DLMDB writes
per commit group and times the following `fsync`. It includes an
independent file test and whole-disk measurements on macOS.

The [eight-worker follow-up](pages.md) compares scalar transactions and
in-memory index maintenance on A and B. It also tests whether clustering
row updates saves pages once the cost of merging them is included.
The [journal and data sync trace](io-stalls.md) checks whether a separate
process writing another file on the same volume stalls at the same time.

The [M1 revision experiment](revisions.md) compares retaining an
intermediate report with writing logical versions of rows and AVE
entries. It uses its own trace and synchronous local commits.

The [steady-state comparison](steady.md) runs A, B, C and E on warm
stores at **2, 4 and 8 workers**. It measures both APIs for 15 seconds
per case after a five-second warmup and reports throughput, tail latency
and CPU time. The [Datalog C sweep](steady.md#datalog-c-from-1-to-14-workers)
measures point reads at every worker count from **1 to 14**. Both engines
reuse query input vectors and validate all ten fields on each read.
The [driver and result allocation comparison](point-consumer.md) separates
the cost of running the trace from building the Datalog result vector.
Separate diagnostics cover [allocation per request](allocator/README.md)
and [where workers wait](contention/prepared-runtime.md).

The [fixed-length prepared replay](projections.md) compares compiled projections,
concurrent range reads and binary KV values against the preceding Javelin
build and original Datalevin. It covers A, B, C and E through both Datalog
and KV at **1, 2, 4 and 8 workers**, with three runs per configuration.
Earlier experiments measured [concurrent write batching](batching.md)
and [journal encoding and transaction report costs](writes.md).

The [snapshot measurements](lifecycle.md) compare three ways to read a
snapshot at every worker count from 1 to 8. With an atomic handoff of
the DLMDB reader slot, fresh reads peaked at 938,142 per second with six
workers. In that earlier snapshot test, throughput at eight workers
trailed four on all three paths.

Earlier experiments cover [reader slot reuse](reader-reuse.md),
[scaling to 14 workers and allocator choices](scaling.md),
[unique key lookups and prepared workloads A, C and E](identity.md)
and [tuple construction and dispatch](allocations.md).

## Results

In the original six-workload run, Datalevin completed more requests per
second in **all 24 comparisons**.
Javelin used **392 MiB** at peak versus **1,119 MiB** for Datalevin, a
65.0% smaller process footprint across the complete run. The tables show
requests per second with **1** and **8** workers. Higher is better.

### Datalog

| Workload | Javelin 1 | Datalevin 1 | Javelin 8 | Datalevin 8 |
| --- | ---: | ---: | ---: | ---: |
| A | 4,770 | 15,609 | 4,627 | 58,215 |
| B | 22,505 | 102,799 | 22,024 | 403,099 |
| C | 39,472 | 253,969 | 35,867 | 956,301 |
| D | 18,158 | 101,471 | 17,872 | 208,392 |
| E | 1,245 | 8,251 | 1,228 | 40,850 |
| F | 4,189 | 24,493 | 4,065 | 94,818 |

### Key-value

| Workload | Javelin 1 | Datalevin 1 | Javelin 8 | Datalevin 8 |
| --- | ---: | ---: | ---: | ---: |
| A | 6,965 | 20,119 | 6,705 | 63,947 |
| B | 22,118 | 189,163 | 20,213 | 451,550 |
| C | 30,029 | 740,860 | 26,052 | 3,610,055 |
| D | 21,348 | 172,760 | 21,071 | 310,015 |
| E | 1,303 | 23,564 | 1,268 | 120,752 |
| F | 5,592 | 27,311 | 6,453 | 91,151 |

[Per-operation rates and p50, p95 and p99 latencies](results/2026-12-13/summary.csv) ·
[Javelin phases](results/2026-12-13/javelin.csv) ·
[Datalevin phases](results/2026-12-13/datalevin.csv) ·
[Javelin footprint](results/2026-12-13/javelin-memory.csv) ·
[Datalevin footprint](results/2026-12-13/datalevin-memory.csv)

We ran the engines separately on December 13, 2026, on a 14-core
Apple M4 Pro with 24 GiB of memory and macOS 27.0.1. Datalevin used
Clojure 1.12.6 and GraalVM Community JDK 25.0.2 with a 4 GiB heap limit.
Javelin used jank 0.1-alpha compiled at `-O 3`.
The tables use the final native replay and the original Datalevin
recording from the same traces. Each engine completed **240,000 timed
operations** and 24,000 warm-up operations. Each case has a single
measured pass. The shortest pass
took only 2.77 ms, so the rates describe this replay and can vary with
scheduling, compilation and garbage collection. Longer runs are needed
to estimate sustained throughput.

### What the run exposed

The [snapshot experiment](snapshots.md) varies only how the Datalog
query gets its database view. It uses one, two, four and eight workers
and repeats each measurement three times.

Workload C only reads records. In an [earlier native run](results/2026-12-13/javelin-before.csv)
using the same inputs, every fresh query decoded the database header.
Javelin now checks the DLMDB transaction ID and reuses the current
snapshot when it is unchanged. A new publication invalidates that check.
For KV point reads the engine can decode the copied payload after
releasing the database lock.

| Workload C | Earlier reads/s | Final reads/s | Earlier p99 | Final p99 |
| --- | ---: | ---: | ---: | ---: |
| Datalog, 1 worker | 11,142 | 39,472 | 100 µs | 34 µs |
| Datalog, 8 workers | 10,714 | 35,867 | 9,364 µs | 498 µs |
| KV, 1 worker | 29,609 | 30,029 | 41 µs | 42 µs |
| KV, 8 workers | 27,640 | 26,052 | 5,266 µs | 676 µs |

Single-worker Datalog throughput rose **3.54×**. Eight-worker KV
throughput fell 5.7% even as its p99 latency improved. Neither API
scaled to eight workers on this workload. This replay predates the
changes to reader lifetimes and snapshot publication.

In a separate [single-worker diagnostic](#repeating-the-read-diagnostic),
the median time per `d/db` call on an unchanged store fell from
**101.35 µs** to **38.63 µs**. Fresh prepared point reads went from
**108.04 µs** to **45.81 µs**. These are medians of three JIT loop times
divided by 10,000, recorded [before](results/2026-12-13/read-costs-before.ednl)
and [after](results/2026-12-13/read-costs.ednl) the change. The main tables use
ahead-of-time builds.

Workload E exposed an additional cost. A commit between snapshot selection
and the range seek could force a full evaluation of a prepared scan. The
[projection planner](../../src/javelin/query/projection.jank) now keeps the
two steps together for fresh prepared reads. A caller passing a pinned
view keeps that revision. The final eight-worker Datalog scan mix took
8.14 s in Javelin and 0.245 s in Datalevin.

## Workloads

Every record has a hashed string key and ten 100-byte ASCII fields.
Reads return all ten fields. Updates replace one randomly chosen field.
The table gives the request probabilities. The
[recorded counts](results/2026-12-13/summary.csv) vary with the seed.

| Workload | Requests | Key selection |
| --- | --- | --- |
| A | 50% reads, 50% updates | Scrambled Zipfian |
| B | 95% reads, 5% updates | Scrambled Zipfian |
| C | 100% reads | Scrambled Zipfian |
| D | 95% reads, 5% inserts | Reads favor recent inserts |
| E | 95% scans, 5% inserts | Scrambled Zipfian |
| F | 50% reads, 50% read-modify-writes | Scrambled Zipfian |

E scans 1–100 records in ascending key order, including the starting key.
F reads all fields and then independently writes one field. Other workers
may interleave their own operations between those two calls.

The KV version stores the payload as a vector and uses a prepared point
lookup, `update-kv` and `get-first-n`. Datalog uses one entity per record
with a unique indexed key and ten unindexed attributes. It prepares the
tuple and range queries once per database, disables Datalevin's result
cache and uses `transact-ack!` for writes. Each measured insert or update
is one API call. The engines can group concurrent writes differently.

## Measurement and checks

- [Generation](generate.clj) calls the original [Datalevin workload
  functions](https://github.com/datalevin/datalevin/blob/fc56446e29e0384e4ce5e373c29b6c524c263255/benchmarks/ycsb-bench/src/ycsb_bench/workload.clj)
  with seed 17. Both engines replay the same keys, values, scan lengths
  and operations for a given workload and worker count. The
  [manifest](results/2026-12-13/manifest.json) pins the trace hashes.
- Each engine runs in one process. Each API, workload and worker count
  gets a 1,000-request warm-up and a 10,000-request measurement on
  separate, freshly loaded databases of 10,000 records. Load batches
  contain 100 records. Loading, preparation and final checks are outside
  request timing.
- A single worker takes the entire trace in order. With `n` workers,
  worker `i` takes positions `i`, `i + n`, `i + 2n` and so on. A worker
  that needs an inserted key waits until its insert succeeds. Other
  committed inserts can appear in a concurrent scan. Generating requests
  in advance changes the timing and the definition of recency relative
  to live generation in the upstream suite.
- Throughput divides completed requests by wall time from releasing the
  workers until they all finish. Individual latencies include result
  materialization and shape checks. Waiting for a key dependency affects
  throughput only. Percentiles use nearest rank. The native monotonic
  clock reports times in whole microseconds on this machine.
- Reads check field sizes, and scans check the inclusive first key,
  strict ordering and page size. After every phase the driver reads back
  **every record** and checks the count and all field values. For a
  contested field, the last write from any participating worker is a
  possible winner. This check cannot establish linearizability. E also
  checks the entire ordered keyspace page by page after all workers stop.
- Both stores use a 4 GiB initial map. Datalevin requests strict WAL and
  Javelin uses its synchronous journal. Their [data-file sync policies](sync.md#what-each-engine-syncs)
  differ. Javelin syncs DLMDB on each commit group. Datalevin enables
  `:nosync` on its native store with WAL enabled. The driver checks that the
  durable log position covers the last committed position in each store.
  This run does not test recovery from power failure.
- The [runner](benchmark.py) samples the launched process's macOS
  physical footprint every 100 ms from startup through the final audit.
  It includes generated data retained in memory and garbage collection.
  Clean file-backed pages generally fall outside this measure.

## Reproduce

Use the [Javelin toolchain](../../examples/jank/README.md), Clojure CLI,
JDK 25 and Python 3 on macOS. Run at the repository root with full Git
history and about 4 GiB of scratch space. The pinned export supplies the JVM engine and generator.

```sh
script/build-jank-benchmark ycsb
work=$(mktemp -d "$PWD/target/jank/ycsb-run.XXXXXX")
tree="$work/src-tree"
mkdir "$tree"
git archive fc56446e29e0384e4ce5e373c29b6c524c263255 \
  src resources deps.edn build.clj project.clj | tar -xf - -C "$tree"
(cd "$tree" && clojure -T:build compile-java)
driver=benchmarks/ycsb/benchmark.py
python3 -B "$driver" prepare "$work" --tree "$tree"
python3 -B "$driver" datalevin "$work" --tree "$tree"
python3 -B "$driver" javelin "$work"
python3 -B "$driver" verify "$work"
```

For a smoke test, add `--records 128 --warmup 24 --ops 100` to `prepare`.
The default uses one and eight workers. To include the intermediate
counts, pass `--widths 1 2 4 8` to `prepare`. Later steps read the worker
counts from the manifest.
The [recordings](results/2026-12-13) include phase timings, record counts,
log positions, process memory samples and compressed per-request latencies
in trace order. In the summary, `all` gives total throughput. Each operation
row divides its own request count by the same full phase duration.
The following command rebuilds the summary and checks the
case sequence, operation agreement, sample counts and durable positions
without either runtime. Full field checks take place during replay.

```sh
python3 -B benchmarks/ycsb/benchmark.py verify benchmarks/ycsb/results/2026-12-13
```

### Repeating the read diagnostic

Run this after the native replay. The diagnostic uses copies of the
read-only workload's two databases. It verifies that the KV and Datalog
lookups return identical fields for every key. It then alternates the order
of five loops, discarding the first round for warm-up. Times cover 10,000
calls each. The snapshot refresh loop checks the revision on each call.
The decode loop parses pre-encoded values without touching the database.

```sh
copies=$(mktemp -d "$work/diagnostic.XXXXXX")
cp -Rc "$work/javelin/kv-c-1-measured" "$work/javelin/datalog-c-1-measured" "$copies/"
JANK_MODULE_PATH="$PWD/benchmarks/ycsb" script/jank -O 3 run benchmarks/ycsb/read_costs.jank -- \
  "$work/inputs/c-1-measured.edn" "$copies" > "$work/read-costs.ednl"
```
