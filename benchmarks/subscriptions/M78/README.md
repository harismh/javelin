# M78 · Paged local subscriptions

Against M77c, [M78d](../../../doc/adr/0091-paged-subscriptions.md)
introduces maintained queries on local paged row snapshots.
On the 1,024-row durable disk trace, the plain subscription startup
fell from 6.455 to 1.178 ms and refresh for a visible value edit
from 6.099 to 0.049 ms. Refresh allocated 48.1 KiB versus 18,507.3
KiB. Complete scored write/refresh service fell from 73.820 to
32.385 ms. The disk writer p99 increased from 18.205 to 24.857 ms.
The durable-memory-snapshot control was similar in two pairs
(24.470 to 25.874 ms complete service).

The M78 candidate also supports the live authorized counterpart on
both durable memory and disk snapshots, verifying exact private
reports and old immutable snapshots. Service was 30.980 and
34.870 ms respectively. The disk visible value refresh was
0.124 ms. M77's authorized paged mode was unavailable, so this
arm reports candidate memory/disk comparisons with independently
checked fresh queries.

The [driver](tools/m78_bench.jank) uses the same independent
alternating-scope fixture and nine-edit M73 trace. Both storage
modes use fresh durable DLMDB paths with explicit `:snapshot-storage`
settings and retain the original snapshot. The disk arm evicts
rows from that snapshot before subscribing. The old ordinary
snapshot is queried again after all writes and closure, separately
from current-snapshot fresh-query and report checks. The plain
arms compare both frozen engines, and the candidate-only filtered
arms validate permission, hidden edits, transfers, revocation and
restoration. Every process executes a verified warmup and one
scored cycle. Each storage/scope/engine arm has two fresh runs,
alternating the paired engine order. All 12 processes checked 216
receipts and answer transitions. Each process needs writable
local temporary storage for its DLMDB files.

Clock definitions are those of [M73](../M73/README.md). The file
sizes are aggregate apparent database-file sizes after close.
There is no separate physical-footprint sampler in this study.

| Storage / scope | Engine | Processes | Service (ms) | Startup (ms) | Startup allocated (MiB) | Fresh q total (ms) | Whole checked trace (ms) | Writer median/p99 (ms) | File size (MiB) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| memory-plain | m77 | 2 | 24.470 | 1.413 | 3.01 | 45.734 | 259.077 | 0.280 / 19.901 | 0.93 |
| memory-plain | m78 | 2 | 25.874 | 1.510 | 3.00 | 46.831 | 262.671 | 0.277 / 19.964 | 0.93 |
| disk-plain | m77 | 2 | 73.820 | 6.455 | 17.39 | 47.148 | 365.567 | 0.368 / 18.205 | 0.93 |
| disk-plain | m78 | 2 | 32.385 | 1.178 | 3.00 | 45.772 | 273.682 | 0.341 / 24.857 | 0.93 |
| memory-filtered | m78 | 2 | 30.980 | 2.190 | 8.11 | 21.253 | 194.755 | 0.266 / 15.576 | 0.93 |
| disk-filtered | m78 | 2 | 34.870 | 2.140 | 8.10 | 20.173 | 201.675 | 0.292 / 20.434 | 0.93 |

| Storage / scope | Engine | Phase | Refresh (ms) | Allocation (KiB) | Fresh q (ms) | Mode |
| --- | --- | --- | ---: | ---: | ---: | --- |
| memory-plain | m77 | visible | 0.051 | 62.1 | 4.787 | incremental |
| memory-plain | m77 | hidden | 0.055 | 54.5 | 6.190 | incremental |
| memory-plain | m77 | retract | 0.052 | 47.0 | 5.154 | incremental |
| memory-plain | m77 | restore-row | 0.046 | 48.9 | 4.005 | incremental |
| memory-plain | m77 | transfer-away | 0.044 | 34.0 | 4.891 | incremental |
| memory-plain | m77 | transfer-back | 0.038 | 29.0 | 5.155 | incremental |
| memory-plain | m77 | dense | 2.997 | 5872.7 | 5.187 | build |
| memory-plain | m77 | revoke | 0.044 | 34.2 | 5.339 | incremental |
| memory-plain | m77 | restore-scope | 0.037 | 34.0 | 5.027 | incremental |
| memory-plain | m78 | visible | 0.051 | 52.7 | 4.058 | incremental |
| memory-plain | m78 | hidden | 0.052 | 55.0 | 5.774 | incremental |
| memory-plain | m78 | retract | 0.051 | 44.4 | 6.035 | incremental |
| memory-plain | m78 | restore-row | 0.051 | 51.6 | 4.069 | incremental |
| memory-plain | m78 | transfer-away | 0.037 | 32.4 | 4.904 | incremental |
| memory-plain | m78 | transfer-back | 0.036 | 27.0 | 5.855 | incremental |
| memory-plain | m78 | dense | 4.261 | 5888.2 | 4.511 | build |
| memory-plain | m78 | revoke | 0.056 | 31.6 | 5.497 | incremental |
| memory-plain | m78 | restore-scope | 0.045 | 32.1 | 6.128 | incremental |
| disk-plain | m77 | visible | 6.099 | 18507.3 | 3.875 | query |
| disk-plain | m77 | hidden | 6.187 | 18504.7 | 5.753 | query |
| disk-plain | m77 | retract | 5.255 | 18487.2 | 5.092 | query |
| disk-plain | m77 | restore-row | 5.998 | 18510.6 | 4.763 | query |
| disk-plain | m77 | transfer-away | 6.424 | 18497.9 | 5.221 | query |
| disk-plain | m77 | transfer-back | 4.983 | 18505.7 | 5.929 | query |
| disk-plain | m77 | dense | 6.907 | 18847.1 | 6.500 | query |
| disk-plain | m77 | revoke | 6.753 | 18505.9 | 3.933 | query |
| disk-plain | m77 | restore-scope | 4.152 | 18502.6 | 6.082 | query |
| disk-plain | m78 | visible | 0.049 | 48.1 | 6.380 | incremental |
| disk-plain | m78 | hidden | 0.059 | 50.4 | 4.013 | incremental |
| disk-plain | m78 | retract | 0.076 | 48.0 | 3.933 | incremental |
| disk-plain | m78 | restore-row | 0.046 | 41.5 | 6.266 | incremental |
| disk-plain | m78 | transfer-away | 0.039 | 30.3 | 6.146 | incremental |
| disk-plain | m78 | transfer-back | 0.042 | 29.6 | 4.133 | incremental |
| disk-plain | m78 | dense | 4.511 | 5873.4 | 4.388 | build |
| disk-plain | m78 | revoke | 0.036 | 31.2 | 3.952 | incremental |
| disk-plain | m78 | restore-scope | 0.035 | 30.7 | 6.559 | incremental |
| memory-filtered | m78 | visible | 0.121 | 192.3 | 2.798 | incremental |
| memory-filtered | m78 | hidden | 0.076 | 100.2 | 2.899 | same-revision |
| memory-filtered | m78 | retract | 0.126 | 164.2 | 3.015 | incremental |
| memory-filtered | m78 | restore-row | 0.101 | 179.2 | 2.848 | incremental |
| memory-filtered | m78 | transfer-away | 0.117 | 161.7 | 2.828 | incremental |
| memory-filtered | m78 | transfer-back | 0.098 | 171.1 | 2.789 | incremental |
| memory-filtered | m78 | dense | 10.299 | 31492.6 | 2.025 | build |
| memory-filtered | m78 | revoke | 0.162 | 230.9 | 0.069 | build |
| memory-filtered | m78 | restore-scope | 2.212 | 8244.1 | 1.982 | build |
| disk-filtered | m78 | visible | 0.124 | 188.8 | 1.862 | incremental |
| disk-filtered | m78 | hidden | 0.059 | 98.2 | 4.207 | same-revision |
| disk-filtered | m78 | retract | 0.112 | 166.0 | 1.871 | incremental |
| disk-filtered | m78 | restore-row | 0.090 | 176.6 | 4.290 | incremental |
| disk-filtered | m78 | transfer-away | 0.115 | 167.4 | 2.049 | incremental |
| disk-filtered | m78 | transfer-back | 0.092 | 174.2 | 1.813 | incremental |
| disk-filtered | m78 | dense | 9.739 | 31495.6 | 2.079 | build |
| disk-filtered | m78 | revoke | 0.136 | 240.1 | 0.055 | build |
| disk-filtered | m78 | restore-scope | 2.118 | 8246.9 | 1.948 | build |

## Reproduction and evidence

Apply the M77 and M78 cumulative patches to archives of
`960455b6813303e7afaf59c14492751a14d57c9d` as in
[M73](../M73/README.md#reproduction). With DLMDB built, build and
run the companions in fresh writable local directories.

```sh
scratch=target/jank/m78/reproduce
tools=benchmarks/subscriptions/M78/tools
sh benchmarks/subscriptions/M75/tools/build-wave.sh 78 "$scratch/baseline-source/src" "$scratch/baseline-build"
sh benchmarks/subscriptions/M75/tools/build-wave.sh 78 "$scratch/final-source/src" "$scratch/final-build"
python3 -B "$tools/score.py" "$scratch/baseline-build/m78-bench" "$scratch/final-build/m78-bench" "$scratch/paged" --rounds 2 --size 1024
```

- [Build and source identities](evidence/build.json), [M78 cumulative patch](evidence/m78-source.patch.gz), [tool hashes](evidence/tools.sha256).
- [Durable memory/disk service and correctness](evidence/paged.json.gz), [raw recordings](evidence/raw.tar.gz).
