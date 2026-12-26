# M76 · Bounding high-degree incremental work

The [M76e checkpoint](../../../doc/adr/0089-maintenance-budget.md)
includes the narrow initial linear-probe gate and restored dependency
routes. It is measured against M75b.

With one root having 300 values on each of two independent arms
(90,000 witnesses), the scalar count's add/remove refresh fell from
811/823 ms to 0.722/0.745 ms. Cumulative refresh allocation dropped
from approximately 2.01 GiB to 2.43 MiB. Restoring the empty arm
fell from 842 to 18.107 ms, with a bounded rebuild route.
Complete service for four scored writes fell from 2,496 to 41.161 ms.
The projected relation control similarly fell from 2,580 to 42.084 ms.
These query outputs are small even though their witness products
are large. Fresh-query clocks remain expensive. The separate
single-pair count memory arm observed a peak physical footprint
of 85.81 to 52.42 MiB and similar collected active heap.

The ordinary scalar sum control at 8,192 rows fell from 244 to
176 ms complete service, dense refresh from 22.573 to 11.521 ms.
Its startup increased from 10.010 to 12.408 ms with essentially
equal allocation of 25.35 MiB. This control measures the retained
linear-probe path at that size.

The [star driver](tools/m76_bench.jank) creates one high-degree
root and a second one-witness root, with indexed cardinality-many
long attributes. The mutated arm uses `:post/tag` to reuse the
independent receipt oracle's many-valued model; the other is
`:r/y`. The scalar distinct-root count and projected relation
make the same four edits, adding one value, removing it, removing
all values on the mutated arm and restoring them. Every complete
result, revision, receipt and fresh query is checked. Two fresh
alternating process pairs per degree (80 and 300) use one warmup
and one scored cycle. The ordinary scalar sum follows the M75
trace at 1,024/8,192 rows, again two pairs. Memory uses one
degree300 pair with one cycle and explicit heap collection.
All 26 scored and memory processes verified.

A [separate direct support diagnostic](tools/m76_support.jank)
checks initial projected support 90,000/1, then 90,300/1, 90,000/1,
one surviving root, and 90,000/1 after restoration. The older state
is checked after every update. Both engines pass. M75's initial
builder is `:probe`, M76's `:factorized`; M76 reports factored
work for add, remove and restore in this diagnostic. The raw
diagnostic is separate from scored service and demonstrates the
actual witness counts beyond the small projected answers.


### star-count

Values are M75 / M76.

| Workload | Size | Pairs | Scored steps/arm | Service (ms) | Fresh q total (ms) | Startup (ms) | Startup allocated (MiB) | Whole workload (ms) | Writer median/p99 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| star-count | 80 | 2 | 8 | 139.425 / 6.019 | 73.091 / 75.189 | 5.375 / 5.291 | 11.33 / 11.34 | 511.453 / 237.927 | 0.661 / 4.876, 0.613 / 4.899 |
| star-count | 300 | 2 | 8 | 2496.244 / 41.161 | 1449.354 / 1724.328 | 41.950 / 20.470 | 152.07 / 58.37 | 8782.476 / 4140.840 | 4.606 / 9.857, 5.260 / 10.733 |

| Workload | Size | Phase | Refresh/delivery median (ms) | P99 (ms) | Allocation (KiB) | Fresh q median (ms) | Observed modes |
| --- | ---: | --- | ---: | ---: | ---: | ---: | --- |
| star-count | 80 | add-arm | 45.626 / 0.479 | 48.971 / 0.491 | 118284.1 / 1361.7 | 23.500 / 25.828 | incremental / incremental |
| star-count | 80 | remove-arm | 44.103 / 0.497 | 47.657 / 0.521 | 116856.6 / 1355.2 | 24.085 / 25.006 | incremental / incremental |
| star-count | 80 | empty-arm | 0.209 / 0.080 | 0.213 / 0.084 | 254.0 / 107.7 | 0.113 / 0.137 | incremental / incremental |
| star-count | 80 | restore-arm | 43.923 / 0.497 | 45.985 / 0.531 | 116920.2 / 1417.3 | 25.392 / 24.218 | incremental / incremental |
| star-count | 300 | add-arm | 811.029 / 0.722 | 814.593 / 0.759 | 2112895.4 / 2488.3 | 475.495 / 580.953 | incremental / incremental |
| star-count | 300 | remove-arm | 823.333 / 0.745 | 823.774 / 0.812 | 2105315.4 / 2492.6 | 478.597 / 569.034 | incremental / incremental |
| star-count | 300 | empty-arm | 0.245 / 0.138 | 0.284 / 0.140 | 384.8 / 237.5 | 0.111 / 0.159 | incremental / build |
| star-count | 300 | restore-arm | 842.024 / 18.107 | 843.707 / 18.746 | 2105519.0 / 59518.9 | 495.152 / 574.182 | incremental / build |

| Workload | Size | First engine process service (ms) | Second engine process service (ms) |
| --- | ---: | --- | --- |
| star-count | 80 | 149.287, 129.563 | 3.985, 8.052 |
| star-count | 300 | 2499.123, 2493.365 | 40.548, 41.775 |

### star-projected

Values are M75 / M76.

| Workload | Size | Pairs | Scored steps/arm | Service (ms) | Fresh q total (ms) | Startup (ms) | Startup allocated (MiB) | Whole workload (ms) | Writer median/p99 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| star-projected | 80 | 2 | 8 | 160.561 / 9.142 | 87.382 / 90.947 | 4.203 / 4.271 | 11.22 / 11.23 | 535.228 / 265.414 | 0.621 / 2.656, 0.622 / 8.194 |
| star-projected | 300 | 2 | 8 | 2580.166 / 42.084 | 1530.761 / 1686.619 | 42.214 / 20.648 | 151.96 / 58.34 | 8871.281 / 4097.095 | 4.689 / 9.882, 4.901 / 11.082 |

| Workload | Size | Phase | Refresh/delivery median (ms) | P99 (ms) | Allocation (KiB) | Fresh q median (ms) | Observed modes |
| --- | ---: | --- | ---: | ---: | ---: | ---: | --- |
| star-projected | 80 | add-arm | 53.206 / 0.543 | 53.216 / 0.566 | 118290.8 / 1457.9 | 27.872 / 31.807 | incremental / incremental |
| star-projected | 80 | remove-arm | 52.327 / 1.942 | 54.742 / 3.370 | 116853.0 / 1462.4 | 28.720 / 30.750 | incremental / incremental |
| star-projected | 80 | empty-arm | 0.149 / 0.065 | 0.163 / 0.068 | 249.1 / 90.8 | 0.085 / 0.130 | incremental / incremental |
| star-projected | 80 | restore-arm | 51.553 / 0.527 | 54.697 / 0.535 | 116906.9 / 1499.0 | 30.705 / 28.259 | incremental / incremental |
| star-projected | 300 | add-arm | 870.090 / 0.726 | 883.796 / 0.788 | 2112111.9 / 2589.0 | 481.635 / 559.076 | incremental / incremental |
| star-projected | 300 | remove-arm | 833.782 / 1.579 | 847.765 / 2.376 | 2104544.5 / 2586.3 | 470.932 / 558.636 | incremental / incremental |
| star-projected | 300 | empty-arm | 0.220 / 0.121 | 0.237 / 0.126 | 383.9 / 212.7 | 0.093 / 0.149 | incremental / build |
| star-projected | 300 | restore-arm | 856.328 / 18.417 | 878.671 / 18.797 | 2104718.1 / 59610.6 | 578.101 / 568.759 | incremental / build |

| Workload | Size | First engine process service (ms) | Second engine process service (ms) |
| --- | ---: | --- | --- |
| star-projected | 80 | 154.144, 166.979 | 11.312, 6.971 |
| star-projected | 300 | 2603.063, 2557.270 | 42.683, 41.485 |

### sum

Values are M75 / M76.

| Workload | Size | Pairs | Scored steps/arm | Service (ms) | Fresh q total (ms) | Startup (ms) | Startup allocated (MiB) | Whole workload (ms) | Writer median/p99 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| sum | 1024 | 2 | 12 | 26.883 / 22.731 | 21.966 / 28.460 | 1.353 / 1.345 | 3.58 / 3.58 | 187.420 / 196.529 | 0.127 / 22.473, 0.128 / 20.327 |
| sum | 8192 | 2 | 12 | 243.552 / 176.428 | 314.989 / 235.776 | 10.010 / 12.408 | 25.35 / 25.35 | 2481.119 / 1581.301 | 0.164 / 240.325, 0.163 / 169.317 |

| Workload | Size | Phase | Refresh/delivery median (ms) | P99 (ms) | Allocation (KiB) | Fresh q median (ms) | Observed modes |
| --- | ---: | --- | ---: | ---: | ---: | ---: | --- |
| sum | 1024 | new-min | 0.928 / 0.070 | 1.724 / 0.073 | 165.8 / 62.2 | 4.074 / 3.616 | incremental / incremental |
| sum | 1024 | duplicate-value | 0.111 / 0.058 | 0.119 / 0.061 | 167.0 / 65.9 | 3.051 / 5.293 | incremental / incremental |
| sum | 1024 | group-move | 0.037 / 0.059 | 0.038 / 0.074 | 29.4 / 29.5 | 3.362 / 4.979 | incremental / incremental |
| sum | 1024 | retract | 0.133 / 0.056 | 0.144 / 0.063 | 141.4 / 58.1 | 3.463 / 3.207 | incremental / incremental |
| sum | 1024 | restore | 0.120 / 0.044 | 0.142 / 0.046 | 159.7 / 55.6 | 4.213 / 5.538 | incremental / incremental |
| sum | 1024 | dense | 2.636 / 1.732 | 3.662 / 1.818 | 5141.0 / 5260.1 | 3.803 / 5.827 | build / build |
| sum | 8192 | new-min | 0.148 / 0.085 | 0.154 / 0.088 | 155.4 / 66.5 | 50.428 / 39.343 | incremental / incremental |
| sum | 8192 | duplicate-value | 0.143 / 0.084 | 0.146 / 0.093 | 162.0 / 69.1 | 50.706 / 35.984 | incremental / incremental |
| sum | 8192 | group-move | 0.044 / 0.045 | 0.047 / 0.049 | 30.2 / 26.2 | 50.967 / 37.214 | incremental / incremental |
| sum | 8192 | retract | 0.136 / 0.072 | 0.136 / 0.074 | 145.4 / 57.1 | 50.142 / 39.295 | incremental / incremental |
| sum | 8192 | restore | 0.138 / 0.070 | 0.151 / 0.071 | 160.6 / 61.7 | 60.705 / 35.850 | incremental / incremental |
| sum | 8192 | dense | 22.573 / 11.521 | 35.755 / 11.551 | 25873.3 / 25871.5 | 52.041 / 48.089 | build / build |

| Workload | Size | First engine process service (ms) | Second engine process service (ms) |
| --- | ---: | --- | --- |
| sum | 1024 | 28.487, 25.279 | 22.467, 22.995 |
| sum | 8192 | 251.112, 235.992 | 182.011, 170.844 |

### star-count

Values are M75 / M76.

| Workload | Size | Pairs | Scored steps/arm | Service (ms) | Fresh q total (ms) | Startup (ms) | Startup allocated (MiB) | Whole workload (ms) | Writer median/p99 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| star-count | 300 | 1 | 4 | 2599.293 / 41.525 | 1442.488 / 1665.564 | 43.599 / 17.120 | 152.08 / 58.38 | 5207.625 / 2855.528 | 5.013 / 9.871, 5.136 / 12.590 |

| Workload | Size | Phase | Refresh/delivery median (ms) | P99 (ms) | Allocation (KiB) | Fresh q median (ms) | Observed modes |
| --- | ---: | --- | ---: | ---: | ---: | ---: | --- |
| star-count | 300 | add-arm | 908.200 / 0.801 | 908.200 / 0.801 | 2112940.4 / 2488.2 | 475.603 / 539.584 | incremental / incremental |
| star-count | 300 | remove-arm | 822.754 / 0.616 | 822.754 / 0.616 | 2105360.4 / 2489.2 | 477.911 / 549.885 | incremental / incremental |
| star-count | 300 | empty-arm | 0.221 / 0.134 | 0.221 / 0.134 | 404.3 / 229.3 | 0.100 / 0.143 | incremental / build |
| star-count | 300 | restore-arm | 848.002 / 16.906 | 848.002 / 16.906 | 2105562.2 / 59525.3 | 488.874 / 575.952 | incremental / build |

| Workload | Size | First engine process service (ms) | Second engine process service (ms) |
| --- | ---: | --- | --- |
| star-count | 300 | 2599.293 | 41.525 |

All heap and physical numbers are MiB.

| Workload | Size | Loaded heap | Active heap | Active minus loaded | Final heap | Released heap | Peak physical |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| star-count | 300 | 27.07 / 27.04 | 27.22 / 27.18 | 0.15 / 0.14 | 28.70 / 28.12 | 27.64 / 27.52 | 85.81 / 52.42 |

## Reproduction

Apply the M75 and M76 cumulative patches to separate archives of
`960455b6813303e7afaf59c14492751a14d57c9d` as in
[M73](../M73/README.md#reproduction). Build identical companions
with the normal DLMDB dependency present.

```sh
scratch=target/jank/m76/reproduce
tools=benchmarks/subscriptions/M76/tools
sh benchmarks/subscriptions/M75/tools/build-wave.sh 76 "$scratch/baseline-source/src" "$scratch/baseline-build"
sh benchmarks/subscriptions/M75/tools/build-wave.sh 76 "$scratch/final-source/src" "$scratch/final-build"
for kind in star-count star-projected sum; do
  python3 -B "$tools/score.py" "$scratch/baseline-build/m76-bench" "$scratch/final-build/m76-bench" "$scratch/$kind" --kind "$kind" --rounds 2
done
python3 -B "$tools/score.py" "$scratch/baseline-build/m76-bench" "$scratch/final-build/m76-bench" "$scratch/memory" --kind star-count --rounds 1 --memory
extra="$PWD/benchmarks/subscriptions/M70/tools:$PWD/benchmarks/subscriptions/M72/tools:$PWD/benchmarks/subscriptions/M73/tools:$PWD/benchmarks/subscriptions/M75/tools:$PWD/$tools"
sh benchmarks/subscriptions/M69/tools/build.sh "$scratch/baseline-source/src" "$scratch/baseline-build" m76-support "$extra"
sh benchmarks/subscriptions/M69/tools/build.sh "$scratch/final-source/src" "$scratch/final-build" m76-support "$extra"
python3 -B "$tools/support.py" "$scratch/baseline-build/m76-support" "$scratch/final-build/m76-support" "$scratch/support"
```

- [Source/build identities](evidence/build.json), [M76 cumulative patch](evidence/m76-source.patch.gz), [tool hashes](evidence/tools.sha256).
- [Star count](evidence/star-count.json.gz), [projected relation](evidence/star-projected.json.gz), [ordinary sum](evidence/sum.json.gz), [memory](evidence/memory.json.gz), [direct multiplicity checks](evidence/support.json.gz), [raw records](evidence/raw.tar.gz).
