# Sustained YCSB throughput

In the [1–14 worker sweep](#datalog-c-from-1-to-14-workers), Javelin
peaked at **1.47 million Datalog reads/s with eight workers**. Five
workers delivered 96% of that throughput with a p99 latency of 9 µs
versus 35 µs at eight. Datalevin peaked at **1.83 million reads/s
with 13 workers** and led at every count from nine through 14.

The [point-read follow-up](point-consumer.md) compares the original
loop with a dedicated point loop at 4, 8 and 14 workers. It also
measures Javelin with an opt-in callback for consuming projected fields.

The chart and full A/B/C/E tables below cover the original run, before
the reader and driver changes. On C, Javelin handled 559,416 Datalog
reads/s at two workers, 636,494 at four and 255,866 at eight.
Datalevin went from 498,711 to 866,226
to 1,549,901 on the same machine. Every eight-worker window on Javelin
was slower than every four-worker window. Javelin led the two-worker
Datalog C comparison. Datalevin led the other 23. Changing how the
driver checked each record [changed the four-worker result](#how-the-driver-affected-point-reads).
After the [read path changes](#workload-c-after-the-read-path-changes),
[precomputing query inputs](#precomputing-datalog-inputs) narrowed the
four-to-eight-worker drop on Javelin to **9.0%**.

![Throughput by API, workload and worker count for Javelin and Datalevin](results/2026-12-13/steady/throughput.svg)

[All recordings](results/2026-12-13/steady) ·
[Full intervals](results/2026-12-13/steady/summary.csv) ·
[Individual windows](results/2026-12-13/steady/windows.csv) ·
[Process footprint](results/2026-12-13/steady/footprint.csv)

## Throughput, tail latency and CPU use

The two engines completed **269,470,813 measured requests** across 48
cases. Each rate covers the full measured interval. The whiskers show
the lowest and highest window rates. Latencies are sampled across the
whole mix, so the p99 on A and B includes updates. Cores are average
process CPU usage during measurement.

### Datalog

| Mix | Workers | Javelin req/s | Datalevin req/s | Javelin p99 (µs) | Datalevin p99 (µs) | Javelin cores | Datalevin cores |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 2 | 5,477 | 32,018 | 1,017.00 | 226.83 | 1.33 | 1.07 |
| A | 4 | 8,480 | 63,280 | 1,284.00 | 213.83 | 1.48 | 1.36 |
| A | 8 | 12,487 | 95,242 | 1,654.00 | 251.83 | 1.68 | 1.77 |
| B | 2 | 24,824 | 167,354 | 810.00 | 121.33 | 0.79 | 1.23 |
| B | 4 | 28,146 | 316,685 | 1,107.00 | 168.71 | 0.78 | 2.35 |
| B | 8 | 43,091 | 437,235 | 1,506.00 | 196.46 | 1.04 | 3.05 |
| C | 2 | 559,416 | 498,711 | 7.00 | 5.67 | 2.86 | 2.04 |
| C | 4 | 636,494 | 866,226 | 32.00 | 6.50 | 4.06 | 4.01 |
| C | 8 | 255,866 | 1,549,901 | 218.00 | 6.62 | 3.44 | 7.91 |
| E | 2 | 7,372 | 15,610 | 861.00 | 293.71 | 2.42 | 2.03 |
| E | 4 | 5,465 | 28,252 | 1,924.00 | 307.08 | 2.83 | 4.00 |
| E | 8 | 3,709 | 48,742 | 13,618.00 | 594.12 | 3.18 | 7.74 |

### Key-value

| Mix | Workers | Javelin req/s | Datalevin req/s | Javelin p99 (µs) | Datalevin p99 (µs) | Javelin cores | Datalevin cores |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 2 | 2,340 | 29,833 | 8,086.00 | 189.71 | 0.34 | 0.69 |
| A | 4 | 2,610 | 46,868 | 15,971.00 | 196.50 | 0.35 | 0.83 |
| A | 8 | 3,629 | 90,339 | 24,001.00 | 246.50 | 0.41 | 1.46 |
| B | 2 | 15,352 | 154,726 | 3,658.00 | 114.46 | 0.90 | 0.58 |
| B | 4 | 14,061 | 290,659 | 752.00 | 141.54 | 0.89 | 0.94 |
| B | 8 | 15,040 | 386,487 | 7,924.00 | 205.75 | 0.96 | 1.17 |
| C | 2 | 39,405 | 1,755,448 | 471.00 | 1.67 | 1.92 | 2.02 |
| C | 4 | 36,913 | 3,306,372 | 474.00 | 1.67 | 1.99 | 4.02 |
| C | 8 | 36,232 | 5,718,323 | 1,413.00 | 2.17 | 1.99 | 7.87 |
| E | 2 | 6,896 | 53,580 | 684.00 | 119.33 | 1.85 | 2.02 |
| E | 4 | 3,680 | 97,066 | 8,558.00 | 121.42 | 2.97 | 3.80 |
| E | 8 | 2,206 | 148,492 | 14,252.00 | 205.42 | 3.98 | 7.11 |

## Interpreting the results

The [earlier fixed-length comparison](projections.md) timed 10,000
requests per store. Some cases finished in milliseconds. Here each
worker kept issuing requests on the same store through warmup and all
three measurement windows. Javelin's peak on Datalog C moved from two
workers to four. The decline going from four to eight persisted.
Warmup, timing overhead, trace partitioning and run length all changed,
so comparisons between the experiments cannot isolate any one effect.

On Datalog C, adding workers from four to eight reduced Javelin's
average CPU use from 4.06 to 3.44 cores. CPU time per completed read
more than doubled from 6.38 to 13.44 µs. Datalevin used 7.91 cores
at eight workers and spent 5.11 µs of CPU time per read. This machine
can scale beyond four cores on this workload. At the same time, Javelin's
sampled p99 rose from 32 to 218 µs, while Datalevin's stayed below 7 µs.

On Datalog A and B, Javelin gained 47% and 53% respectively going
from four to eight workers. Datalog E fell 32% and KV E fell 40%.
The two KV point-read cases at four and eight workers used about two
cores and delivered almost the same throughput. The largest gap at
eight workers was KV C, where Datalevin handled 158 times as many
requests per second.

### How the driver affected point reads

At eight workers, 2,544 of 5,688 sampled worker stacks on Datalog C
showed a wait for allocation inside the benchmark's record check.
The driver used `every?` over the ten fields of each returned record.
We [ran Datalog C again](results/2026-12-13/steady/indexed) using `nth`
to check the same ten positions directly. Both engines still had to
return ten strings of length 100. We changed only the shared checker,
kept the input files byte-identical and ran the same final audit.

| Workers | Javelin original req/s | Javelin indexed req/s | Datalevin original req/s | Datalevin indexed req/s |
| ---: | ---: | ---: | ---: | ---: |
| 2 | 559,416 | 668,789 | 498,711 | 480,379 |
| 4 | 636,494 | 1,167,450 | 866,226 | 842,026 |
| 8 | 255,866 | 557,765 | 1,549,901 | 1,463,473 |

At four workers, Javelin went from trailing Datalevin to leading by
39%. Its eight-worker throughput more than doubled, yet still trailed
its four-worker result by 52%. Sampled p99 on Javelin fell from 218
to 131 µs at eight workers. These are end-to-end rates. The difference
between the two runs shows how sensitive they are to driver code.
There was no change to either database engine.

In a [second set of profiles](results/2026-12-13/steady/indexed/contention.csv)
the indexed checker showed no sampled allocator waits. At eight workers,
3,760 of 5,912 samples (63.6%) still showed allocator waits. Of those,
1,385 had a visible Javelin frame and 2,375 had no visible engine or
checker frame. Caller code and the runtime still matter. The profile
cannot assign every allocation to a specific source expression.

### Where workers waited

The [runtime profiles](contention/prepared-runtime.md) sampled independent
processes running the original driver. Percentages refer to worker stack
samples, including time blocked. The [Datalog](allocator/prepared-costs.md)
and [KV](allocator/kv-prepared-costs.md) allocation probes used separate
read-only fixtures. They count bytes allocated through jank's garbage
collector, which is a different measure from live process memory.

| Path at 8 workers | Allocator wait | Lifecycle lock wait |
| --- | ---: | ---: |
| Datalog C | 79.7% | 0.1% |
| Datalog E | 44.8% | 34.7% |
| KV C | 0.5% | 86.6% |
| KV E | 55.5% | 23.5% |

The first investigation focused on [read transaction setup](../../src/javelin/lmdb.jank).
An empty KV read transaction allocated 48,472 bytes per request at
eight workers, about 90% of the 53,944 bytes for a full lookup in
that experiment. The original transaction start constructed a box for
the native handle, parsed metadata and attached it while holding the
lifecycle lock. This made repeated metadata parsing a candidate for removal.

For Datalog E, the raw prepared scan allocated about 74 kB per page.
The YCSB adapter added another 53 kB to return key and field pairs.
Supplying precomputed entity IDs cut the raw scan to about 21 kB.
That control also skips cursor work. A narrower experiment would
decode the entity ID from the cursor key before advancing it, keeping
the same revision pin, result order and limit.

### Workload C after the read path changes

**Javelin still slowed down from four to eight workers.** Datalog peaked
at four in both runs. KV peaked at two. Datalevin gained throughput at
each step on both APIs.

This rerun used Javelin with shared transaction metadata and direct
indexing of prepared query inputs. Each transaction kept its own native
handle. Both engines used the [indexed field check](contention/indexed-fields.patch)
and the same input files as the earlier Datalog C control. The original
chart and tables above describe the earlier build.

| Reads/s | Engine | 2 workers | 4 workers | 8 workers | 4 → 8 |
| --- | --- | ---: | ---: | ---: | ---: |
| [Datalog](results/2026-12-13/steady/point-reads/datalog/summary.csv) | Javelin | 613,818 | 945,378 | 630,999 | −33.3% |
| Datalog | Datalevin | 489,639 | 888,241 | 1,026,577 | +15.6% |
| [Datalog repeat](results/2026-12-13/steady/point-reads/datalog-repeat/summary.csv) | Javelin | 630,232 | 990,736 | 675,300 | −31.8% |
| Datalog repeat | Datalevin | 485,728 | 905,951 | 1,348,073 | +48.8% |
| [KV](results/2026-12-13/steady/point-reads/kv/summary.csv) | Javelin | 175,905 | 144,393 | 86,268 | −40.3% |
| KV | Datalevin | 1,845,771 | 3,322,736 | 4,669,163 | +40.5% |

We repeated Datalog on fresh stores because Datalevin's eight-worker
[windows](results/2026-12-13/steady/point-reads/datalog/windows.csv)
ranged from 887k to 1.29M reads/s during other CPU activity. Across
both runs, Javelin's fastest eight-worker window (679k) fell below its
slowest four-worker window (845k). In the [repeat](results/2026-12-13/steady/point-reads/datalog-repeat/windows.csv),
Javelin's p99 rose from 15 to 106 µs while average CPU use rose from
4.10 to 4.58 cores. Datalevin used 7.84 cores at eight workers.

In the separate [KV allocation probe](allocator/kv-prepared-costs.md#reproduce),
median allocation per full KV lookup at eight workers fell from
[53,944 bytes](results/2026-12-13/steady/kv-extended.csv) to
[7,613 bytes](results/2026-12-13/steady/point-reads/kv-extended.csv).
The probe counts bytes allocated through the garbage collector.

In [separate Javelin profiles](results/2026-12-13/steady/point-reads/contention.csv),
allocator waits rose from 14.8% of Datalog worker samples at four workers
to 59.7% at eight. Of the 3,803 allocator waits at eight, 1,915 occurred
while the [driver](ycsb_bench.cljc#L62) built the one-element input vector
and 1,094 while Javelin built the result tuple. The remaining 794 came
from reading the operation tag and the timer. On KV at eight workers,
allocator waits accounted for 44.7% of samples and lifecycle lock
waits for 30.6%.

### Precomputing Datalog inputs

At eight workers Javelin handled **1,288,723 reads/s** when the driver
reused query arguments, up from **651,343** when it built `[key]` on
each read. Its p99 fell from 109 to 37 µs. Throughput still peaked at
four workers. The drop from four to eight narrowed from 38.3% to 9.0%.

The [shared driver](steady_bench.cljc) builds one immutable input vector
per trace entry before warmup. Each timed operation still executes a
prepared query on the current database and checks all ten fields. The
final audit uses the original scalar keys. This measures the cost of
replaying known inputs. Applications that construct arguments on demand
also pay for that construction.

| Workers | Javelin inline | Javelin precomputed | Change | Datalevin inline | Datalevin precomputed | Change |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 621,120 | 750,364 | +20.8% | 446,630 | 503,309 | +12.7% |
| 4 | 1,056,471 | 1,416,629 | +34.1% | 877,301 | 930,551 | +6.1% |
| 8 | 651,343 | 1,288,723 | +97.9% | 1,484,153 | 1,536,278 | +3.5% |

Rates are reads per second. We ran [precomputed inputs](results/2026-12-13/steady/input-vectors/precomputed/summary.csv)
first, then [per-read construction](results/2026-12-13/steady/input-vectors/inline/summary.csv)
with the same binaries, traces, indexed field checks and worker order.
Each case had five seconds of warmup and three consecutive five-second
windows on a fresh store. Small differences can reflect run order or
machine load. With precomputed inputs at eight workers, both engines
used about 5.13 µs of CPU per read. Javelin averaged 6.62 cores and
Datalevin averaged 7.89.

We profiled Javelin separately from the timed runs. At eight workers
the share of samples waiting on the allocator fell from
[58.6% with inline inputs](results/2026-12-13/steady/input-vectors/inline/contention.csv)
to [16.5% with precomputed inputs](results/2026-12-13/steady/input-vectors/precomputed/contention.csv).
The largest remaining wait was the lifecycle lock in
[`guarded-probe-id`](../../src/javelin/lmdb.jank#L170), which checks the
latest committed revision. It accounted for 210 of 5,288 samples at
four workers (4.0%) and 1,356 of 7,560 at eight (17.9%).

The [KV control](results/2026-12-13/steady/input-vectors/kv/summary.csv)
uses scalar keys throughout. At two, four and eight workers, Javelin
handled 175,135, 136,788 and 92,574 reads/s. Datalevin handled 1,860,756,
3,604,099 and 5,874,835 reads/s.

### Concurrent revision checks

Javelin checks the latest committed DLMDB revision before using an
immutable snapshot. Previously, when one reader held the cached
transaction, the next reader had to acquire the lifecycle lock. Now
[readers can claim independent slots](../../src/javelin/lmdb.jank#L144).
The pool grows on demand to eight slots per eligible environment.
Each reader renews its transaction, reads the revision and resets the
transaction before returning its slot. The lock still protects the
fallback path and lifecycle changes.

We reran C with the same driver, trace files, worker order and field
checks as the preceding run. Both engines reused Datalog input vectors.
Each rate covers 15 seconds after a five-second warmup on a fresh store.

| Datalog workers | Javelin reads/s | Datalevin reads/s | Javelin p99 (µs) | Datalevin p99 (µs) |
| ---: | ---: | ---: | ---: | ---: |
| 2 | 736,369 | 491,664 | 4.00 | 5.88 |
| 4 | 1,362,164 | 973,674 | 5.00 | 5.46 |
| 8 | 1,742,578 | 1,490,139 | 25.00 | 12.04 |

[Javelin throughput](results/2026-12-13/steady/probe-pool/datalog/summary.csv)
rose **27.9%** from four to eight workers. Even the slowest eight-worker
[window](results/2026-12-13/steady/probe-pool/datalog/windows.csv)
beat the fastest four-worker window. Compared with the
[single-slot run](results/2026-12-13/steady/input-vectors/precomputed/summary.csv),
Javelin was 1.9% slower at two workers, 3.8% slower at four and **35.2%
faster at eight**. Eight-worker p99 fell from 37 to 25 µs.

The [separate profile](results/2026-12-13/steady/probe-pool/datalog/contention.csv)
showed no lifecycle lock waits in 8,584 eight-worker samples, down from
17.9% in the single-slot profile. This is a sampled observation. The
guarded path still runs when a slot needs to be created or all slots
are busy. Allocator waits accounted for 2,157 samples (25.1%), including
1,247 during result tuple construction.

The [KV control](results/2026-12-13/steady/probe-pool/kv/summary.csv)
still slowed down by **37.0%** on Javelin from four to eight workers.
[KV lookups](../../src/javelin/kv.jank#L241) open a read transaction
for each request. The new slots serve the Datalog revision check.

| KV workers | Javelin reads/s | Datalevin reads/s | Javelin p99 (µs) | Datalevin p99 (µs) |
| ---: | ---: | ---: | ---: | ---: |
| 2 | 178,199 | 1,934,573 | 25.00 | 1.46 |
| 4 | 140,164 | 3,542,666 | 80.00 | 1.75 |
| 8 | 88,312 | 6,128,887 | 277.00 | 2.62 |

### Variation under writes

The write workloads sometimes stalled. In Javelin's four-worker KV B
run, all four workers crossed the first measurement deadline about
4.7 seconds late. That left just 0.30 seconds for the second window.
The median of the three window rates was 23,978 requests/s. Total
requests divided by actual measured time gave **14,061 requests/s**.
We use the latter method throughout so a short window gets only its
share of the total time.

Datalevin also varied under writes. Its eight-worker Datalog B windows
ranged from 184,818 to 629,798 requests/s. Individual windows are useful
for spotting stalls. They provide limited evidence for the magnitude of
a repeatable speedup on write-heavy workloads.

### Repeating KV A

Javelin's eight-worker KV A windows fell from 6,425 to 4,124 to
160 requests/s. We [repeated the pair](results/2026-12-13/steady/kv-a-repeat)
on fresh stores with identical traces, engine order and worker order.
The repeat is separate from the chart and tables above.

| Workers | Javelin req/s | Repeat | Datalevin req/s | Repeat |
| ---: | ---: | ---: | ---: | ---: |
| 2 | 2,340 | 5,057 | 29,833 | 38,144 |
| 4 | 2,610 | 4,457 | 46,868 | 40,739 |
| 8 | 3,629 | 6,233 | 90,339 | 79,429 |

The eight-worker repeat on Javelin ranged from 1,986 to 12,709 requests/s
by window. Datalevin led every pair in both runs. The cause of the
write stalls remains open. Separating journal sync time, queueing and
database commit time would help establish which part accounts for them.

## Datalog C from 1 to 14 workers

Javelin led in throughput at one through six workers and at eight.
From eight to 14 workers Javelin lost **30.0%** in throughput while
Datalevin gained **19.3%**. At 14 workers Datalevin handled 62% more
reads per second with a p99 latency of 13.88 µs against Javelin's 157 µs.

![Throughput and p99 latency for prepared Datalog reads on Javelin and Datalevin at every worker count from 1 to 14](results/2026-12-13/steady/workers-14/scaling.svg)

[Full intervals](results/2026-12-13/steady/workers-14/summary.csv) ·
[Five-second windows](results/2026-12-13/steady/workers-14/windows.csv) ·
[Process footprint](results/2026-12-13/steady/workers-14/footprint.csv) ·
[Run manifest](results/2026-12-13/steady/workers-14/manifest.json)

| Workers | Javelin reads/s | Datalevin reads/s | Javelin p99 (µs) | Datalevin p99 (µs) |
| ---: | ---: | ---: | ---: | ---: |
| 4 | 1,271,072 | 834,951 | 6 | 6.75 |
| 5 | 1,419,342 | 1,019,354 | 9 | 7.21 |
| 8 | 1,471,673 | 1,402,419 | 35 | 13.83 |
| 9 | 1,443,901 | 1,593,621 | 52 | 13.50 |
| 13 | 1,036,121 | 1,829,853 | 137 | 13.29 |
| 14 | 1,030,477 | 1,672,905 | 157 | 13.88 |

Javelin's median read took 3 µs at both eight and 14 workers. Over
that range, average CPU use grew from 6.52 to 7.59 cores and CPU
time per read rose from 4.43 to 7.36 µs. Datalevin used 9.96 cores
at 14 workers and spent 5.95 µs of CPU per read. Peak physical
footprint across the whole sweep was 348 MiB for Javelin and
1,254 MiB for Datalevin.

In [separate Javelin profiles](results/2026-12-13/steady/workers-14/contention.csv),
the share of worker stacks waiting for the allocator to refill rose
from **5.7% at four workers** to **23.2% at eight** and **40.4% at 14**.
At 14 workers, 2,444 of 4,185 allocator waits occurred while
[building the result tuple](../../src/javelin/query/projection.jank#L40).
The remaining 1,741 came from the driver. None of the 10,360 worker
samples at 14 showed a wait on the lifecycle lock. These two-second
profiles point to allocation as the next place to investigate. Sample
shares alone cannot tell us how much throughput an optimization would recover.

This sweep kept the [eight-slot reader pool](#concurrent-revision-checks)
and the same 10,000-record input. Javelin ran first, then Datalevin.
Each engine went from one to 14 workers in order. Each worker count
got a fresh store, five seconds of warmup and three consecutive five-second
windows. Both engines built the `[key]` vectors before warmup. Every
timed read ran the prepared query and checked all ten returned fields.
The whiskers show variation within one run per case. The earlier
[2, 4 and 8 worker run](#concurrent-revision-checks) reached 1.74 million
reads/s at eight on the same Javelin sources. The difference between
runs is larger than the gap between five and eight workers in this sweep.

For C, worker `i` reads positions `i`, `i + workers` and so on, then
returns to `i` at the end of the 10,000-request trace. At 14 workers
four workers get 715 requests each per pass and ten get 714. This covers
every trace position once per pass. Write workloads still require
evenly divided traces.

## Measurement

The original A/B/C/E run compared [Javelin at `59608db5`](https://github.com/harismh/javelin/commit/59608db50a0e2c2c7449209d355ca434e040a1c5)
with [Datalevin 1.2.11 at `fc56446e`](https://github.com/datalevin/datalevin/tree/fc56446e29e0384e4ce5e373c29b6c524c263255)
on a 14-core Apple M4 Pro with 24 GiB of memory and macOS 27.0.1.
Javelin ran ahead-of-time compiled jank 0.1-alpha at `-O 3` with
synchronous logging. Datalevin used Clojure 1.12.6 on GraalVM Community
JDK 25.0.2 with `-Xmx4g` and strict logging. Its Datalog result cache
and background sampling were disabled.

The [runner](steady.py) started a separate process for each combination
of engine, API and workload, one at a time. Each pair used the same
worker order. The [original schedule](results/2026-12-13/steady/manifest.json)
varies the starting engine and rotates the starting worker count.
Each worker count got a new store with 10,000 records loaded in batches
of 100. Each record has ten 100-byte fields. Datalog uses ordinary
transactions with a unique key and unindexed payload fields.

The [timed driver](steady_bench.cljc) starts all workers together.
Each worker runs a closed loop for five seconds of warmup and three
consecutive five-second measurement windows. A request that crosses a
deadline counts in the window in which it started. Elapsed time uses
the last worker to cross each deadline. The workers continue without
stopping for one another. Rates in the main comparison use the time
between the last warmup completion and the last measured completion.
Measured intervals lasted 14.56–15.01 seconds.
The chart shows **one run per case**. Its ranges do not measure
run-to-run variation or guarantee that a store has reached equilibrium.

### Workload and checks

- Both engines use the [same operations](ycsb_bench.cljc), including
  prepared point lookups and Datalog scans. The timer includes result
  construction, field length checks and inclusive scan ordering. Setup,
  loading, writing samples to disk and final audits are outside the timer.
- Each mix repeats a 10,000-request trace from the pinned Datalevin
  generator with seed 17 and scrambled Zipfian keys. Worker `i` starts
  at offset `i` and advances by the worker count. Faster workers can
  complete more cycles. Counts and actual write fractions are in the
  window recordings. The same input trace is partitioned at every width.
- A and B contain 4,981 and 475 single-field updates per trace. Updates
  alternate the first character of the value on successive passes so
  repeated writes can still change the field. C has only reads.
- E has 9,507 inclusive scans of 1–100 rows and 493 inserts per trace.
  Each worker draws fresh insert keys from a disjoint sequence. Scan
  starts stay in the initial 10,000 keys so a worker can always start
  a scan even after a peer stops. Scans can return new rows. Faster
  stores grow more during the same time, including during warmup.
- At the end of each case the driver checks record counts, every field,
  ordered pages on E and the durable WAL position. For an updated field,
  any participating worker's last write to that field can win. These
  checks do not prove linearizability.

### How much workload E grew

All stores started at 10,000 rows. These final counts include inserts
during warmup and the measured windows. Each E request is one scan or
one insert, regardless of the number of fields or rows returned.

| API | Workers | Javelin rows | Datalevin rows |
| --- | ---: | ---: | ---: |
| Datalog | 2 | 17,248 | 25,320 |
| Datalog | 4 | 15,608 | 38,155 |
| Datalog | 8 | 13,756 | 57,002 |
| KV | 2 | 16,950 | 61,359 |
| KV | 4 | 13,555 | 105,721 |
| KV | 8 | 12,192 | 156,929 |

### Latency, CPU and memory

Each worker samples the first request in each measured window and
then every 13th request on A and E, every 41st on B and every 257th
on C. The strides are coprime to the per-worker trace lengths. We pool
samples from all workers across the three windows for each case and
take nearest-rank percentiles. The original run collected 2,520,799 latency
samples. A rare long stall can fall between samples. Latencies cover the
operation and result checks. CPU time comes from the process CPU clock
on jank and the JVM's `OperatingSystemMXBean`. CPU seconds divided by
elapsed seconds give average cores used, including runtime threads.

The runner samples physical footprint via macOS `proc_pid_rusage` every
100 ms. Peaks span the **whole process**, including startup, load, all
worker counts, sample output and audits. They cannot be assigned
to an individual worker count. E also retains a pool of 524,288 insert
keys and accumulates new records.

| Original peak footprint (MiB) | Javelin Datalog | Datalevin Datalog | Javelin KV | Datalevin KV |
| --- | ---: | ---: | ---: | ---: |
| A | 353 | 843 | 198 | 744 |
| B | 327 | 853 | 191 | 782 |
| C | 329 | 1,130 | 160 | 1,313 |
| E | 729 | 1,093 | 722 | 1,382 |

## Reproduce

Follow the [toolchain and Datalevin setup](README.md#reproduce) through
JVM compilation. Keep `$work` and `$tree` and run from the repository root.
Allow about 10 GiB of scratch space for the primary run, plus builds
and any extra runs.

```sh
suite=benchmarks/ycsb
script/build-jank-benchmark steady "$PWD/src" "$work/bin"
python3 -B "$suite/steady.py" prepare "$work/measure" --tree "$tree"
python3 -B "$suite/steady.py" compare "$work/measure" --tree "$tree" \
  --binary "$work/bin/steady-bench"
```

For a short test, add `--warmup-ms 500 --window-ms 650 --windows 2`
to `prepare`. The default settings produce the comparison above.
To repeat a single pair, use a fresh directory and add `--pair kv-a`
to `prepare`. Run `compare` on that directory.

The separate Datalog C check uses a copy of the shared driver with
[indexed validation](contention/indexed-fields.patch) on both engines.
Use the same inputs and unmodified Javelin sources.

```sh
drivers="$work/indexed-src"
mkdir "$drivers"
cp "$suite/generate.clj" "$suite/ycsb_bench.cljc" "$suite/steady_bench.cljc" "$drivers"
patch -s -p1 -d "$drivers" < "$suite/contention/indexed-fields.patch"
JAVELIN_YCSB_BENCH="$drivers" script/build-jank-benchmark steady "$PWD/src" "$work/indexed-bin"
python3 -B "$suite/steady.py" prepare "$work/indexed" --tree "$tree" \
  --pair datalog-c --drivers "$drivers"
diff -qr "$work/measure/inputs" "$work/indexed/inputs"
python3 -B "$suite/steady.py" compare "$work/indexed" --tree "$tree" \
  --binary "$work/indexed-bin/steady-bench" --drivers "$drivers"
python3 -B "$suite/contention/profile_steady.py" --indexed --work "$work" \
  --output "$work/contention/indexed"
```

For the workload C rerun, use the updated Javelin sources with the
indexed driver above. Repeat the `prepare` and `compare` commands with
`--pair kv-c` on `prepare` and a fresh directory for KV. Use another
fresh directory with `--pair datalog-c` for the Datalog repeat.
To profile both APIs outside the timed comparison, use the same
`indexed-bin` and `indexed/inputs` directories from the rerun.

```sh
PYTHONPATH="$suite/contention" python3 -B - "$work" <<'PY'
import sys
from pathlib import Path
import profile_steady as profile

work = Path(sys.argv[1]).resolve()
out = work / "contention/point-reads"
for api in profile.APIS:
    for width in profile.WIDTHS:
        profile.run_case(work / "indexed-bin/steady-bench", work / "indexed/inputs",
                         out, api, "c", width, 257)
profile.write_counts(out, profile.APIS, (("c", 257),))
PY
```

To compare input construction with reuse, keep the indexed driver and
binary above. The `--precompute-inputs` option on `prepare` records the
mode in the manifest for both engines. Use a fresh directory per pair.
The concurrent revision check run used the `precomputed` and `kv`
pairs and the precomputed profile with the updated engine.

```sh
run_c_pair() {
  destination="$work/$1"
  shift
  python3 -B "$suite/steady.py" prepare "$destination" --tree "$tree" \
    --drivers "$drivers" "$@" &&
  python3 -B "$suite/steady.py" compare "$destination" --tree "$tree" \
    --drivers "$drivers" --binary "$work/indexed-bin/steady-bench"
}
run_c_pair precomputed --pair datalog-c --precompute-inputs
run_c_pair inline --pair datalog-c
run_c_pair kv --pair kv-c
python3 -B "$suite/contention/profile_steady.py" --indexed --precompute-inputs \
  --work "$work" --output "$work/contention/precomputed"
python3 -B "$suite/contention/profile_steady.py" --indexed \
  --work "$work" --output "$work/contention/inline"
```

To repeat the 14-worker sweep, use the indexed build and `run_c_pair`
above. The profile command runs separately using the same generated inputs.

```sh
run_c_pair workers-14 --pair datalog-c --precompute-inputs \
  --widths 1 2 3 4 5 6 7 8 9 10 11 12 13 14
diff -qr "$work/indexed/inputs" "$work/workers-14/inputs"
python3 -B "$suite/contention/profile_steady.py" --indexed --precompute-inputs \
  --widths 4 8 9 10 12 14 --work "$work" --output "$work/contention/workers-14"
```

To check the archived counters, write counts, deadlines, sample counts,
store sizes and WAL positions, rebuild the summaries with Python 3.
Recreating the chart also requires Matplotlib.

```sh
results=benchmarks/ycsb/results/2026-12-13/steady
python3 -B benchmarks/ycsb/steady.py verify "$results"
python3 -B benchmarks/ycsb/steady.py verify "$results/kv-a-repeat"
python3 -B benchmarks/ycsb/steady.py verify "$results/indexed"
for run in datalog datalog-repeat kv; do
  python3 -B benchmarks/ycsb/steady.py verify "$results/point-reads/$run"
done
for run in precomputed inline kv; do
  python3 -B benchmarks/ycsb/steady.py verify "$results/input-vectors/$run"
done
for run in datalog kv; do
  python3 -B benchmarks/ycsb/steady.py verify "$results/probe-pool/$run"
done
python3 -B benchmarks/ycsb/steady.py verify "$results/workers-14"
python3 -B "$results/plot.py"
python3 -B "$results/workers-14/plot.py"
```
