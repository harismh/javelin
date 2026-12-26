# M73 · Incremental queries on authorized views

This compares the frozen M72 commit `960455b6813303e7afaf59c14492751a14d57c9d`
with the first [M73 source checkpoint](../../../doc/adr/0086-filtered-reports.md).

At 10,000 posts, the filtered relation's visible edit fell from
42.268 to 0.315 ms and its authorization transfer from 42.009 to
0.181 ms. The scalar count's visible edit fell from 27.339 to
0.209 ms, even though that edit preserves count. Sparse refresh
allocation fell from approximately 79–84 MiB to 0.24–0.28 MiB.
Complete write-and-refresh service improved from 1,131 to 605 ms for
the relation and 908 to 598 ms for count. Dense and restored-scope
rebuilds still dominated the new service cost. Hidden edits stayed
on the same-view route. Startup allocation also decreased.
The one-process-per-arm memory check shows the active heap above
loaded heap grew for count from 2.13 to 4.63 MiB and declined for
the relation from 8.01 to 6.68 MiB. Final and released heaps vary.

The [companion](tools/m73_bench.jank) uses alternating visible and hidden
rows, a live principal, independent plain-map reference, and relation
or scalar count query. Each nine-write cycle edits a visible row,
edits a hidden row, retracts and restores a visible value, transfers
membership away and back, edits all values, revokes and restores
scope. Count can remain unchanged on a visible value edit, and the
revoked empty count returns nil. Manual refreshes verify complete
private-version reports, cached results, previous immutable answers
and a fresh query on every step. Automatic runs check exact changed
reports and no extra callbacks across visible barriers. Fresh query
checks are deferred on silent automatic steps. Write receipts and
post-close exact history release are verified.

The primary manual timing runs two alternating fresh pairs at
1,000 and 10,000 posts for each query, with one warmup and two
measured cycles. Automatic delivery uses one pair per query at
1,000 posts, one warmup and one measured cycle. Memory uses one pair
per query at 10,000 posts, one measured cycle with forced collection
at loaded, active, final, closed and released points.
Service sums write and manual refresh clocks, or takes the maximum
of write and callback-entry clocks for automatic delivery.
Startup, independent reference checks and fresh queries are separate.
Whole workload includes warmup, fixture, validation and any memory
collections. Allocation uses process GC cumulative bytes and p99
uses nearest rank. Reported totals are process medians and per-phase
clocks are pooled operation medians. These are local native results
on one machine, with small sample counts, especially memory.


### timing

Values are M72 / M73.

| Workload | Size | Pairs | Scored steps/arm | Service (ms) | Fresh q total (ms) | Startup (ms) | Startup allocated (MiB) | Whole workload (ms) | Writer median/p99 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| count | 1000 | 2 | 36 | 90.378 / 60.114 | 39.560 / 38.460 | 5.930 / 3.856 | 15.08 / 8.47 | 291.123 / 242.325 | 0.100 / 15.636, 0.090 / 15.960 |
| count | 10000 | 2 | 36 | 908.035 / 597.735 | 439.865 / 517.663 | 61.185 / 59.605 | 149.25 / 82.75 | 3159.535 / 2925.936 | 0.158 / 220.801, 0.158 / 241.960 |
| relation | 1000 | 2 | 36 | 88.534 / 58.787 | 40.141 / 44.132 | 6.314 / 5.154 | 15.62 / 8.58 | 290.536 / 246.347 | 0.093 / 14.730, 0.090 / 15.197 |
| relation | 10000 | 2 | 36 | 1131.053 / 605.098 | 634.634 / 583.074 | 131.721 / 58.175 | 154.67 / 83.91 | 4417.926 / 3196.765 | 0.147 / 232.308, 0.150 / 261.938 |

| Workload | Size | Phase | Refresh/delivery median (ms) | P99 (ms) | Allocation (KiB) | Fresh q median (ms) | Observed modes |
| --- | ---: | --- | ---: | ---: | ---: | ---: | --- |
| count | 1000 | visible | 1.916 / 0.163 | 2.137 / 0.223 | 8293.3 / 278.9 | 3.381 / 1.809 | query / incremental |
| count | 1000 | hidden | 0.063 / 0.050 | 0.081 / 0.070 | 104.8 / 103.5 | 1.783 / 2.578 | same-revision / same-revision |
| count | 1000 | retract | 3.475 / 0.128 | 3.736 / 0.189 | 8257.3 / 246.9 | 1.847 / 2.909 | query / incremental |
| count | 1000 | restore-row | 2.854 / 0.169 | 3.977 / 0.181 | 8277.3 / 264.8 | 1.764 / 1.885 | query / incremental |
| count | 1000 | transfer-away | 1.985 / 0.118 | 3.508 / 0.138 | 8263.6 / 243.5 | 2.586 / 2.644 | query / incremental |
| count | 1000 | transfer-back | 1.958 / 0.177 | 2.134 / 0.205 | 8288.1 / 272.8 | 3.413 / 1.885 | query / incremental |
| count | 1000 | dense | 12.066 / 10.211 | 12.594 / 13.053 | 36719.8 / 31145.7 | 2.837 / 1.884 | query / build |
| count | 1000 | revoke | 0.142 / 0.143 | 0.158 / 0.147 | 212.7 / 243.5 | 0.045 / 0.060 | query / build |
| count | 1000 | restore-scope | 5.278 / 2.595 | 5.512 / 4.329 | 15348.6 / 8568.6 | 1.790 / 3.656 | query / build |
| count | 10000 | visible | 27.339 / 0.209 | 29.824 / 0.222 | 80778.5 / 280.5 | 26.522 / 33.118 | query / incremental |
| count | 10000 | hidden | 0.086 / 0.085 | 0.090 / 0.092 | 97.9 / 101.4 | 27.174 / 33.411 | same-revision / same-revision |
| count | 10000 | retract | 28.172 / 0.194 | 28.405 / 0.215 | 80752.1 / 256.6 | 26.290 / 32.236 | query / incremental |
| count | 10000 | restore-row | 23.954 / 0.205 | 27.680 / 0.211 | 80781.0 / 268.1 | 26.326 / 33.231 | query / incremental |
| count | 10000 | transfer-away | 26.887 / 0.196 | 28.448 / 0.209 | 80754.5 / 241.9 | 26.542 / 35.288 | query / incremental |
| count | 10000 | transfer-back | 27.444 / 0.199 | 28.392 / 0.220 | 80776.5 / 271.9 | 26.509 / 27.953 | query / incremental |
| count | 10000 | dense | 66.400 / 42.874 | 69.279 / 48.153 | 152723.3 / 84641.0 | 40.550 / 35.084 | query / build |
| count | 10000 | revoke | 0.205 / 0.174 | 0.295 / 0.175 | 207.9 / 238.8 | 0.059 / 0.080 | query / build |
| count | 10000 | restore-scope | 48.964 / 36.131 | 50.523 / 43.626 | 152731.2 / 84643.0 | 26.488 / 31.271 | query / build |
| relation | 1000 | visible | 2.097 / 0.153 | 3.515 / 0.167 | 8847.4 / 281.6 | 1.940 / 3.630 | query / incremental |
| relation | 1000 | hidden | 0.060 / 0.065 | 0.070 / 0.079 | 97.1 / 105.2 | 2.316 / 2.922 | same-revision / same-revision |
| relation | 1000 | retract | 2.178 / 0.131 | 3.370 / 0.170 | 8815.7 / 243.1 | 2.036 / 1.938 | query / incremental |
| relation | 1000 | restore-row | 2.733 / 0.123 | 3.809 / 0.145 | 8840.5 / 271.5 | 1.875 / 3.704 | query / incremental |
| relation | 1000 | transfer-away | 2.090 / 0.151 | 4.012 / 0.162 | 8823.5 / 249.5 | 1.827 / 3.599 | query / incremental |
| relation | 1000 | transfer-back | 2.974 / 0.137 | 4.256 / 0.159 | 8842.4 / 270.0 | 2.787 / 1.927 | query / incremental |
| relation | 1000 | dense | 10.709 / 10.540 | 12.697 / 11.035 | 37275.8 / 31267.2 | 2.013 / 3.087 | query / build |
| relation | 1000 | revoke | 0.127 / 0.141 | 0.150 / 0.157 | 209.2 / 234.2 | 0.042 / 0.061 | query / build |
| relation | 1000 | restore-scope | 5.717 / 2.316 | 6.038 / 4.333 | 15910.9 / 8692.3 | 2.042 / 2.041 | query / build |
| relation | 10000 | visible | 42.268 / 0.315 | 47.344 / 0.454 | 86334.4 / 286.4 | 41.633 / 31.892 | query / incremental |
| relation | 10000 | hidden | 0.090 / 0.098 | 0.109 / 0.119 | 104.0 / 100.9 | 43.283 / 32.030 | same-revision / same-revision |
| relation | 10000 | retract | 42.041 / 0.183 | 42.639 / 0.199 | 86305.8 / 250.2 | 42.319 / 31.147 | query / incremental |
| relation | 10000 | restore-row | 43.512 / 0.199 | 44.086 / 0.214 | 86337.6 / 270.4 | 41.830 / 42.252 | query / incremental |
| relation | 10000 | transfer-away | 42.009 / 0.181 | 47.096 / 0.431 | 86304.0 / 245.8 | 43.170 / 39.500 | query / incremental |
| relation | 10000 | transfer-back | 41.584 / 0.192 | 45.822 / 0.201 | 86331.8 / 272.7 | 33.480 / 36.328 | query / incremental |
| relation | 10000 | dense | 81.219 / 46.815 | 92.895 / 47.203 | 158272.8 / 85818.2 | 40.747 / 42.156 | query / build |
| relation | 10000 | revoke | 0.171 / 0.170 | 0.173 / 0.184 | 206.1 / 235.9 | 0.045 / 0.074 | query / build |
| relation | 10000 | restore-scope | 64.338 / 34.634 | 66.620 / 54.152 | 158283.7 / 85821.4 | 41.509 / 39.675 | query / build |

| Workload | Size | First engine process service (ms) | Second engine process service (ms) |
| --- | ---: | --- | --- |
| count | 1000 | 93.635, 87.121 | 61.676, 58.551 |
| count | 10000 | 912.361, 903.710 | 609.276, 586.194 |
| relation | 1000 | 89.508, 87.559 | 61.875, 55.699 |
| relation | 10000 | 1163.759, 1098.347 | 643.829, 566.367 |

### push

Values are M72 / M73.

| Workload | Size | Pairs | Scored steps/arm | Service (ms) | Fresh q total (ms) | Startup (ms) | Startup allocated (MiB) | Whole workload (ms) | Writer median/p99 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| count | 1000 | 1 | 9 | 44.239 / 26.608 | 10.575 / 12.335 | 5.917 / 3.558 | 15.09 / 8.46 | 185.187 / 149.470 | 0.101 / 15.124, 0.080 / 14.411 |
| relation | 1000 | 1 | 9 | 40.654 / 31.411 | 19.436 / 17.645 | 5.302 / 3.911 | 15.63 / 8.57 | 198.179 / 168.763 | 0.083 / 13.041, 0.071 / 15.154 |

| Workload | Size | Phase | Refresh/delivery median (ms) | P99 (ms) | Allocation (KiB) | Fresh q median (ms) | Observed modes |
| --- | ---: | --- | ---: | ---: | ---: | ---: | --- |
| count | 1000 | retract | 2.416 / 0.223 | 2.416 / 0.223 | 10581.2 / 325.5 | 3.551 / 1.848 | same-revision / incremental |
| count | 1000 | restore-row | 3.468 / 0.211 | 3.468 / 0.211 | 8368.3 / 339.6 | 1.786 / 3.393 | query / incremental |
| count | 1000 | transfer-away | 3.879 / 0.230 | 3.879 / 0.230 | 8358.5 / 369.1 | 1.705 / 1.700 | query / incremental |
| count | 1000 | transfer-back | 3.641 / 0.245 | 3.641 / 0.245 | 8417.2 / 355.8 | 1.710 / 1.791 | query / incremental |
| count | 1000 | revoke | 9.971 / 8.871 | 9.971 / 8.871 | 29913.5 / 25711.9 | 0.058 / 0.089 | same-revision / same-revision |
| count | 1000 | restore-scope | 5.531 / 2.287 | 5.531 / 2.287 | 15457.2 / 8668.5 | 1.765 / 3.514 | query / build |
| relation | 1000 | visible | 2.051 / 0.268 | 2.051 / 0.268 | 8941.1 / 362.5 | 4.121 / 1.949 | query / incremental |
| relation | 1000 | retract | 2.061 / 2.273 | 2.061 / 2.273 | 8901.9 / 336.4 | 1.671 / 1.948 | query / incremental |
| relation | 1000 | restore-row | 4.397 / 0.229 | 4.397 / 0.229 | 8935.5 / 381.1 | 1.903 / 3.649 | query / incremental |
| relation | 1000 | transfer-away | 1.899 / 0.237 | 1.899 / 0.237 | 8915.5 / 357.3 | 3.867 / 1.932 | query / incremental |
| relation | 1000 | transfer-back | 2.115 / 0.234 | 2.115 / 0.234 | 8922.3 / 357.5 | 1.841 / 1.891 | query / incremental |
| relation | 1000 | dense | 23.946 / 25.537 | 23.946 / 25.537 | 73321.7 / 67331.5 | 1.837 / 2.134 | query / build |
| relation | 1000 | revoke | 0.235 / 0.268 | 0.235 / 0.268 | 309.4 / 346.8 | 0.051 / 0.058 | query / build |
| relation | 1000 | restore-scope | 3.856 / 2.311 | 3.856 / 2.311 | 16014.4 / 8781.7 | 4.145 / 4.084 | query / build |

| Workload | Size | First engine process service (ms) | Second engine process service (ms) |
| --- | ---: | --- | --- |
| count | 1000 | 44.239 | 26.608 |
| relation | 1000 | 40.654 | 31.411 |

### memory

Values are M72 / M73.

| Workload | Size | Pairs | Scored steps/arm | Service (ms) | Fresh q total (ms) | Startup (ms) | Startup allocated (MiB) | Whole workload (ms) | Writer median/p99 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| count | 10000 | 1 | 9 | 588.459 / 358.914 | 384.468 / 425.991 | 123.628 / 78.744 | 149.25 / 82.76 | 2449.547 / 2215.735 | 0.151 / 221.110, 0.149 / 267.956 |
| relation | 10000 | 1 | 9 | 654.027 / 387.699 | 385.664 / 473.677 | 138.531 / 94.263 | 154.67 / 83.91 | 2550.046 / 2410.247 | 0.148 / 221.760, 0.153 / 286.864 |

| Workload | Size | Phase | Refresh/delivery median (ms) | P99 (ms) | Allocation (KiB) | Fresh q median (ms) | Observed modes |
| --- | ---: | --- | ---: | ---: | ---: | ---: | --- |
| count | 10000 | visible | 54.583 / 0.267 | 54.583 / 0.267 | 80779.4 / 285.3 | 56.667 / 59.226 | query / incremental |
| count | 10000 | hidden | 0.095 / 0.081 | 0.095 / 0.081 | 108.9 / 106.8 | 63.001 / 57.944 | same-revision / same-revision |
| count | 10000 | retract | 41.377 / 0.179 | 41.377 / 0.179 | 80751.8 / 243.2 | 54.755 / 75.278 | query / incremental |
| count | 10000 | restore-row | 37.185 / 0.205 | 37.185 / 0.205 | 80771.3 / 274.4 | 39.202 / 59.331 | query / incremental |
| count | 10000 | transfer-away | 37.840 / 0.182 | 37.840 / 0.182 | 80762.2 / 244.8 | 37.375 / 60.847 | query / incremental |
| count | 10000 | transfer-back | 38.866 / 0.188 | 38.866 / 0.188 | 80784.5 / 264.3 | 53.969 / 37.597 | query / incremental |
| count | 10000 | dense | 91.547 / 41.044 | 91.547 / 41.044 | 152718.6 / 84633.9 | 39.644 / 34.344 | query / build |
| count | 10000 | revoke | 0.228 / 0.164 | 0.228 / 0.164 | 211.7 / 235.7 | 0.076 / 0.074 | query / build |
| count | 10000 | restore-scope | 64.414 / 47.500 | 64.414 / 47.500 | 152741.9 / 84661.0 | 39.779 / 41.350 | query / build |
| relation | 10000 | visible | 79.827 / 0.489 | 79.827 / 0.489 | 86329.5 / 293.9 | 40.784 / 91.819 | query / incremental |
| relation | 10000 | hidden | 0.088 / 0.100 | 0.088 / 0.100 | 97.2 / 108.2 | 56.241 / 65.708 | same-revision / same-revision |
| relation | 10000 | retract | 55.687 / 0.195 | 55.687 / 0.195 | 86298.3 / 247.0 | 56.843 / 45.948 | query / incremental |
| relation | 10000 | restore-row | 39.250 / 0.254 | 39.250 / 0.254 | 86335.4 / 275.3 | 54.819 / 68.697 | query / incremental |
| relation | 10000 | transfer-away | 57.801 / 0.179 | 57.801 / 0.179 | 86307.0 / 243.3 | 39.850 / 67.023 | query / incremental |
| relation | 10000 | transfer-back | 54.937 / 0.222 | 54.937 / 0.222 | 86328.5 / 281.1 | 57.358 / 45.844 | query / incremental |
| relation | 10000 | dense | 79.180 / 47.991 | 79.180 / 47.991 | 158265.7 / 85822.8 | 40.680 / 45.641 | query / build |
| relation | 10000 | revoke | 0.163 / 0.161 | 0.163 / 0.161 | 199.2 / 238.9 | 0.047 / 0.068 | query / build |
| relation | 10000 | restore-scope | 64.197 / 50.079 | 64.197 / 50.079 | 158275.6 / 85822.1 | 39.042 / 42.929 | query / build |

| Workload | Size | First engine process service (ms) | Second engine process service (ms) |
| --- | ---: | --- | --- |
| count | 10000 | 588.459 | 358.914 |
| relation | 10000 | 654.027 | 387.699 |

All heap and physical numbers are MiB.

| Workload | Size | Loaded heap | Active heap | Active minus loaded | Final heap | Released heap | Peak physical |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| count | 10000 | 64.29 / 64.05 | 66.42 / 68.68 | 2.13 / 4.63 | 89.85 / 110.53 | 86.78 / 91.34 | 199.75 / 200.25 |
| relation | 10000 | 64.26 / 64.46 | 72.27 / 71.13 | 8.01 / 6.68 | 100.59 / 113.56 | 87.03 / 83.76 | 217.11 / 200.34 |

## Reproduction

The native driver is built with the same jank 0.1-alpha compiler,
`-O 3`, and DLMDB on Apple M4 Pro (14 cores, 24 GiB).
The cumulative patch is against the exact M72 commit. The following
builds from a clean source archive, with a previously built DLMDB
library in the normal target directory.

```sh
scratch=target/jank/m73/reproduce
tools=benchmarks/subscriptions/M73/tools
mkdir -p "$scratch/baseline-source" "$scratch/final-source"
git archive 960455b6813303e7afaf59c14492751a14d57c9d src | tar -xf - -C "$scratch/baseline-source"
git archive 960455b6813303e7afaf59c14492751a14d57c9d src | tar -xf - -C "$scratch/final-source"
gzip -dc benchmarks/subscriptions/M73/evidence/m73-source.patch.gz > "$scratch/m73.patch"
git apply --directory="$scratch/final-source" "$scratch/m73.patch"
extra="$PWD/benchmarks/subscriptions/M70/tools:$PWD/benchmarks/subscriptions/M72/tools:$PWD/$tools"
sh benchmarks/subscriptions/M69/tools/build.sh "$scratch/baseline-source/src" "$scratch/baseline-build" m73-bench "$extra"
sh benchmarks/subscriptions/M69/tools/build.sh "$scratch/final-source/src" "$scratch/final-build" m73-bench "$extra"
for suite in timing push memory; do
  rounds=2
  case "$suite" in push|memory) rounds=1 ;; esac
  python3 -B "$tools/score.py" "$scratch/baseline-build/m73-bench" "$scratch/final-build/m73-bench" "$scratch/$suite" --suite "$suite" --rounds "$rounds" --baseline-source "$scratch/baseline-source/src"
done
python3 -B "$tools/tables.py" "$scratch/timing/summary.json" "$scratch/push/summary.json" "$scratch/memory/summary.json"
```

## Evidence

- [Build record](evidence/build.json), [M72 source manifest](evidence/source-m72.sha256), [M73 source manifest](evidence/source-m73.sha256), [cumulative M73 patch](evidence/m73-source.patch.gz) and [tool hashes](evidence/tools.sha256).
- [Manual timing](evidence/timing.json.gz), [automatic delivery](evidence/push.json.gz), [memory](evidence/memory.json.gz), and [raw recordings](evidence/raw.tar.gz).

All 24 processes complete their independent checks. The archived
M73 checkpoint predates later refinements to the same feature.
