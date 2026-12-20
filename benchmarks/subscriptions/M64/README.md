# M64 subscription rebuilds

[ADR-0077](../../../doc/adr/0077-subscription-rebuilds.md) describes the maintained
query rebuild path and reuse of pull projection indexes. This study compares the
original M63 binary from `66d4f8d3b7b3341b83e283ea48ce7c6c3cb574d5` with M64,
including single pull and the four-reader union/count/pull/union workload.

## Final matched performance

The four-reader trace falls from **2.946 to 1.134 seconds** at 1,024 posts
(61.5% lower) and from **7.136 to 2.689 seconds** at 8,192 posts (62.3% lower).
The median changed sparse pull refresh at 1,024 posts falls from 0.651 to
0.307 ms alone and from 0.992 to 0.268 ms in mixed. At 8,192 posts it falls
from 43.904 to 1.724 ms alone and from 45.071 to 1.111 ms in mixed. All 24
native timing processes passed, with 6,750 reader polls, 7,080 receipt-bearing
writes and 2,700 publication/poll steps. The two builds' complete observed
revision, receipt-count and endpoint-report sequences match.

### Complete service and selective refresh

| Posts | Readers | Polls/arm | Whole service M63 / M64 (ms) | M64 Δ | Setup+service | Sparse changed pull | All poll median | Poll p99 | Write median | Write p99 | Sparse effective write p99 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1024 | mixed | 2160 | 2946.053 / 1134.263 | -61.5% | 3071.680 / 1182.890 | 0.992 / 0.268 | 0.184 / 0.161 | 71.460 / 24.383 | 0.056 / 0.053 | 2.411 / 2.337 | 0.247 / 0.235 |
| 1024 | pull | 540 | 354.981 / 228.382 | -35.7% | 371.945 / 242.505 | 0.651 / 0.307 | 0.129 / 0.133 | 20.522 / 11.201 | 0.040 / 0.042 | 1.561 / 1.543 | 0.163 / 0.177 |
| 8192 | mixed | 540 | 7135.682 / 2688.901 | -62.3% | 8590.978 / 3583.945 | 45.071 / 1.111 | 0.231 / 0.230 | 646.145 / 255.487 | 0.081 / 0.090 | 20.343 / 21.611 | 0.282 / 0.578 |
| 8192 | pull | 135 | 1574.766 / 504.390 | -68.0% | 1834.123 / 702.845 | 43.904 / 1.724 | 0.187 / 0.182 | 466.193 / 141.825 | 0.061 / 0.072 | 22.035 / 25.849 | 0.272 / 0.363 |

| Posts | Workload | Reader kind | Changed sparse n | Changed sparse median | Dense median | Expired median | Dense+expired total |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1024 | mixed | count | 105 | 0.250 / 0.229 | 4.727 / 1.446 | 6.561 / 1.048 | 271.634 / 99.803 |
| 1024 | mixed | pull | 144 | 0.992 / 0.268 | 17.233 / 9.286 | 25.816 / 12.818 | 953.164 / 494.598 |
| 1024 | mixed | union | 288 | 0.530 / 0.560 | 66.425 / 22.264 | 67.216 / 21.642 | 6543.171 / 2159.733 |
| 1024 | pull | pull | 144 | 0.651 / 0.307 | 13.068 / 9.158 | 20.500 / 11.008 | 712.645 / 474.423 |
| 8192 | mixed | count | 33 | 0.267 / 0.342 | 71.645 / 13.000 | 67.709 / 13.070 | 853.358 / 215.096 |
| 8192 | mixed | pull | 36 | 45.071 / 1.111 | 250.691 / 102.439 | 342.397 / 134.216 | 3317.725 / 1404.213 |
| 8192 | mixed | union | 72 | 0.619 / 0.522 | 617.874 / 242.564 | 616.718 / 243.887 | 14887.355 / 5839.371 |
| 8192 | pull | pull | 36 | 43.904 / 1.724 | 207.468 / 99.555 | 298.306 / 115.302 | 3599.634 / 1355.976 |

| Posts | Workload | Dense complete step median (ms) | Expired complete step median | p99 complete step |
| --- | --- | ---: | ---: | ---: |
| 1024 | mixed | 155.976 / 60.506 | 168.079 / 59.575 | 179.905 / 63.701 |
| 1024 | pull | 14.588 / 10.659 | 21.811 / 12.351 | 21.853 / 12.713 |
| 8192 | mixed | 1578.751 / 628.837 | 1657.530 / 632.743 | 1758.783 / 689.175 |
| 8192 | pull | 229.503 / 120.950 | 300.068 / 116.991 | 480.066 / 169.881 |

Each cell uses M63 / M64. Clock units are milliseconds. Complete trace service
and setup-inclusive service are medians of per-process sums. Poll and write
medians and p99 use pooled observations across the three fresh processes.
Dense/expired totals in the reader-specific table are summed over all samples
in the three processes for each arm. Changed-sparse filters the eight selective
phases to polls whose answer actually changed, with counts determined by the
independent model.

Most mixed savings come from union rebuilds. At 8,192 posts the pooled union
dense median falls from 617.874 to 242.564 ms and expired from 616.718 to
243.887 ms. Count dense and expired medians fall from 71.645/67.709 ms to
13.000/13.070 ms. The dense and expiry full-step median for four readers
falls below 0.7 s at this scale. A writer tail increases at 8,192 posts.
Effective sparse write p99 changes from 0.282 to 0.578 ms in mixed and from
0.272 to 0.363 ms in single pull. All-write p99 moves from 20.343 to 21.611 ms
and from 22.035 to 25.849 ms respectively. At 1,024 mixed, all-write p99
slightly decreases (2.411 to 2.337 ms). These clocks include the actual
interleaved writer and reader collection history.


### Process totals and membership edits

| Posts | Workload | M63 process service (ms) | M64 process service (ms) |
| --- | --- | --- | --- |
| 1024 | mixed | 2745.045, 3019.534, 2946.053 | 1184.068, 1126.131, 1134.263 |
| 1024 | pull | 354.981, 352.497, 356.089 | 229.216, 228.382, 226.058 |
| 8192 | mixed | 7135.682, 7648.680, 6891.352 | 2722.082, 2498.530, 2688.901 |
| 8192 | pull | 1516.762, 3495.696, 1574.766 | 470.385, 684.161, 504.390 |

| Posts | Workload | Category edit (ms) | Owner removal | Owner restoration |
| --- | --- | ---: | ---: | ---: |
| 1024 | mixed | 0.130 / 0.124 | 1.240 / 0.294 | 4.465 / 0.350 |
| 1024 | pull | 0.142 / 0.141 | 1.879 / 0.336 | 3.240 / 0.364 |
| 8192 | mixed | 0.132 / 0.159 | 124.740 / 1.968 | 124.132 / 1.992 |
| 8192 | pull | 0.197 / 0.221 | 102.160 / 1.926 | 99.558 / 2.006 |

At 8,192 posts the ordered membership edit now takes roughly two milliseconds
for the pull reader, down from approximately 100–125 ms. Category-only edits
remain around 0.12–0.22 ms. The individual 1,024 union and 8,192 count changed
sparse medians increase from 0.530 to 0.560 ms and from 0.267 to 0.342 ms.

Natural-GC process variation remains visible in the 8,192 single-pull baseline.
The second process was materially slower than the first and third. The median
summarizes all three observed processes. The first-cut driver sensitivity and
individual alternate-entrypoint diagnostics are retained below.

## Workload and scope

The primary study uses the unchanged [M63 driver](../M63/tools/m63_bench.jank)
and [M62 trace](../M62/tools/m62_bench.jank) as the native entrypoint in both
builds. A fixture has eight posts per owner. It includes selective category and
owner edits, support-only changes, a membership removal and restoration, idle
polls, no-op and net-zero transactions, a roundtrip, dense changes, and covered
32-revision and expired 33-revision gaps. The driver checks each receipt, every
subscription report and cached answer, the earlier immutable snapshots, and exact
change history after releasing readers. Both builds receive identical writes and
answer/report contracts. Mixed measures all four readers, including two
independent union readers. The single reader projects nested owner fields in
root order.

The primary memory-storage timing matrix uses three alternating fresh-process
rounds at each size and workload. There are twelve cycles at 1,024 posts and
three at 8,192 posts, with fifteen polling steps per cycle. A new store is
loaded before the first subscription, and the initial answer and preparation
are measured separately. Natural collections run during the entire trace.
The complete service clock sums all receipt-bearing transaction and refresh
intervals. It excludes initial fixture loading, independent model and output
verification and the separately measured 256 cached dereferences after each
poll. Setup-inclusive service adds subscription preparation and the first answer.
The first cycle is included in the score and the 8,192-post traces each have one
expired interval per process. Independent JVM warmup uses a full unscored
trace on a separate store before measuring a fresh one.

The separate memory protocol uses the same trace, with explicit Boehm collection
and footprint checkpoints at load, active, midpoint, final, close and scope exit.
Darwin external physical-footprint counters are sampled every 20 ms. Peak
values take the larger of external samples and internal readings. Heap after
collection is allocated heap less free heap, and the entire allocation counter
also includes the model, checking and logging. The lifecycle probe measures
individual subscription operations separately from this whole-process counter.

The [lifecycle driver](tools/m64_bench.jank) repeatedly subscribes, refreshes,
closes and drops the subscriptions and retained answers while retaining only the
open connection and independent evolving model. It runs category, dense and
expired steps twice in six separate lifecycles. The driver verifies all reports
and cached answers and confirms that the last reader releases exact history.
It measures the Boehm cumulative allocation counter directly around each
`subscribe` and `refresh!` call, with the model and checking outside those
allocation intervals. Collection checkpoints after each reader scope exits
show retained heap trends. This protocol uses an equivalent helper entrypoint
compiled against each source and is distinct from primary service scoring.

## Physical footprint, allocation and release

The memory study used 16 fresh processes. Each build ran each workload
three times at 1,024 posts (including one extra paired run) and once
at 8,192 posts. Each process traced three cycles. The table reports
MiB, measured as the median of the aligned process checkpoints at 1,024 and
as the individual observed pair at 8,192. The 20 ms external samples and
internal checkpoints establish observed peaks.

| Posts | Workload | Processes/arm | Peak physical | Loaded heap | Active heap | Final heap | After close | After scope release | Released vs loaded | Trace allocated |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1024 | mixed | 3 | 102.95 / 120.16 | 30.84 / 31.31 | 40.75 / 42.46 | 58.59 / 65.76 | 55.53 / 63.39 | 33.83 / 33.28 | 2.99 / 1.33 | 4307.76 / 3155.06 |
| 1024 | pull | 3 | 85.23 / 68.34 | 31.42 / 30.98 | 37.79 / 33.77 | 39.83 / 38.91 | 39.70 / 38.83 | 38.05 / 34.06 | 6.46 / 3.14 | 1090.49 / 951.71 |
| 8192 | mixed | 1 | 556.34 / 538.99 | 46.23 / 46.51 | 114.54 / 117.36 | 296.66 / 299.96 | 273.34 / 287.46 | 95.72 / 52.82 | 49.50 / 6.31 | 62807.46 / 49030.94 |
| 8192 | pull | 1 | 249.63 / 214.97 | 63.81 / 46.97 | 89.31 / 64.41 | 133.64 / 111.66 | 131.20 / 109.63 | 91.93 / 69.84 | 28.12 / 22.87 | 36786.08 / 31192.00 |

The primary memory adverse result is the 1,024 mixed peak, which increases
from 102.95 to 120.16 MiB (+16.7%) despite cumulative trace allocation falling
from 4,307.76 to 3,155.06 MiB (-26.8%). Active and final collected heap also
increase. All three individual peak samples are shown below. The additional
matched sensitivity pair confirms the high candidate peak. Single pull has
lower median observed peak and cumulative allocation.

| 1,024 workload | M63 peak physical samples (MiB) | M64 peak physical samples (MiB) |
| --- | --- | --- |
| Mixed | 102.84, 102.95, 103.19 | 103.27, 120.16, 120.17 |
| Pull | 84.97, 85.25, 85.23 | 85.13, 68.34, 68.34 |

At 8,192 posts, the observed mixed peak decreases modestly (556.34 to 538.99
MiB) and its collected final heap increases (296.66 to 299.96 MiB). The
mixed released-minus-loaded delta decreases from 49.50 to 6.31 MiB, with a
single pair at this scale. Pure pull also has a lower peak (249.63 to 214.97
MiB). Its initial loaded heap varies substantially between builds in this
single pair, so the active and released comparisons include the loaded heap
and the within-process released-minus-loaded value. Cumulative allocated bytes
cover the complete trace harness and are much larger than the live heap.

### Targeted allocation and six-cycle release diagnostic

Eight fresh lifecycle processes ran six cycles each, totaling 48 independent
subscribe/refresh/close scopes and 120 verified subscribe/refresh pairs. Every last
reader close released exact-history bytes to zero. The allocation medians are
MiB around one actual engine call. Each category, dense and expired refresh
is repeated twice per process, with four observations per phase for the two
union readers in mixed. Setup medians use all six subscriptions per reader.

| Posts | Workload | Reader | Setup allocated | Category allocated | Dense allocated | Expired allocated |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| 1024 | mixed | count | 12.17 / 2.87 | 0.48 / 0.48 | 12.84 / 3.38 | 12.16 / 2.84 |
| 1024 | mixed | pull | 53.95 / 34.99 | 0.24 / 0.23 | 34.09 / 22.11 | 53.92 / 24.37 |
| 1024 | mixed | union | 131.09 / 34.71 | 1.77 / 1.74 | 137.48 / 41.09 | 135.47 / 39.06 |
| 1024 | pull | pull | 53.94 / 34.98 | 0.23 / 0.24 | 34.09 / 22.11 | 53.92 / 24.39 |
| 8192 | mixed | count | 96.66 / 21.26 | 0.49 / 0.49 | 101.97 / 26.38 | 96.65 / 21.21 |
| 8192 | mixed | pull | 879.93 / 726.39 | 0.23 / 0.24 | 722.50 / 178.37 | 879.90 / 192.84 |
| 8192 | mixed | union | 1050.28 / 272.84 | 1.77 / 1.75 | 1110.42 / 332.99 | 1089.31 / 311.68 |
| 8192 | pull | pull | 879.92 / 726.40 | 0.23 / 0.23 | 722.51 / 178.37 | 879.91 / 192.84 |

| Posts | Workload | Peak physical | M63 released heap Δ per cycle | M64 released heap Δ per cycle |
| --- | --- | ---: | --- | --- |
| 1024 | mixed | 86.19 / 86.16 | +3.99, +3.80, +1.17, +1.15, +1.20, +5.69 | +7.75, +0.97, +13.07, +12.55, +1.57, +13.11 |
| 1024 | pull | 85.92 / 68.25 | +6.87, +7.50, +7.96, +8.15, +1.13, +10.18 | +4.14, +5.21, +1.51, +3.93, +4.25, +4.31 |
| 8192 | mixed | 437.08 / 339.30 | +0.40, +4.62, +5.08, +5.11, +65.91, +58.87 | +0.37, +63.37, +79.76, +4.45, +3.72, +3.66 |
| 8192 | pull | 162.66 / 198.98 | +0.07, +19.55, +29.55, +2.23, +22.14, +3.20 | +0.16, +22.45, +4.36, +22.55, +44.78, +4.64 |

The targeted allocation measurements isolate rebuild savings from independent
reference and receipt work. At 8,192 posts each union dense rebuild allocates
1,110.42 MiB in M63 and 332.99 MiB in M64. Expired pull decreases from roughly
879.90 to 192.84 MiB and dense pull from 722.50 to 178.37 MiB. Category
allocations stay similar. Initial large pull subscription setup still allocates
about 726 MiB in M64. The repeated-cycle 8,192 single-pull observed peak rises
from 162.66 to 198.98 MiB, even though the full-trace peak decreases in the
separate memory study. Mixed 8,192 lifecycle peak falls from 437.08 to 339.30 MiB.

Collected heap after a released scope fluctuates over the six cycles. In
1,024 mixed the last M64 scope is +13.11 MiB relative to loaded heap, versus
+5.69 in M63. Its earlier cycle deltas range +0.97 to +13.07 MiB. At 8,192
mixed M64 reaches +79.76 MiB after an early cycle, then reaches +3.66 by the
sixth, while M63 ends +58.87 MiB. These are individual process histories under
a conservative collector. Six cycles establish repeated close and exact-history
release, with longer retained-heap behavior still open.

## File-backed comparison with original Datalevin

Each native build ran the same three-cycle disk trace once per size and
reader mix. Four Datalevin JVM processes replayed those fixtures. Each JVM
first ran the full trace on a separate store to warm up. All eight native
processes and four scored JVM processes passed.
The native runs checked 900 reader polls and 944 transaction receipts.
The scored JVMs checked 450 ordinary answers and 472 transaction receipts
against the model, with the same reader order, edits and checks for
changes between answers as the native runs. Datalevin ran at commit
`cf77b26ea5c80812fe46612b1606043a3749dd71` with its default query cache
settings. The driver disabled write-ahead logging. Javelin used its
ordinary disk connections and receipt-bearing transactions.

| Posts | Workload | Polls/arm | M63 subscription service | M64 subscription service | Datalevin ordinary service | Datalevin service + endpoint report |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1024 | mixed | 180 | 727.806 | 316.970 | 685.853 | 833.961 |
| 1024 | pull | 45 | 142.376 | 86.408 | 354.321 | 356.291 |
| 8192 | mixed | 180 | 6979.980 | 2703.604 | 3579.091 | 5585.600 |
| 8192 | pull | 45 | 3160.979 | 511.445 | 1809.749 | 1818.868 |

| Posts | Workload | Setup and first answer M63 / M64 / Datalevin | Setup + service | Datalevin setup + report-service |
| --- | --- | ---: | ---: | ---: |
| 1024 | mixed | 123.200 / 43.917 / 29.119 | 851.006 / 360.887 / 714.973 | 863.080 |
| 1024 | pull | 17.898 / 19.206 / 16.276 | 160.274 / 105.614 / 370.596 | 372.566 |
| 8192 | mixed | 1421.790 / 848.609 / 136.778 | 8401.770 / 3552.213 / 3715.869 | 5722.378 |
| 8192 | pull | 684.058 / 179.056 / 88.557 | 3845.037 / 690.501 / 1898.306 | 1907.425 |

| Posts | Workload | Poll median M63 / M64 / Datalevin | Poll p99 | Write median | Write p99 |
| --- | --- | ---: | ---: | ---: | ---: |
| 1024 | mixed | 0.184 / 0.175 / 3.537 | 66.235 / 25.257 / 12.263 | 0.274 / 0.243 / 0.471 | 2.805 / 2.481 / 4.645 |
| 1024 | pull | 0.176 / 0.154 / 8.491 | 22.421 / 11.411 / 15.050 | 0.240 / 0.216 / 0.381 | 2.673 / 1.992 / 4.801 |
| 8192 | mixed | 0.209 / 0.239 / 16.570 | 638.112 / 257.244 / 69.549 | 0.239 / 0.270 / 0.425 | 22.471 / 23.656 / 18.567 |
| 8192 | pull | 0.188 / 0.184 / 64.261 | 489.819 / 102.721 / 88.828 | 0.275 / 0.237 / 0.370 | 37.801 / 23.128 / 19.060 |

Clock units are milliseconds. Each file-backed cell is an individual fresh
process per arm. The unusually slow 8,192 M63 single-pull disk trace is
retained in the data. Ordinary Datalevin service charges receipt construction
and each `d/q` answer. Its separate endpoint-report clock copies union
endpoints into immutable sets and calculates the changed flag and net union
additions/removals. Javelin subscription refresh clocks already include the
full report and revision fields. Setup includes the first subscription answer
or each fresh ordinary query's first answer. Fixture loading is outside both
service clocks.

For this 8,192 mixed cell M64 complete service is 2.704 s, versus 3.579 s for
ordinary Datalevin and 5.586 s including the endpoint-report copies and changes.
The setup and first-answer cost is 0.849 s for M64 and 0.137 s for ordinary
Datalevin, bringing the setup-inclusive totals to 3.552 and 3.716 s respectively.
Datalevin retains a materially lower pooled large-mixed ordinary poll p99
(69.549 ms versus M64's 257.244 ms), and its corresponding writer p99 is
18.567 ms versus 23.656 ms. M64 pays for occasional maintained-state rebuilds
while avoiding whole-query work on selective and idle intervals. At 1,024
mixed the complete M64 trace costs 0.317 s versus 0.686 s for ordinary
Datalevin and 0.834 s including its endpoint-report clock. Datalevin mixed
ordinary poll p99 is again lower (12.263 vs 25.257 ms).

During preflight an initial JVM driver attempted `clojure.set/difference`
directly on Datalevin's mutable `SpillableSet`. Its `disjoin` mutates the set,
so the report construction could empty an actual query answer before the
answer equality check. This caused the same observed empty union at the first
support-only step under default and diagnostic cache configurations. The
corrected driver validates the raw answer before report construction, copies
both union endpoints into persistent sets for the report clock and rechecks
the raw answer afterward. The corrected 128-post smoke and all four target-size
ordinary controls pass. The prior [driver diagnostic](evidence/datalevin-driver-diagnostic.json)
records the error and correction. Only correctly verified ordinary results
enter the tables.

## First-cut measurements and diagnostic controls

A first implementation streamed maintenance rebuilds and prepared ordered pull
rows directly. The initial pilot reached a 50.5% lower mixed service time at
1,024 posts. Its subsequent 24-process study exposed an important adverse
result. The candidate used a helper `m64-bench` entrypoint whereas the archived
baseline was linked as `m63-bench`.

| Posts | Readers | Complete service M63 / first-cut M64 (ms) | Change |
| --- | --- | ---: | ---: |
| 1024 | mixed | 2698.794 / 1293.954 | -52.1% |
| 1024 | pull | 366.132 / 325.730 | -11.0% |
| 8192 | mixed | 7149.407 / 3936.631 | -44.9% |
| 8192 | pull | 1553.477 / 3108.555 | +100.1% |

The three 8,192-post pure pull processes consistently slowed, under both run
orders. Their complete service times were 1553.477, 1583.169 and 1507.593 ms
for M63 and 2822.198, 3108.555 and 3218.247 ms for the first-cut wrapper.
The unchanged membership patch path also slowed about twofold. A separate
first-cut 1,024 mixed effective sparse writer p99 increased from 0.283 ms to
3.532 ms. These are retained in the first-cut evidence.

To isolate the driver/build effect, both sources were linked to the alternate
entrypoint and run without diagnostic logging. M63 source with the M64 helper
completed the 8,192 pull trace in 1605.522 ms. First-cut M64 source linked to
`m63-bench` completed it in 1535.977 ms, with owner removal/restoration medians
96.646/96.282 ms, dense 189.259 ms and expired 204.162 ms. The corresponding
original M63 first-cut medians were approximately 97/98/198/288 ms. Running the
baseline helper with verbose GC statistics increased its service to 3120.651 ms.
The combination of wrapper, native layout and collection behavior can therefore
materially affect these clocks. The exact original driver is used for both
sides of the final timing, memory and disk studies.

One aligned forced-GC memory diagnostic of the original-entrypoint pair,
8,192-post pull, likewise converged on similar service (2907.285 / 2880.504 ms).
Peak physical footprint was 250.20 / 232.72 MiB, final collected heap
137.15 / 126.85 MiB and post-scope heap 89.43 / 66.40 MiB. The trace allocation
was 36,786 / 36,447 MiB including harness work. These individual diagnostic
processes are separate from the primary natural-GC measurements, and cannot
establish the retained-memory distribution by themselves. The final source
also reuses unchanged indexes during dense/expired projection rebuilds and
linearly merges membership edits into the ordered root vector.

The first-cut source can be reconstructed by decompressing and applying the [compressed source patch](evidence/first-cut-source.patch.gz)
to the M63 checkout. Its [source manifest](evidence/source-m64-first-cut.sha256),
[scored observations](evidence/first-cut-timing.json.gz) and
[entrypoint diagnostics](evidence/diagnostic-entrypoints.json.gz) remain available.

## Reproduction

The measurement host was an Apple M4 Pro (14 logical cores, 24 GB), macOS 27.0.1,
jank 0.1-alpha and DLMDB. Native code was compiled with `-O 3`. The source and
object manifests, binary hashes and cache-seeding records are in [evidence](evidence).
The M63 source manifest was compared with every archived Javelin module from
the baseline commit, and the existing M63 binary was verified against its
original published build hash. The final M64 primary and lifecycle binaries
were compiled from one frozen source snapshot. Independent tests cleared before
official timing. Native subprocesses and scored JVM subprocesses ran serially.

The following commands use a fresh local scratch directory. Supply the existing
archived M63 binary/build and source commit where available.

```sh
tools=benchmarks/subscriptions/M64/tools
scratch=target/jank/m64/reproduce
mkdir -p "$scratch/baseline-source" "$scratch/final-source"
git archive 66d4f8d3b7b3341b83e283ea48ce7c6c3cb574d5 src | tar -xf - -C "$scratch/baseline-source"
cp -R src "$scratch/final-source/src"
old=target/jank/m63/sol/build
python3 -B benchmarks/authorization/M51/tools/seed.py \
  "$scratch/baseline-source/src" "$scratch/final-source/src" "$old" "$scratch/final-build"
sh benchmarks/subscriptions/M63/tools/build.sh "$scratch/final-source/src" "$scratch/final-build"
sh "$tools/build.sh" "$scratch/final-source/src" "$scratch/final-build"
python3 -B benchmarks/authorization/M51/tools/seed.py \
  "$scratch/baseline-source/src" "$scratch/baseline-source/src" "$old" "$scratch/baseline-helper-build"
sh "$tools/build.sh" "$scratch/baseline-source/src" "$scratch/baseline-helper-build"
baseline="$old/m63-bench"
primary="$scratch/final-build/m63-bench"
helper="$scratch/final-build/m64-bench"
python3 -B "$tools/score.py" "$baseline" "$primary" "$scratch/timing-final" --suite timing --rounds 3
python3 -B "$tools/score.py" "$baseline" "$primary" "$scratch/memory" --suite memory --rounds 2 --large-rounds 1
python3 -B "$tools/score.py" "$baseline" "$helper" "$scratch/lifecycle" --suite lifecycle --rounds 1 \
  --baseline-helper "$scratch/baseline-helper-build/m64-bench"
python3 -B "$tools/score.py" "$baseline" "$primary" "$scratch/disk" --suite disk --rounds 1
python3 -B "$tools/score.py" "$baseline" "$primary" "$scratch/memory-small-sensitivity" --suite memory --rounds 1 --sizes 1024
python3 -B "$tools/score_datalevin.py" "$helper" ../datalevin "$scratch/disk/summary.json" "$scratch/datalevin" --rounds 1
python3 -B "$tools/tables.py" "$scratch"
```

Fresh native compilation is also supported by running the same build scripts
without seeding objects. When the byte-identical archived M63 binary is absent,
build from the unpacked baseline source using the original M63 build script and
pass `--rebuilt-baseline-source "$scratch/baseline-source/src"` to the scorer.
This explicit option verifies the source manifest and records that the binary
differs from the measured archived baseline. The published measurements use
strict original-binary verification.

## Evidence files

- [Final primary timings](evidence/timing.json.gz) and [pooled summaries](evidence/timing-medians.json.gz)
- [Memory measurements](evidence/memory.json.gz), [additional 1,024 sensitivity pair](evidence/memory-small-sensitivity.json.gz) and [combined footprints](evidence/memory-combined.json.gz)
- [Six-cycle allocation/release measurements](evidence/lifecycle.json.gz) and [summary](evidence/lifecycle-medians.json.gz)
- [File-backed native measurements](evidence/disk.json.gz) and [original Datalevin measurements](evidence/datalevin.json.gz)
- [Build identities](evidence/build.json), [M63 source manifest](evidence/source-m63.sha256), [M64 source manifest](evidence/source-m64.sha256) and [tool manifest](evidence/tools.sha256)
- [First-cut native timings](evidence/first-cut-timing.json.gz), [source patch](evidence/first-cut-source.patch.gz), [entrypoint diagnosis](evidence/diagnostic-entrypoints.json.gz) and [aligned memory diagnosis](evidence/diagnostic-memory-exact.json.gz)
- [Raw numeric outputs and exact replay fixtures](evidence/raw.tar.gz), approximately 10.3 MiB compressed across 158 captures. The archive omits JVM stderr and local diagnostic stack paths.
