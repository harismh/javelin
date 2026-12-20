# M66 shared subscription maintenance

M66 follows [M65](../M65/README.md), comparing the frozen source at
`22e46083e3e63ace5327f2aa460fe88925efb611` with the shared immutable
subscription implementation. The [M65 native source, primary executable
and lifecycle helper](../M65/evidence/build.json) were verified byte for byte.
Both versions use the original M63 benchmark for the unchanged mixed and
single-reader traces, and the same new entrypoint for fan-out and live policy
scope comparisons.

## Final mixed and single-reader results

Across three fresh alternating pairs, M66 improved mixed complete service by
21.4% at 1,024 posts and 28.7% at 8,192 posts. Both mixed traces improved in
every individual pair. The larger trace, including subscription setup and
first answer, fell from 1,756.814 to 1,166.953 ms. Dense and expired complete
steps at that size fell from 300.322 to 204.421 ms and 257.754 to 185.330 ms.
The aligned duplicate union reader's changed-sparse median fell from 0.485 to
0.040 ms at 8,192, after the first-cut regression was addressed. The two
union readers retain separate positions and refresh reports. Single-reader pull
complete service rose 0.9% at 1,024 and 10.5% at 8,192 in these samples.

Twenty-four fresh processes verified 7,080 write receipts and 6,750 polls.
Full service and startup-inclusive service are medians of per-process totals.
Operation medians and nearest-rank p99s pool samples within each workload and
reader type. All clocks below are milliseconds, including startup, complete
write receipts and full endpoint reports. See the [workload details](#workloads-and-verification).

| Posts | Workload | Polls/arm | Service M65 / M66 (ms) | Change | Setup + service | Poll median | Poll p99 | Write median | Write p99 | Effective sparse write p99 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1024 | mixed | 2160 | 572.386 / 449.803 | -21.4% | 590.928 / 461.522 | 0.134 / 0.038 | 10.666 / 9.225 | 0.043 / 0.044 | 2.290 / 2.442 | 0.170 / 0.213 |
| 1024 | pull | 540 | 140.393 / 141.691 | +0.9% | 147.691 / 148.547 | 0.115 / 0.119 | 5.905 / 5.792 | 0.035 / 0.034 | 1.438 / 1.438 | 0.123 / 0.131 |
| 8192 | mixed | 540 | 1241.858 / 885.834 | -28.7% | 1756.814 / 1166.953 | 0.204 / 0.061 | 108.373 / 103.424 | 0.055 / 0.056 | 18.498 / 19.094 | 0.230 / 0.201 |
| 8192 | pull | 135 | 393.019 / 434.397 | +10.5% | 838.673 / 912.412 | 0.172 / 0.181 | 81.976 / 88.488 | 0.049 / 0.049 | 30.656 / 36.247 | 0.226 / 0.191 |

| Posts | Workload | Reader | Changed sparse n | Changed sparse median | Changed sparse p99 | Dense median | Expired median |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1024 | mixed | count | 105 | 0.215 / 0.215 | 2.144 / 3.619 | 0.607 / 0.636 | 0.652 / 0.625 |
| 1024 | mixed | pull | 144 | 0.236 / 0.237 | 3.946 / 3.346 | 4.030 / 4.348 | 7.417 / 4.777 |
| 1024 | mixed | union | 288 | 0.527 / 0.117 | 3.981 / 3.889 | 9.938 / 5.244 | 5.998 / 5.327 |
| 1024 | pull | pull | 144 | 0.260 / 0.259 | 0.383 / 0.383 | 5.234 / 5.225 | 5.879 / 5.784 |
| 8192 | mixed | count | 33 | 0.280 / 0.284 | 0.445 / 0.468 | 6.068 / 6.124 | 5.521 / 5.241 |
| 8192 | mixed | pull | 36 | 0.971 / 0.983 | 1.941 / 2.132 | 36.204 / 52.445 | 51.911 / 52.747 |
| 8192 | mixed | union | 72 | 0.492 / 0.158 | 22.373 / 0.869 | 106.138 / 56.245 | 99.121 / 58.572 |
| 8192 | pull | pull | 36 | 1.389 / 1.261 | 2.126 / 2.118 | 73.435 / 79.768 | 57.710 / 61.984 |

| Posts | Workload | Dense complete step median | Expired complete step median | Complete step p99 | Setup + first answer |
| --- | --- | ---: | ---: | ---: | ---: |
| 1024 | mixed | 26.424 / 19.206 | 22.114 / 17.485 | 29.529 / 22.078 | 18.335 / 11.645 |
| 1024 | pull | 6.663 / 6.659 | 6.926 / 6.844 | 7.188 / 7.039 | 7.298 / 6.888 |
| 8192 | mixed | 300.322 / 204.421 | 257.754 / 185.330 | 319.275 / 218.855 | 480.127 / 273.020 |
| 8192 | pull | 103.901 / 114.273 | 59.167 / 63.149 | 118.188 / 123.144 | 445.654 / 478.015 |

| Posts | Workload | M65 process service (ms) | M66 process service (ms) | M65 startup (ms) | M66 startup (ms) |
| --- | --- | --- | --- | --- | --- |
| 1024 | mixed | 549.310, 572.386, 607.866 | 405.511, 449.803, 456.601 | 17.326, 18.542, 18.335 | 11.645, 11.719, 11.549 |
| 1024 | pull | 138.543, 148.921, 140.393 | 137.643, 141.691, 144.464 | 7.207, 7.307, 7.298 | 6.888, 6.856, 8.502 |
| 8192 | mixed | 1176.477, 1241.858, 1276.687 | 797.749, 885.834, 893.933 | 258.017, 538.865, 480.127 | 192.029, 433.675, 273.020 |
| 8192 | pull | 393.019, 266.856, 472.024 | 259.356, 434.397, 480.672 | 445.654, 117.739, 456.426 | 109.951, 478.015, 544.472 |

| Posts | Union reader | Sparse changed median | Sparse changed p99 | Dense median | Expired median | Candidate shared hits / polls |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1024 | 0 | 0.432 / 0.586 | 3.981 / 4.055 | 9.751 / 9.511 | 5.998 / 7.513 | 0/540 |
| 1024 | 3 | 0.527 / 0.015 | 3.826 / 0.038 | 10.016 / 1.371 | 5.931 / 1.277 | 444/540 |
| 8192 | 0 | 0.516 / 0.542 | 22.373 / 0.869 | 105.741 / 100.402 | 98.275 / 103.478 | 0/135 |
| 8192 | 3 | 0.485 / 0.040 | 0.935 / 0.052 | 106.535 / 17.834 | 99.968 / 20.829 | 111/135 |

The shared union follower handles 444/540 small and 111/135 large polls with
shared endpoints. Its large dense and expiry medians improve from 106.535
and 99.968 ms to 17.834 and 20.829 ms, respectively. Its large changed-sparse
p99 falls from 0.935 to 0.052 ms, while the small changed-sparse median and
p99 decrease from 0.527 and 3.826 to 0.015 and 0.038 ms. The first union
reader still performs the maintenance work. Its small changed-sparse median
increases from 0.432 to 0.586 ms and large from 0.516 to 0.542 ms. The
complete sparse write p99 increased slightly at 1,024 mixed. Both write p99
and mixed pull dense latency increased in the larger mixed case.

Large single-pull per-process startup and service clocks vary considerably.
M65 startup ranges from 117.739 to 456.426 ms, and M66 from 109.951 to
544.472 ms. The paired M66 large single-pull service increases in two of the
three rounds. The median service and setup-inclusive total both increased,
so the regression remains visible. M66 large single-pull changed-sparse
median is 1.261 ms versus 1.389 ms in M65, and the 1,024 single-pull median
remains 0.259 ms. This workload has no other reader with which to share
maintenance at the same revision. The measurements establish aggregate
variability and observed total regression, with its precise cause unresolved.

## Dedicated fan-out and staggered readers

The dedicated fan-out study ran 28 fresh processes in two alternating pairs
per cell. It verified 2,160 write receipts and 1,136 polls. Small processes
run three five-step cycles, larger processes one. Table values are M65 / M66.
Service and startup are medians of the paired process totals, and allocation
counts are the Boehm allocation-counter differences around each engine call.
They include each refresh report, with independent oracle work outside the
operation clocks. Startup time also includes first dereference. At 8,192 posts,
four aligned readers improve complete service by 58.0%, and four staggered
readers by 62.4%. Four aligned large readers reduce total startup allocation
from 375.25 to 94.15 MiB, and total refresh allocation from 1,023.22 to 354.09
MiB. The large singleton's allocation counts stay essentially constant, as
expected without any reuse. Its observed elapsed times vary more between
processes than the deterministic call-allocation counts.

| Posts | Readers | Schedule | Processes/arm | Service | Startup | Startup + service | Setup allocated (MiB) | Poll allocated (MiB) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1024 | 1 | aligned | 2 | 56.190 / 53.678 | 5.920 / 4.992 | 62.110 / 58.669 | 12.54 / 12.59 | 106.18 / 106.31 |
| 1024 | 4 | aligned | 2 | 201.080 / 80.055 | 23.288 / 4.122 | 224.368 / 84.177 | 49.71 / 12.77 | 424.87 / 144.44 |
| 1024 | 4 | stagger | 2 | 206.273 / 80.879 | 21.945 / 4.867 | 228.218 / 85.746 | 49.70 / 12.77 | 404.05 / 144.25 |
| 1024 | 8 | aligned | 2 | 437.397 / 113.412 | 44.492 / 5.760 | 481.888 / 119.172 | 99.26 / 13.05 | 849.66 / 195.31 |
| 8192 | 1 | aligned | 2 | 298.652 / 217.466 | 146.914 / 55.873 | 445.567 / 273.339 | 93.94 / 93.98 | 255.81 / 255.84 |
| 8192 | 4 | aligned | 2 | 806.638 / 339.202 | 247.076 / 52.996 | 1053.714 / 392.199 | 375.25 / 94.15 | 1023.22 / 354.09 |
| 8192 | 4 | stagger | 2 | 897.621 / 337.774 | 388.558 / 110.562 | 1286.179 / 448.337 | 375.24 / 94.16 | 1016.24 / 354.07 |

| Posts | Readers | Schedule | Phase | Complete step | Reader refresh incl. report | Call allocation (MiB) | Candidate cache hits / polls | Candidate delta hits / polls | Candidate identical endpoint objects / polls |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1024 | 1 | aligned | category | 0.760 / 0.715 | 0.648 / 0.627 | 1.73 / 1.74 | 0/12 | 0/12 | 0/12 |
| 1024 | 1 | aligned | dense | 9.164 / 8.505 | 7.290 / 6.662 | 17.14 / 17.15 | 0/6 | 0/6 | 0/6 |
| 1024 | 1 | aligned | idle | 0.018 / 0.018 | 0.018 / 0.018 | 0.01 / 0.01 | 0/6 | 0/6 | 0/6 |
| 1024 | 1 | aligned | gap-33 | 6.653 / 7.425 | 5.351 / 5.386 | 14.92 / 14.93 | 0/6 | 0/6 | 0/6 |
| 1024 | 4 | aligned | category | 2.481 / 0.858 | 0.597 / 0.028 | 1.73 / 0.02 | 36/48 | 36/48 | 36/48 |
| 1024 | 4 | aligned | dense | 31.956 / 14.568 | 6.840 / 1.182 | 17.14 / 2.22 | 18/24 | 0/24 | 18/24 |
| 1024 | 4 | aligned | idle | 0.068 / 0.077 | 0.015 / 0.017 | 0.01 / 0.01 | 0/24 | 0/24 | 18/24 |
| 1024 | 4 | aligned | gap-33 | 30.294 / 10.072 | 5.835 / 0.998 | 14.93 / 2.17 | 18/24 | 0/24 | 18/24 |
| 1024 | 4 | stagger | category | 1.448 / 0.792 | 0.660 / 0.328 | 1.73 / 0.87 | 12/24 | 12/24 | 12/24 |
| 1024 | 4 | stagger | dense | 33.721 / 13.296 | 7.348 / 1.198 | 17.14 / 2.22 | 18/24 | 0/24 | 18/24 |
| 1024 | 4 | stagger | idle | 0.075 / 0.079 | 0.018 / 0.021 | 0.01 / 0.01 | 0/24 | 0/24 | 18/24 |
| 1024 | 4 | stagger | gap-33 | 29.220 / 11.366 | 6.405 / 1.110 | 14.93 / 2.18 | 18/24 | 0/24 | 18/24 |
| 1024 | 8 | aligned | category | 5.109 / 0.990 | 0.604 / 0.026 | 1.73 / 0.02 | 84/96 | 84/96 | 84/96 |
| 1024 | 8 | aligned | dense | 67.951 / 17.930 | 6.899 / 1.042 | 17.14 / 2.22 | 42/48 | 0/48 | 42/48 |
| 1024 | 8 | aligned | idle | 0.120 / 0.149 | 0.015 / 0.018 | 0.01 / 0.01 | 0/48 | 0/48 | 42/48 |
| 1024 | 8 | aligned | gap-33 | 62.579 / 15.757 | 6.274 / 1.031 | 14.92 / 2.17 | 42/48 | 0/48 | 42/48 |
| 8192 | 1 | aligned | category | 0.942 / 0.967 | 0.812 / 0.810 | 1.74 / 1.75 | 0/4 | 0/4 | 0/4 |
| 8192 | 1 | aligned | dense | 183.123 / 119.421 | 143.531 / 96.973 | 137.18 / 137.18 | 0/2 | 0/2 | 0/2 |
| 8192 | 1 | aligned | idle | 0.036 / 0.061 | 0.036 / 0.061 | 0.01 / 0.01 | 0/2 | 0/2 | 0/2 |
| 8192 | 1 | aligned | gap-33 | 113.631 / 96.049 | 112.013 / 94.370 | 115.15 / 115.15 | 0/2 | 0/2 | 0/2 |
| 8192 | 4 | aligned | category | 3.024 / 0.992 | 0.713 / 0.051 | 1.74 / 0.02 | 12/16 | 12/16 | 12/16 |
| 8192 | 4 | aligned | dense | 415.913 / 173.338 | 96.692 / 17.511 | 137.17 / 15.45 | 6/8 | 0/8 | 6/8 |
| 8192 | 4 | aligned | idle | 0.138 / 0.151 | 0.035 / 0.039 | 0.01 / 0.01 | 0/8 | 0/8 | 6/8 |
| 8192 | 4 | aligned | gap-33 | 384.545 / 163.180 | 98.681 / 20.953 | 115.15 / 17.27 | 6/8 | 0/8 | 6/8 |
| 8192 | 4 | stagger | category | 1.627 / 0.929 | 0.736 / 0.355 | 1.74 / 0.88 | 4/8 | 4/8 | 4/8 |
| 8192 | 4 | stagger | dense | 494.937 / 183.044 | 117.118 / 16.782 | 137.17 / 15.45 | 6/8 | 0/8 | 6/8 |
| 8192 | 4 | stagger | idle | 0.161 / 0.142 | 0.037 / 0.038 | 0.01 / 0.01 | 0/8 | 0/8 | 6/8 |
| 8192 | 4 | stagger | gap-33 | 399.262 / 152.432 | 106.930 / 19.702 | 115.15 / 17.27 | 6/8 | 0/8 | 6/8 |

| Posts | Readers | Schedule | Shared startup hits / starts | Candidate actual shared polls / all polls |
| --- | --- | --- | ---: | ---: |
| 1024 | 1 | aligned | 0/2 | 0/30 |
| 1024 | 4 | aligned | 6/8 | 72/120 |
| 1024 | 4 | stagger | 6/8 | 48/96 |
| 1024 | 8 | aligned | 14/16 | 168/240 |
| 8192 | 1 | aligned | 0/2 | 0/10 |
| 8192 | 4 | aligned | 6/8 | 24/40 |
| 8192 | 4 | stagger | 6/8 | 16/32 |

| Posts | Readers | Schedule | Per-process service in round order (ms) |
| --- | --- | --- | --- |
| 1024 | 1 | aligned | 54.373, 58.007 / 52.880, 54.475 |
| 1024 | 4 | aligned | 202.396, 199.764 / 79.596, 80.514 |
| 1024 | 4 | stagger | 201.912, 210.634 / 79.584, 82.174 |
| 1024 | 8 | aligned | 427.856, 446.937 / 115.635, 111.190 |
| 8192 | 1 | aligned | 281.140, 316.165 / 216.367, 218.565 |
| 8192 | 4 | aligned | 855.556, 757.720 / 312.316, 366.089 |
| 8192 | 4 | stagger | 884.122, 911.121 / 374.283, 301.265 |

Aligned large readers shared 24/40 polled endpoints and 12/40 incremental
transitions. Staggered readers shared 16/32 endpoints, with only four matching
incremental predecessor transitions. The dense and expired reports still
compute per-reader endpoint differences, notably for readers skipping an
earlier category edit. Exact independent report checks verify both cases.
Shared readers hold identical immutable endpoint objects, even across idle
polls that require no cache lookup. At 1,024 posts the four-aligned and
eight-aligned total services improve 60.2% and 74.1%, respectively. Each
fan-out cell improves in both pairs. The large one-reader control shows
virtually identical call allocations, with lower observed timing on these two
runs. This secondary control uses a different entrypoint and shortened trace
from the primary single-pull workload.

## Filtered policy-scope controls

Six fresh processes cover two alternating-order runs of the three arms with
four authenticated handles and three five-step cycles each. Every one of 90
write receipts and 360 poll reports matches the independent principal-scoped
model. The three-value columns are M65 ordinary query + replacement report /
M66 subscription refresh / M66 ordinary query + replacement report. All clocks
are milliseconds. Startup time includes handle binding and first answer,
while setup allocation covers query/subscription and initial dereference.
Ordinary query/report and subscription operations use the same public
observable result and replacement format. The ordinary adapter keeps the
previous result and private logical version in its own reader record. No
M65 native subscription was available for live filtered policy handles.

| Posts | Readers | Schedule | Processes/arm | Service | Startup | Startup + service | Setup allocated (MiB) | Poll allocated (MiB) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1024 | 4 | aligned | 2 | 283.395 / 205.230 / 288.596 | 14.563 / 9.676 / 15.630 | 297.959 / 214.906 / 304.226 | 49.34 / 32.16 / 49.32 | 766.92 / 506.13 / 766.81 |

| Posts | Readers | Schedule | Phase | Complete step | Reader refresh incl. report | Call allocation (MiB) | Candidate cache hits / polls | Candidate delta hits / polls | Candidate identical endpoint objects / polls |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1024 | 4 | aligned | value | 10.873 / 6.306 / 9.725 | 2.232 / 1.071 / 2.168 | 8.77 / 4.42 / 8.77 | 12/24 | 0/24 | 10/24 |
| 1024 | 4 | aligned | dense | 40.906 / 35.955 / 42.153 | 6.989 / 4.927 / 7.131 | 21.66 / 17.31 / 21.66 | 12/24 | 0/24 | 12/24 |
| 1024 | 4 | aligned | grant-change | 16.012 / 10.024 / 16.441 | 3.117 / 1.839 / 4.248 | 12.32 / 7.97 / 12.32 | 12/24 | 0/24 | 6/24 |
| 1024 | 4 | aligned | row-transfer | 10.569 / 6.292 / 10.877 | 2.171 / 1.077 / 2.170 | 8.79 / 4.43 / 8.79 | 12/24 | 0/24 | 12/24 |
| 1024 | 4 | aligned | restore-scope | 16.033 / 9.900 / 16.552 | 4.040 / 2.982 / 4.134 | 12.31 / 7.96 / 12.30 | 12/24 | 0/24 | 6/24 |

| Posts | Readers | Schedule | Shared startup hits / starts | Candidate actual shared polls / all polls |
| --- | --- | --- | ---: | ---: |
| 1024 | 4 | aligned | 4/8 | 60/120 |

| Posts | Readers | Schedule | Per-process service in round order (ms) |
| --- | --- | --- | --- |
| 1024 | 4 | aligned | 280.471, 286.319 / 204.469, 205.991 / 300.358, 276.834 |

| Reader | Phase | Scope | Changed polls | Candidate hits / polls | Candidate median call (ms) |
| --- | --- | --- | ---: | ---: | ---: |
| 0 | value | 1 | 4 | 0/6 | 3.515 |
| 0 | dense | 1 | 6 | 0/6 | 10.244 |
| 0 | grant-change | 1 | 0 | 0/6 | 5.707 |
| 0 | row-transfer | 1 | 6 | 0/6 | 3.962 |
| 0 | restore-scope | 1 | 0 | 0/6 | 4.856 |
| 1 | value | 1 | 4 | 6/6 | 0.061 |
| 1 | dense | 1 | 6 | 6/6 | 0.038 |
| 1 | grant-change | 1 | 0 | 6/6 | 0.064 |
| 1 | row-transfer | 1 | 6 | 6/6 | 0.035 |
| 1 | restore-scope | 1 | 0 | 6/6 | 0.061 |
| 2 | value | 1 | 4 | 6/6 | 0.049 |
| 2 | dense | 1 | 6 | 6/6 | 0.026 |
| 2 | grant-change | 2 | 6 | 0/6 | 3.928 |
| 2 | row-transfer | 2 | 6 | 0/6 | 2.144 |
| 2 | restore-scope | 1 | 6 | 6/6 | 0.024 |
| 3 | value | 2 | 2 | 0/6 | 2.237 |
| 3 | dense | 2 | 6 | 0/6 | 10.108 |
| 3 | grant-change | 2 | 0 | 6/6 | 0.058 |
| 3 | row-transfer | 2 | 6 | 6/6 | 0.031 |
| 3 | restore-scope | 2 | 0 | 0/6 | 3.990 |

Complete service is 283.395 / 205.230 / 288.596 ms and total poll allocation
is 766.92 / 506.13 / 766.81 MiB. M66 subscriptions take advantage of query
sharing across identical authorized views in addition to the pre-existing
policy projection cache. The two equivalent follower handles share their
first endpoint in each candidate process, while the distinct group starts
independently. During normal group-1 reads both reader 1 and reader 2 hit
reader 0's authorized result. During the permission transfer reader 2 moves to
group 2 and computes its own new endpoint, then reader 3 legitimately shares
that group-2 endpoint. Only reader 2's private version increments in the
permission-transfer and restore steps. The full independent result oracle
verifies group isolation on every poll. Filtered subscriptions always use
replacement reports and the delta-hit count stays zero. Equal unchanged
results may retain a reader's earlier object, so cache-hit status and observed
object identity are shown independently. This small fixture and two paired
three-arm rounds are limited evidence for more complex policy workloads.

## Fan-out memory and repeated release

Four fresh memory-protocol processes replay the four-aligned fan-out trace,
one matched pair per size. They verified 288 writes and 160 polls. Values
below are MiB. External physical-footprint sampling is every 20 ms, with
explicit collected heap checkpoints. The difference between released and
loaded heap is calculated within the same process.

| Posts | Readers | Schedule | Peak physical | Loaded heap | Active heap | Final heap | Closed heap | Released heap | Released Δ |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1024 | 4 | aligned | 104.09 / 86.88 | 30.24 / 30.61 | 38.84 / 35.36 | 65.57 / 51.32 | 62.27 / 49.34 | 37.89 / 31.26 | 7.65 / 0.65 |
| 8192 | 4 | aligned | 514.34 / 375.52 | 62.88 / 63.29 | 154.53 / 111.43 | 342.62 / 202.52 | 323.18 / 190.99 | 121.88 / 66.22 | 59.00 / 2.93 |

The observed peak fell from 104.09 to 86.88 MiB at 1,024 posts and 514.34 to
375.52 MiB at 8,192. Released-minus-loaded collected heap fell from 7.65 to
0.65 MiB and 59.00 to 2.93 MiB, respectively. The loaded heap is comparable
within each observed pair. This is one paired process observation per size
under a conservative collector, so the data do not establish a memory
distribution or longer-run retention behavior. All final closes released
exact-history bytes.

### Repeated mixed lifecycles

Four fresh mixed lifecycle processes run six independent subscribe/refresh/close
scopes each, verifying 24 scopes and 96 per-reader subscribe/refresh pairs.
Each last reader close releases exact-history bytes to zero. The dense,
category and expired refresh calls each occur twice per reader. Allocation
measurements are MiB around actual engine calls, including the full report.
The two identical union readers pool four calls per phase per process, while
the count and pull readers contribute two each.

| Posts | Workload | Reader | Setup allocated | Category allocated | Dense allocated | Expired allocated |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| 1024 | mixed | count | 1.40 / 1.45 | 0.49 / 0.49 | 1.84 / 1.84 | 1.36 / 1.37 |
| 1024 | mixed | pull | 21.80 / 21.85 | 0.23 / 0.24 | 11.04 / 11.04 | 11.21 / 11.21 |
| 1024 | mixed | union | 12.69 / 6.25 | 1.74 / 0.89 | 17.11 / 9.66 | 14.65 / 8.29 |
| 8192 | mixed | count | 9.55 / 9.58 | 0.49 / 0.50 | 14.59 / 14.59 | 9.50 / 9.51 |
| 8192 | mixed | pull | 620.91 / 620.95 | 0.24 / 0.24 | 89.83 / 89.83 | 87.35 / 87.36 |
| 8192 | mixed | union | 96.83 / 46.94 | 1.76 / 0.88 | 137.12 / 77.29 | 112.64 / 63.71 |

| Posts | Workload | Peak physical | M65 released heap Δ per cycle | M66 released heap Δ per cycle |
| --- | --- | ---: | --- | --- |
| 1024 | mixed | 85.84 / 85.92 | +5.43, +0.36, +3.92, +3.20, +1.27, +4.01 | +4.46, +0.61, +1.09, +1.09, +1.46, +1.52 |
| 8192 | mixed | 305.27 / 287.50 | +41.12, +4.46, +50.59, +55.55, +56.38, +3.96 | +0.36, +37.90, +3.05, +38.65, +4.09, +3.83 |

Large union allocation falls from 96.83 to 46.94 MiB for median startup,
1.76 to 0.88 MiB for sparse category refresh, 137.12 to 77.29 MiB for dense
and 112.64 to 63.71 MiB for expiry. The distinct count and pull allocation
measurements stay approximately flat. The larger mixed lifecycle peak falls
from 305.27 to 287.50 MiB. The small observed peak increases slightly, from
85.84 to 85.92 MiB. Sixth-scope released heap delta above fixture load is
4.01 to 1.52 MiB at 1,024 and 3.96 to 3.83 MiB at 8,192. Conservative
collected heap varies materially across individual large cycles. These six
scopes establish repeated successful release, with longer-run memory
behavior unmeasured.

## First-cut pilot and regression diagnosis

The initial sharing implementation retained the complete immutable target
endpoint and computed each reader's own result crossings on cache hits. The
first-cut primary benchmark ran all 24 scheduled processes (7,080 writes and
6,750 polls), and every report and receipt matched. It saved dense/expired
maintenance work but showed a substantial sparse crossing regression at
8,192 posts. The duplicate union reader initially spent 8.101 ms median for
changed sparse refresh, compared with 0.504 ms in M65, despite its dense
median falling from 104.096 to 18.296 ms. The complete mixed median rose
6.3% at the larger size. The single-pull median also worsened with substantial
variation between process startup and GC-normal service timings. All three
paired process samples are included below. Clocks in milliseconds use the
same conventions as the final paired study.

| Posts | Workload | Polls/arm | Service M65 / first-cut M66 (ms) | Change | Setup + service | Poll median | Poll p99 | Write median | Write p99 | Effective sparse write p99 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1024 | mixed | 2160 | 560.985 / 473.854 | -15.5% | 577.899 / 485.523 | 0.132 / 0.149 | 10.436 / 9.123 | 0.043 / 0.043 | 2.347 / 2.505 | 0.180 / 0.188 |
| 1024 | pull | 540 | 137.244 / 140.936 | +2.7% | 143.849 / 147.790 | 0.110 / 0.114 | 5.844 / 5.780 | 0.035 / 0.034 | 1.441 / 1.438 | 0.142 / 0.124 |
| 8192 | mixed | 540 | 1174.364 / 1247.921 | +6.3% | 1442.112 / 1695.263 | 0.202 / 0.212 | 110.472 / 107.425 | 0.058 / 0.056 | 32.456 / 24.481 | 0.215 / 0.209 |
| 8192 | pull | 135 | 262.707 / 399.749 | +52.2% | 378.605 / 787.311 | 0.169 / 0.180 | 77.261 / 79.150 | 0.047 / 0.050 | 19.495 / 34.664 | 0.227 / 0.209 |

| Posts | Workload | Reader | Changed sparse n | Changed sparse median | Changed sparse p99 | Dense median | Expired median |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1024 | mixed | count | 105 | 0.193 / 0.206 | 3.275 / 0.334 | 0.613 / 0.607 | 0.535 / 0.556 |
| 1024 | mixed | pull | 144 | 0.233 / 0.238 | 0.369 / 0.371 | 4.074 / 4.465 | 6.053 / 5.333 |
| 1024 | mixed | union | 288 | 0.507 / 0.482 | 4.388 / 3.917 | 9.882 / 5.659 | 6.450 / 3.488 |
| 1024 | pull | pull | 144 | 0.249 / 0.248 | 0.361 / 0.385 | 5.027 / 5.125 | 5.787 / 5.772 |
| 8192 | mixed | count | 33 | 0.285 / 0.285 | 0.458 / 0.480 | 6.100 / 5.985 | 6.359 / 5.421 |
| 8192 | mixed | pull | 36 | 1.002 / 0.991 | 2.071 / 15.837 | 37.389 / 50.537 | 39.595 / 54.221 |
| 8192 | mixed | union | 72 | 0.512 / 2.496 | 0.996 / 34.453 | 103.231 / 69.576 | 102.668 / 63.645 |
| 8192 | pull | pull | 36 | 1.012 / 1.095 | 2.373 / 2.026 | 48.707 / 58.240 | 47.884 / 61.640 |

| Posts | Workload | Dense complete step median | Expired complete step median | Complete step p99 | Setup + first answer |
| --- | --- | ---: | ---: | ---: | ---: |
| 1024 | mixed | 26.543 / 19.167 | 21.884 / 16.508 | 29.502 / 21.678 | 17.646 / 11.676 |
| 1024 | pull | 6.470 / 6.530 | 6.822 / 6.810 | 7.193 / 7.095 | 6.605 / 6.854 |
| 8192 | mixed | 295.420 / 207.371 | 266.481 / 206.922 | 323.360 / 219.225 | 267.748 / 447.342 |
| 8192 | pull | 62.343 / 91.851 | 49.392 / 63.202 | 109.305 / 113.485 | 116.515 / 364.647 |

| Posts | Workload | M65 process service (ms) | first-cut M66 process service (ms) | M65 startup (ms) | first-cut M66 startup (ms) |
| --- | --- | --- | --- | --- | --- |
| 1024 | mixed | 641.141, 559.756, 560.985 | 529.592, 464.232, 473.854 | 21.017, 17.646, 16.914 | 12.773, 11.676, 11.669 |
| 1024 | pull | 151.451, 137.244, 135.017 | 146.839, 140.936, 137.464 | 7.110, 6.605, 6.441 | 8.717, 6.854, 6.764 |
| 8192 | mixed | 1174.364, 1125.156, 1333.725 | 1247.921, 1314.854, 1094.389 | 267.748, 257.805, 535.825 | 447.342, 452.560, 206.155 |
| 8192 | pull | 262.707, 243.297, 411.558 | 262.370, 399.749, 422.664 | 115.898, 116.515, 464.833 | 115.479, 504.983, 364.647 |

| Posts | Union reader | Sparse changed median | Sparse changed p99 | Dense median | Expired median | Candidate shared hits / polls |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1024 | 0 | 0.425 / 0.587 | 4.388 / 4.386 | 9.902 / 9.143 | 6.230 / 5.977 | 0/540 |
| 1024 | 3 | 0.507 / 0.480 | 3.827 / 3.741 | 9.872 / 1.278 | 6.951 / 1.122 | 444/540 |
| 8192 | 0 | 0.534 / 0.516 | 0.915 / 0.873 | 98.823 / 103.996 | 103.126 / 118.387 | 0/135 |
| 8192 | 3 | 0.504 / 8.101 | 0.996 / 34.453 | 104.096 / 18.296 | 96.673 / 19.772 | 111/135 |

With equivalent aligned cursors, the first-cut reader still traversed full
relation sets to derive sparse endpoint differences. In the first large mixed
pair, that duplicate reader's dense and expiry totals fell from 433.792 to
76.568 ms, while its category total rose from 2.162 to 49.214 ms and its
membership removal total rose from 0.835 to 50.481 ms. These observations
prompted the second implementation iteration focused on sharing safe
transitions for matched predecessor cursors. The [first-cut source patch](evidence/first-cut-source.patch.gz)
reconstructs all 115 first-cut source modules from the baseline commit and
its [raw pilot summaries](evidence/first-cut-primary.json.gz) remain separate
from the final scored native binaries.

## Workloads and verification

The unchanged [M63 service driver](../M63/tools/m63_bench.jank) and
[M62 fixture/trace](../M62/tools/m62_bench.jank) measure 12 full cycles for
1,024 posts and three for 8,192. Each process issues 15 polls per cycle per
reader. The mixed workload has two identical union readers, a distinct scalar
count, and a nested ordered pull. The reader forms and inputs are unchanged
from the previous benchmark. The repeated full-rebuild phases
include all-owner dense category changes and expired 33-commit intervals.
Sparse changes, idle, unrelated, no-op, net-zero, support-only, covered
32-commit and round-trip steps are preserved. Timed write receipts and full
refresh reports are checked against an independent model. Cached dereferences,
fixture construction, original-snapshot validation and logging are excluded
from complete service. Startup and first answer are charged separately.

The original entrypoint is unchanged. In M66 a successful shared-hit status
reports `:mode :shared`, `:reason :shared`, and `:revisited 0`.
For the legacy route validator, the new scorer checks that these hits are
on the duplicate union reader with identical prior/current revision, phase
and observable endpoint counts. It then validates the leading reader's
corresponding route, retaining the original hit status in the actual data.
All native driver checks of full report, receipts, cached answers and
retained snapshots are still executed.

The [new fan-out driver](tools/m66_bench.jank) uses the same union query and
independent maintenance fixture. One, four or eight readers start at the
same source revision. Each five-step cycle has a selective category edit,
dense all-owner category edit, idle poll, second selective edit and expired
33-commit batch. The staggered schedule skips selective polls for odd-indexed
readers, so the next rebuild must report differences from different prior
endpoints despite sharing one current result. Each report's `from`, `to`,
complete relation, added rows, removed rows and changed flag are checked against
that reader's independent position. A skipped subscription must still expose
its prior cached value. Both schedules check closed readers and release of
exact history. The scorer verifies expected hit counts and object identity of
shared fan-out endpoint results. The final driver's `:shared-delta?` indicator
records proven transition hits. It is true only for an incremental delta with
a matching opaque predecessor endpoint token and revision. The scorer also
rejects a reported delta hit when the preceding revision differs from the
leader's. Large or mismatched transitions still use each reader's own report
calculation. Allocation counters bracket actual subscribe,
refresh and ordinary-query calls, excluding the independent oracle.

The four-reader live filtered workload uses schema-authenticated handles
with a scope policy reading `:post/value` only when the post's group equals the
principal's group. Readers 0 and 1 use different handles for the same principal
in group 1, reader 2 uses another principal initially in group 1, and reader 3
uses a third principal in group 2. The group-1 readers can share an identical
authorized view under the existing M49 policy cache. Each five-step cycle
includes a changed value, dense value replacement, group-2 transfer of reader
2's principal (loss of group-1 access plus gain of group-2 access), a post
transfer between groups and restoration of reader 2's principal to group 1.
Every answer is independently enumerated from a plain map for that principal.
Every replacement report is compared exactly, including the private version
which starts at zero and increments only on observable result change. A distinct
scope must never reuse a result from another scope. Since M65 did not support
subscriptions over live policy handles, the M65 ordinary `d/q` control creates
the equivalent full replacement reports from each reader's fresh result. M66
ordinary `d/q` is a simultaneous three-arm control for non-subscription query
and policy-cache cost. All arms include query/poll and report construction.
Neither ordinary control maintains engine subscriptions. The benchmark also
measures handle binding, first result, per-call allocations and sharing
status only where the engine supports those diagnostics.

The native physical-footprint/release measurements run separately from timing,
with explicit Boehm collection at engine checkpoints and Darwin external
samples every 20 ms. Observed peak takes the larger of internal checkpoints
and external samples. Collected heap is heap less free bytes. The released
heap delta compares collected heap after the subscription/answer-owning scope
exits to the loaded-fixture checkpoint while the same connection is open.
Repeated close/release cycles use the same [M64 lifecycle helper](../M64/tools/m64_bench.jank)
built against each source. Cumulative trace allocations in that protocol
include the independent model and logging, while the fan-out operation
allocation counters isolate engine calls and matched replacement reports.

## Reproduction

The recorded native builds use jank 0.1-alpha with `-O 3`, DLMDB and the same
original driver modules on an Apple M4 Pro (14 cores, 24 GiB memory).

```sh
scratch=target/jank/m66/reproduce
tools=benchmarks/subscriptions/M66/tools
old=target/jank/m65/sol/final-build
mkdir -p "$scratch/baseline-source" "$scratch/final-source"
git archive 22e46083e3e63ace5327f2aa460fe88925efb611 src | tar -xf - -C "$scratch/baseline-source"
cp -R src "$scratch/final-source/src"
python3 -B benchmarks/authorization/M51/tools/seed.py \
  "$scratch/baseline-source/src" "$scratch/baseline-source/src" "$old" "$scratch/baseline-build"
python3 -B benchmarks/authorization/M51/tools/seed.py \
  "$scratch/baseline-source/src" "$scratch/final-source/src" "$old" "$scratch/final-build"
sh "$tools/build.sh" "$scratch/baseline-source/src" "$scratch/baseline-build"
sh benchmarks/subscriptions/M63/tools/build.sh "$scratch/final-source/src" "$scratch/final-build"
sh benchmarks/subscriptions/M64/tools/build.sh "$scratch/final-source/src" "$scratch/final-build"
sh "$tools/build.sh" "$scratch/final-source/src" "$scratch/final-build"
```

The recorded second-cut build reused verified unaffected objects from the
first-cut native build. The direct M65-to-final seed above is sufficient to
reproduce the study. To reconstruct the first-cut pilot source, apply its
compressed unified diff to a fresh baseline source archive in scratch.

```sh
mkdir -p "$scratch/first-cut-source"
git archive 22e46083e3e63ace5327f2aa460fe88925efb611 src | tar -xf - -C "$scratch/first-cut-source"
gzip -dc benchmarks/subscriptions/M66/evidence/first-cut-source.patch.gz > "$scratch/first-cut.patch"
git apply --directory="$scratch/first-cut-source" "$scratch/first-cut.patch"
sh benchmarks/subscriptions/M63/tools/build.sh "$scratch/first-cut-source/src" "$scratch/first-cut-build"
python3 -B "$tools/score.py" "$old/m63-bench" "$scratch/first-cut-build/m63-bench" "$scratch/first-cut-primary" --suite primary --rounds 3
```

For a clean clone without the ignored historical target executables, build
DLMDB using the normal project setup, compile the original primary and helper
entrypoints from the baseline source archive, and skip both seed commands.
Use `--rebuilt-baseline-source "$scratch/baseline-source/src"` when scoring
with a different native binary checksum. The scorer verifies the rebuilt
source manifest before accepting it. The new fan-out driver always needs
compilation against both M65 and M66.

```sh
old="$scratch/rebuilt-baseline"
sh benchmarks/subscriptions/M63/tools/build.sh "$scratch/baseline-source/src" "$old"
sh benchmarks/subscriptions/M64/tools/build.sh "$scratch/baseline-source/src" "$old"
```

Run from the repository root with the previously selected `old` build and
matching new binaries. On a reproduction from rebuilt baseline, append the
source verification option described above to each score command.

```sh
primary="$scratch/final-build/m63-bench"
helper="$scratch/final-build/m64-bench"
old_fanout="$scratch/baseline-build/m66-bench"
new_fanout="$scratch/final-build/m66-bench"
python3 -B "$tools/score.py" "$old/m63-bench" "$primary" "$scratch/primary" --suite primary --rounds 3
python3 -B "$tools/score.py" "$old_fanout" "$new_fanout" "$scratch/fanout" --suite fanout --rounds 2 --baseline-primary "$old/m63-bench"
python3 -B "$tools/score.py" "$old_fanout" "$new_fanout" "$scratch/filter" --suite filter --rounds 2 --baseline-primary "$old/m63-bench"
python3 -B "$tools/score.py" "$old_fanout" "$new_fanout" "$scratch/fanout-memory" --suite fanout-memory --readers 4 --schedules aligned --rounds 1 --baseline-primary "$old/m63-bench"
python3 -B "$tools/score.py" "$old/m63-bench" "$helper" "$scratch/lifecycle" --suite lifecycle --rounds 1 --kinds mixed --baseline-helper "$old/m64-bench"
python3 -B "$tools/tables.py" "$scratch"
```

This study measures local in-memory subscriptions and live policy scopes.
The [M65 file-backed comparison](../M65/README.md#file-backed-comparison-with-original-datalevin)
contains validated historical ordinary Datalevin disk-query results. No new
Datalevin or file-backed timing was scored in M66, because those earlier
fresh query results do not measure the subscription-state sharing contract.

## Evidence

- [Build identity and cache reuse](evidence/build.json), [M65 source manifest](evidence/source-m65.sha256), [final M66 source manifest](evidence/source-m66.sha256), and [tool hashes](evidence/tools.sha256).
- [Original paired primary](evidence/primary.json.gz) and [case metrics](evidence/primary-medians.json.gz).
- [Fan-out timings, hit diagnostics and allocations](evidence/fanout.json.gz), [three-arm filtered replacement controls](evidence/filter.json.gz), and [fan-out memory](evidence/fanout-memory.json.gz).
- [Repeated mixed lifecycles](evidence/lifecycle.json.gz) and [lifecycle medians](evidence/lifecycle-medians.json.gz).
- [First-cut primary pilot](evidence/first-cut-primary.json.gz), [pilot metrics](evidence/first-cut-primary-medians.json.gz), [first-cut source manifest](evidence/source-m66-first-cut.sha256), and [reconstructable first-cut patch](evidence/first-cut-source.patch.gz).
- [Raw numeric outputs and memory samples](evidence/raw.tar.gz), 106 members, 619 KiB compressed. All member bytes match scratch recordings. The archive excludes local diagnostic stderr and log files and contains no local personal paths.

All 114 baseline source module hashes and 115 final and first-cut source
module hashes were verified. Build records verify every seeded object is
byte-identical after compilation. The earlier pilot and the final scored
matrix are linked to distinct source and binary identities.
