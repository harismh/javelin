# M74 · Bidirectional dependencies and prepared nested pulls

[M74](../../../doc/adr/0087-dependency-routes.md) extends the first M73 checkpoint.

At 8,192 orders, complete write/refresh service for an incoming
reference projection fell from 1,642 to 220 ms in the plain case
and 1,755 to 311 ms in the authorized case, against the first M73
checkpoint. Moving an order with duplicate root support took
173.051 to 1.573 ms (plain) and 176.821 to 1.688 ms (authorized).
Removing its last singleton support took 190.024 to 0.927 ms
and 175.749 to 1.049 ms. The old route was a full query. The new
sparse route is incremental, with bounded rebuild on coverage.

The separate 10,000-child nested pull controls directly compare
M72 with M74, a cumulative comparison spanning M73 and M74. Plain startup fell from 1,085 to 921 ms, allocation
from 1,047 to 951 MiB, dense refresh from 640 to 545 ms. The
authorized nested pull showed an adverse clock difference. Startup
rose from 1,137 to 1,843 ms, dense refresh from 767 to 1,206 ms
and scope restoration from 681 to 1,150 ms, although each large
build allocated about 96 MiB less. Sparse authorized membership
still refreshed in roughly 0.47–0.53 ms. Fresh-query elapsed time
also rose substantially in the same samples. The small two-pair
study leaves the cause of elapsed-time variability uncertain.

The [join driver](tools/m74_bench.jank) projects customer IDs from
customer-name, incoming order-reference and order-total facts.
There are ordinary duplicate-support customers and one singleton.
The eight-write trace alternates a duplicated-root move, singleton
movement away and back, order value retract/restore, high-fanout
customer root name removal/restoration and a dense order-value
edit. The authorized counterpart uses a live policy granting the
relevant rows. Independent model, fresh query, exact report and
old result checks verify every write. Each cell has two fresh
alternating pairs at 1,000 and 8,192 orders, one verified warmup
and one measured cycle. The nested controls use the unchanged M72
driver at 10,000 children with one warmup and one scored cycle,
two pairs per plain/filtered shape. All 24 processes completed.
Clock definitions and allocation measurements follow [M73](../M73/README.md)
and [M72](../M72/README.md#matched-workloads-and-clocks).


### join

Values are M73 / M74.

| Workload | Size | Pairs | Scored steps/arm | Service (ms) | Fresh q total (ms) | Startup (ms) | Startup allocated (MiB) | Whole workload (ms) | Writer median/p99 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| join | 1000 | 2 | 16 | 160.403 / 30.284 | 139.807 / 146.051 | 20.496 / 2.345 | 47.65 / 3.70 | 728.803 / 449.079 | 0.127 / 16.011, 0.129 / 21.311 |
| join | 8192 | 2 | 16 | 1641.916 / 219.866 | 1465.059 / 1615.554 | 248.045 / 45.597 | 385.01 / 27.14 | 8692.462 / 5607.958 | 0.172 / 239.165, 0.180 / 212.494 |

| Workload | Size | Phase | Refresh/delivery median (ms) | P99 (ms) | Allocation (KiB) | Fresh q median (ms) | Observed modes |
| --- | ---: | --- | ---: | ---: | ---: | ---: | --- |
| join | 1000 | duplicate-move | 18.488 / 3.193 | 19.420 / 3.282 | 48536.9 / 5766.7 | 16.432 / 17.400 | query / incremental |
| join | 1000 | singleton-away | 18.475 / 1.748 | 19.076 / 2.606 | 48530.2 / 3064.0 | 16.934 / 18.361 | query / incremental |
| join | 1000 | singleton-back | 19.066 / 0.896 | 19.286 / 0.928 | 48543.8 / 3103.3 | 17.462 / 19.111 | query / incremental |
| join | 1000 | retract-order | 17.945 / 0.169 | 19.896 / 0.177 | 48526.3 / 307.3 | 18.202 / 19.087 | query / incremental |
| join | 1000 | restore-order | 18.422 / 0.177 | 20.326 / 0.185 | 48538.3 / 331.6 | 16.585 / 17.426 | query / incremental |
| join | 1000 | retract-root | 16.096 / 0.158 | 17.398 / 0.160 | 46265.8 / 251.6 | 17.008 / 16.300 | query / incremental |
| join | 1000 | restore-root | 17.601 / 0.801 | 17.801 / 0.814 | 48545.6 / 2911.4 | 18.006 / 18.351 | query / incremental |
| join | 1000 | dense | 18.864 / 1.038 | 21.169 / 1.092 | 48545.5 / 3702.0 | 19.178 / 20.014 | query / build |
| join | 8192 | duplicate-move | 173.051 / 1.573 | 213.255 / 1.602 | 394181.3 / 5527.5 | 189.296 / 200.832 | query / incremental |
| join | 8192 | singleton-away | 190.024 / 0.927 | 242.831 / 0.961 | 394165.6 / 2950.9 | 174.761 / 212.115 | query / incremental |
| join | 8192 | singleton-back | 186.938 / 0.879 | 246.624 / 0.912 | 394173.2 / 2970.0 | 172.552 / 207.291 | query / incremental |
| join | 8192 | retract-order | 168.194 / 0.199 | 207.675 / 0.202 | 394166.4 / 314.1 | 183.122 / 194.638 | query / incremental |
| join | 8192 | restore-order | 186.387 / 0.191 | 244.906 / 0.194 | 394169.7 / 330.4 | 173.505 / 179.735 | query / incremental |
| join | 8192 | retract-root | 171.101 / 0.188 | 216.018 / 0.201 | 392075.7 / 248.2 | 185.024 / 197.821 | query / incremental |
| join | 8192 | restore-root | 173.946 / 0.877 | 218.894 / 0.888 | 394174.8 / 2792.3 | 185.143 / 208.903 | query / incremental |
| join | 8192 | dense | 199.607 / 22.048 | 235.858 / 33.747 | 394178.5 / 27728.9 | 201.655 / 214.220 | query / build |

| Workload | Size | First engine process service (ms) | Second engine process service (ms) |
| --- | ---: | --- | --- |
| join | 1000 | 171.186, 149.619 | 29.344, 31.224 |
| join | 8192 | 2066.466, 1217.365 | 252.411, 187.321 |

### authorized-join

Values are M73 / M74.

| Workload | Size | Pairs | Scored steps/arm | Service (ms) | Fresh q total (ms) | Startup (ms) | Startup allocated (MiB) | Whole workload (ms) | Writer median/p99 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| authorized-join | 1000 | 2 | 16 | 181.685 / 54.700 | 142.026 / 140.500 | 28.581 / 9.659 | 70.33 / 26.38 | 790.751 / 505.654 | 0.118 / 17.118, 0.124 / 15.942 |
| authorized-join | 8192 | 2 | 16 | 1755.444 / 311.317 | 1448.737 / 1175.144 | 375.522 / 86.665 | 571.10 / 213.24 | 8730.891 / 4013.403 | 0.179 / 200.350, 0.165 / 155.536 |

| Workload | Size | Phase | Refresh/delivery median (ms) | P99 (ms) | Allocation (KiB) | Fresh q median (ms) | Observed modes |
| --- | ---: | --- | ---: | ---: | ---: | ---: | --- |
| authorized-join | 1000 | duplicate-move | 16.008 / 1.692 | 16.278 / 1.755 | 48814.1 / 6019.7 | 16.890 / 18.294 | query / incremental |
| authorized-join | 1000 | singleton-away | 16.451 / 0.977 | 16.790 / 0.978 | 48803.9 / 3337.3 | 17.412 / 17.814 | query / incremental |
| authorized-join | 1000 | singleton-back | 17.855 / 0.957 | 19.000 / 0.967 | 48805.2 / 3348.2 | 17.571 / 15.633 | query / incremental |
| authorized-join | 1000 | retract-order | 17.401 / 0.266 | 18.541 / 0.270 | 48772.4 / 556.2 | 17.601 / 18.770 | query / incremental |
| authorized-join | 1000 | restore-order | 17.622 / 0.290 | 18.721 / 0.305 | 48799.6 / 584.9 | 17.706 / 16.228 | query / incremental |
| authorized-join | 1000 | retract-root | 17.537 / 3.035 | 18.449 / 4.149 | 48731.1 / 6762.6 | 16.457 / 16.471 | query / build |
| authorized-join | 1000 | restore-root | 17.277 / 1.991 | 17.304 / 2.044 | 52151.8 / 7070.0 | 18.859 / 19.044 | query / build |
| authorized-join | 1000 | dense | 45.377 / 29.483 | 45.396 / 30.435 | 129983.5 / 84957.9 | 19.529 / 18.247 | query / build |
| authorized-join | 8192 | duplicate-move | 176.821 / 1.688 | 219.017 / 1.706 | 394349.4 / 5778.9 | 180.732 / 140.027 | query / incremental |
| authorized-join | 8192 | singleton-away | 175.749 / 1.049 | 211.416 / 1.176 | 394342.2 / 3203.4 | 178.127 / 144.736 | query / incremental |
| authorized-join | 8192 | singleton-back | 175.896 / 1.027 | 211.759 / 1.052 | 394359.1 / 3235.2 | 177.730 / 147.725 | query / incremental |
| authorized-join | 8192 | retract-order | 179.170 / 0.297 | 221.290 / 0.297 | 394310.1 / 557.1 | 176.950 / 145.786 | query / incremental |
| authorized-join | 8192 | restore-order | 180.183 / 0.325 | 219.304 / 0.333 | 394336.6 / 584.9 | 177.772 / 139.559 | query / incremental |
| authorized-join | 8192 | retract-root | 180.272 / 11.738 | 219.262 / 11.859 | 394423.0 / 31642.9 | 173.628 / 137.778 | query / build |
| authorized-join | 8192 | restore-root | 178.791 / 12.316 | 217.942 / 12.868 | 397612.5 / 31925.3 | 174.418 / 142.324 | query / build |
| authorized-join | 8192 | dense | 325.560 / 128.245 | 383.829 / 152.312 | 584621.0 / 218151.3 | 209.381 / 177.209 | query / build |

| Workload | Size | First engine process service (ms) | Second engine process service (ms) |
| --- | ---: | --- | --- |
| authorized-join | 1000 | 178.583, 184.788 | 53.900, 55.500 |
| authorized-join | 8192 | 2105.484, 1405.404 | 284.631, 338.003 |

### nested

Values are M72 / M74.

| Workload | Size | Pairs | Scored steps/arm | Service (ms) | Fresh q total (ms) | Startup (ms) | Startup allocated (MiB) | Whole workload (ms) | Writer median/p99 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| filtered | 10000 | 2 | 18 | 1849.122 / 2698.119 | 3324.788 / 5872.954 | 1137.432 / 1842.734 | 1580.70 / 1484.92 | 16234.785 / 25728.530 | 0.223 / 426.720, 0.249 / 363.574 |
| plain | 10000 | 2 | 10 | 937.933 / 894.000 | 3547.343 / 3605.762 | 1084.912 / 921.385 | 1047.16 / 951.39 | 13746.888 / 13541.916 | 0.211 / 325.596, 0.217 / 379.121 |

| Workload | Size | Phase | Refresh/delivery median (ms) | P99 (ms) | Allocation (KiB) | Fresh q median (ms) | Observed modes |
| --- | ---: | --- | ---: | ---: | ---: | ---: | --- |
| filtered | 10000 | visible-leaf | 0.285 / 0.297 | 0.289 / 0.304 | 471.9 / 483.5 | 391.562 / 791.195 | incremental / incremental |
| filtered | 10000 | hidden-leaf | 0.178 / 0.157 | 0.183 / 0.160 | 339.1 / 331.7 | 442.712 / 801.153 | same-revision / same-revision |
| filtered | 10000 | transfer-away | 0.529 / 0.508 | 0.545 / 0.514 | 665.2 / 661.3 | 395.680 / 781.633 | incremental / incremental |
| filtered | 10000 | transfer-back | 0.560 / 0.526 | 0.568 / 0.535 | 771.2 / 782.3 | 428.350 / 772.980 | incremental / incremental |
| filtered | 10000 | move-away | 0.502 / 0.470 | 0.513 / 0.472 | 621.1 / 624.5 | 432.578 / 778.987 | incremental / incremental |
| filtered | 10000 | move-back | 0.490 / 0.527 | 0.495 / 0.536 | 649.0 / 652.0 | 394.731 / 770.598 | incremental / incremental |
| filtered | 10000 | revoke | 0.315 / 0.486 | 0.322 / 0.653 | 576.7 / 619.8 | 0.175 / 0.161 | build / build |
| filtered | 10000 | restore | 681.391 / 1150.276 | 787.131 / 1198.994 | 1624663.4 / 1526598.1 | 453.863 / 618.945 | build / build |
| filtered | 10000 | dense | 767.026 / 1206.434 | 887.188 / 1254.302 | 1624673.2 / 1526599.4 | 385.139 / 557.303 | build / build |
| plain | 10000 | leaf-last | 0.102 / 0.106 | 0.110 / 0.113 | 82.9 / 95.7 | 774.212 / 758.074 | incremental / incremental |
| plain | 10000 | leaf-middle | 0.092 / 0.096 | 0.095 / 0.096 | 89.7 / 90.8 | 684.121 / 754.337 | incremental / incremental |
| plain | 10000 | move-away | 0.344 / 0.316 | 0.358 / 0.318 | 201.3 / 203.8 | 758.984 / 754.604 | incremental / incremental |
| plain | 10000 | move-back | 0.351 / 0.345 | 0.381 / 0.352 | 235.3 / 238.7 | 760.086 / 770.251 | incremental / incremental |
| plain | 10000 | dense | 639.890 / 544.791 | 656.640 / 562.043 | 1073551.1 / 975476.5 | 569.940 / 568.495 | build / build |

| Workload | Size | First engine process service (ms) | Second engine process service (ms) |
| --- | ---: | --- | --- |
| filtered | 10000 | 1592.351, 2105.894 | 2566.107, 2830.130 |
| plain | 10000 | 983.945, 891.922 | 879.750, 908.249 |

## Reproduction

Reconstruct M72 from commit `960455b6813303e7afaf59c14492751a14d57c9d`
and M73/M74 from separate copies of that commit with the cumulative
patches in the respective evidence directories. Follow the [M73 build
recipe](../M73/README.md#reproduction), adding
`$PWD/benchmarks/subscriptions/M74/tools` to the module path. Compile
`m74-bench` for M73 and M74 and `m73-bench` for the M72 nested baseline.
The recorded runs used verified incremental object seeding.

```sh
tools=benchmarks/subscriptions/M74/tools
# Set m72, m73, and m74 to the three compiled companion binaries.
for kind in join authorized-join; do
  python3 -B "$tools/score.py" "$m73" "$m74" "target/jank/m74/reproduce/$kind" --suite join --kind "$kind" --rounds 2
done
python3 -B "$tools/score.py" "$m72" "$m74" target/jank/m74/reproduce/nested --suite nested --rounds 2
```

## Evidence

- [Build and source identities](evidence/build.json), [M74 cumulative patch](evidence/m74-source.patch.gz), [tool hashes](evidence/tools.sha256).
- [Plain join](evidence/join.json.gz), [authorized join](evidence/authorized-join.json.gz), [nested controls](evidence/nested.json.gz), [raw evidence](evidence/raw.tar.gz).

## Separate filtered nested confirmation

After later milestone measurements, one additional reversed pair
used the exact same binaries and filtered trace. M74 ran first.
Its complete service was 1,515 ms versus 2,028 ms for M72.
Startup was 461 versus 2,017 ms, restore 523 versus 768 ms,
dense refresh 678 versus 882 ms, summed fresh queries 2,314
versus 3,930 ms, and whole checked workload 10.336 versus
18.805 seconds. Startup allocation was 1,485 versus 1,581 MiB
as before. This reversed the elapsed-time direction observed in the
initial two-pair study and illustrates the large process
variability. The initial matrix remains intact.

```sh
python3 -B benchmarks/subscriptions/M74/tools/confirm.py "$m72" "$m74" target/jank/m74/reproduce/nested-confirmation
```

The [separate confirmation summary](evidence/nested-confirmation.json.gz),
[raw records](evidence/nested-confirmation-raw.tar.gz) and
[build identity](evidence/nested-confirmation-build.json) preserve
this additional pair independently of the original scoring window.
