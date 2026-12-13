# Batched loads and individual writes on YCSB

Javelin took **26.2% less time to load Datalog records** and **34.4%
less time to load KV records** than the previous build. Those loads
commit 100 records at a time. Individual updates did not see the same
benefit. At eight workers, throughput on the 50% update mix fell **14.6%**
for Datalog and **4.7%** for KV.

Original Datalevin led **15 of 16** throughput comparisons. Javelin led
single-worker Datalog reads with 284,762 requests/s against 237,412.
At eight workers, Datalevin handled **9.7×** as many Datalog requests
per second on A. Its [journal positions](#what-the-log-tells-us) show
how much work it can combine when several writes arrive together.

![Median and range of requests per second for both APIs and worker counts](results/2026-12-13/writes/throughput.svg)

## Results

Request rates and latency are medians of three [runs](results/2026-12-13/writes/rounds.csv).
Change compares the two Javelin builds. The shortest measured phase lasted
3.05 ms. These are short replays, so scheduler and runtime effects can
move the medians. The [per-operation results](results/2026-12-13/writes/summary.csv)
also give p50, p95 and p99 latency.

### Requests per second

#### Datalog

| Mix | Workers | Previous Javelin | Javelin | Change | Datalevin |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 1 | 4,904 | 4,709 | −4.0% | 9,667 |
| A | 8 | 4,969 | 4,244 | −14.6% | 41,131 |
| B | 1 | 43,353 | 42,562 | −1.8% | 74,465 |
| B | 8 | 44,079 | 41,205 | −6.5% | 238,205 |
| C | 1 | 293,988 | 284,762 | −3.1% | 237,412 |
| C | 8 | 142,519 | 123,834 | −13.1% | 847,715 |
| E | 1 | 1,687 | 1,666 | −1.3% | 7,412 |
| E | 8 | 1,619 | 1,621 | +0.1% | 39,739 |

#### Key-value

| Mix | Workers | Previous Javelin | Javelin | Change | Datalevin |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 1 | 5,858 | 6,048 | +3.2% | 14,118 |
| A | 8 | 6,136 | 5,846 | −4.7% | 51,227 |
| B | 1 | 19,776 | 17,735 | −10.3% | 140,912 |
| B | 8 | 16,162 | 14,978 | −7.3% | 458,350 |
| C | 1 | 26,941 | 27,541 | +2.2% | 688,563 |
| C | 8 | 19,805 | 19,944 | +0.7% | 2,715,424 |
| E | 1 | 1,200 | 1,268 | +5.6% | 21,507 |
| E | 8 | 496 | 497 | +0.1% | 107,276 |

The two Javelin builds' ranges overlapped on eight-worker Datalog A
(4,439–5,013 before and 4,159–5,035 after). Read-only Datalog C also
fell 13.1% at that width. The three runs cannot isolate the effect of
encoding a single frame. The decline in eight-worker KV A was more
consistent. All three new rates fell below all three previous rates.

### Write latency

These are the medians of each run's 99th percentile at **eight workers**.
They cover only the named operation. A contained 5,025 updates per run,
B contained 513 updates and E contained 500 inserts.

| API | Mix | Operation | Previous p99 | Javelin p99 | Datalevin p99 |
| --- | --- | --- | ---: | ---: | ---: |
| Datalog | A | Update | 14,087 µs | 14,644 µs | 700.7 µs |
| Datalog | B | Update | 13,026 µs | 13,814 µs | 1,836.0 µs |
| Datalog | E | Insert | 15,463 µs | 14,840 µs | 1,510.2 µs |
| KV | A | Update | 4,904 µs | 5,255 µs | 471.5 µs |
| KV | B | Update | 1,612 µs | 3,557 µs | 508.4 µs |
| KV | E | Insert | 6,169 µs | 6,944 µs | 1,166.0 µs |

On Datalog A, the 5,025 updates accounted for 2,132 completed updates/s
in Javelin and 20,669 in Datalevin over the full mixed phase. Scans
dominated E. At eight workers, a Datalog scan took a median of 4,259 µs
in Javelin and 156 µs in Datalevin. Javelin's
[prepared range query](../../src/javelin/query/projection.jank) holds
the store lock while selecting a fresh view and running the seek.

### Loading 10,000 records

The table takes the median of 24 measured-phase loads per API and build.
The timer covers 100 batches of 100 records and the initial count check.
Every updated Javelin load finished faster than every previous load
for the same API.

| API | Previous Javelin | Javelin | Time saved | Datalevin |
| --- | ---: | ---: | ---: | ---: |
| Datalog | 1,994.1 ms | 1,472.1 ms | 26.2% | 96.2 ms |
| KV | 680.8 ms | 446.4 ms | 34.4% | 167.7 ms |

Peak sampled physical footprint across the three processes for each
build was **363.7 MiB** for Javelin, **428.6 MiB** for previous Javelin
and **1,092.9 MiB** for Datalevin. Samples cover startup through the
final audit at 100 ms intervals, including loading and both APIs.

## What changed

The [journal encoder](../../src/javelin/wal_frame.jank) now appends the
sequence number and mutations into one buffer, fills in the checksum
and passes the bytes directly to the writer. It still writes JVW1
frames and calls `fsync` before DLMDB commits. Both APIs use this path.

For Datalog, local `d/transact-ack!` skips constructing a transaction
report that the caller would discard. It uses the same
[transaction function](../../src/javelin/store.jank) as `d/transact!`
for validation, rollback, persistence and publication. A successful
standalone write publishes an immutable snapshot after commit.

### What the log tells us

With one worker, workload A made 4,981 updates and both Datalog engines
advanced their logs by 4,981 positions. At eight workers the trace made
5,025 updates. Javelin advanced by 5,025 positions in each run.
Datalevin advanced by **659, 656 and 662**. Its
[local transaction path](https://github.com/datalevin/datalevin/blob/fc56446e29e0384e4ce5e373c29b6c524c263255/src/datalevin/conn.clj#L724-L768)
can combine concurrent requests. The median works out to about **7.6
updates per log position**.

To estimate the log growth due to updates, subtract the final committed
sequence number for read-only C from A in the same process, API and
worker count. Both start with identical loads. The `verified` rows in
[Javelin](results/2026-12-13/writes/javelin-1.csv) and
[Datalevin](results/2026-12-13/writes/datalevin-1.csv) give committed
and durable positions in the last two fields. These positions do not
count system calls or isolate the cost of flushing.

The next write experiment should let a single writer drain a bounded
batch of already waiting requests, keep each caller's outcome separate
and acknowledge success only after durable commit. Compare with the
single-request path under A and B. Check single-worker latency, rollback
and recovery as well as eight-worker throughput. C and E also expose
read costs that batching alone cannot address.

## Measurement

On December 13, 2026 we ran the [shared driver](ycsb_bench.cljc)
on a 14-core M4 Pro with 24 GiB running macOS 27.0.1. Both Javelin
builds used jank 0.1-alpha at `-O 3`. [Datalevin 1.2.11](https://github.com/datalevin/datalevin/tree/fc56446e29e0384e4ce5e373c29b6c524c263255)
used Clojure 1.12.6 on GraalVM Community JDK 25.0.2 with `-Xmx4g`,
strict WAL, result caching disabled and background sampling off.

We ran one process at a time. Each build ran first, second and last once.
The first round ran Datalevin, [previous Javelin](https://github.com/harismh/javelin/commit/6d95a4205f4e314681d08ff3d587f7c0fc3a0242)
and then Javelin. The second started with previous Javelin and the third
with Javelin. The [source fingerprints](results/2026-12-13/writes/source-sha256.csv)
cover the concatenated `.jank` files under `src` in sorted path order.

- The [manifest](results/2026-12-13/writes/manifest.json) pins the same seed-17
  inputs as the [original run](results/2026-12-13/manifest.json) for A, B, C
  and E. The base has 10,000 records with ten 100-byte fields each.
  A updates one field on half its requests, B on 5%. C only reads.
  E scans 1–100 records on 95% of requests and inserts on the rest.
- Every API, workload and worker count gets a 1,000-request warm-up and
  a 10,000-request measurement, each on a freshly loaded database.
  Throughput covers worker release through the last completion, including
  per-request checks. Loading, preparation and final audits are separate.
- Datalog uses prepared point and range queries on ordinary stores and
  `transact-ack!` for writes. KV uses prepared point reads, `update-kv`
  and `get-first-n`. These requests use no imported columns. The
  [compiled minimum experiment](../stats-ceb/README.md#compiled-filtered-minima)
  and [longer snapshot tests](lifecycle.md) measure different paths.
- The [audits](README.md#measurement-and-checks) check final field values,
  record counts, scan ordering and durable journal positions. They allow
  any participating worker's last value for a contested field. They do
  not establish linearizability or simulate a power failure.

## Reproduce

Follow [the setup instructions](README.md#reproduce) through JVM
compilation, keeping `$work` and `$tree`. Allow about 12 GiB for the
builds and all nine processes' databases. Run from the repository root.

```sh
suite=benchmarks/ycsb
mkdir "$work/before" "$work/javelin"
git archive 6d95a420 src | tar -xf - -C "$work/before"
script/build-jank-benchmark ycsb "$work/before/src" "$work/before"
script/build-jank-benchmark ycsb "$PWD/src" "$work/javelin"
python3 -B "$suite/benchmark.py" prepare "$work/prepared" --tree "$tree" \
  --workloads a b c e --rounds 3 --baseline
python3 -B "$suite/benchmark.py" compare "$work/prepared" --tree "$tree" \
  --binary "$work/javelin/ycsb-bench" --before-binary "$work/before/ycsb-bench"
```

To verify the [saved recordings](results/2026-12-13/writes) and regenerate
the tables offline, run the first command below. The second redraws the
chart with Matplotlib.

```sh
results=benchmarks/ycsb/results/2026-12-13/writes
python3 -B benchmarks/ycsb/benchmark.py verify "$results"
python3 -B "$results/plot.py"
```
