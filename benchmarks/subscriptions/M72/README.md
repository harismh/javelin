# M72 · Maintaining large nested-pull collections

This study compares the exact M71 commit
`0d13c69a9d10c1989fe9601d0f5d2152f4fb3821`
with [M72's compact pull trees and sparse collection updates](../../../doc/adr/0085-ordered-pull-membership.md).

## Final results

At 10,000 children, a single middle-child removal took **0.325 ms to
refresh**, down from 158.970 ms, and restoration took 0.330 ms, down
from 172.080 ms. Refresh allocation fell from about 791 MiB to
205 KiB for removal and 227 KiB for restoration. Under live authorization,
permission transfer and membership changes fell from 170–176 ms to
0.494–0.603 ms, with 623–772 KiB of allocation. Every such edit retained
the identity of all 9,999 unchanged children and 9,089 unchanged details.

Repeated changes at the front, middle and tail of the plain collection
took 0.075–0.586 ms in M72. Moving a child out near the front cost
0.564 ms compared with 0.075 ms near the tail, as the update shifts
a different length of the ordered suffix. At 10,000 visible children,
the corresponding filtered transfer removals took 0.746 and 0.256 ms.
The repeated-membership service total over twelve measured changes fell
from 6,934 to 25.1 ms (plain) and from 4,674 to 8.7 ms (filtered).
One plain M72 writer sample took 37.945 ms, yielding 43.942 ms of service
in that process. The other process took 6.247 ms in total.

The 10,000-child mixed trace improved 7.6% for complete plain write/refresh
service and 33.0% for filtered service. The plain dense refresh, however,
rose from 348 to 521 ms despite about 29 MiB less refresh allocation.
The median whole checked trace rose from 9.54 to
17.03 seconds. Fresh queries and subscription startup were also slower
in those plain mixed samples. Filtered whole-trace time fell from
17.84 to 15.65 seconds. Small leaf changes remained submillisecond, and
automatic delivery of membership changes at 1,000 children improved
as well.

Heap results are mixed. In the plain repeated-membership study, where
both pairs' loaded heaps were close, active minus loaded heap fell
from 20.00 to 15.93 MiB, absolute active heap from 132.62 to 128.86 MiB,
and physical peak from 259.50 to 243.68 MiB. Holding twelve previous
answers and model states added 0.69 MiB instead of 1.13 MiB. The
collected released heap delta increased from 0.41 to 16.23 MiB.

In the separate eight-leaf-version retention study, plain median
absolute active heap fell from 132.59 to 95.16 MiB, but active minus
loaded heap rose from 20.19 to 24.89 MiB across different loaded-heap
regimes. Two pairs with closely matched loaded heaps had smaller M72
active-minus-loaded heap. Filtered median active minus loaded heap
fell from 73.69 to 71.28 MiB and absolute active heap from 224.80 to
223.33 MiB, with essentially equal physical peaks. These process-wide
heap and footprint observations should be interpreted alongside the
paired raw checkpoints and the separate zero-edit startup/close controls.
In the latter, both plain and filtered active-minus-loaded heap medians
were lower (27.39 to 19.72 MiB and 72.04 to 71.07 MiB), while median
absolute heap and physical peak were higher. M72 released near the loaded
heap in all four zero-edit controls. The plain and filtered startup both
allocated about 29 MiB less at 10,000 children.

## Interpreting the large-case clocks and memory

The plain 10,000-child mixed workload's complete checked-clock observations
were 8.83, 9.54 and 19.98 seconds in M71, and 17.03, 14.50 and 17.79
seconds in M72. The median subscription startup clock rose from 265 to
1,022 ms, and the summed scored fresh-query clocks from 2,921 to 6,285 ms.
The fresh-query work uses the same query and reference data. Its individual
allocation counts remain essentially equal. The first two M71 processes
ran markedly faster than both the final M71 process and the M72 processes.
In the leaf-retention study, plain startup and fresh-query clocks instead
improved, with different observed loaded/active heap regimes. Even the
zero-edit control has large loaded heap and startup differences across
processes. The measured clocks demonstrate substantial process variability,
and its contribution to the mixed-trace difference remains uncertain.
All measured process service and fresh query observations are retained.

The source change removes the root collection's per-child ordinal map
and stores the projected value directly for leaf nodes. For the initial
plain 10,000-child fixture this eliminates 10,000 entries in the root
ordinal map and 9,090 detail-leaf wrapper maps and singleton child-node
maps. These counts follow from the frozen tree layout and the fixture's
missing detail references. The process-wide collected heap measurements
also include the store and query data, reference model, runtime caches,
and conservative collection effects.

The most comparable repeated-membership plain runs have similar loaded
heaps in each pair. Both have lower M72 active-minus-loaded and absolute
active values. The same holds for the zero-edit pairs with closely
matched loaded heaps (plain pair 2 and filtered pair 1). The
plain repeated-membership release delta was higher with M72, while
the filtered release delta was lower with M72. The zero-edit control
demonstrates near-loaded release in both M72 shapes. The release test
also verifies that subscriptions and filtered handles close, dereferencing
the subscription returns nil, and exact write-history retention drops
to zero. A larger collected heap after close can reflect retained
objects or conservative GC roots. These finite single-close observations
leave persistence across repeated lifecycles unresolved.

## Matched workloads and clocks

The [M72 companion](tools/m72_bench.jank) calls the unchanged
[M69 plain](../M69/tools/m69_bench.jank) and [M70 live-authorized](../M70/tools/m70_bench.jank)
nested-pull drivers. They maintain one scalar pull of a watched root, whose
ordered reverse child references contain child ID and name and a nested
detail ID/value. Every 11th child lacks a detail reference and every 13th
detail initially lacks a value. The filtered version includes about 10%
additional unauthorized children, and uses live group-dependent policies
on root, child and detail attributes.

The plain mixed trace cycles through late and middle leaf updates, removal
of a child via its parent reference, restoration and a dense detail update.
The filtered trace cycles through visible and hidden leaf changes, child
and detail permission transfer away and back, membership movement and
return, root scope revocation, scope restoration and a dense edit. Both
traces measure reverse membership via `:child/_parent`, including the
change to authorized membership after permission transfer. The nested
forward detail reference has cardinality one. Forward cardinality-many
edits are covered by functional tests outside the timing study. The
original drivers check every receipt and the entire returned report and
cached result against an independent plain-map oracle, alongside a fresh
`d/q` and the unchanged previous endpoint. Filtered manual reports
check the private version and hidden-write silence. Automatic checks
use the same visible barriers and omit the fresh query during the
hidden step, as in M70.

Three fresh alternating process pairs per shape and size measure the
manual mixed trace at 1,000 and 10,000 children. Each process performs
one verified warmup cycle and three or two measured cycles at 1,000
and 10,000 respectively. Two automatic pairs at 1,000 run one warmup
and two scored cycles per shape.

The separate memory cases retain eight previous immutable results from
successive leaf edits, together with their oracle model states, then
check those old versions after explicit collection. Two fresh process
pairs at 1,000 and three at 10,000 per shape capture loaded, active,
retained, active-only, closed and released heap and physical footprint.
The active minus loaded metric is calculated individually within each
process, before summarizing fresh paired samples. The old-answers
retained increment includes the reference harness. All heap values
are Boehm heap in use after requested full collection and physical
peak is the largest sampled or checkpoint process physical footprint.

The supplemental zero-edit control uses the exact same two executables
and retention driver with zero cycles, two fresh pairs for each shape at
10,000 children. It verifies the initial fresh query, zero retained old
answers, closed handles, cleared subscription result and released exact
history. Its collected heap checkpoints are independent of edit-induced
allocations.

The new repeated-membership trace at 10,000 makes a removal and
restoration at each of the front, middle, and tail of the ordered child
collection. Plain runs move each child to another root. Filtered runs
transfer the front and tail child's authorization (including its detail)
and move the middle child. The driver repeats the trace, verifying
every fresh query, exact report, preserved prior result and unchanged
child/detail identity counts. One warmup cycle precedes two retained
cycles, holding twelve previous model/answer versions across collection.
Two fresh pairs per shape perform that trace, with memory checkpoints at
the same stages as the leaf-retention study. Timing in this last study
includes the effect of accumulating older versions during scored edits.

Manual service sums write receipt and refresh/report clocks. The
automatic delivery clock measures from starting the write to callback
entry, and service uses the maximum of write and delivery. Hidden
automatic steps have a writer clock only. Both kinds exclude fixture
load, initial query, independent validation, previous-answer checks
and fresh query clocks. The whole checked-workload clock includes those
activities, warmup, setup, close and any requested memory collections.
The separate startup clock brackets subscription creation plus automatic
registration if used and excludes handle binding and validation. The
reported allocation is Boehm cumulative allocated bytes across manual
refresh or the full automatic interaction. P99 uses nearest rank over
each pooled cell, with limited sample counts per phase. The complete
service, fresh query total, startup and whole-workload summaries use
medians across fresh processes. In all tables, slash-separated values are
M71 / M72 except where the column explicitly lists different quantities.

### Manual mixed trace

| Shape | Children | Pairs | Scored steps/arm | Complete service (ms) | Fresh q total (ms) | Whole checked workload (ms) | Startup (ms) | Startup allocated (MiB) | Writer median/p99 (ms), M71 then M72 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| filtered | 1000 | 3 | 81 | 394.626 / 364.237 | 360.068 / 334.553 | 1358.613 / 1324.051 | 36.699 / 52.131 | 92.20 / 89.67 | 0.147 / 25.226, 0.151 / 24.812 |
| filtered | 10000 | 3 | 54 | 4715.174 / 3160.421 | 4913.751 / 4963.683 | 17839.854 / 15646.287 | 557.649 / 528.613 | 1609.73 / 1580.69 | 0.212 / 327.584, 0.212 / 347.319 |
| plain | 1000 | 3 | 45 | 113.777 / 104.741 | 204.362 / 191.426 | 642.267 / 590.130 | 16.768 / 13.469 | 38.93 / 36.41 | 0.145 / 18.204, 0.135 / 19.345 |
| plain | 10000 | 3 | 30 | 1846.458 / 1705.255 | 2921.035 / 6284.950 | 9542.688 / 17031.044 | 264.835 / 1021.998 | 1076.21 / 1047.16 | 0.195 / 335.590, 0.184 / 325.818 |

| Shape | Children | Phase | Refresh/delivery median (ms) | P99 (ms) | Refresh/interaction allocated median (KiB) | Fresh q median (ms) | Equal children | Shared children | Equal details | Shared details |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| filtered | 1000 | visible-leaf | 0.226 / 0.236 | 0.257 / 0.251 | 476.05 / 471.34 | 15.039 / 14.133 | 999 | 999 / 999 | 908 | 908 / 908 |
| filtered | 1000 | hidden-leaf | 0.156 / 0.148 | 0.184 / 5.346 | 334.31 / 340.89 | 14.301 / 14.715 | 1000 | 1000 / 1000 | 909 | 909 / 909 |
| filtered | 1000 | transfer-away | 2.076 / 0.275 | 5.539 / 0.301 | 10874.25 / 539.20 | 15.162 / 14.105 | 999 | 999 / 999 | 908 | 908 / 908 |
| filtered | 1000 | transfer-back | 1.746 / 0.306 | 6.108 / 0.352 | 11013.67 / 651.53 | 14.037 / 14.159 | 999 | 999 / 999 | 908 | 908 / 908 |
| filtered | 1000 | move-away | 1.612 / 0.244 | 5.917 / 0.323 | 10835.44 / 503.95 | 14.151 / 13.853 | 999 | 999 / 999 | 908 | 908 / 908 |
| filtered | 1000 | move-back | 1.797 / 0.264 | 5.210 / 0.326 | 10892.39 / 531.42 | 13.958 / 14.141 | 999 | 999 / 999 | 908 | 908 / 908 |
| filtered | 1000 | revoke | 0.271 / 0.279 | 0.320 / 0.295 | 577.36 / 571.78 | 0.092 / 0.095 | 0 | 0 / 0 | 0 | 0 / 0 |
| filtered | 1000 | restore | 41.351 / 38.885 | 44.888 / 42.912 | 94890.11 / 92309.83 | 14.730 / 14.797 | 0 | 0 / 0 | 0 | 0 / 0 |
| filtered | 1000 | dense | 54.583 / 54.776 | 64.904 / 68.177 | 128039.62 / 128494.33 | 15.039 / 15.174 | 91 | 91 / 91 | 0 | 0 / 0 |
| filtered | 10000 | visible-leaf | 0.303 / 0.284 | 0.320 / 0.296 | 479.02 / 472.58 | 325.301 / 324.635 | 9999 | 9999 / 9999 | 9089 | 9089 / 9089 |
| filtered | 10000 | hidden-leaf | 0.174 / 0.165 | 0.238 / 0.216 | 339.81 / 337.27 | 331.820 / 305.488 | 10000 | 10000 / 10000 | 9090 | 9090 / 9090 |
| filtered | 10000 | transfer-away | 175.572 / 0.520 | 432.389 / 0.584 | 810635.27 / 657.20 | 321.151 / 322.774 | 9999 | 9999 / 9999 | 9089 | 9089 / 9089 |
| filtered | 10000 | transfer-back | 172.972 / 0.603 | 448.565 / 0.614 | 810983.80 / 771.73 | 341.651 / 330.777 | 9999 | 9999 / 9999 | 9089 | 9089 / 9089 |
| filtered | 10000 | move-away | 176.199 / 0.494 | 443.941 / 0.530 | 810598.17 / 623.32 | 315.294 / 328.154 | 9999 | 9999 / 9999 | 9089 | 9089 / 9089 |
| filtered | 10000 | move-back | 170.382 / 0.534 | 459.127 / 0.586 | 810867.41 / 645.98 | 315.597 / 301.723 | 9999 | 9999 / 9999 | 9089 | 9089 / 9089 |
| filtered | 10000 | revoke | 0.310 / 0.305 | 0.330 / 0.319 | 573.80 / 573.77 | 0.160 / 0.167 | 0 | 0 / 0 | 0 | 0 / 0 |
| filtered | 10000 | restore | 653.492 / 594.739 | 1166.701 / 1012.890 | 1654407.59 / 1624674.94 | 331.377 / 308.851 | 0 | 0 / 0 | 0 | 0 / 0 |
| filtered | 10000 | dense | 781.950 / 696.342 | 1190.933 / 1081.762 | 1654399.42 / 1624674.09 | 322.714 / 320.562 | 910 | 0 / 0 | 0 | 0 / 0 |
| plain | 1000 | leaf-last | 0.078 / 0.082 | 0.094 / 0.098 | 86.80 / 88.36 | 13.877 / 12.601 | 999 | 999 / 999 | 908 | 908 / 908 |
| plain | 1000 | leaf-middle | 0.072 / 0.070 | 0.092 / 0.102 | 91.50 / 88.98 | 13.205 / 13.159 | 999 | 999 / 999 | 908 | 908 / 908 |
| plain | 1000 | move-away | 3.308 / 0.088 | 3.992 / 0.099 | 10417.44 / 87.30 | 13.976 / 12.387 | 999 | 999 / 999 | 908 | 908 / 908 |
| plain | 1000 | move-back | 1.725 / 0.104 | 3.697 / 2.328 | 10472.44 / 115.50 | 14.074 / 11.411 | 999 | 999 / 999 | 908 | 908 / 908 |
| plain | 1000 | dense | 15.116 / 16.016 | 17.463 / 19.446 | 36070.27 / 36523.23 | 14.600 / 13.842 | 91 | 91 / 91 | 0 | 0 / 0 |
| plain | 10000 | leaf-last | 0.085 / 0.093 | 0.096 / 0.103 | 89.33 / 86.48 | 290.920 / 621.236 | 9999 | 9999 / 9999 | 9089 | 9089 / 9089 |
| plain | 10000 | leaf-middle | 0.100 / 0.093 | 0.139 / 0.100 | 87.16 / 88.66 | 282.963 / 631.529 | 9999 | 9999 / 9999 | 9089 | 9089 / 9089 |
| plain | 10000 | move-away | 158.970 / 0.325 | 445.591 / 0.385 | 810186.23 / 204.55 | 302.601 / 646.264 | 9999 | 9999 / 9999 | 9089 | 9089 / 9089 |
| plain | 10000 | move-back | 172.080 / 0.330 | 443.034 / 0.385 | 810447.41 / 227.34 | 301.220 / 639.086 | 9999 | 9999 / 9999 | 9089 | 9089 / 9089 |
| plain | 10000 | dense | 348.406 / 520.556 | 590.932 / 603.104 | 1103279.34 / 1073552.48 | 314.477 / 517.838 | 910 | 0 / 0 | 0 | 0 / 0 |

| Shape | Children | M71 service by process (ms) | M72 service by process (ms) |
| --- | ---: | --- | --- |
| filtered | 1000 | 418.904, 394.626, 380.325 | 377.989, 364.237, 346.158 |
| filtered | 10000 | 4715.174, 4603.675, 7891.040 | 3160.421, 4376.648, 3133.749 |
| plain | 1000 | 113.777, 120.201, 109.924 | 91.315, 115.529, 104.741 |
| plain | 10000 | 1636.950, 1846.458, 3247.224 | 1705.255, 1367.830, 1791.172 |

### Automatic delivery

| Shape | Children | Pairs | Scored steps/arm | Complete service (ms) | Fresh q total (ms) | Whole checked workload (ms) | Startup (ms) | Startup allocated (MiB) | Writer median/p99 (ms), M71 then M72 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| filtered | 1000 | 2 | 36 | 252.751 / 218.393 | 198.558 / 181.375 | 953.474 / 921.566 | 45.453 / 42.834 | 92.21 / 89.67 | 0.148 / 22.516, 0.141 / 22.400 |
| plain | 1000 | 2 | 20 | 74.693 / 60.574 | 136.523 / 117.618 | 475.786 / 432.505 | 14.136 / 12.623 | 38.93 / 36.41 | 0.126 / 17.208, 0.123 / 16.511 |

| Shape | Children | Phase | Refresh/delivery median (ms) | P99 (ms) | Refresh/interaction allocated median (KiB) | Fresh q median (ms) | Equal children | Shared children | Equal details | Shared details |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| filtered | 1000 | visible-leaf | 0.444 / 0.414 | 0.460 / 0.429 | 605.12 / 596.85 | 13.024 / 13.088 | 999 | 999 / 999 | 908 | 908 / 908 |
| filtered | 1000 | transfer-away | 3.415 / 0.432 | 5.089 / 0.469 | 11056.09 / 731.15 | 15.473 / 13.350 | 999 | 999 / 999 | 908 | 908 / 908 |
| filtered | 1000 | transfer-back | 1.812 / 0.519 | 4.658 / 0.560 | 11214.02 / 850.80 | 13.322 / 13.148 | 999 | 999 / 999 | 908 | 908 / 908 |
| filtered | 1000 | move-away | 3.123 / 0.442 | 4.360 / 0.471 | 10997.90 / 677.92 | 13.171 / 13.612 | 999 | 999 / 999 | 908 | 908 / 908 |
| filtered | 1000 | move-back | 1.916 / 0.468 | 2.085 / 3.549 | 11054.27 / 701.25 | 14.284 / 11.242 | 999 | 999 / 999 | 908 | 908 / 908 |
| filtered | 1000 | revoke | 0.443 / 0.422 | 0.497 / 0.431 | 711.31 / 698.09 | 0.092 / 0.099 | 0 | 0 / 0 | 0 | 0 / 0 |
| filtered | 1000 | restore | 38.730 / 34.047 | 40.715 / 35.297 | 95029.67 / 92452.95 | 15.226 / 12.968 | 0 | 0 / 0 | 0 | 0 / 0 |
| filtered | 1000 | dense | 74.608 / 71.910 | 81.454 / 75.506 | 168832.06 / 169289.04 | 14.098 / 13.902 | 91 | 91 / 91 | 0 | 0 / 0 |
| plain | 1000 | leaf-last | 0.228 / 0.223 | 0.248 / 0.248 | 189.41 / 185.84 | 12.774 / 11.893 | 999 | 999 / 999 | 908 | 908 / 908 |
| plain | 1000 | leaf-middle | 0.234 / 0.212 | 0.238 / 0.218 | 184.54 / 190.90 | 12.903 / 11.575 | 999 | 999 / 999 | 908 | 908 / 908 |
| plain | 1000 | move-away | 3.639 / 0.252 | 4.032 / 0.275 | 10555.38 / 219.07 | 13.723 / 10.784 | 999 | 999 / 999 | 908 | 908 / 908 |
| plain | 1000 | move-back | 1.762 / 0.274 | 3.604 / 0.296 | 10609.34 / 250.49 | 14.140 / 11.617 | 999 | 999 / 999 | 908 | 908 / 908 |
| plain | 1000 | dense | 31.532 / 28.978 | 31.990 / 31.698 | 72564.08 / 73015.23 | 13.871 / 13.173 | 91 | 91 / 91 | 0 | 0 / 0 |

| Shape | Children | M71 service by process (ms) | M72 service by process (ms) |
| --- | ---: | --- | --- |
| filtered | 1000 | 244.995, 260.507 | 221.472, 215.313 |
| plain | 1000 | 75.254, 74.132 | 63.449, 57.699 |

### Leaf retention

| Shape | Children | Pairs | Scored steps/arm | Complete service (ms) | Fresh q total (ms) | Whole checked workload (ms) | Startup (ms) | Startup allocated (MiB) | Writer median/p99 (ms), M71 then M72 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| filtered | 1000 | 2 | 16 | 3.042 / 3.058 | 112.963 / 100.699 | 969.821 / 932.656 | 40.812 / 36.727 | 92.20 / 89.68 | 0.122 / 0.211, 0.119 / 0.241 |
| filtered | 10000 | 3 | 24 | 3.567 / 3.440 | 7989.384 / 8204.323 | 14259.028 / 14432.472 | 1827.757 / 1878.539 | 1609.73 / 1580.70 | 0.174 / 0.211, 0.170 / 0.234 |
| plain | 1000 | 2 | 16 | 1.603 / 1.593 | 89.895 / 88.590 | 864.269 / 861.966 | 16.273 / 15.785 | 38.94 / 36.42 | 0.114 / 0.186, 0.109 / 0.200 |
| plain | 10000 | 3 | 24 | 2.044 / 2.035 | 5454.526 / 2030.567 | 9803.707 / 4422.777 | 977.397 / 233.690 | 1076.20 / 1047.17 | 0.154 / 0.207, 0.159 / 0.187 |

| Shape | Children | Phase | Refresh/delivery median (ms) | P99 (ms) | Refresh/interaction allocated median (KiB) | Fresh q median (ms) | Equal children | Shared children | Equal details | Shared details |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| filtered | 1000 | retain-leaf | 0.215 / 0.224 | 0.659 / 0.384 | 473.95 / 473.82 | 14.812 / 12.515 | 999 | 999 / 999 | 908 | 908 / 908 |
| filtered | 10000 | retain-leaf | 0.248 / 0.239 | 0.629 / 1.603 | 475.91 / 475.25 | 991.272 / 989.511 | 9999 | 9999 / 9999 | 9089 | 9089 / 9089 |
| plain | 1000 | retain-leaf | 0.074 / 0.075 | 0.133 / 0.125 | 90.55 / 88.80 | 10.444 / 10.309 | 999 | 999 / 999 | 908 | 908 / 908 |
| plain | 10000 | retain-leaf | 0.088 / 0.088 | 0.404 / 1.286 | 87.23 / 88.51 | 659.218 / 254.450 | 9999 | 9999 / 9999 | 9089 | 9089 / 9089 |

| Shape | Children | M71 service by process (ms) | M72 service by process (ms) |
| --- | ---: | --- | --- |
| filtered | 1000 | 2.916, 3.167 | 3.115, 3.002 |
| filtered | 10000 | 3.759, 3.410, 3.567 | 3.440, 4.676, 3.270 |
| plain | 1000 | 1.580, 1.627 | 1.585, 1.600 |
| plain | 10000 | 2.348, 2.044, 1.818 | 2.035, 3.154, 1.966 |

All heap and physical values are MiB. Each line is a matched pair.

| Shape | Children | Pair | Peak physical | Loaded heap | Active heap | Active − loaded | Old answers retained heap | Retained − active | Active-only heap | Released heap | Released − loaded |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| filtered | 1000 | 1 | 71.20 / 71.30 | 34.05 / 33.81 | 43.00 / 42.70 | 8.95 / 8.89 | 43.27 / 42.88 | 0.27 / 0.18 | 43.25 / 42.87 | 34.36 / 34.10 | 0.30 / 0.29 |
| filtered | 1000 | 2 | 88.89 / 71.23 | 40.79 / 33.97 | 52.55 / 42.70 | 11.76 / 8.72 | 52.72 / 42.89 | 0.17 / 0.20 | 52.69 / 42.89 | 41.13 / 42.50 | 0.34 / 8.53 |
| filtered | 10000 | 1 | 281.24 / 386.08 | 84.55 / 152.05 | 150.77 / 223.33 | 66.21 / 71.28 | 151.26 / 223.78 | 0.50 / 0.45 | 151.25 / 223.78 | 85.12 / 221.30 | 0.56 / 69.25 |
| filtered | 10000 | 2 | 385.97 / 386.17 | 151.11 / 150.59 | 224.80 / 223.57 | 73.69 / 72.98 | 225.30 / 224.04 | 0.49 / 0.46 | 225.30 / 224.03 | 151.75 / 151.25 | 0.64 / 0.66 |
| filtered | 10000 | 3 | 386.02 / 264.89 | 149.84 / 84.25 | 225.18 / 145.91 | 75.35 / 61.67 | 225.68 / 146.27 | 0.50 / 0.36 | 225.68 / 146.27 | 223.34 / 84.69 | 73.50 / 0.45 |
| plain | 1000 | 1 | 69.84 / 69.98 | 33.53 / 32.45 | 41.03 / 40.80 | 7.50 / 8.34 | 41.20 / 41.01 | 0.16 / 0.21 | 41.17 / 40.99 | 33.70 / 32.72 | 0.17 / 0.27 |
| plain | 1000 | 2 | 69.81 / 69.84 | 33.41 / 33.38 | 41.05 / 40.69 | 7.64 / 7.31 | 41.18 / 40.89 | 0.14 / 0.20 | 41.16 / 40.87 | 41.11 / 33.61 | 7.70 / 0.23 |
| plain | 10000 | 1 | 260.42 / 243.72 | 112.40 / 113.48 | 132.59 / 127.26 | 20.19 / 13.78 | 132.91 / 127.64 | 0.32 / 0.38 | 132.89 / 127.61 | 132.79 / 113.81 | 20.38 / 0.33 |
| plain | 10000 | 2 | 243.53 / 190.27 | 113.85 / 69.52 | 133.04 / 95.16 | 19.18 / 25.64 | 133.32 / 95.43 | 0.29 / 0.27 | 133.27 / 95.40 | 121.62 / 95.32 | 7.77 / 25.80 |
| plain | 10000 | 3 | 191.02 / 190.95 | 69.48 / 69.89 | 96.89 / 94.79 | 27.41 / 24.89 | 97.20 / 95.08 | 0.31 / 0.30 | 97.19 / 95.05 | 97.07 / 70.16 | 27.59 / 0.27 |

| Shape | Children | Median active − loaded | Median active heap | Median retained − active | Median released − loaded | Median sampled peak |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| filtered | 1000 | 10.36 / 8.80 | 47.78 / 42.70 | 0.22 / 0.19 | 0.32 / 4.41 | 80.05 / 71.27 |
| filtered | 10000 | 73.69 / 71.28 | 224.80 / 223.33 | 0.50 / 0.45 | 0.64 / 0.66 | 385.97 / 386.08 |
| plain | 1000 | 7.57 / 7.83 | 41.04 / 40.74 | 0.15 / 0.21 | 3.94 / 0.25 | 69.83 / 69.91 |
| plain | 10000 | 20.19 / 24.89 | 132.59 / 95.16 | 0.31 / 0.30 | 20.38 / 0.33 | 243.53 / 190.95 |

### Repeated membership

| Shape | Children | Pairs | Scored steps/arm | Complete service (ms) | Fresh q total (ms) | Whole checked workload (ms) | Startup (ms) | Startup allocated (MiB) | Writer median/p99 (ms), M71 then M72 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| filtered | 10000 | 2 | 24 | 4673.898 / 8.697 | 6889.712 / 7722.044 | 22684.850 / 16889.537 | 1215.318 / 1193.925 | 1609.73 / 1580.70 | 0.209 / 0.244, 0.216 / 0.298 |
| plain | 10000 | 2 | 24 | 6933.729 / 25.095 | 9821.383 / 10060.030 | 30554.968 / 19914.858 | 968.525 / 976.366 | 1076.20 / 1047.17 | 0.210 / 0.268, 0.194 / 37.945 |

| Shape | Children | Phase | Refresh/delivery median (ms) | P99 (ms) | Refresh/interaction allocated median (KiB) | Fresh q median (ms) | Equal children | Shared children | Equal details | Shared details |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| filtered | 10000 | transfer-front-away | 389.143 / 0.746 | 664.912 / 0.752 | 810634.12 / 788.44 | 551.476 / 662.705 | 9999 | 9999 / 9999 | 9089 | 9089 / 9089 |
| filtered | 10000 | transfer-front-back | 390.063 / 0.780 | 665.316 / 0.795 | 810992.63 / 900.86 | 601.436 / 649.096 | 9999 | 9999 / 9999 | 9089 | 9089 / 9089 |
| filtered | 10000 | move-middle-away | 385.893 / 0.482 | 666.334 / 0.508 | 810604.05 / 622.69 | 495.365 / 540.003 | 9999 | 9999 / 9999 | 9089 | 9089 / 9089 |
| filtered | 10000 | move-middle-back | 401.320 / 0.485 | 682.446 / 0.493 | 810865.87 / 646.07 | 520.715 / 661.369 | 9999 | 9999 / 9999 | 9089 | 9089 / 9089 |
| filtered | 10000 | transfer-tail-away | 394.241 / 0.256 | 649.174 / 0.271 | 810622.45 / 522.18 | 549.364 / 652.929 | 9999 | 9999 / 9999 | 9089 | 9089 / 9089 |
| filtered | 10000 | transfer-tail-back | 357.238 / 0.298 | 672.761 / 0.324 | 810967.58 / 621.42 | 549.821 / 638.332 | 9999 | 9999 / 9999 | 9089 | 9089 / 9089 |
| plain | 10000 | move-front-away | 572.552 / 0.564 | 607.521 / 0.586 | 810189.05 / 328.22 | 808.408 / 848.430 | 9999 | 9999 / 9999 | 9089 | 9089 / 9089 |
| plain | 10000 | move-front-back | 588.205 / 0.586 | 604.861 / 0.598 | 810443.12 / 361.09 | 831.432 / 853.121 | 9999 | 9999 / 9999 | 9089 | 9089 / 9089 |
| plain | 10000 | move-middle-away | 612.130 / 0.305 | 631.518 / 0.310 | 810186.18 / 202.68 | 832.591 / 856.544 | 9999 | 9999 / 9999 | 9089 | 9089 / 9089 |
| plain | 10000 | move-middle-back | 572.491 / 0.334 | 602.265 / 0.346 | 810454.16 / 233.32 | 835.323 / 854.838 | 9999 | 9999 / 9999 | 9089 | 9089 / 9089 |
| plain | 10000 | move-tail-away | 595.606 / 0.075 | 600.948 / 0.078 | 810183.07 / 73.20 | 832.131 / 870.712 | 9999 | 9999 / 9999 | 9089 | 9089 / 9089 |
| plain | 10000 | move-tail-back | 583.431 / 0.091 | 592.365 / 0.102 | 810449.15 / 96.78 | 819.376 / 871.149 | 9999 | 9999 / 9999 | 9089 | 9089 / 9089 |

| Shape | Children | M71 service by process (ms) | M72 service by process (ms) |
| --- | ---: | --- | --- |
| filtered | 10000 | 1468.061, 7879.735 | 8.686, 8.707 |
| plain | 10000 | 6914.532, 6952.925 | 6.247, 43.942 |

All heap and physical values are MiB. Each line is a matched pair.

| Shape | Children | Pair | Peak physical | Loaded heap | Active heap | Active − loaded | Old answers retained heap | Retained − active | Active-only heap | Released heap | Released − loaded |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| filtered | 10000 | 1 | 297.70 / 385.67 | 85.18 / 151.25 | 150.91 / 221.57 | 65.73 / 70.32 | 152.78 / 222.18 | 1.87 / 0.62 | 152.25 / 222.09 | 149.45 / 152.13 | 64.27 / 0.88 |
| filtered | 10000 | 2 | 402.75 / 265.69 | 149.82 / 84.81 | 224.81 / 146.10 | 74.99 / 61.29 | 226.81 / 146.67 | 2.00 / 0.57 | 226.34 / 146.56 | 223.06 / 85.48 | 73.24 / 0.67 |
| plain | 10000 | 1 | 259.94 / 243.81 | 112.39 / 113.85 | 132.19 / 129.06 | 19.80 / 15.21 | 133.12 / 129.67 | 0.93 / 0.61 | 132.58 / 129.43 | 112.84 / 129.33 | 0.45 / 15.48 |
| plain | 10000 | 2 | 259.06 / 243.55 | 112.85 / 112.01 | 133.04 / 128.66 | 20.19 / 16.65 | 134.38 / 129.43 | 1.34 / 0.77 | 133.82 / 129.22 | 113.21 / 129.00 | 0.36 / 16.99 |

| Shape | Children | Median active − loaded | Median active heap | Median retained − active | Median released − loaded | Median sampled peak |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| filtered | 10000 | 70.36 / 65.80 | 187.86 / 183.83 | 1.93 / 0.59 | 68.75 / 0.78 | 350.23 / 325.68 |
| plain | 10000 | 20.00 / 15.93 | 132.62 / 128.86 | 1.13 / 0.69 | 0.41 / 16.23 | 259.50 / 243.68 |

### Startup and close without edits

| Shape | Children | Pairs | Startup (ms) | Startup allocated (MiB) | Whole checked workload (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| filtered | 10000 | 2 | 1218.716 / 1858.475 | 1609.73 / 1580.70 | 4170.252 / 5658.943 |
| plain | 10000 | 2 | 251.648 / 602.565 | 1076.20 / 1047.17 | 1934.012 / 2804.450 |

All heap and physical values are MiB. Each line is a matched pair.

| Shape | Children | Pair | Peak physical | Loaded heap | Active heap | Active − loaded | Old answers retained heap | Retained − active | Active-only heap | Released heap | Released − loaded |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| filtered | 10000 | 1 | 386.11 / 386.11 | 151.59 / 153.39 | 224.53 / 222.98 | 72.95 / 69.59 | 224.53 / 222.98 | 0.00 / 0.00 | 224.53 / 222.98 | 222.49 / 153.79 | 70.90 / 0.40 |
| filtered | 10000 | 2 | 280.28 / 385.69 | 84.60 / 149.11 | 155.72 / 221.67 | 71.12 / 72.56 | 155.72 / 221.67 | 0.00 / 0.00 | 155.72 / 221.67 | 149.28 / 149.50 | 64.68 / 0.39 |
| plain | 10000 | 1 | 189.41 / 226.09 | 68.81 / 112.41 | 96.88 / 126.85 | 28.07 / 14.43 | 96.88 / 126.85 | -0.00 / 0.00 | 96.88 / 126.84 | 68.91 / 112.51 | 0.10 / 0.10 |
| plain | 10000 | 2 | 189.00 / 173.70 | 70.32 / 69.90 | 97.03 / 94.91 | 26.71 / 25.00 | 97.02 / 94.91 | -0.00 / 0.00 | 97.02 / 94.90 | 70.42 / 69.96 | 0.10 / 0.06 |

| Shape | Children | Median active − loaded | Median active heap | Median retained − active | Median released − loaded | Median sampled peak |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| filtered | 10000 | 72.04 / 71.07 | 190.13 / 222.33 | 0.00 / 0.00 | 67.79 / 0.39 | 333.20 / 385.90 |
| plain | 10000 | 27.39 / 19.72 | 96.96 / 110.88 | -0.00 / 0.00 | 0.10 / 0.08 | 189.20 / 199.90 |
## Reproduction

The benchmark uses the same companion entrypoint on both engines with
jank 0.1-alpha at `-O 3` on an Apple M4 Pro (14 cores, 24 GiB memory).
The baseline source is M71 at
`0d13c69a9d10c1989fe9601d0f5d2152f4fb3821`. Apply M72's patch
to a separate copy of this exact commit. Optional seeding uses the
existing verified M71 delivery benchmark build and checks reused object
bytes. A clean clone can omit the two seed commands once the normal
DLMDB build exists.

```sh
scratch=target/jank/m72/reproduce
tools=benchmarks/subscriptions/M72/tools
old=target/jank/m71/sol/final-build
mkdir -p "$scratch/baseline-source" "$scratch/final-source"
git archive 0d13c69a9d10c1989fe9601d0f5d2152f4fb3821 src | tar -xf - -C "$scratch/baseline-source"
git archive 0d13c69a9d10c1989fe9601d0f5d2152f4fb3821 src | tar -xf - -C "$scratch/final-source"
gzip -dc benchmarks/subscriptions/M72/evidence/m72-source.patch.gz > "$scratch/m72.patch"
git apply --directory="$scratch/final-source" "$scratch/m72.patch"
python3 -B benchmarks/authorization/M51/tools/seed.py "$scratch/baseline-source/src" "$scratch/baseline-source/src" "$old" "$scratch/baseline-build"
python3 -B benchmarks/authorization/M51/tools/seed.py "$scratch/baseline-source/src" "$scratch/final-source/src" "$old" "$scratch/final-build"
extra="$PWD/benchmarks/subscriptions/M70/tools:$PWD/$tools"
sh benchmarks/subscriptions/M69/tools/build.sh "$scratch/baseline-source/src" "$scratch/baseline-build" m72-bench "$extra"
sh benchmarks/subscriptions/M69/tools/build.sh "$scratch/final-source/src" "$scratch/final-build" m72-bench "$extra"
baseline="$scratch/baseline-build/m72-bench"
candidate="$scratch/final-build/m72-bench"
python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/timing" --suite timing --rounds 3 --baseline-source "$scratch/baseline-source/src"
python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/push" --suite push --rounds 2 --baseline-source "$scratch/baseline-source/src"
python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/memory" --suite memory --rounds 3 --small-rounds 2 --baseline-source "$scratch/baseline-source/src"
python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/stress" --suite stress --rounds 2 --baseline-source "$scratch/baseline-source/src"
python3 -B "$tools/startup.py" "$baseline" "$candidate" "$scratch/startup" --rounds 2 --baseline-source "$scratch/baseline-source/src"
python3 -B "$tools/tables.py" "$scratch"
```

## Evidence

- [Native build identities](evidence/build.json), [M71 source manifest](evidence/source-m71.sha256), [M72 source manifest](evidence/source-m72.sha256), [tool hashes](evidence/tools.sha256), and [M72 source patch](evidence/m72-source.patch.gz).
- [Manual mixed timings](evidence/timing.json.gz), [automatic delivery](evidence/push.json.gz), [leaf retention](evidence/memory.json.gz), [repeated membership](evidence/stress.json.gz), and [zero-edit startup/close](evidence/startup.json.gz).
- [Raw numeric recordings and memory samples](evidence/raw.tar.gz).

The five studies contain 68 verified native process records, 1,060
receipts and answer transitions (including warmup), and 1,006 visible
changes. The supplemental startup study verifies zero retained older
answers and exact history release in eight additional zero-edit
processes included in that count. All 140 raw archive members match
their scratch recordings byte-for-byte. The M72 patch reconstructs
all 118 frozen source modules, and build records verify all reused
seed object bytes against the measured binaries.
