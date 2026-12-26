# M75 · Integer aggregate maintenance

Against the M74 checkpoint, the [M75b aggregate checkpoint](../../../doc/adr/0088-subscription-aggregates.md)
maintains authorized ordered group counts and sums, ordered minima,
scalar count-distinct and scalar integer sums. At 8,192 rows,
complete write/refresh service fell from 1,296 to 380 ms for grouped
count/sum, 910 to 374 ms for grouped min, 416 to 231 ms for scalar
distinct and 534 to 221 ms for scalar sum. Grouped sparse refreshes
fell from roughly 101–175 ms to 0.31–0.37 ms. Scalar distinct
new-min edits fell from 36.757 to 0.136 ms and scalar sum new-min
edits from 45.061 to 0.137 ms. Those two scalar sparse allocation
samples dropped from 87–108 thousand KiB to 148–166 KiB.

The ordered minimum complete checked workload grew from 4,404 to
4,588 ms although its delivered service fell. Fresh queries were
slower across those samples, and startup and writer maximums also
varied. Dense rebuilds still dominate the new service times.

The [driver](tools/m75_bench.jank) creates 32 groups and repeated
integer values across rows. The grouped count/sum and min arms are
separate ordered queries with an entity `:with` basis, using a live
authorization handle granting the rows. Scalar distinct and
integer sum use an unfiltered source. In each six-edit cycle an
extreme new value is created, replaced with a duplicate value,
moved between groups, retracted, restored and followed by a dense
value change. The independent ledger verifies group counts, sums,
minima and distinct values. Fresh queries, full reports, old
results and exact history release are checked by the common
[M73 driver](../M73/tools/m73_bench.jank).

Each shape and size (1,024 and 8,192 rows) uses two fresh alternating
paired process runs with one checked warmup and one scored cycle.
All 32 processes verified, and all measured sparse candidate
polls used the incremental route. Baseline mode was query,
candidate dense mode build. Clock and allocation semantics follow
[M73](../M73/README.md). These are small local samples.


### grouped

Values are M74 / M75.

| Workload | Size | Pairs | Scored steps/arm | Service (ms) | Fresh q total (ms) | Startup (ms) | Startup allocated (MiB) | Whole workload (ms) | Writer median/p99 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| grouped | 1024 | 2 | 12 | 117.002 / 50.132 | 70.974 / 72.055 | 24.659 / 12.409 | 56.12 / 27.37 | 521.845 / 367.538 | 0.129 / 14.708, 0.115 / 16.208 |
| grouped | 8192 | 2 | 12 | 1296.063 / 379.597 | 932.369 / 974.290 | 439.447 / 231.577 | 444.78 / 211.23 | 6615.221 / 4578.309 | 0.165 / 235.151, 0.189 / 235.639 |

| Workload | Size | Phase | Refresh/delivery median (ms) | P99 (ms) | Allocation (KiB) | Fresh q median (ms) | Observed modes |
| --- | ---: | --- | ---: | ---: | ---: | ---: | --- |
| grouped | 1024 | new-min | 12.833 / 0.290 | 14.019 / 0.295 | 36056.6 / 503.2 | 12.469 / 11.470 | query / incremental |
| grouped | 1024 | duplicate-value | 13.392 / 0.291 | 14.727 / 0.302 | 36063.9 / 511.3 | 11.444 / 11.595 | query / incremental |
| grouped | 1024 | group-move | 12.321 / 0.275 | 13.252 / 0.276 | 36051.9 / 523.5 | 11.630 / 11.469 | query / incremental |
| grouped | 1024 | retract | 11.492 / 1.634 | 12.123 / 2.995 | 36036.4 / 466.8 | 11.421 / 11.485 | query / incremental |
| grouped | 1024 | restore | 11.652 / 0.340 | 11.700 / 0.419 | 36055.3 / 493.8 | 11.695 / 12.557 | query / incremental |
| grouped | 1024 | dense | 40.133 / 31.733 | 41.802 / 33.890 | 112013.7 / 85025.3 | 12.313 / 13.480 | query / build |
| grouped | 8192 | new-min | 146.492 / 0.346 | 149.428 / 0.356 | 283858.9 / 505.6 | 146.260 / 159.097 | query / incremental |
| grouped | 8192 | duplicate-value | 148.356 / 0.342 | 148.507 / 0.359 | 283860.8 / 507.5 | 159.977 / 154.690 | query / incremental |
| grouped | 8192 | group-move | 174.930 / 0.366 | 178.688 / 0.385 | 283852.0 / 523.7 | 146.207 / 159.837 | query / incremental |
| grouped | 8192 | retract | 154.607 / 0.344 | 160.604 / 0.388 | 283816.2 / 469.8 | 147.179 / 171.686 | query / incremental |
| grouped | 8192 | restore | 156.287 / 0.316 | 164.869 / 0.338 | 283846.7 / 489.0 | 155.840 / 159.096 | query / incremental |
| grouped | 8192 | dense | 292.224 / 154.123 | 307.817 / 157.558 | 455267.0 / 216115.7 | 176.906 / 169.883 | query / build |

| Workload | Size | First engine process service (ms) | Second engine process service (ms) |
| --- | ---: | --- | --- |
| grouped | 1024 | 112.808, 121.196 | 45.266, 54.997 |
| grouped | 8192 | 1278.052, 1314.075 | 389.145, 370.049 |

### grouped-min

Values are M74 / M75.

| Workload | Size | Pairs | Scored steps/arm | Service (ms) | Fresh q total (ms) | Startup (ms) | Startup allocated (MiB) | Whole workload (ms) | Writer median/p99 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| grouped-min | 1024 | 2 | 12 | 115.106 / 48.210 | 69.004 / 71.882 | 21.942 / 9.489 | 55.48 / 29.51 | 493.493 / 354.673 | 0.128 / 16.836, 0.133 / 15.373 |
| grouped-min | 8192 | 2 | 12 | 909.862 / 374.354 | 649.776 / 960.682 | 223.802 / 238.096 | 439.99 / 229.49 | 4404.432 / 4588.262 | 0.185 / 167.782, 0.160 / 211.916 |

| Workload | Size | Phase | Refresh/delivery median (ms) | P99 (ms) | Allocation (KiB) | Fresh q median (ms) | Observed modes |
| --- | ---: | --- | ---: | ---: | ---: | ---: | --- |
| grouped-min | 1024 | new-min | 12.184 / 0.317 | 12.546 / 0.321 | 35417.4 / 505.2 | 11.250 / 11.993 | query / incremental |
| grouped-min | 1024 | duplicate-value | 11.595 / 0.290 | 11.956 / 0.291 | 35413.5 / 501.5 | 11.183 / 11.485 | query / incremental |
| grouped-min | 1024 | group-move | 11.523 / 0.304 | 11.825 / 0.326 | 35421.7 / 520.6 | 11.531 / 12.293 | query / incremental |
| grouped-min | 1024 | retract | 11.904 / 0.314 | 11.942 / 0.332 | 35383.9 / 464.2 | 11.450 / 12.174 | query / incremental |
| grouped-min | 1024 | restore | 12.079 / 0.310 | 12.259 / 0.316 | 35397.6 / 490.8 | 11.882 / 11.793 | query / incremental |
| grouped-min | 1024 | dense | 39.672 / 30.984 | 43.038 / 31.346 | 111367.4 / 87132.5 | 11.708 / 12.143 | query / build |
| grouped-min | 8192 | new-min | 104.906 / 0.369 | 105.733 / 0.395 | 278958.2 / 509.3 | 105.265 / 154.935 | query / incremental |
| grouped-min | 8192 | duplicate-value | 100.968 / 0.349 | 104.933 / 0.360 | 278958.3 / 506.5 | 105.496 / 155.846 | query / incremental |
| grouped-min | 8192 | group-move | 109.232 / 0.346 | 114.895 / 0.349 | 278957.4 / 520.2 | 109.374 / 157.027 | query / incremental |
| grouped-min | 8192 | retract | 103.797 / 0.314 | 108.435 / 0.318 | 278929.7 / 465.2 | 99.050 / 158.741 | query / incremental |
| grouped-min | 8192 | restore | 106.150 / 0.322 | 112.098 / 0.326 | 278948.2 / 498.5 | 106.508 / 158.126 | query / incremental |
| grouped-min | 8192 | dense | 225.605 / 163.177 | 235.600 / 168.486 | 450362.8 / 234836.8 | 124.082 / 176.006 | query / build |

| Workload | Size | First engine process service (ms) | Second engine process service (ms) |
| --- | ---: | --- | --- |
| grouped-min | 1024 | 121.030, 109.183 | 48.289, 48.131 |
| grouped-min | 8192 | 869.204, 950.521 | 376.500, 372.209 |

### distinct

Values are M74 / M75.

| Workload | Size | Pairs | Scored steps/arm | Service (ms) | Fresh q total (ms) | Startup (ms) | Startup allocated (MiB) | Whole workload (ms) | Writer median/p99 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| distinct | 1024 | 2 | 12 | 38.119 / 23.433 | 22.072 / 23.333 | 3.779 / 0.942 | 11.28 / 2.57 | 197.320 / 172.881 | 0.104 / 15.862, 0.108 / 21.549 |
| distinct | 8192 | 2 | 12 | 416.269 / 231.315 | 223.898 / 248.067 | 63.892 / 5.554 | 85.43 / 16.84 | 2469.985 / 2187.818 | 0.144 / 215.224, 0.162 / 235.268 |

| Workload | Size | Phase | Refresh/delivery median (ms) | P99 (ms) | Allocation (KiB) | Fresh q median (ms) | Observed modes |
| --- | ---: | --- | ---: | ---: | ---: | ---: | --- |
| distinct | 1024 | new-min | 3.308 / 0.111 | 4.129 / 0.126 | 11473.2 / 149.2 | 3.211 / 3.787 | query / incremental |
| distinct | 1024 | duplicate-value | 4.356 / 0.120 | 4.858 / 0.129 | 11460.8 / 142.7 | 3.454 / 3.762 | query / incremental |
| distinct | 1024 | group-move | 3.590 / 0.027 | 4.383 / 0.030 | 11462.5 / 21.9 | 4.152 / 4.429 | query / incremental |
| distinct | 1024 | retract | 3.386 / 0.097 | 4.044 / 0.104 | 11453.9 / 126.2 | 3.374 / 3.559 | query / incremental |
| distinct | 1024 | restore | 3.526 / 0.092 | 4.131 / 0.106 | 11470.2 / 135.3 | 3.481 / 3.792 | query / incremental |
| distinct | 1024 | dense | 3.841 / 1.331 | 4.701 / 1.495 | 11458.6 / 4201.2 | 4.399 / 4.004 | query / build |
| distinct | 8192 | new-min | 36.757 / 0.136 | 49.592 / 0.141 | 87399.9 / 147.6 | 36.519 / 40.708 | query / incremental |
| distinct | 8192 | duplicate-value | 36.094 / 0.132 | 46.240 / 0.135 | 87403.0 / 147.0 | 35.931 / 32.916 | query / incremental |
| distinct | 8192 | group-move | 36.610 / 0.043 | 49.561 / 0.048 | 87399.2 / 24.2 | 39.270 / 42.797 | query / incremental |
| distinct | 8192 | retract | 35.190 / 0.131 | 46.623 / 0.132 | 87388.1 / 124.2 | 35.370 / 45.068 | query / incremental |
| distinct | 8192 | restore | 39.200 / 0.144 | 48.756 / 0.166 | 87405.6 / 139.0 | 38.580 / 42.924 | query / incremental |
| distinct | 8192 | dense | 44.483 / 5.694 | 54.883 / 5.860 | 87382.1 / 17170.7 | 38.228 / 43.656 | query / build |

| Workload | Size | First engine process service (ms) | Second engine process service (ms) |
| --- | ---: | --- | --- |
| distinct | 1024 | 38.277, 37.961 | 22.905, 23.960 |
| distinct | 8192 | 320.924, 511.614 | 242.591, 220.038 |

### sum

Values are M74 / M75.

| Workload | Size | Pairs | Scored steps/arm | Service (ms) | Fresh q total (ms) | Startup (ms) | Startup allocated (MiB) | Whole workload (ms) | Writer median/p99 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| sum | 1024 | 2 | 12 | 45.044 / 22.738 | 26.796 / 25.888 | 5.334 / 1.341 | 13.67 / 3.57 | 226.002 / 177.558 | 0.115 / 16.129, 0.108 / 20.395 |
| sum | 8192 | 2 | 12 | 534.437 / 220.885 | 308.531 / 251.154 | 97.528 / 10.145 | 105.84 / 25.34 | 3076.061 / 2043.753 | 0.164 / 241.677, 0.170 / 204.809 |

| Workload | Size | Phase | Refresh/delivery median (ms) | P99 (ms) | Allocation (KiB) | Fresh q median (ms) | Observed modes |
| --- | ---: | --- | ---: | ---: | ---: | ---: | --- |
| sum | 1024 | new-min | 4.999 / 0.162 | 5.371 / 0.166 | 13915.2 / 160.1 | 5.136 / 4.260 | query / incremental |
| sum | 1024 | duplicate-value | 5.310 / 0.107 | 5.349 / 0.111 | 13900.5 / 163.1 | 3.233 / 3.230 | query / incremental |
| sum | 1024 | group-move | 3.388 / 0.026 | 3.430 / 0.027 | 13906.9 / 27.6 | 5.122 / 4.950 | query / incremental |
| sum | 1024 | retract | 4.822 / 0.116 | 4.856 / 0.118 | 13892.4 / 141.8 | 4.957 / 3.059 | query / incremental |
| sum | 1024 | restore | 4.948 / 0.091 | 5.147 / 0.096 | 13905.9 / 160.6 | 4.008 / 5.135 | query / incremental |
| sum | 1024 | dense | 5.099 / 1.607 | 5.103 / 1.607 | 13902.6 / 5135.7 | 4.340 / 5.254 | query / build |
| sum | 8192 | new-min | 45.061 / 0.137 | 51.718 / 0.147 | 108297.7 / 165.8 | 47.281 / 38.516 | query / incremental |
| sum | 8192 | duplicate-value | 51.764 / 0.166 | 53.904 / 0.179 | 108298.6 / 160.6 | 46.060 / 42.712 | query / incremental |
| sum | 8192 | group-move | 61.261 / 0.041 | 79.320 / 0.041 | 108303.0 / 25.6 | 52.124 / 38.731 | query / incremental |
| sum | 8192 | retract | 60.404 / 0.134 | 82.674 / 0.142 | 108275.7 / 136.5 | 44.745 / 43.800 | query / incremental |
| sum | 8192 | restore | 44.535 / 0.150 | 52.899 / 0.152 | 108301.6 / 158.6 | 58.214 / 41.099 | query / incremental |
| sum | 8192 | dense | 51.551 / 25.298 | 53.044 / 33.499 | 108298.8 / 25871.2 | 60.108 / 46.297 | query / build |

| Workload | Size | First engine process service (ms) | Second engine process service (ms) |
| --- | ---: | --- | --- |
| sum | 1024 | 44.236, 45.851 | 23.056, 22.421 |
| sum | 8192 | 616.059, 452.814 | 239.849, 201.921 |

## Reproduction and evidence

Reconstruct the M74 and M75b snapshots by applying the respective
cumulative source patches to separate archives of commit
`960455b6813303e7afaf59c14492751a14d57c9d` as in
[M73](../M73/README.md#reproduction). With normal DLMDB built,
use the shared build wrapper for each source root.

```sh
scratch=target/jank/m75/reproduce
tools=benchmarks/subscriptions/M75/tools
sh "$tools/build-wave.sh" 75 "$scratch/baseline-source/src" "$scratch/baseline-build"
sh "$tools/build-wave.sh" 75 "$scratch/final-source/src" "$scratch/final-build"
for kind in grouped grouped-min distinct sum; do
  python3 -B "$tools/score.py" "$scratch/baseline-build/m75-bench" "$scratch/final-build/m75-bench" "$scratch/$kind" --kind "$kind" --rounds 2
done
```

- [Build and source identities](evidence/build.json), [cumulative M75 patch](evidence/m75-source.patch.gz) and [tool hashes](evidence/tools.sha256).
- [Grouped count/sum](evidence/grouped.json.gz), [grouped min](evidence/grouped-min.json.gz), [scalar distinct](evidence/distinct.json.gz), [scalar sum](evidence/sum.json.gz), [raw records](evidence/raw.tar.gz).
