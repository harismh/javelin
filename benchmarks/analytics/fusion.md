# Operator fusion on TPC-H and SNB data

**Fusion reduced the median five-query pass from 1,436 ms to 48 ms**
on December 16, 2026. The same Javelin executable ran both configurations.
Datalevin took **224 ms**. Javelin had the lowest median for each query.

**Datalevin finished all nine repeat passes in less total query time.**
Seven Javelin passes took 45–50 ms each. Two took over a second each,
both in trial 2. The collector accounted for 2.13 s of Javelin’s 2.56 s
total. Datalevin took 2.16 s. All 180 executions, including first calls,
passed the answer checks.

[Raw results](fusion.csv) · [Run hashes](fusion-hashes.json) ·
[Pilot results](fusion-pilot.csv) ·
[Operator design](../../doc/adr/0017-compiled-operators.md#fusing-arithmetic-and-aggregation)

## Repeat passes

Each pass adds the five query durations, including time in the collector.
The median and total use all nine repeat passes per configuration.
First calls appear separately below.

| Engine | Trial 1 (ms) | Trial 2 (ms) | Trial 3 (ms) | Median pass (ms) | All 9 passes (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Javelin | 47.70, 47.12, 45.94 | 1,102.06, 1,130.57, 49.19 | 49.03, 47.98, 45.25 | 47.98 | 2,564.85 |
| Unfused | 7,938.65, 7,867.16, 7,056.96 | 1,361.67, 1,436.32, 1,388.58 | 1,424.55, 1,401.02, 1,453.68 | 1,436.32 | 31,328.60 |
| Datalevin | 260.96, 199.92, 211.65 | 250.14, 271.69, 211.60 | 311.72, 224.39, 217.78 | 224.39 | 2,159.85 |

Fusion improved Javelin’s median pass by **29.94×** and its cumulative
query time by **12.21×**. The three trials show how much the result can
change between processes. They are too short to estimate sustained
throughput or a tail latency percentile.

### Individual queries

Times show the median and range of nine calls in milliseconds. Speedup
divides Javelin’s unfused median by its fused median.

| Query | Fused (ms) | Unfused (ms) | Speedup | Datalevin (ms) |
| --- | ---: | ---: | ---: | ---: |
| TPC-H Q1 | 12.62 (12.32–13.41) | 614.52 (568.11–3,041.39) | 48.71× | 37.91 (31.06–93.68) |
| TPC-H Q3 | 6.18 (5.97–6.52) | 69.85 (68.54–112.97) | 11.31× | 7.36 (6.89–10.58) |
| Two hops · degree 21 | 5.99 (5.29–1,056.78) | 30.24 (28.50–69.29) | 5.05× | 11.45 (8.45–19.14) |
| Two hops · degree 920 | 10.70 (9.66–12.30) | 219.40 (178.10–1,847.86) | 20.51× | 41.46 (32.46–52.07) |
| Three hops · degree 21 | 12.38 (11.88–1,094.08) | 501.70 (481.15–2,963.53) | 40.52× | 120.37 (113.93–146.07) |

Q1 computes eight aggregates across 59,307 qualifying lines. Q3
follows references from lines to orders and customers, and only 356
lines reach the revenue sum. Q3 had the smallest margin over Datalevin.
The two-hop cases use the same form and different people. The three-hop
query counts paths by destination city.

### Managed allocation

Median allocation per five-query pass fell **98.48%**, from **4,004.64 MB**
to **60.75 MB**. The values below are median changes in
`GC_get_total_bytes` per query in decimal MB. They exclude native memory,
including the batch buffer and the group table. Peak footprint and JVM
allocation were outside this experiment.

| Query | Input rows | Fused (MB) | Unfused (MB) | Reduction | Fused bytes per row |
| --- | ---: | ---: | ---: | ---: | ---: |
| TPC-H Q1 | 59,307 | 5.46 | 1,649.29 | 99.67% | 92.0 |
| TPC-H Q3 | 356 | 4.94 | 129.15 | 96.17% | 13,888.4 |
| Two hops · degree 21 | 7,325 | 15.46 | 94.52 | 83.65% | 2,109.9 |
| Two hops · degree 920 | 55,357 | 22.48 | 592.13 | 96.20% | 406.1 |
| Three hops · degree 21 | 146,317 | 12.42 | 1,539.55 | 99.19% | 84.9 |

Each per-row figure divides the whole query’s allocation by the number of
qualifying rows entering the reducer. It includes planning, scanning and
result construction. Q3 pays those costs across comparatively few matches.

### Garbage collection

Totals cover the nine repeat calls for each case. The driver records the
interval from `GC_EVENT_START` to `GC_EVENT_END` using the same monotonic
clock as the query. This measures collection duration, including work
outside the stop-the-world phase. During validation the collector’s
built-in cumulative timer sometimes exceeded the full elapsed time of a
forced collection, so we used event timestamps instead.

| Query | Fused collections | Fused GC (ms) | Unfused collections | Unfused GC (ms) |
| --- | ---: | ---: | ---: | ---: |
| TPC-H Q1 | 0 | 0.00 | 23 | 7,989.73 |
| TPC-H Q3 | 0 | 0.00 | 1 | 40.27 |
| Two hops · degree 21 | 1 | 1,050.16 | 1 | 38.49 |
| Two hops · degree 920 | 0 | 0.00 | 10 | 4,307.88 |
| Three hops · degree 21 | 1 | 1,079.48 | 21 | 7,968.17 |

The 1,057 ms two-hop call included 1,050 ms of collection. The 1,094 ms
three-hop call included 1,079 ms. The counters tell us when the runtime
collected, but they cannot identify which earlier allocations triggered
it. A longer run should measure retained heap after opening the snapshot
and track how much live data the collector scans on each cycle.

### First pass

The table shows the median of the three first passes for each case.
Only Q1 ran first in each process. The second two-hop case reuses the
same query form with a different starting vertex.

| Query | Fused (ms) | Unfused (ms) | Datalevin (ms) |
| --- | ---: | ---: | ---: |
| TPC-H Q1 | 13.31 | 597.60 | 194.61 |
| TPC-H Q3 | 6.55 | 68.98 | 57.15 |
| Two hops · degree 21 | 41.78 | 29.45 | 82.27 |
| Two hops · degree 920 | 11.32 | 218.45 | 117.99 |
| Three hops · degree 21 | 12.60 | 492.00 | 232.16 |

## Earlier analytics pilot

The [original eight cases](README.md) use separate stores and a different
protocol. Each measured pass starts a fresh process and runs all eight
queries in file order. These are medians and ranges across three passes.
The pilot checks that the existing specialized operators still run,
including the filtered sum, existence check and packed triangle count.

| Query | Javelin (ms) | Datalevin (ms) |
| --- | ---: | ---: |
| TPC-H Q4 | 589.040 (211.702–679.120) | 73.855 (71.747–74.990) |
| TPC-H Q6 | 1.822 (1.787–1.831) | 30.189 (29.022–32.002) |
| Paged minimum | 2.004 (1.968–2.006) | 41.340 (35.874–42.170) |
| Top customers by orders | 5.137 (5.016–5.242) | 21.131 (21.108–23.061) |
| SNB IS1 | 0.310 (0.306–0.313) | 6.988 (6.966–7.109) |
| SNB IS3 | 0.724 (0.711–0.750) | 8.454 (8.353–8.732) |
| Top people by degree | 2.290 (2.159–2.296) | 25.287 (21.049–27.362) |
| Top triangle counts | 11.039 (11.034–11.296) | 307.744 (221.181–318.463) |

Q4 ran first in every full pass. The existing existence operator
recorded a collection on all three calls. In a separate one-query
process, Javelin took 32.47 ms on its first call and a median **4.68 ms**
on calls 2–5, which saw no collections. Datalevin took 71.63 ms and
**7.17 ms**, respectively. The pilot records collection counts only,
so it cannot isolate how much time those collections took.

The 32 KiB spill checks wrote eight sorted runs for orders and seven
for triangles. Both returned the same results as the default budget.
These checks and the isolated calls are separate from the table.

## How to read this comparison

We used the [same four Datalog forms](composition.edn), parameters and
933,822 facts as the [first experiment](composition.md#what-was-held-out).
The engine and query files were fixed before timing. These queries were
known during development. This run measures the effect of fusion on those
cases. It does not establish how often new workloads will qualify.

- **Javelin** sends batches of up to 4,096 typed rows to a reducer that
  evaluates integer expressions and updates all aggregates in one loop.
  The scan and the reduction share a reusable buffer. The planner checks
  that the query preserves the unique row key before using this path.
- **Unfused** runs the same executable and store with only `fusion/plan`
  disabled. It uses the [row implementation](../../src/javelin/query/aggregate.jank)
  from `5203daff`. This is a fresh measurement. The earlier experiment
  disabled the entire composition planner for its control.
- **Datalevin** uses [the original source](https://github.com/datalevin/datalevin/tree/fc56446e29e0384e4ce5e373c29b6c524c263255)
  on OpenJDK 25.0.2 with a 5 GiB heap limit. The [JVM driver](datalevin.clj)
  disables result caching and background sampling.

The [runner](composition.py) rotates which configuration goes first
across three trials. Each configuration starts a fresh process per
trial and runs all five cases four times on one open snapshot. The first
pass starts with Q1, then each pass rotates the starting case by one.
The [native driver](composition_bench.jank) checks the selected kernel
and fails if the measured fused query retries through the row path.
Both native configurations reject fallback to the general evaluator.

Each timer covers planning, `d/q` and realization of the result vector.
Building the executable, loading, compaction, opening the database,
checking answers and explaining plans are outside the timer. Both
drivers verify the ordered rows against SQLite. Only double-valued
JVM averages allow one unit in the last place. The [input builder](prepare_composition.py)
calculates the number of rows entering each aggregate from the SQL
groups before the result limit. That number is used only for reporting.

The machine was a 14-core Apple M4 Pro with 24 GiB on macOS 27.0.1.
Javelin used jank 0.1-alpha compiled ahead of time at `-O 3`. These
are local measurements of two TPC-H queries at SF 0.01 and custom graph
queries on LDBC SNB Interactive v1 SF 1 data.

## Reproduce

Follow the [composition setup](composition.md#reproduce) through the
Java build, using this revision. Replace the last command with the
following invocation in the same shell.

```sh
python3 "$bench/composition.py" "$work/data" "$work/datalevin" "$work/results" --fusion
```

The [pilot setup](README.md#reproduce) uses a separate working directory
and the smaller SNB dataset. After building the current analytics driver
and Java classes, run the following command without the historical
triangle control.

```sh
python3 "$bench/benchmark.py" "$data" "$work/datalevin" "$work/pilot.csv"
```
