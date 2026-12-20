# M65 subscription rebuilds

This study follows [M64](../M64/README.md) and compares the original M64
native subscription driver from `23af092753356e2ef6bde8bb5d50b1d4c8868f54`
with M65. [ADR-0078](../../../doc/adr/0078-subscription-probes.md)
describes the engine changes. The M64 source manifest and byte-identical
native benchmark executable were verified against the existing evidence.

## Final in-memory results

With four readers, median time spent on writes and refreshes fell **41.6%
at 1,024 posts** and **46.3% at 8,192 posts**. M65 finished sooner in
all three pairs for each of the four workloads. The clock includes each
reader’s complete refresh report.

At 8,192 posts, changing every owner’s category and refreshing all four
answers took 300 ms, down from 582 ms. Catching up after 33 commits took
261 ms, down from 531 ms. Including subscription setup and first answers,
the full mixed trace fell from 2.81 to 1.71 seconds.

For small edits that changed an answer at 1,024 posts, the median nested
pull refresh stayed below 0.3 ms. The 99th percentile for union refreshes
in that subset rose from 0.810 to 4.428 ms.

These results cover 24 fresh native processes, 7,080 verified write receipts
and 6,750 verified polls. Service and setup-inclusive service use medians of
three individual process totals. Operation medians and nearest-rank p99s
pool samples within each cell. All times in these tables are milliseconds.
See [the matched workload](#matched-final-workload) for cycle counts and
verification details.

| Posts | Workload | Polls/arm | Service M64 / M65 (ms) | Change | Setup + service | Poll median | Poll p99 | Write median | Write p99 | Effective sparse write p99 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1024 | mixed | 2160 | 1003.797 / 586.344 | -41.6% | 1048.333 / 604.350 | 0.133 / 0.137 | 20.069 / 10.623 | 0.043 / 0.045 | 2.250 / 2.319 | 0.159 / 0.193 |
| 1024 | pull | 540 | 202.747 / 147.236 | -27.4% | 214.981 / 154.661 | 0.114 / 0.120 | 10.050 / 6.209 | 0.036 / 0.036 | 1.450 / 1.464 | 0.133 / 0.144 |
| 8192 | mixed | 540 | 2291.083 / 1230.535 | -46.3% | 2813.030 / 1714.217 | 0.200 / 0.189 | 228.244 / 109.691 | 0.057 / 0.055 | 34.213 / 31.337 | 0.226 / 0.202 |
| 8192 | pull | 135 | 705.091 / 268.842 | -61.9% | 1169.422 / 388.364 | 0.160 / 0.177 | 163.101 / 73.083 | 0.047 / 0.046 | 34.751 / 19.096 | 0.181 / 0.225 |

| Posts | Workload | Reader | Changed sparse n | Changed sparse median | Changed sparse p99 | Dense median | Expired median |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1024 | mixed | count | 105 | 0.200 / 0.220 | 0.332 / 0.354 | 1.389 / 0.615 | 0.958 / 0.619 |
| 1024 | mixed | pull | 144 | 0.248 / 0.250 | 0.336 / 0.360 | 7.686 / 4.184 | 11.850 / 6.401 |
| 1024 | mixed | union | 288 | 0.401 / 0.528 | 0.810 / 4.428 | 19.351 / 9.975 | 18.626 / 6.298 |
| 1024 | pull | pull | 144 | 0.264 / 0.259 | 0.375 / 0.379 | 8.501 / 5.380 | 9.857 / 6.178 |
| 8192 | mixed | count | 33 | 0.237 / 0.259 | 0.422 / 0.445 | 12.493 / 6.255 | 11.161 / 5.543 |
| 8192 | mixed | pull | 36 | 0.977 / 0.979 | 2.036 / 1.968 | 89.183 / 37.163 | 108.050 / 40.119 |
| 8192 | mixed | union | 72 | 0.585 / 0.469 | 9.816 / 0.914 | 220.119 / 109.054 | 207.702 / 99.289 |
| 8192 | pull | pull | 36 | 1.780 / 1.716 | 2.083 / 2.427 | 136.949 / 48.147 | 160.112 / 48.662 |

| Posts | Workload | Dense complete step median | Expired complete step median | Complete step p99 | Setup + first answer |
| --- | --- | ---: | ---: | ---: | ---: |
| 1024 | mixed | 53.060 / 26.547 | 52.211 / 22.510 | 55.403 / 30.603 | 43.151 / 18.006 |
| 1024 | pull | 9.947 / 6.888 | 10.980 / 7.294 | 11.399 / 7.404 | 11.581 / 7.425 |
| 8192 | mixed | 581.540 / 300.051 | 530.678 / 261.023 | 601.927 / 312.759 | 521.947 / 483.682 |
| 8192 | pull | 171.978 / 64.931 | 161.612 / 50.336 | 184.409 / 107.467 | 464.331 / 119.522 |

| Posts | Workload | M64 process service (ms) | M65 process service (ms) | M64 startup (ms) | M65 startup (ms) |
| --- | --- | --- | --- | --- | --- |
| 1024 | mixed | 1013.396, 1003.797, 989.088 | 586.344, 583.259, 596.584 | 42.258, 44.536, 43.151 | 18.006, 19.739, 17.556 |
| 1024 | pull | 201.893, 202.747, 207.209 | 145.320, 155.595, 147.236 | 11.581, 12.234, 10.995 | 7.635, 7.264, 7.425 |
| 8192 | mixed | 2430.103, 2238.677, 2291.083 | 1230.535, 1232.468, 1177.086 | 835.857, 505.324, 521.947 | 483.682, 546.446, 259.825 |
| 8192 | pull | 422.916, 739.560, 705.091 | 258.842, 395.943, 268.842 | 162.522, 494.431, 464.331 | 112.529, 380.290, 119.522 |

The 1024 mixed union changed-sparse median increased from 0.401 to 0.528 ms.
Its p99 reflects nine of 288 changed-sparse polls above 1 ms in M65, compared
with two of 288 in M64. Slow calls span category, simultaneous and owner
removal edits, across two of the three M65 processes. At 8192, changed-sparse
pull remained around 1 ms in mixed and 1.7 ms in single-reader runs, with an
increase in the single-reader p99 from 2.083 to 2.427 ms. Small sparse write
p99 increased slightly in both workloads. The higher small-tail measurements
are preserved despite improved complete service. Natural collection and
process setup vary materially at the larger size, as shown by the individual
process clocks. This experiment does not resolve the precise cause of each
individual tail observation. At 8192 in mixed, 48 of the 540 reader polls per
arm are rebuilds. Their pooled time fell from 6.52 to 3.21 seconds, with the
two union readers still consuming 2.55 seconds of the candidate rebuilds.

Initial fixture loading is excluded from all service and startup-inclusive
values. Mixed startup sums the setup and first-answer clocks across four
independent readers, and the two union readers remain separate subscriptions.

## Physical footprint and collected heap

Twelve fresh processes ran the separate memory protocol with three full
cycles each. There are two paired processes per 1,024-post workload and one
pair per 8,192-post workload. All 1,416 write receipts and 1,350 polls were
verified. Every number below is in MiB, with M64 and M65 in that order.
Collected heap is allocated heap less free heap after explicit Boehm
collection. Peak physical footprint is the largest of the 20 ms external
samples and engine checkpoints. Released Δ is the within-process collected
heap after the retained scope exits minus its loaded baseline with the
connection open. Trace allocation includes the independent verification,
logging and model as well as engine work.

| Posts | Workload | Processes/arm | Peak physical | Loaded heap | Active heap | Final heap | After close | Released heap | Released Δ | Trace allocation |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1024 | mixed | 2 | 103.41 / 120.22 | 32.25 / 31.28 | 44.95 / 39.95 | 63.35 / 61.61 | 60.82 / 57.31 | 42.13 / 34.75 | 9.88 / 3.48 | 3155.07 / 2849.77 |
| 1024 | pull | 2 | 68.45 / 68.23 | 31.66 / 31.32 | 35.02 / 32.58 | 39.88 / 37.31 | 39.81 / 37.05 | 35.64 / 32.47 | 3.98 / 1.15 | 951.71 / 892.22 |
| 8192 | mixed | 1 | 607.31 / 537.97 | 63.75 / 46.79 | 141.85 / 106.53 | 332.23 / 285.90 | 317.07 / 268.86 | 134.93 / 87.76 | 71.18 / 40.96 | 49030.92 / 46555.28 |
| 8192 | pull | 1 | 250.05 / 214.03 | 62.52 / 46.75 | 86.47 / 65.62 | 134.86 / 108.33 | 131.93 / 106.58 | 90.39 / 70.86 | 27.87 / 24.11 | 31192.01 / 30715.90 |

| Posts | Workload | M64 peak samples (MiB) | M65 peak samples (MiB) |
| --- | --- | --- | --- |
| 1024 | mixed | 103.42, 103.41 | 120.22, 120.22 |
| 1024 | pull | 68.48, 68.41 | 68.25, 68.22 |
| 8192 | mixed | 607.31 | 537.97 |
| 8192 | pull | 250.05 | 214.03 |

In both 1,024 mixed pairs the physical-footprint peak increased, on average
from 103.41 to 120.22 MiB (+16.3%), while active and released collected heap
and cumulative trace allocation decreased. Single-pull peak was nearly
unchanged at that size. At 8,192 posts, observed mixed peak fell 11.4% and
single-pull peak fell 14.4%. The larger mixed released-minus-loaded heap
decreased from 71.18 to 40.96 MiB. Initial loaded heap also varied materially
in the large processes. These are limited observations with a conservative
collector. The single pair at 8,192 cannot establish a memory distribution.

### Operation-specific allocation and release

The matched [M64 lifecycle helper](../M64/tools/m64_bench.jank) ran six
scopes per process for eight fresh processes, totaling 48 scopes and 120
verified subscribe/refresh pairs. Each last-reader close released exact-history
bytes to zero. The category, dense and 33-commit expired scenarios run twice
per reader. Setup medians use six subscriptions per reader and refresh medians
use two per reader/phase, pooling both union readers in mixed. Below, MiB
values count allocations directly around engine calls. Collection and
verification happen outside those measured intervals.

| Posts | Workload | Reader | Setup allocated | Category allocated | Dense allocated | Expired allocated |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| 1024 | mixed | count | 2.87 / 1.41 | 0.48 / 0.49 | 3.38 / 1.83 | 2.84 / 1.36 |
| 1024 | mixed | pull | 34.98 / 21.80 | 0.23 / 0.23 | 22.10 / 11.04 | 24.38 / 11.20 |
| 1024 | mixed | union | 34.70 / 12.69 | 1.74 / 1.74 | 41.10 / 17.10 | 39.05 / 14.66 |
| 1024 | pull | pull | 34.99 / 21.80 | 0.23 / 0.23 | 22.10 / 11.04 | 24.38 / 11.19 |
| 8192 | mixed | count | 21.26 / 9.55 | 0.49 / 0.48 | 26.39 / 14.58 | 21.21 / 9.49 |
| 8192 | mixed | pull | 726.40 / 620.92 | 0.24 / 0.23 | 178.37 / 89.83 | 192.84 / 87.35 |
| 8192 | mixed | union | 272.84 / 96.83 | 1.75 / 1.75 | 332.98 / 137.13 | 311.69 / 112.64 |
| 8192 | pull | pull | 726.40 / 620.91 | 0.22 / 0.23 | 178.38 / 89.83 | 192.84 / 87.34 |

| Posts | Workload | Peak physical | M64 released heap Δ per cycle | M65 released heap Δ per cycle |
| --- | --- | ---: | --- | --- |
| 1024 | mixed | 86.03 / 85.89 | +8.46, +2.08, +13.45, +2.56, +13.45, +13.38 | +4.17, +0.27, +4.91, +3.21, +0.93, +1.22 |
| 1024 | pull | 68.25 / 68.13 | +4.04, +5.17, +0.42, +0.41, +3.41, +3.69 | +1.77, +2.76, +2.77, +2.86, +3.07, +3.18 |
| 8192 | mixed | 304.74 / 286.84 | +0.48, +58.35, +5.78, +63.78, +77.12, +4.88 | +37.52, +3.94, +42.82, +4.30, +3.39, +3.53 |
| 8192 | pull | 146.70 / 146.20 | +0.09, +1.46, +17.90, +1.43, +1.43, +17.68 | +0.07, +19.11, +2.05, +2.03, +2.11, +1.82 |

The large union dense allocation fell 58.8%, from 332.98 to 137.13 MiB per
reader. The expired allocation fell 63.9%, from 311.69 to 112.64 MiB.
Large pull dense and expired allocations fell roughly in half, while its
initial subscription still allocates around 621 MiB. Sparse category allocation
stays near its prior values, including around 1.75 MiB for the union reader.
The separate lifecycle peak decreased for all four cells. Collected heap after
the sixth released scope was lower in each workload, including 13.38 to
1.22 MiB above loaded heap at 1,024 mixed, and 4.88 to 3.53 MiB at 8,192 mixed.
Within-process released heap varied by tens of MiB at the large scale. These
six scopes demonstrate repeated close and exact-history release, and longer-run
retained-heap behavior remains unmeasured.

## File-backed comparison with original Datalevin

Each M64 and M65 file-backed case ran once in a new temporary DLMDB store,
using the same three-cycle trace. The eight processes verify 944 write
receipts and 900 polls. Four original Datalevin JVM recordings from M64 are
included as a historical ordinary-query control. Each recording was scored
after an unscored prime on a separate store, at the original Datalevin commit
`cf77b26ea5c80812fe46612b1606043a3749dd71` and default cache configuration.
The recorded control checks complete fresh query/pull answers and receipt
construction. The separately timed endpoint-report column adds the cost of
constructing the observable differences for a caller wanting old/new reports.

The reuse validator confirmed original archive, Git blob and replay identities
and compared all 472 recorded write receipts and 450 poll observables with
both newly scored native arms. Only the two native versions were timed again
here. All times are milliseconds.

| Posts | Workload | Polls/arm | M64 / M65 service | Archived Datalevin ordinary service | Datalevin + endpoint report | Setup + service M64 / M65 / Datalevin |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1024 | mixed | 180 | 285.931 / 173.616 | 685.853 | 833.961 | 329.751 / 192.820 / 714.973 |
| 1024 | pull | 45 | 81.054 / 61.328 | 354.321 | 356.291 | 93.230 / 72.097 / 370.596 |
| 8192 | mixed | 180 | 2409.568 / 1388.464 | 3579.091 | 5585.600 | 2952.061 / 1921.952 / 3715.869 |
| 8192 | pull | 45 | 769.004 / 300.369 | 1809.749 | 1818.868 | 1302.718 / 419.152 / 1898.306 |

| Posts | Workload | Poll median M64 / M65 / Datalevin | Poll p99 | Write median | Write p99 | Setup + first M64 / M65 / Datalevin |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1024 | mixed | 0.141 / 0.142 / 3.537 | 23.030 / 10.878 / 12.263 | 0.235 / 0.212 / 0.471 | 2.689 / 2.507 / 4.645 | 43.820 / 19.204 / 29.119 |
| 1024 | pull | 0.120 / 0.121 / 8.491 | 10.639 / 6.099 / 15.050 | 0.193 / 0.178 / 0.381 | 3.291 / 1.772 / 4.801 | 12.176 / 10.769 / 16.276 |
| 8192 | mixed | 0.226 / 0.198 / 16.570 | 229.197 / 126.868 / 69.549 | 0.197 / 0.203 / 0.425 | 21.421 / 39.116 / 18.567 | 542.493 / 533.488 / 136.778 |
| 8192 | pull | 0.166 / 0.173 / 64.261 | 170.456 / 50.301 / 88.828 | 0.184 / 0.222 / 0.370 | 37.623 / 15.951 / 19.060 | 533.714 / 118.783 / 88.557 |

For the 8,192-post mixed case, M65's complete service is 1,388.464 ms
compared with the archived 3,579.091 ms ordinary Datalevin result. Including
first answer and subscription setup, the totals are 1,921.952 and 3,715.869
ms. Datalevin begins returning answers faster in this larger workload,
its ordinary poll p99 is 69.549 ms compared with 126.868 ms in M65, and its
write p99 is 18.567 ms compared with 39.116 ms in M65. The M65 large mixed
write p99 also increased compared with M64 (21.421 ms). Each trace
had 118 writes. The three updates that changed every owner’s category
were the three slowest writes in each version, so the second slowest
of those updates determined p99. In 8,192 standalone
pull, Datalevin first answer is 88.557 ms versus M65 startup and first answer
118.783 ms. These differences matter for startup- and tail-sensitive readers.
The observed full traces favor native subscriptions for this replay. The
historical JVM controls and single fresh native pair per cell limit statistical
inference, especially for tails.

## Where M64 spent rebuild time

The 8,192-post mixed workload has two equivalent union subscriptions, one
scalar count, and one ordered nested pull projection. Its M64 dense and
33-commit expired complete-step medians were 628.837 and 632.743 ms. The two
union readers each cost approximately 243 ms on either rebuild path, and the
pull reader cost 102.439 ms dense and 134.216 ms expired.

The [component probe](tools/rebuild_profile.jank) instruments the actual
M64 subscription refresh on the frozen baseline source. It uses nested clocks
and Boehm allocated-byte counters around state advancement, root discovery,
maintenance rebuild, binding fold, projection rerender and report construction.
Every receipt, report, cached answer and exact-history release is checked.
Two fresh processes each ran one full 15-step trace, with 80 writes and 60
reader polls. The first overlapped a separate JIT verification workload. The
second ran without another requested compiler/test workload. This is an
instrumented diagnostic compiled as its own entrypoint, separate from scoring.

The following table reports the quiet diagnostic in milliseconds. Nested
clocks are inclusive, so their values cannot be added together to obtain an
independent total.

| Phase | Reader | Refresh | Next state | Maintenance rebuild | Binding folds | Report | Pull rerender |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| dense | union 0 | 246.10 | 195.11 | 187.03 | 177.30 | 50.97 | — |
| dense | union 3 | 227.14 | 203.49 | 197.44 | 188.43 | 23.62 | — |
| dense | count | 31.41 | 31.40 | 30.55 | 30.51 | 0.00 | — |
| dense | pull | 105.29 | 105.27 | — | — | 0.00 | 100.31 |
| expired | union 0 | 232.11 | 198.64 | 198.44 | 190.02 | 33.45 | — |
| expired | union 3 | 235.71 | 172.92 | 172.72 | 163.04 | 62.76 | — |
| expired | count | 12.92 | 12.90 | 12.79 | 12.76 | 0.00 | — |
| expired | pull | 130.43 | 130.41 | 41.35 | 38.90 | 0.01 | 87.67 |

The union folds dominate the maintenance rebuild. An independent count-only
probe over the same prepared branches in the quiet run visits 16,383 and
8,192 bindings. It costs 123.509 ms combined for the dense endpoint and
139.299 ms for the expired endpoint, allocating approximately 236 MiB in each.
The full union binding folds allocate roughly 270 MiB, including support
construction. The count-only operation is a separate lower-work measurement
with its own collection history. It identifies the considerable allocation in
generic EAV traversal and row binding independently of support aggregation.

Union response construction also traverses the whole result to compare
endpoints. The dense case has 8,184 additions and 9 removals. The expired case
has eight additions and eight removals, and the response still allocates about
42.5 MiB. Both union readers have equal root/support/result values but distinct
objects. Their duplicate computation accounts for much of the mixed service.
For pull the dense rerender consumes about 100 ms and 156.6 MiB, while expiry
also needs a base maintenance rebuild. These observations directed the work on
direct-slot probes, result crossings and prepared pull projection.

## First-cut pilot and sensitivity

The first M65 candidate replaced generic full-binding materialization with
slot-indexed EAV probes and changed rebuild report crossings. Its pilot used
the same original `m63-bench` entrypoint in both builds. Four small processes
used three cycles and four large processes used one cycle each. All answers,
receipts and reports matched the independent model.

| Posts | Workload | M64 / first-cut M65 service (ms) | Change |
| --- | --- | ---: | ---: |
| 1024 | mixed | 256.396 / 158.559 | -38.2% |
| 1024 | pull | 52.310 / 49.765 | -4.9% |
| 8192 | mixed | 1157.428 / 732.712 | -36.7% |
| 8192 | pull | 208.874 / 332.881 | +59.4% |

The larger single-pull pilot was adverse. An additional balanced-order
three-cycle sensitivity test confirmed variability within the candidate.

| Order | M64 service (ms) | First-cut M65 service (ms) | Candidate setup + first (ms) |
| --- | ---: | ---: | ---: |
| M64 first | 449.101 | 447.619 | 149.372 |
| M65 first | 450.533 | 704.581 | 529.714 |

In the slower process the candidate's complete write clock increased from
65.674 to 113.247 ms, wall time from 7.87 to 16.13 s and dense pull median
from 90.237 to 140.114 ms. The first candidate process matched the baseline,
with dense 89.912 vs 86.652 ms and expired 91.997 vs 100.639 ms. Sparse
ordered membership refreshes stayed around 1.6–2.0 ms. The profile and pilot
point to workload and collection sensitivity as well as remaining pull
projection work. All first-cut results and the frozen source patch are
retained separately from final measurements.

The prepared-projector iteration initially failed ahead-of-time compilation
because jank emitted an incomplete C++ assignment for a recursively captured
local pattern compiler. A top-level private implementation replaced the local
recursive captures. The [AOT diagnostic](evidence/aot-prepared-projector-failure.json)
and [failed source manifest](evidence/source-m65-aot-failed.sha256) retain that
build failure. The failed variant has no scored times.

## Matched final workload

The final study uses the unchanged [M63 service driver](../M63/tools/m63_bench.jank)
and [M62 trace](../M62/tools/m62_bench.jank), compiled as the original
`m63-bench` entrypoint on both M64 and M65. The M64 first-cut investigation
showed that extra native entrypoint code can materially change collection
and allocation behavior. Using the identical entrypoint controls that
difference. The 1,024-post cases have twelve cycles and the 8,192-post cases
have three cycles, with fifteen polls per cycle. There are three alternating
fresh pairs for each size and workload. Initial fixture loading occurs before
the scored trace, and subscription startup and first answer are separately
measured. All timed operations include natural GC and the complete refresh
report or transaction receipt. Independent model verification, logging and the
separately timed 256 cached dereferences are outside complete service.

The traces include selective category and reference edits, membership removal
and restoration, support-only edits, unrelated writes, true no-op and net-zero
transactions, idle polls, a roundtrip, dense category changes and 32-/33-commit
covered/expired intervals. Every report, cached answer, prior snapshot, and
write receipt is verified. The original M64 validator additionally checks
route status and exact-history release. Mixed costs two independent union
subscriptions, one scalar count and one nested ordered pull subscription.

The memory and release protocols are unchanged from M64. Explicit collection
and 20 ms external physical-footprint sampling are used separately from the
natural-GC timing runs. The lifecycle experiment uses the same M64 helper
entrypoint compiled against both sources. It times allocation directly around
subscription setup and refresh, checks all reports and closes, and examines
collected heap after each independent scope exits while the connection stays
open. Physical footprint, live heap and cumulative allocation are reported
independently. The cumulative whole-trace counter includes checking and logging.

The original Datalevin ordinary disk control is reused from the M64 study.
Its original commit, JVM driver hash, helper binary identity and recorded
replay hashes are verified. The [reuse validator](tools/verify_datalevin.py)
checks the archive's committed Git blob identities and compares every
Datalevin receipt count, publication/poll step and endpoint-report observable
with the new M64 and M65 file-backed native runs. The JVM processes used a
complete unscored prime trace before each original scoring run. Their clocks
remain earlier measurements from the same host.

## Reproduction

Native builds use jank 0.1-alpha with `-O 3`, DLMDB and the same original
benchmark modules. The Apple M4 Pro host has 14 logical cores and 24 GiB memory.
The primary and helper baseline binaries are the exact verified binaries in
`target/jank/m64/sol/final-build`. Build the frozen M64 source and the final M65
working source into separate scratch directories.

```sh
tools=benchmarks/subscriptions/M65/tools
scratch=target/jank/m65/reproduce
old=target/jank/m64/sol/final-build
mkdir -p "$scratch/baseline-source" "$scratch/final-source"
git archive 23af092753356e2ef6bde8bb5d50b1d4c8868f54 src | tar -xf - -C "$scratch/baseline-source"
cp -R src "$scratch/final-source/src"
python3 -B benchmarks/authorization/M51/tools/seed.py \
  "$scratch/baseline-source/src" "$scratch/final-source/src" "$old" "$scratch/final-build"
sh benchmarks/subscriptions/M63/tools/build.sh "$scratch/final-source/src" "$scratch/final-build"
sh benchmarks/subscriptions/M64/tools/build.sh "$scratch/final-source/src" "$scratch/final-build"
baseline="$old/m63-bench"
candidate="$scratch/final-build/m63-bench"
helper="$scratch/final-build/m64-bench"
python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/timing" --suite timing --rounds 3
python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/memory" --suite memory --rounds 2 --large-rounds 1
python3 -B "$tools/score.py" "$baseline" "$helper" "$scratch/lifecycle" --suite lifecycle --rounds 1 --baseline-helper "$old/m64-bench"
python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/disk" --suite disk --rounds 1
python3 -B "$tools/verify_datalevin.py" "$scratch/disk/summary.json" "$scratch/datalevin-reuse"
python3 -B "$tools/tables.py" "$scratch"
```

For a clean clone without the archived target binaries, build DLMDB using the
normal repository setup and compile both baseline entrypoints from the Git
archive. The same build scripts can compile final M65 without the seed step.

```sh
old="$scratch/baseline-build"
sh benchmarks/subscriptions/M63/tools/build.sh "$scratch/baseline-source/src" "$old"
sh benchmarks/subscriptions/M64/tools/build.sh "$scratch/baseline-source/src" "$old"
sh benchmarks/subscriptions/M63/tools/build.sh "$scratch/final-source/src" "$scratch/final-build"
sh benchmarks/subscriptions/M64/tools/build.sh "$scratch/final-source/src" "$scratch/final-build"
baseline="$old/m63-bench"
```

Append `--rebuilt-baseline-source "$scratch/baseline-source/src"` to each
`score.py` command. The scorer verifies source against the archived manifest
and records whether the binary is byte-identical. The archive reuse
verification of Datalevin requires the exact original M64 binary. For fresh
ordinary disk controls, replay using the M64 Datalevin driver and reproduction
instructions in [M64](../M64/README.md), substituting the new M65 helper to
generate the replay. The scored M65 measurements here use the frozen final
working source and the Datalevin clocks are from the historical M64 archive.

Compile the instrumented baseline profile against frozen M64 source.
Its binding probe uses M64’s original traversal.

```sh
python3 -B benchmarks/authorization/M51/tools/seed.py \
  "$scratch/baseline-source/src" "$scratch/baseline-source/src" "$old" "$scratch/profile-build"
sh "$tools/build-profile.sh" "$scratch/baseline-source/src" "$scratch/profile-build"
"$scratch/profile-build/rebuild-profile" 8192 1 > "$scratch/profile.ednl"
```

The first-cut source patch is provided as compressed unified diff relative to
the baseline commit. Its measurements are diagnostic and preserved independently
of the final source, binary and results.

## Evidence

- [Final source and binary identities](evidence/build.json), [M64 source manifest](evidence/source-m64.sha256), [M65 source manifest](evidence/source-m65.sha256) and [tool hashes](evidence/tools.sha256).
- [Primary paired timings](evidence/timing.json.gz) and [per-case metrics](evidence/timing-medians.json.gz).
- [Memory protocol](evidence/memory.json.gz), [footprint checkpoints](evidence/memory-footprint.json.gz), [six-cycle allocation and release](evidence/lifecycle.json.gz) and [lifecycle metrics](evidence/lifecycle-medians.json.gz).
- [Native disk runs](evidence/disk.json.gz) and [archived Datalevin replay verification](evidence/datalevin-reuse.json.gz).
- [M64 nested instrumented profile](evidence/profile.json.gz), [first-cut small pilot](evidence/first-cut-pilot.json.gz), [large pilot](evidence/first-cut-pilot-large.json.gz), [balanced-order sensitivity](evidence/first-cut-sensitivity.json.gz), and [first-cut source patch](evidence/first-cut-source.patch.gz).
- [Raw numeric output and memory samples](evidence/raw.tar.gz) (106 members, 479 KiB compressed). Raw member bytes were checked against the scratch recordings. The archive excludes local diagnostic stderr/logs and contains no local personal paths.

All 114 baseline and final source module hashes were verified against the
frozen trees. Final build records also preserve the seeded module hashes
and confirm that each reused object was byte-identical after compilation.
