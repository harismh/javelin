# Snapshot memory and collection latency

On December 16, 2026, Javelin took **3.66 s** of query time for 80 repeat
passes of the five-query workload. Datalevin took **16.04 s** and the
previous Javelin build (`62088e9f`) took **23.13 s**. The default Javelin
connection used **77.2% less total query time than Datalevin** and had a
median sampled peak footprint of **276 MB** against **1,266 MB**.

The largest change came from checking the number of facts **before**
timing. That check used to allocate 2.39 GB and leave the collector with
work to do during later queries. Replacing just the count brought the
previous engine down to **4.29 s**. Ranking groups before constructing
rows reduced the allocation inside the queries themselves.

[Query timings](heap.csv) · [Controls](heap-controls.csv) ·
[Process peaks](heap-footprint.csv) · [Heap samples](heap-samples.csv) ·
[Eight-case pilot](heap-pilot.csv) · [Run hashes](heap-hashes.json)

## Repeat passes

![Cumulative query time across four independent trials. The earlier Javelin build has large jumps in trials one, two and four.](heap.svg)

Each pass adds the five query durations, including any collection during
a call. **Before** and **Javelin** both use ordinary connections. **Scoped**
holds one read-only column view for the workload. Only the last column
below includes initial passes.

| Engine | Median (ms) | p95 (ms) | Slowest (ms) | 80 passes (s) | First pass median (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Javelin | 42.10 | 55.15 | 55.73 | 3.658 | 41.95 |
| Javelin `62088e9f` | 47.34 | 1,146.32 | 1,183.17 | 23.127 | 485.07 |
| Datalevin | 196.15 | 231.06 | 352.50 | 16.037 | 699.75 |
| Javelin scoped | 29.12 | 30.74 | 37.07 | 2.363 | 30.22 |

The four Javelin trials took 0.910–0.919 s each for 20 repeats. The
earlier build ranged from 0.937 to 9.799 s. It had a competitive median
in the [shorter run](fusion.md), where two long collections accounted for
most of its cumulative query time.

### Median query time

| Query | Javelin (ms) | Before (ms) | Datalevin (ms) | Scoped (ms) |
| --- | ---: | ---: | ---: | ---: |
| TPC-H Q1 | 12.68 | 12.35 | 31.39 | 10.87 |
| TPC-H Q3 | 6.28 | 6.17 | 6.06 | 4.65 |
| Two hops · degree 21 | 4.23 | 6.04 | 8.26 | 1.05 |
| Two hops · degree 920 | 6.91 | 10.39 | 33.26 | 3.59 |
| Three hops · degree 21 | 11.84 | 12.20 | 112.17 | 8.63 |

Javelin was faster than Datalevin on four of the five cases. Datalevin
had a 0.22 ms lead on Q3. Q1 and Q3 also took slightly longer on the
ordinary connection than in the earlier build. Both two-hop queries
improved by about a third. They use the same query form with different
starting people.

## What caused the stalls?

We ran two more builds with the same driver after the main comparison.
Each used four fresh processes and 20 repeats per process. We alternated
which control went first. Both used the ordinary connection.

| Javelin build | Median pass (ms) | 80 passes (s) | GC in queries (s) | Max GC per call (ms) | MB per pass |
| --- | ---: | ---: | ---: | ---: | ---: |
| Before | 47.34 | 23.127 | 19.312 | 1,132.0 | 60.74 |
| New count only | 47.51 | 4.289 | 0.514 | 20.8 | 60.74 |
| Count and sharing | 59.63 | 4.365 | 0.566 | 14.1 | 60.74 |
| All changes | 42.10 | 3.658 | 0.302 | 13.3 | 36.87 |

The count-only build still allocated 60.74 MB per pass. Its longest
in-query collection fell from 1,132 ms to 20.8 ms. Sharing singleton sets
reduced the retained heap, yet the sharing control collected more often
and took slightly longer in total than the count-only build. Adding typed
ranking cut median allocation by **39.3%** and total time by **16.2%**
relative to the sharing control. These controls show how sensitive
query timing is to earlier allocations. The 6.32× overall gain over
the old build includes that effect.

### Collection time and allocation

| Path | MB per pass | Collections | In queries (ms) | Max per call (ms) | Between calls (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Javelin | 36.87 | 24 | 301.7 | 13.3 | 302.1 |
| Javelin `62088e9f` | 60.74 | 20 | 19,312.1 | 1,132.0 | 6,986.6 |
| Javelin scoped | 9.25 | 36 | 52.4 | 2.8 | 27.1 |

MB per pass is the median change in `GC_get_total_bytes` summed across
the five calls, in decimal MB. It excludes native buffers. We timed each
collection from `GC_EVENT_START` to `GC_EVENT_END` on the query clock.
The interval includes collector work outside the stop-the-world phase.
No measured call recorded more than one collection.

The last column sums collection time between the preceding query
and each repeat call, including answer and plan checks. It is
excluded from query time. The JVM comparison includes any GC in its
query times. Only Javelin has separate collector counters here.

| Query | Javelin (MB) | Before (MB) | Scoped (MB) |
| --- | ---: | ---: | ---: |
| TPC-H Q1 | 5.45 | 5.45 | 2.00 |
| TPC-H Q3 | 4.70 | 4.94 | 1.23 |
| Two hops · degree 21 | 8.00 | 15.45 | 1.10 |
| Two hops · degree 920 | 8.49 | 22.48 | 1.60 |
| Three hops · degree 21 | 10.23 | 12.41 | 3.31 |

## Memory

The runner sampled each process’s macOS physical footprint every 100 ms,
including startup, opening, the size check and all queries. Each trial
shows the highest sample in decimal MB. Sampling can miss brief peaks.
The data load ran separately.

| Engine | Trial 1 | Trial 2 | Trial 3 | Trial 4 | Median peak (MB) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Javelin | 275.9 | 275.9 | 276.0 | 275.7 | 275.9 |
| Javelin `62088e9f` | 1,255.5 | 1,219.2 | 1,091.4 | 1,273.7 | 1,237.3 |
| Datalevin | 1,157.2 | 1,306.8 | 1,314.8 | 1,225.9 | 1,266.3 |
| Javelin scoped | 64.7 | 64.5 | 64.5 | 64.5 | 64.5 |

### Managed heap after full collection

Separate diagnostic processes forced two full collections per stage
and measured the second one. The timing trials never force collection.
The table reports `GC_get_memory_use`, an estimate of occupied managed
heap that includes allocator overhead. It excludes native mappings.
Each path has one diagnostic process.

| Path | Before (MB) | Open (MB) | Counted (MB) | Queried (MB) | Closed (MB) | Full GC at open (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Javelin | 24.40 | 171.70 | 171.70 | 171.72 | 25.52 | 9.60 |
| Javelin `62088e9f` | 24.17 | 251.79 | 252.51 | 252.54 | 28.01 | 15.14 |
| Javelin scoped | 23.70 | 23.80 | 23.80 | 23.83 | 23.74 | 1.01 |

Opening the ordinary snapshot added **147.3 MB** to the managed heap,
down from **227.6 MB**. The revised count allocated **13,504 bytes**
to check 933,822 facts. The earlier count allocated **2,392,828,672 bytes**.
After that check and collection the earlier process still had
a physical footprint of 1,055 MB, although its occupied managed heap
was 253 MB. Closing released most of the live heap. The allocator
retained much of its mapped space.

## Eight-case pilot

The [earlier pilot](README.md) uses a smaller graph and starts a fresh
process for every pass. The table shows the median and range of three
measured passes per engine. All eight medians favored Javelin.

| Query | Javelin (ms) | Datalevin (ms) |
| --- | ---: | ---: |
| TPC-H Q4 | 5.253 (4.935–5.351) | 70.902 (69.991–71.107) |
| TPC-H Q6 | 1.620 (1.589–1.649) | 28.575 (28.302–33.432) |
| Paged minimum | 1.563 (1.512–1.572) | 40.451 (39.600–40.832) |
| Top customers by orders | 4.495 (4.401–4.563) | 22.805 (21.476–24.233) |
| SNB IS1 | 0.319 (0.316–0.327) | 6.916 (6.205–7.036) |
| SNB IS3 | 0.763 (0.754–0.793) | 8.364 (8.143–8.643) |
| Top people by degree | 2.250 (2.196–2.257) | 25.515 (23.942–26.164) |
| Top triangle counts | 24.825 (24.642–25.152) | 243.460 (237.444–263.461) |

Q4 runs first. It took 5.25 ms with no collections in any measured call,
down from 589 ms in the [previous pilot](fusion.md#earlier-analytics-pilot).
The last query, triangle ranking, rose from 11.04 ms to 24.83 ms.
Each measured call now included one collection. In a separate process
its first call took 11.00 ms and calls 2–5 had a median of 10.68 ms.
One of those four calls collected and took 23.67 ms. IS1 and IS3 also
rose slightly from 0.310 and 0.724 ms.

## What changed

- The [column decoder](../../src/javelin/columns/transactional.jank) reuses
  immutable singleton sets for repeated values in one attribute. Its
  temporary lookup table stops growing at 1,024 values and goes away at
  the end of that column. Doubles bypass sharing to preserve signed zero.
- The [fact counter](../../src/javelin/core.jank) adds the sizes of AVE
  postings when the index covers the requested facts. The old size
  check enumerated a triple per fact. Both drivers still verify the
  full count before the first query. Neither times the check.
- For small ordered windows, the [fused reducer](../../src/javelin/query/fused_aggregate.jank)
  ranks group indices in its existing scratch space. It constructs result
  rows only for the requested page. The [ordinary window](../../src/javelin/query.jank)
  still handles text and average sort keys and windows larger than 8,192
  entries, counting the offset. Both paths resolve the same order and
  break ties with the projected group keys.

## Method

We used the same [five cases](composition.edn), 933,822 facts and SQLite
answers as the [fusion experiment](fusion.md). Q1 and Q3 use TPC-H
SF 0.01 data. The three graph cases are custom Datalog queries on LDBC
SNB Interactive v1 SF 1 data. This is a local comparison on one machine.

The [runner](composition.py) rotates the four configurations across four
trials. Each starts a fresh process, opens one snapshot and runs one
initial pass followed by 20 repeat passes. The starting query advances by
one each pass. Each case runs first four times per process during repeats.
The timer covers planning, `d/q` and result realization. It excludes
startup, loading, opening, checking answers, explaining plans and closing.
A pass is the sum of the five query times. The p95 is the 76th smallest
of 80 repeat passes. These samples share four processes and one dataset.
All 1,680 main calls, 840 control calls and 88 pilot calls passed the
answer checks.

Both Javelin builds use the same [native driver](composition_bench.jank)
and compacted store, loaded once with the earlier build. The driver
rejects a retry through row aggregation or
the general evaluator and checks the fused plan after every query.
**Before** uses the engine at `62088e9f`. **Javelin** uses the new engine.
Both call `d/get-conn`. **Scoped** uses the new engine with
`d/with-transactional-columns` for the entire process. Its read-only
snapshot expires at the end of the callback. This path avoids building
the ordinary entity and index maps.

The [JVM driver](datalevin.clj) runs [Datalevin at fc56446e](https://github.com/datalevin/datalevin/tree/fc56446e29e0384e4ce5e373c29b6c524c263255)
with result caching and background sampling disabled. Both drivers compare
ordered rows with SQLite. Only double-valued JVM averages allow a
difference of one unit in the last place.

Hardware and runtime match the earlier run. We used a 14-core Apple M4 Pro
with 24 GiB of memory on macOS 27.0.1, jank 0.1-alpha compiled ahead of
time with `-O 3` and OpenJDK 25.0.2 with a 5 GiB heap limit.

## Reproduce

Follow the [composition setup](composition.md#reproduce) through the Java
build. In the same shell, use this revision’s driver for both engines.
The following command replaces the last invocation of `composition.py`.

```sh
mkdir "$work/before"
git archive 62088e9f src | tar -xf - -C "$work/before"
script/build-jank-benchmark composition "$work/before/src" "$work/before/bin"
"$work/before/bin/composition-bench" "$work/data" "$bench/composition.edn" load
(cd "$work/datalevin" && clojure -J-Xmx5g -M:dev "$bench/datalevin.clj" \
  "$work/data" "$bench/composition.edn" load)
python3 "$bench/composition.py" "$work/data" "$work/datalevin" "$work/results" \
  --preloaded --steady "$work/before/bin/composition-bench"
```

To reproduce the two controls, start with two copies of the extracted
`62088e9f` source. For **New count only**, replace `src/javelin/core.jank`
with this revision’s file. For **Count and sharing**, also replace
`src/javelin/columns/transactional.jank` and `src/javelin/query.jank`.
The latter factors out order resolution. Both controls keep the old
fused reducer. Build each with the same command as the baseline and
run the following phase four times per binary, alternating their order.

```sh
"$binary" "$work/data" "$bench/composition.edn" steady
```

The [eight-case pilot](README.md#reproduce) uses a separate data directory
and SNB SF 0.1. Run its driver without the historical triangle control.

```sh
python3 "$bench/benchmark.py" "$data" "$work/datalevin" "$work/pilot.csv"
```
