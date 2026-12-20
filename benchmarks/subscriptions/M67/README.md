# M67 push subscription delivery

This study compares M66 (`971d67ed254e877233274c65c9e0c50fcedb8759`) with M67
push delivery over an existing local subscription. See the [M66 shared
maintenance study](../M66/README.md) for the preceding manual-refresh work.
The M66 source, all three existing native benchmark binaries and DLMDB were
verified against the committed M66 evidence before compiling this study.

## Final results and tradeoffs

The revised implementation removes duplicate concurrent maintenance for the
same immutable endpoint. The four-reader aligned push trace improves 82.2%
at 1,024 posts and 76.5% at 8,192 compared with the first-cut push variant.
Compared with the revised sequential manual control doing the same visible
work, push complete service is 7.6% and 9.5% higher, respectively. At the larger
size push delivers the last answer at 0.948 ms median and 195.147 ms p99,
including the transaction. The earlier four-reader push p99 was 717.422 ms.

The four-reader filtered policy trace is 3.62 times slower with push than current manual.
Concurrent burst delivery increases writer latency while continuing to progress
with the first callback blocked. The large no-subscriber writer control shows
higher complete service in both the main and follow-up study medians, while
the 1,024-post writer-only totals are essentially unchanged. A 32-idle-listener
measurement shows 32 additional native worker threads, all observed released
after close, with a modest physical-footprint increase in that individual run.

All 60 final measured processes passed (2,096 checked write receipts and
3,023 checked deliveries), including the separate writer-only sensitivity
and memory protocols. The first-cut pilot and non-scored route probe are
reported independently below. See the [delivery ADR](../../../doc/adr/0080-subscription-delivery.md)
for the implementation contract and the [benchmark driver](tools/m67_bench.jank)
for the exact workload and clock placement.

### Final aligned writer and delivery matrix

Thirty-two fresh processes across two rotating rounds execute 960 writes and
1,800 visible reports. All clocks are milliseconds. The median service is
computed over complete process totals. Last-answer and write metrics pool
individual per-step clocks for each cell.

| Posts | Readers | Engine / mode | Processes | Writes | Callbacks | Service total (ms) | Startup (ms) | Write median / p99 (ms) | Last answer median / p99 (ms) | Postcommit wait median / p99 (ms) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1024 | 0 | M66 writer | 2 | 80 | 0 | 6.899 | 0.000 | 0.030 / 2.799 | — | — |
| 1024 | 0 | M67 writer | 2 | 80 | 0 | 6.862 | 0.000 | 0.029 / 2.621 | — | — |
| 1024 | 1 | M66 manual | 2 | 80 | 80 | 72.201 | 6.298 | 0.098 / 4.566 | 0.703 / 12.587 | 0.595 / 10.138 |
| 1024 | 1 | M67 manual | 2 | 80 | 80 | 71.745 | 4.795 | 0.104 / 4.202 | 0.694 / 11.051 | 0.594 / 8.912 |
| 1024 | 1 | M67 push | 2 | 80 | 80 | 75.389 | 5.748 | 0.112 / 4.271 | 0.782 / 16.734 | 0.647 / 14.133 |
| 1024 | 4 | M66 manual | 2 | 80 | 320 | 81.640 | 4.854 | 0.108 / 2.059 | 0.731 / 15.320 | 0.623 / 13.309 |
| 1024 | 4 | M67 manual | 2 | 80 | 320 | 87.740 | 5.428 | 0.116 / 4.133 | 0.775 / 18.149 | 0.665 / 15.553 |
| 1024 | 4 | M67 push | 2 | 80 | 320 | 94.441 | 5.808 | 0.112 / 4.297 | 0.818 / 18.204 | 0.714 / 15.085 |
| 8192 | 0 | M66 writer | 2 | 40 | 0 | 24.942 | 0.000 | 0.034 / 13.234 | — | — |
| 8192 | 0 | M67 writer | 2 | 40 | 0 | 54.007 | 0.000 | 0.035 / 37.241 | — | — |
| 8192 | 1 | M66 manual | 2 | 40 | 40 | 291.293 | 75.154 | 0.141 / 40.152 | 0.831 / 163.211 | 0.694 / 124.774 |
| 8192 | 1 | M67 manual | 2 | 40 | 40 | 299.935 | 69.862 | 0.133 / 41.391 | 0.824 / 165.193 | 0.697 / 127.418 |
| 8192 | 1 | M67 push | 2 | 40 | 40 | 326.256 | 95.956 | 0.141 / 41.580 | 0.859 / 161.490 | 0.721 / 126.289 |
| 8192 | 4 | M66 manual | 2 | 40 | 160 | 449.916 | 99.758 | 0.150 / 39.338 | 0.890 / 226.911 | 0.756 / 207.616 |
| 8192 | 4 | M67 manual | 2 | 40 | 160 | 332.473 | 58.401 | 0.144 / 24.667 | 0.878 / 171.563 | 0.737 / 146.896 |
| 8192 | 4 | M67 push | 2 | 40 | 160 | 363.923 | 73.945 | 0.142 / 36.818 | 0.948 / 195.147 | 0.816 / 178.194 |

| Posts | Readers | Engine / mode | Phase | Write median (ms) | Complete step median (ms) | Last answer median (ms) |
| --- | --- | --- | --- | ---: | ---: | ---: |
| 1024 | 0 | M66 writer | category | 0.029 | 0.029 | — |
| 1024 | 0 | M66 writer | dense | 1.261 | 1.261 | — |
| 1024 | 0 | M67 writer | category | 0.029 | 0.029 | — |
| 1024 | 0 | M67 writer | dense | 1.262 | 1.262 | — |
| 1024 | 1 | M66 manual | category | 0.095 | 0.679 | 0.678 |
| 1024 | 1 | M66 manual | dense | 2.205 | 9.764 | 9.763 |
| 1024 | 1 | M67 manual | category | 0.099 | 0.683 | 0.683 |
| 1024 | 1 | M67 manual | dense | 2.021 | 10.467 | 10.466 |
| 1024 | 1 | M67 push | category | 0.104 | 0.745 | 0.745 |
| 1024 | 1 | M67 push | dense | 2.026 | 10.617 | 10.617 |
| 1024 | 4 | M66 manual | category | 0.107 | 0.722 | 0.721 |
| 1024 | 4 | M66 manual | dense | 2.022 | 13.287 | 13.286 |
| 1024 | 4 | M67 manual | category | 0.113 | 0.764 | 0.764 |
| 1024 | 4 | M67 manual | dense | 2.147 | 13.024 | 13.023 |
| 1024 | 4 | M67 push | category | 0.106 | 0.806 | 0.806 |
| 1024 | 4 | M67 push | dense | 2.090 | 14.861 | 14.861 |
| 8192 | 0 | M66 writer | category | 0.033 | 0.033 | — |
| 8192 | 0 | M66 writer | dense | 12.113 | 12.113 | — |
| 8192 | 0 | M67 writer | category | 0.034 | 0.034 | — |
| 8192 | 0 | M67 writer | dense | 26.694 | 26.694 | — |
| 8192 | 1 | M66 manual | category | 0.140 | 0.821 | 0.820 |
| 8192 | 1 | M66 manual | dense | 30.485 | 133.304 | 133.301 |
| 8192 | 1 | M67 manual | category | 0.131 | 0.805 | 0.804 |
| 8192 | 1 | M67 manual | dense | 30.599 | 138.111 | 138.108 |
| 8192 | 1 | M67 push | category | 0.140 | 0.850 | 0.850 |
| 8192 | 1 | M67 push | dense | 38.470 | 150.713 | 150.713 |
| 8192 | 4 | M66 manual | category | 0.141 | 0.873 | 0.873 |
| 8192 | 4 | M66 manual | dense | 29.314 | 215.126 | 215.124 |
| 8192 | 4 | M67 manual | category | 0.140 | 0.855 | 0.855 |
| 8192 | 4 | M67 manual | dense | 20.519 | 158.696 | 158.695 |
| 8192 | 4 | M67 push | category | 0.141 | 0.939 | 0.939 |
| 8192 | 4 | M67 push | dense | 23.718 | 174.540 | 174.540 |

| Posts | Readers | Engine / mode | Complete service per process (ms) | Startup per process (ms) |
| --- | --- | --- | --- | --- |
| 1024 | 0 | M66 writer | 5.941, 7.856 | 0.000, 0.000 |
| 1024 | 0 | M67 writer | 7.408, 6.315 | 0.000, 0.000 |
| 1024 | 1 | M66 manual | 64.264, 80.138 | 6.810, 5.787 |
| 1024 | 1 | M67 manual | 67.126, 76.364 | 5.382, 4.209 |
| 1024 | 1 | M67 push | 61.015, 89.764 | 5.380, 6.116 |
| 1024 | 4 | M66 manual | 79.205, 84.075 | 3.918, 5.791 |
| 1024 | 4 | M67 manual | 79.241, 96.238 | 5.211, 5.644 |
| 1024 | 4 | M67 push | 90.382, 98.500 | 5.403, 6.212 |
| 8192 | 0 | M66 writer | 24.595, 25.289 | 0.000, 0.000 |
| 8192 | 0 | M67 writer | 32.906, 75.107 | 0.000, 0.000 |
| 8192 | 1 | M66 manual | 244.875, 337.712 | 51.744, 98.564 |
| 8192 | 1 | M67 manual | 342.506, 257.363 | 86.483, 53.240 |
| 8192 | 1 | M67 push | 307.570, 344.942 | 93.550, 98.361 |
| 8192 | 4 | M66 manual | 455.567, 444.265 | 106.363, 93.154 |
| 8192 | 4 | M67 manual | 333.400, 331.545 | 61.748, 55.054 |
| 8192 | 4 | M67 push | 406.227, 321.620 | 90.407, 57.482 |

The 1,024-post four-reader total is 81.640 ms in M66 manual, 87.740 in M67
manual, and 94.441 in M67 push. The large four-reader total is 449.916,
332.473 and 363.923 ms respectively. Both final four-reader push processes at
each size are much faster than their first-cut counterparts. At 1,024 posts,
the final push trace still has a higher total than both manual controls, while
at 8,192 it falls between the two. Large push p99 write latency is 36.818 ms
versus 24.667 ms for current manual and 39.338 ms for M66 manual. The final
singleton push totals are 75.389 and 326.256 ms for small and large versus
71.745 and 299.935 ms for current manual. Those are also adverse medians.
The first-cut versus final route probe directly confirms elimination of the
redundant same-endpoint maintenance. The remaining scheduling and GC costs
are observed in aggregate and their specific contributions remain unresolved.

### Additional writer-only cross-check at 8,192 posts

The main two-pair no-listener large trace regresses from 24.942 to 54.007 ms
complete service, despite a similar category-write median (0.033 to 0.034 ms).
The additional five alternating fresh pairs on the same exact binaries
(200 verified writes) assess the sensitivity of that observation. This is a
separate study with all main samples retained.

| Posts | Readers | Engine / mode | Processes | Writes | Callbacks | Service total (ms) | Startup (ms) | Write median / p99 (ms) | Last answer median / p99 (ms) | Postcommit wait median / p99 (ms) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8192 | 0 | M66 writer | 5 | 100 | 0 | 41.756 | 0.000 | 0.037 / 36.086 | — | — |
| 8192 | 0 | M67 writer | 5 | 100 | 0 | 72.536 | 0.000 | 0.039 / 37.948 | — | — |

| Posts | Readers | Engine / mode | Phase | Write median (ms) | Complete step median (ms) | Last answer median (ms) |
| --- | --- | --- | --- | ---: | ---: | ---: |
| 8192 | 0 | M66 writer | category | 0.036 | 0.036 | — |
| 8192 | 0 | M66 writer | dense | 20.494 | 20.494 | — |
| 8192 | 0 | M67 writer | category | 0.037 | 0.037 | — |
| 8192 | 0 | M67 writer | dense | 35.675 | 35.675 | — |

| Posts | Readers | Engine / mode | Complete service per process (ms) | Startup per process (ms) |
| --- | --- | --- | --- | --- |
| 8192 | 0 | M66 writer | 25.453, 69.464, 25.149, 41.756, 107.580 | 0.000, 0.000, 0.000, 0.000, 0.000 |
| 8192 | 0 | M67 writer | 85.514, 47.879, 28.769, 75.841, 72.536 | 0.000, 0.000, 0.000, 0.000, 0.000 |

The follow-up median is 41.756 to 72.536 ms (+73.7%), with per-process ranges
25.149–107.580 and 28.769–85.514 ms. Three of five paired rounds have higher
M67 complete service. Pooled write p99 is 36.086 to 37.948 ms, while dense
write median rises from 20.494 to 35.675 ms. Category-write median is 0.036 to
0.037 ms. With two dense writes per process, large total service is sensitive
to their cost. The overlapping process ranges and earlier first-cut baseline
variation show meaningful run-to-run variation. The higher median recurs in
this separate observation. A cause for the no-subscriber dense-clock shift
remains unestablished by these measurements.

### Filtered policy delivery

All six processes in two rotating rounds verify the same 18 writes and 49
private-version replacement reports each (108 writes and 294 deliveries in
total). This includes transfers between equivalent and distinct principal
scopes, hidden value writes and complete visible barriers. Tables report
milliseconds and exact counts of observed changed deliveries.

| Posts | Readers | Engine / mode | Processes | Writes | Callbacks | Service total (ms) | Startup (ms) | Write median / p99 (ms) | Last answer median / p99 (ms) | Postcommit wait median / p99 (ms) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1024 | 4 | M66 manual | 2 | 36 | 98 | 320.970 | 9.309 | 0.115 / 16.415 | 8.076 / 39.960 | 7.957 / 24.542 |
| 1024 | 4 | M67 manual | 2 | 36 | 98 | 324.196 | 8.578 | 0.110 / 16.770 | 7.997 / 40.698 | 7.905 / 24.167 |
| 1024 | 4 | M67 push | 2 | 36 | 98 | 1173.271 | 8.796 | 0.128 / 16.165 | 47.438 / 131.858 | 47.322 / 116.732 |

| Posts | Readers | Engine / mode | Phase | Write median (ms) | Complete step median (ms) | Last answer median (ms) |
| --- | --- | --- | --- | ---: | ---: | ---: |
| 1024 | 4 | M66 manual | barrier | 14.498 | 37.477 | 37.475 |
| 1024 | 4 | M66 manual | dense | 15.043 | 36.847 | 36.846 |
| 1024 | 4 | M66 manual | grant-change | 0.111 | 10.376 | 10.283 |
| 1024 | 4 | M66 manual | restore-scope | 0.093 | 10.189 | 5.842 |
| 1024 | 4 | M66 manual | row-transfer | 0.098 | 5.490 | 5.490 |
| 1024 | 4 | M66 manual | value | 0.114 | 6.163 | 3.038 |
| 1024 | 4 | M67 manual | barrier | 15.152 | 38.099 | 38.099 |
| 1024 | 4 | M67 manual | dense | 14.226 | 37.042 | 37.040 |
| 1024 | 4 | M67 manual | grant-change | 0.099 | 10.181 | 10.076 |
| 1024 | 4 | M67 manual | restore-scope | 0.093 | 10.115 | 5.000 |
| 1024 | 4 | M67 manual | row-transfer | 0.098 | 5.567 | 5.566 |
| 1024 | 4 | M67 manual | value | 0.111 | 6.559 | 3.642 |
| 1024 | 4 | M67 push | barrier | 15.189 | 128.512 | 128.512 |
| 1024 | 4 | M67 push | dense | 14.918 | 116.577 | 116.577 |
| 1024 | 4 | M67 push | grant-change | 0.122 | 46.777 | 46.777 |
| 1024 | 4 | M67 push | restore-scope | 0.115 | 47.669 | 47.669 |
| 1024 | 4 | M67 push | row-transfer | 0.122 | 25.465 | 25.465 |
| 1024 | 4 | M67 push | value | 0.127 | 25.087 | 25.087 |

| Posts | Readers | Engine / mode | Complete service per process (ms) | Startup per process (ms) |
| --- | --- | --- | --- | --- |
| 1024 | 4 | M66 manual | 321.462, 320.478 | 10.145, 8.472 |
| 1024 | 4 | M67 manual | 325.464, 322.928 | 8.525, 8.631 |
| 1024 | 4 | M67 push | 1183.626, 1162.916 | 8.751, 8.842 |

| Reader | Phase | Delivered count / steps | M67 push delivery median (ms) |
| --- | --- | ---: | ---: |
| 0 | value | 4/6 | 25.756 |
| 0 | dense | 6/6 | 116.493 |
| 0 | grant-change | 0/6 | — |
| 0 | row-transfer | 6/6 | 25.444 |
| 0 | restore-scope | 0/6 | — |
| 0 | barrier | 6/6 | 128.250 |
| 1 | value | 4/6 | 24.916 |
| 1 | dense | 6/6 | 116.503 |
| 1 | grant-change | 0/6 | — |
| 1 | row-transfer | 6/6 | 24.741 |
| 1 | restore-scope | 0/6 | — |
| 1 | barrier | 6/6 | 128.511 |
| 2 | value | 4/6 | 25.755 |
| 2 | dense | 6/6 | 116.518 |
| 2 | grant-change | 6/6 | 46.777 |
| 2 | row-transfer | 6/6 | 25.174 |
| 2 | restore-scope | 6/6 | 47.669 |
| 2 | barrier | 6/6 | 128.346 |
| 3 | value | 2/6 | 23.030 |
| 3 | dense | 6/6 | 116.475 |
| 3 | grant-change | 0/6 | — |
| 3 | row-transfer | 6/6 | 25.340 |
| 3 | restore-scope | 0/6 | — |
| 3 | barrier | 6/6 | 128.381 |

Complete service is 320.970 ms for M66 manual, 324.196 ms for M67 manual,
and 1,173.271 ms for M67 push. Compared with current manual, push delivers
last answer at 47.438 vs 7.997 ms median and 131.858 vs 40.698 ms p99. The
grant-change phase delivers only to reader 2 and its private version changes
exactly once, while the three other readers observe zero deliveries. All
restoration and hidden-write checks also pass. Multiple workers resolve live
policy views before entering shared endpoint maintenance, and overlapping
authorization/projection and collection are hypotheses for this remaining
slowdown. The route probe checked unfiltered union work. The individual
filtered delivery costs remain unprofiled. The adverse filtered clocks include
all this real work and independent endpoint verification succeeds.


### Slow callback and burst catch-up

The two rotating rounds per arm cover 768 verified writes and 689
actually delivered reports. Each process issues 128 unique visible updates.
Manual processes refresh twice per reader, whereas three nonblocked push
readers consume many intermediate reports. The first push reader is held
inside its first callback through the entire remaining writer burst. Clocks
are milliseconds and the last two columns show observed delivery counts in
reader order.

| Engine / mode | Round | Write median / p99 (ms) | Write total (ms) | Burst window (ms) | First write to last answer (ms) | Release to last answer (ms) | Last write to last answer (ms) | Callback counts by reader | Counts while reader 0 paused |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| M66 manual | 1 | 0.030 / 0.077 | 4.085 | 7.343 | 9.128 | 1.656 | 1.785 | 2, 2, 2, 2 | 1, 1, 1, 1 |
| M66 manual | 2 | 0.033 / 0.089 | 5.789 | 7.862 | 10.141 | 2.132 | 2.279 | 2, 2, 2, 2 | 1, 1, 1, 1 |
| M67 manual | 1 | 0.032 / 0.089 | 4.286 | 7.504 | 9.252 | 1.691 | 1.748 | 2, 2, 2, 2 | 1, 1, 1, 1 |
| M67 manual | 2 | 0.030 / 0.082 | 3.997 | 7.235 | 8.954 | 1.632 | 1.719 | 2, 2, 2, 2 | 1, 1, 1, 1 |
| M67 push | 1 | 0.093 / 0.548 | 15.543 | 22.699 | 25.180 | 2.333 | 2.481 | 2, 120, 120, 122 | 1, 118, 119, 120 |
| M67 push | 2 | 0.155 / 0.521 | 24.152 | 36.409 | 37.516 | 0.853 | 1.107 | 2, 111, 85, 95 | 1, 109, 83, 93 |

The blocked reader receives two callbacks in both push runs, coalescing 126
of 128 visible write endpoints. It has exactly one entered callback at gate
release, when the writer has returned from all 128 writes and all three
other listeners have already delivered intermediate answers. All four finish
with the exact last result. Final catch-up after the gate opens takes 2.333
and 0.853 ms. The three nonblocked listeners deliver 120/120/122 and
111/85/95 callbacks respectively in the two rounds. The number of observed
callbacks demonstrates coalescing and independent progress during a blocked
callback. Internal queue depth and queue-memory use remain unmeasured.

The push writer does incur higher latency here, with write p99 of 0.548 and
0.521 ms compared with 0.089 and 0.082 ms in the corresponding M67 manual
controls. Push's 15.543 and 24.152 ms summed writer clocks increase from
4.286 and 3.997 ms manual. The manual controls perform eight total refreshes
per process and the push arm performs hundreds of visible deliveries. These
bursts have deliberately different delivery work. The concurrent engine work
and allocation/collection are possible contributors to higher writer clocks.
They have not been separately profiled in this protocol.

### Active and idle memory, thread and release observations

Memory is measured once per arm with explicit collection and external 20 ms
physical samples. Three 1,024-post four-reader aligned processes verify 60
writes and 240 visible deliveries. The three idle processes have 128 posts
and 32 established subscriptions each. All closes release exact-history bytes.
Heap and physical footprint values are MiB, startup and close clocks are
milliseconds. A dash means the idle or active protocol lacks that checkpoint.

| Posts | Readers | Engine / mode | Peak physical (MiB) | Loaded heap | Active heap | Final heap | Closed heap | Released heap | Released Δ | Startup (ms) | Close (ms) | Native threads loaded/active/closed/released |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 1024 | 4 | M66 manual | 69.38 | 31.03 | 34.20 | 41.61 | 40.48 | 31.42 | 0.39 | 6.208 | 0.109 | — |
| 1024 | 4 | M67 manual | 69.33 | 31.85 | 34.50 | 42.64 | 40.94 | 32.16 | 0.31 | 6.327 | 0.132 | — |
| 1024 | 4 | M67 push | 69.50 | 31.50 | 34.50 | 41.45 | 41.17 | 31.91 | 0.41 | 5.769 | 0.194 | — |

| Posts | Readers | Engine / mode | Peak physical (MiB) | Loaded heap | Active heap | Final heap | Closed heap | Released heap | Released Δ | Startup (ms) | Close (ms) | Native threads loaded/active/closed/released |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 128 | 32 | M66 manual | 39.89 | 26.31 | 26.52 | — | 26.30 | 26.29 | -0.02 | 2.192 | 0.158 | 14 / 14 / 14 / 14 |
| 128 | 32 | M67 manual | 39.98 | 26.32 | 26.51 | — | 26.31 | 26.31 | -0.01 | 2.153 | 0.352 | 14 / 14 / 14 / 14 |
| 128 | 32 | M67 push | 40.78 | 26.21 | 26.50 | — | 26.48 | 26.28 | 0.06 | 3.198 | 0.999 | 14 / 46 / 14 / 14 |

The active push observed peak is 69.50 MiB versus 69.33 MiB for current manual.
Released-minus-loaded heap is 0.41 vs 0.31 MiB. Active and final checkpoints
include full reports retained in the benchmark harness for validation. The
released checkpoint occurs after those reader/report scopes leave. In the
32-idle-reader push process, the native thread count rises from 14 to 46 and
returns to 14 after close and release. In both manual controls it remains 14.
Observed push idle peak is 40.78 MiB versus current manual 39.98 MiB. Idle
push setup is 3.198 ms vs 2.153 ms and close calls take 0.999 ms vs 0.352 ms.
Collected released-minus-loaded heap delta is +0.06 MiB in push and -0.01 MiB
in current manual. These individual process measurements have limited
statistical scope. Long-run retained memory and larger idle-reader populations
remain unmeasured.

## First-cut pilot and overlapping maintenance

The first implementation delivered correct push results with independent
worker threads, but four concurrent readers duplicated the same maintenance
while each worker awaited its own result. The first-cut aligned study ran
all 32 matched processes in two rotating rounds. All 960 write receipts and
1,800 deliveries were verified. Four-reader push complete service rose to
531.015 ms at 1,024 posts versus 94.320 ms in the same version's sequential
manual control, and 1,546.280 ms at 8,192 versus 393.959 ms manual. Every
four-reader push pair was adverse. The large last-answer p99 grew from
198.759 to 717.422 ms. Writer-only and singleton controls show substantially
smaller differences and process variability. All clocks in the pilot are
retained below separately from the final scores.

| Posts | Readers | Engine / mode | Processes | Writes | Callbacks | Service total (ms) | Startup (ms) | Write median / p99 (ms) | Last answer median / p99 (ms) | Postcommit wait median / p99 (ms) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1024 | 0 | M66 writer | 2 | 80 | 0 | 7.486 | 0.000 | 0.032 / 3.105 | — | — |
| 1024 | 0 | first-cut M67 writer | 2 | 80 | 0 | 8.018 | 0.000 | 0.031 / 2.982 | — | — |
| 1024 | 1 | M66 manual | 2 | 80 | 80 | 77.251 | 8.957 | 0.130 / 3.977 | 0.782 / 13.410 | 0.657 / 11.097 |
| 1024 | 1 | first-cut M67 manual | 2 | 80 | 80 | 68.868 | 6.990 | 0.120 / 2.216 | 0.743 / 11.856 | 0.623 / 9.640 |
| 1024 | 1 | first-cut M67 push | 2 | 80 | 80 | 85.684 | 6.335 | 0.129 / 4.298 | 0.829 / 12.691 | 0.700 / 10.687 |
| 1024 | 4 | M66 manual | 2 | 80 | 320 | 88.828 | 6.122 | 0.137 / 2.339 | 0.841 / 15.728 | 0.710 / 13.443 |
| 1024 | 4 | first-cut M67 manual | 2 | 80 | 320 | 94.320 | 6.322 | 0.134 / 5.134 | 0.829 / 19.729 | 0.693 / 14.595 |
| 1024 | 4 | first-cut M67 push | 2 | 80 | 320 | 531.015 | 6.059 | 0.148 / 5.471 | 7.013 / 81.616 | 6.859 / 79.443 |
| 8192 | 0 | M66 writer | 2 | 40 | 0 | 60.134 | 0.000 | 0.041 / 41.034 | — | — |
| 8192 | 0 | first-cut M67 writer | 2 | 40 | 0 | 57.117 | 0.000 | 0.041 / 46.863 | — | — |
| 8192 | 1 | M66 manual | 2 | 40 | 40 | 312.394 | 85.948 | 0.167 / 42.139 | 0.920 / 179.574 | 0.756 / 161.363 |
| 8192 | 1 | first-cut M67 manual | 2 | 40 | 40 | 322.250 | 95.788 | 0.169 / 43.591 | 0.944 / 173.353 | 0.777 / 131.500 |
| 8192 | 1 | first-cut M67 push | 2 | 40 | 40 | 289.325 | 63.389 | 0.172 / 26.526 | 0.988 / 133.343 | 0.818 / 107.840 |
| 8192 | 4 | M66 manual | 2 | 40 | 160 | 521.266 | 100.855 | 0.166 / 43.845 | 0.983 / 265.505 | 0.821 / 221.660 |
| 8192 | 4 | first-cut M67 manual | 2 | 40 | 160 | 393.959 | 63.603 | 0.165 / 27.946 | 0.923 / 198.759 | 0.756 / 170.932 |
| 8192 | 4 | first-cut M67 push | 2 | 40 | 160 | 1546.280 | 95.900 | 0.173 / 20.951 | 6.987 / 717.422 | 6.811 / 698.161 |

| Posts | Readers | Engine / mode | Phase | Write median (ms) | Complete step median (ms) | Last answer median (ms) |
| --- | --- | --- | --- | ---: | ---: | ---: |
| 1024 | 0 | M66 writer | category | 0.032 | 0.032 | — |
| 1024 | 0 | M66 writer | dense | 1.347 | 1.347 | — |
| 1024 | 0 | first-cut M67 writer | category | 0.030 | 0.030 | — |
| 1024 | 0 | first-cut M67 writer | dense | 1.285 | 1.285 | — |
| 1024 | 1 | M66 manual | category | 0.127 | 0.774 | 0.774 |
| 1024 | 1 | M66 manual | dense | 2.192 | 11.210 | 11.208 |
| 1024 | 1 | first-cut M67 manual | category | 0.117 | 0.736 | 0.735 |
| 1024 | 1 | first-cut M67 manual | dense | 2.122 | 10.142 | 10.140 |
| 1024 | 1 | first-cut M67 push | category | 0.125 | 0.823 | 0.823 |
| 1024 | 1 | first-cut M67 push | dense | 2.162 | 11.238 | 11.238 |
| 1024 | 4 | M66 manual | category | 0.136 | 0.831 | 0.831 |
| 1024 | 4 | M66 manual | dense | 2.204 | 13.507 | 13.505 |
| 1024 | 4 | first-cut M67 manual | category | 0.131 | 0.816 | 0.816 |
| 1024 | 4 | first-cut M67 manual | dense | 2.232 | 14.865 | 14.864 |
| 1024 | 4 | first-cut M67 push | category | 0.147 | 6.808 | 6.808 |
| 1024 | 4 | first-cut M67 push | dense | 2.195 | 70.868 | 70.868 |
| 8192 | 0 | M66 writer | category | 0.040 | 0.040 | — |
| 8192 | 0 | M66 writer | dense | 29.698 | 29.698 | — |
| 8192 | 0 | first-cut M67 writer | category | 0.041 | 0.041 | — |
| 8192 | 0 | first-cut M67 writer | dense | 25.686 | 25.686 | — |
| 8192 | 1 | M66 manual | category | 0.166 | 0.915 | 0.915 |
| 8192 | 1 | M66 manual | dense | 25.502 | 143.901 | 143.897 |
| 8192 | 1 | first-cut M67 manual | category | 0.167 | 0.932 | 0.931 |
| 8192 | 1 | first-cut M67 manual | dense | 25.102 | 141.690 | 141.686 |
| 8192 | 1 | first-cut M67 push | category | 0.171 | 0.978 | 0.978 |
| 8192 | 1 | first-cut M67 push | dense | 26.259 | 131.722 | 131.722 |
| 8192 | 4 | M66 manual | category | 0.165 | 0.969 | 0.968 |
| 8192 | 4 | M66 manual | dense | 41.533 | 244.274 | 244.270 |
| 8192 | 4 | first-cut M67 manual | category | 0.162 | 0.906 | 0.905 |
| 8192 | 4 | first-cut M67 manual | dense | 25.810 | 188.775 | 188.774 |
| 8192 | 4 | first-cut M67 push | category | 0.172 | 6.819 | 6.819 |
| 8192 | 4 | first-cut M67 push | dense | 19.908 | 710.380 | 710.380 |

| Posts | Readers | Engine / mode | Complete service per process (ms) | Startup per process (ms) |
| --- | --- | --- | --- | --- |
| 1024 | 0 | M66 writer | 8.613, 6.359 | 0.000, 0.000 |
| 1024 | 0 | first-cut M67 writer | 8.018, 8.019 | 0.000, 0.000 |
| 1024 | 1 | M66 manual | 82.753, 71.750 | 11.318, 6.596 |
| 1024 | 1 | first-cut M67 manual | 69.349, 68.388 | 7.506, 6.474 |
| 1024 | 1 | first-cut M67 push | 76.531, 94.837 | 6.425, 6.244 |
| 1024 | 4 | M66 manual | 88.992, 88.663 | 6.025, 6.220 |
| 1024 | 4 | first-cut M67 manual | 89.035, 99.605 | 6.234, 6.411 |
| 1024 | 4 | first-cut M67 push | 487.339, 574.692 | 5.954, 6.163 |
| 8192 | 0 | M66 writer | 81.375, 38.893 | 0.000, 0.000 |
| 8192 | 0 | first-cut M67 writer | 29.458, 84.775 | 0.000, 0.000 |
| 8192 | 1 | M66 manual | 264.728, 360.061 | 61.736, 110.161 |
| 8192 | 1 | first-cut M67 manual | 340.498, 304.002 | 125.435, 66.141 |
| 8192 | 1 | first-cut M67 push | 275.978, 302.672 | 60.777, 66.002 |
| 8192 | 4 | M66 manual | 560.770, 481.763 | 98.021, 103.689 |
| 8192 | 4 | first-cut M67 manual | 395.718, 392.200 | 65.288, 61.919 |
| 8192 | 4 | first-cut M67 push | 1536.928, 1555.632 | 90.779, 101.021 |

The unscored [route probe](tools/m67_route_probe.jank) instruments the actual
subscription status after delivery, preserving independent exact answer and
receipt checks from the original driver. In the first-cut 1,024 case, sequential
manual readers shared 54 of 72 selective category refreshes and six of eight
dense refreshes. Push readers shared zero of those 80 refreshes. Actual
revisited roots were 144 versus 576 for category refreshes and 2,048 versus
8,192 for dense. The four workers computed duplicate endpoints before an
existing cached answer became visible. This directed the follow-up in-flight
reuse work. The diagnostic was compiled as a separate native entrypoint and
its route counts are used independently of the scored clocks.


| Cut | Delivery | Phase | Polls | Shared endpoints | Shared delta hits | Actual roots revisited |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| first-cut | manual | category | 72 | 54 | 54 | 144 |
| first-cut | manual | dense | 8 | 6 | 0 | 2048 |
| first-cut | push | category | 72 | 0 | 0 | 576 |
| first-cut | push | dense | 8 | 0 | 0 | 8192 |
| final | manual | category | 72 | 54 | 54 | 144 |
| final | manual | dense | 8 | 6 | 0 | 2048 |
| final | push | category | 72 | 54 | 54 | 144 |
| final | push | dense | 8 | 6 | 0 | 2048 |

The revised automatic workers coordinate identical in-flight maintenance
for the same immutable endpoint, while completing callback delivery on their
separate serial cursors. The actual revisited-root counts now match the
sequential manual control at both category and dense phases. This establishes
that the first-cut parallel duplicate maintenance was removed in the
instrumented workload. The same route probe ran 20 transactions per variant
and delivery mode, verifying every receipt and all 320 reader reports.
These diagnostic routes are kept separate from the measured timing matrix.

The [first-cut source patch](evidence/first-cut-source.patch.gz) reconstructs
all 115 source modules from the M66 Git archive. The first-cut source, native
executable identity and aligned timings are preserved separately.

## Matched work and timing conventions

The [native driver](tools/m67_bench.jank) uses the same source and independent
model in every arm. M66 is compiled with the small [baseline listen adapter](tools/baseline/listen_adapter.jank),
which fails if the unsupported API is called. The M67 build uses the [production
adapter](tools/production/listen_adapter.jank) to invoke `d/listen!`. Neither
adapter is in the writer/manual hot paths of the driver. Both builds use the
same compiler optimization, modules and native dependencies. Code layout,
collection and thread scheduling can still vary across native processes.

The aligned workload extends the [M62 union model](../M62/tools/m62_bench.jank)
used in earlier subscription studies. It creates 1,024 or 8,192 posts with
owner/category relationships and two union support branches. Each transaction
changes an owner's category, with every tenth transaction changing all owner
categories. Every transaction is visible to each listener. At each size we
study (a) ordinary writer with no subscriptions, M66 and M67, (b) one and four
manual-refresh subscriptions on each version, and (c) one and four M67 push
listeners over already-created subscriptions. At 1,024 posts the driver issues 40
transactions per process. At 8,192 posts it issues 20. The driver completes two
fresh alternating rounds and rotates arm order across cases. Each scored
aligned step waits for the expected visible report from **every** reader
before issuing the next transaction. Thus manual and push perform the same visible work for the same sequence of
changes. Writer-only runs execute
identical transactions with no reader maintenance or report work.

The model computes the next expected receipt and exact answer before the
transaction clock starts. Write latency brackets `d/transact!` including the
receipt return. The callback's delivery clock is captured on function entry,
when the full refresh report reaches the listener. Manual refresh invokes the
same capture function immediately after each synchronous `d/refresh!` returns
an observably changed report. Report checking, reporting numeric rows,
fixture creation and comparison with the independent model occur outside the
measured write and delivery clocks. Manual readers are refreshed sequentially.
Push workers can overlap each other and the write operation. Last-answer delay
is elapsed from write start until the last callback entry (manual capture
entry for the manual arm). Postcommit wait is the positive part of the interval
from write return to last answer. Complete step service is elapsed from write start to the later of write
return and last callback/capture entry. It also charges completion of the
sequential manual refresh loop. Startup records handle binding when applicable,
subscription setup, first cached answer and listen registration. Neither the
startup nor initial fixture load is included in the complete service totals.

The scorer verifies each write receipt against the independent model and
checks every callback's complete answer, from/to positions, added/removed
relation rows and observable change flag. It verifies cached final answers
and last-reader release of exact history. No listener report is used as the
oracle for another. Measured p99 uses nearest rank over pooled observations
and process service totals are summarized by the median. Two rounds allow
observing process-to-process variation, with limited tail sample sizes at
8,192 posts.

## Filtered permissions and invisible commits

The scope fixture uses the existing [M66 live policy model](../M66/tools/m66_bench.jank).
Four independent live handles consist of two for the same group-1 principal,
a second group-1 principal, and a distinct group-2 principal. Each six-step
cycle changes one visible value, changes all values, transfers the second
principal to group 2, transfers a post between groups, restores the principal,
and updates values in both groups as a final observable barrier. Three cycles
per process exercise edits hidden from individual readers and changes in
authorized scope. Every expected answer is enumerated independently for that
principal. The private version starts at zero and advances only for observable
change, so the only push deliveries are visible changes. Exact replacement
reports check permission changes, private versions, complete new result and
the absence of relation-delta keys. M66 and M67 manual refresh every reader
on every write, while M67 push waits for each expected visible callback. A
subsequent visible barrier ensures all readers have reached the intended
observable endpoint. Hidden work can finish asynchronously between steps or
coalesce, so filtered complete service compares the observed delivery
contract. Subsequent visible barriers check the private versions and exact
delivery counts for preceding hidden writes as well. Any unexpected delivery
causes the count or exact observable version checks to fail.

## Burst and slow-listener protocol

The burst fixture has 1,024 distinct rows and updates the same visible value
to a new unique integer in each of 128 commits. Four readers begin at the
same endpoint. M66 and M67 manual controls refresh each reader after the
first write and once at the final endpoint. M67 push uses the exact same
write sequence. The first callback for push reader 0 records the report and
waits on an explicit gate. The writer executes in a separate future. The
harness requires the first writer and the complete remaining burst writer
to finish while that gate is closed, then confirms reader 0 has had exactly
one callback and is in `:delivering` before releasing the gate. Every actual
callback (including intermediate deliveries to the three other independent
listeners) is verified against its exact source-revision endpoint. Reader 0
must deliver exactly two callbacks total, and every reader must finish with
the final cached answer. The remaining listeners may deliver different
numbers of intermediate answers depending on scheduling. This is a finite
coalescing test of visible endpoints and writer progress under an artificially
blocked listener. Its measured workload differs from the equal-delivery
aligned trace. The burst window includes driver checks and logging
between writes. Summed individual write latency excludes them. The release
clock is taken after the last write and before opening the gate (or before
manual final refresh), allowing observation of final catch-up time separately.
The number of observed callbacks demonstrates coalescing at the observer.
Internal queue memory remains unmeasured. The implementation uses a shared per-store
notification generation and a single serial worker per listener.

## Separate memory and idle-worker protocol

Memory measurements use the same model and explicit Boehm collection at
load, active, final, close and released checkpoints, separate from scored
timing. The 20 ms Darwin physical-footprint samples and internal checkpoints
establish observed peaks. The driver retains full callback/manual reports in
vectors until the final validation and through final/closed checkpoints.
Those retained answers are harness retention in addition to subscription
state. The released checkpoint occurs after that reader scope exits while the
connection remains open. For the idle protocol the fixture contains 128 posts
and 32 already-established identical manual or push subscriptions with zero
writes. Registration time and close time are recorded independently. Darwin
`proc_pidinfo` observes native thread counts before reader creation, during
active readers and after close and scope release. A bounded observation window
after close allows asynchronous workers to exit. The close clock covers the
close calls themselves. Idle memory is a separate individual observation of 32 readers. Larger-scale
thread and retained-heap distributions remain unmeasured.

## Reproduction

The recorded native builds use jank 0.1-alpha with `-O 3`, DLMDB and the
same companion driver on an Apple M4 Pro (14 cores, 24 GiB memory). To run
against the frozen M66 source and the M67 working source from repository root:

```sh
scratch=target/jank/m67/reproduce
tools=benchmarks/subscriptions/M67/tools
old=target/jank/m66/sol/final-build
mkdir -p "$scratch/baseline-source" "$scratch/final-source"
git archive 971d67ed254e877233274c65c9e0c50fcedb8759 src | tar -xf - -C "$scratch/baseline-source"
cp -R src "$scratch/final-source/src"
python3 -B benchmarks/authorization/M51/tools/seed.py \
  "$scratch/baseline-source/src" "$scratch/baseline-source/src" "$old" "$scratch/baseline-build"
python3 -B benchmarks/authorization/M51/tools/seed.py \
  "$scratch/baseline-source/src" "$scratch/final-source/src" "$old" "$scratch/final-build"
sh "$tools/build.sh" "$scratch/baseline-source/src" "$scratch/baseline-build" baseline
sh "$tools/build.sh" "$scratch/final-source/src" "$scratch/final-build" production
```

The recorded final build was seeded from the intermediate AOT pilot to reuse
the verified unaffected objects, then rebuilt for the second-cut source.
The direct seed from archived M66 above
builds the same source and driver. For a clean clone without the ignored prior
binary cache, build DLMDB using the normal project setup and skip both seed
commands. The M66 baseline is always compiled from the verified Git archive
with the explicit baseline adapter.

The first-cut pilot source is reproducible from the compressed source patch.
Build its original companion binary and the separate route-probe entrypoint
on each source to reproduce the unscored route observations.

```sh
mkdir -p "$scratch/first-cut-source"
git archive 971d67ed254e877233274c65c9e0c50fcedb8759 src | tar -xf - -C "$scratch/first-cut-source"
gzip -dc benchmarks/subscriptions/M67/evidence/first-cut-source.patch.gz > "$scratch/first-cut.patch"
git apply --directory="$scratch/first-cut-source" "$scratch/first-cut.patch"
sh "$tools/build.sh" "$scratch/first-cut-source/src" "$scratch/first-cut-build" production
sh "$tools/build.sh" "$scratch/first-cut-source/src" "$scratch/first-cut-build" production m67-route-probe
sh "$tools/build.sh" "$scratch/final-source/src" "$scratch/final-build" production m67-route-probe
python3 -B "$tools/routes.py" "$scratch/first-cut-build/m67-route-probe" "$scratch/final-build/m67-route-probe" "$scratch/route-diagnostic"
```

```sh
baseline="$scratch/baseline-build/m67-bench"
candidate="$scratch/final-build/m67-bench"
python3 -B "$tools/score.py" "$baseline" "$scratch/first-cut-build/m67-bench" "$scratch/first-cut-aligned" --suite aligned --rounds 2 --baseline-source "$scratch/baseline-source/src"
python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/aligned" --suite aligned --rounds 2 --baseline-source "$scratch/baseline-source/src"
python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/filter" --suite filter --rounds 2 --baseline-source "$scratch/baseline-source/src"
python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/burst" --suite burst --rounds 2 --baseline-source "$scratch/baseline-source/src"
python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/memory" --suite memory --rounds 1 --baseline-source "$scratch/baseline-source/src"
python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/idle" --suite idle --rounds 1 --baseline-source "$scratch/baseline-source/src"
python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/writer-sensitivity" --suite aligned --sizes 8192 --readers 0 --rounds 5 --baseline-source "$scratch/baseline-source/src"
python3 -B "$tools/tables.py" "$scratch"
```

The earlier [M65 file-backed comparison](../M65/README.md#file-backed-comparison-with-original-datalevin)
already records verified ordinary Datalevin disk-query controls. M67 studies
in-memory push delivery, a different workload from those historical timings.

## Evidence

- [Source/build identity and native object reuse](evidence/build.json), [M66 source manifest](evidence/source-m66.sha256), [final M67 source manifest](evidence/source-m67.sha256), and [benchmark tool hashes](evidence/tools.sha256).
- [Final aligned writer and delivery study](evidence/aligned.json.gz) and [separate writer-only sensitivity](evidence/writer-sensitivity.json.gz).
- [Filtered policy delivery](evidence/filter.json.gz), [burst delivery and blocked callback](evidence/burst.json.gz), [active memory](evidence/memory.json.gz), and [idle worker/thread release](evidence/idle.json.gz).
- [First-cut aligned pilot](evidence/first-cut-aligned.json.gz), [first-cut source manifest](evidence/source-m67-first-cut.sha256), [reconstructable source patch](evidence/first-cut-source.patch.gz), and [verified unscored route observations](evidence/route-diagnostic.json.gz).
- [Raw numeric outputs and external memory samples](evidence/raw.tar.gz), 108 members, 140 KiB compressed. Every raw member matches its scratch recording. Local diagnostic stderr and log files are excluded, and the raw and summary archives contain no local personal paths.

All 115 baseline, 115 first-cut, 115 pilot and 115 final source module hashes
were verified against their frozen trees. The first-cut patch reconstructs
all 115 first-cut modules exactly. The native build manifests also verify
that every seeded source object remains byte-identical after compilation.
The diagnostic entrypoints have separate executable hashes. The pilot
timings and final scores retain their respective source and binary identities.
