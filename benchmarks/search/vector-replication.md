# Incremental vector repair on local replicas

M14 compares against M13 (`7f3e99c2`) with the same paced writer,
caller-driven graph repair, and bounded local journal replay. The timing
host is a MacBook Pro (Mac16,8) with a 14-core Apple M4 Pro, 24 GiB, and
macOS 27.0.1 (26A434). Both binaries use jank AOT `-O 3` and the same
stock DLMDB library.

Each arm seeds and saves a graph of 1,024 eight-dimensional vectors,
checkpoints the primary, and creates a replica from that checkpoint.
The timed writer replaces vectors in rotating entity-ID order on an
absolute arrival schedule, independent of replica progress. The builder
starts repairs at 24 pending IDs and admission caps the exact delta at
64. A dedicated follower task transfers up to eight commits or 2 MiB at
a time. Two concurrent reader tasks run ANN lookups against the live
follower and a retained immutable checkpoint-era follower snapshot.
The pinned task checks exact top-10 membership for each query against its
starting answers. The live task checks returned cardinality. After drain,
the driver compares every final row, the entire graph and pending index
state, and held-out ANN membership against the primary. Final recall@10
uses brute force over each arm's accepted corpus.

The trace samples primary acknowledged, replica applied and replica
served LSNs every second. Backlog is acknowledged minus applied LSN.
The reported latter-half growth is the endpoint change divided by
observed time. Sampling the replica first and the primary second can
slightly overstate simultaneous backlog. Write propagation lag joins
acknowledged row positions to the first completed sync that serves those
positions. A new graph advances LSN even when the Datalog revision stays
fixed. Final read and repair drain are reported separately from the
traffic window.

Refresh classification uses actual copied WAL intervals and the primary
journal's physical generation records. A batch containing a rollover or
other full generation is separate from a batch containing only ordinary
rows and patch repairs. Both live and drain batches count toward refresh
totals. Disk counts allocated file blocks in the primary and replica
directories. Sampled peak process physical footprint covers all tasks,
including seeding and verification. The benchmark uses an immutable
owned snapshot for the pinned reader.

Original Datalevin has no comparable local Javelin journal or follower
graph-apply path. The [single-store M13 study](vector-replay.md) remains
the reference for graph repair preparation and recall without replica
traffic.

## Admission and backlog

Two 20-second trials per rate used M13→M14 and then M14→M13.
The scored run order was 128/s, 512/s, 64/s, then 32/s. The larger
seed diagnostic ran between 64/s and 32/s. The counts and
growth rates below show the range across the two trials.
[Per-trial results](results/vector-replication/runs.csv) and
[one-second watermarks](results/vector-replication/watermarks.csv) include
all measured arms. [Raw traces](results/vector-replication/traffic-raw.tar.gz)
retain the write, repair, query, transfer and classification records.

| Offered/s | Engine | Accepted at deadline | Accepted total | Refused | Applied backlog at end | Served backlog at end | Growth in latter half (commits/s) |
| --: | :-- | --: | --: | --: | --: | --: | --: |
| 32 | M13 | 640 | 640 | 0 | 1 to 8 | 1 to 9 | -0.10 to 0.70 |
| 32 | M14 | 640 | 640 | 0 | 0 | 0 | 0.00 |
| 64 | M13 | 1,221 to 1,230 | 1,221 to 1,230 | 50 to 59 | 105 to 133 | 113 to 133 | 4.40 to 4.60 |
| 64 | M14 | 1,184 to 1,280 | 1,184 to 1,280 | 0 to 96 | 0 to 1 | 0 to 1 | -0.10 to 0.10 |
| 128 | M13 | 1,376 to 1,575 | 1,376 to 1,575 | 985 to 1,184 | 172 to 180 | 180 to 188 | 2.90 to 8.50 |
| 128 | M14 | 1,716 to 1,768 | 1,716 to 1,768 | 792 to 844 | 0 | 0 | 0.00 |
| 512 | M13 | 1,202 to 1,328 | 1,203 to 1,328 | 8,912 to 9,037 | 202 to 219 | 210 to 227 | 8.90 to 11.30 |
| 512 | M14 | 1,611 to 1,684 | 1,611 to 1,684 | 8,556 to 8,629 | 0 to 24 | 0 to 24 | 0.00 to 0.60 |

At 32/s both engines admitted every write in both trials. M14's applied
and served backlog ended at zero with flat latter-half growth. At 64/s
one M14 trial admitted every write and the other refused 96. At 128/s
M14 kept up with the admitted 85.8–88.4 writes/s, while refusing
792–844 of 2,560 offered writes. At 512/s both arms shed most offered
work, and one M14 trial ended 24 commits behind. These windows bracket
the tested workload. They do not establish a production saturation point.

## Patch refresh and latency

| Offered/s | Engine | Physical patches | Patch-only incremental | Patch-only full | Rollover full |
| --: | :-- | --: | --: | --: | --: |
| 32 | M13 | 27 | 0 | 27 | 0 |
| 32 | M14 | 27 | 27 | 0 | 0 |
| 64 | M13 | 44 to 47 | 0 | 43 to 47 | 1 |
| 64 | M14 | 42 to 53 | 41 to 52 | 0 | 1 |
| 128 | M13 | 42 to 49 | 0 | 41 to 48 | 1 |
| 128 | M14 | 53 to 54 | 52 to 53 | 0 | 1 |
| 512 | M13 | 37 to 40 | 0 | 36 to 39 | 1 |
| 512 | M14 | 49 to 51 | 48 to 50 | 0 | 1 |

All 350 M14 patch-only batches refreshed incrementally, covering all 356
physical patch commits. Six of those batches carried two patches. Six
separate rollover batches took the full fallback. Neither
arm recorded an unclassified full-generation or row-only full refresh
in these scored trials. The verification used actual journal positions
and compared the resulting graph and rows independently.

Latency figures are in milliseconds. Write-to-serve p99 shows trials 1
and 2 in that order; the other columns give medians of trial measurements.
The write-to-serve column starts at writer acknowledgement. Write
response includes wait from scheduled arrival. Replica final drain
starts after primary maintenance finishes.

| Offered/s | Engine | Write→serve p99 (trials 1 / 2) | Patch-only sync p99 | Live ANN p99 | Pinned ANN p99 | Write response p99 | Replica final drain |
| --: | :-- | --: | --: | --: | --: | --: | --: |
| 32 | M13 | 289.82 / 268.22 | 313.34 | 10.11 | 9.38 | 7.22 | 56.15 |
| 32 | M14 | 15.64 / 11.21 | 17.71 | 11.68 | 10.70 | 7.13 | 5.17 |
| 64 | M13 | 2,987.72 / 2,819.56 | 802.28 | 18.07 | 16.24 | 10.60 | 251.64 |
| 64 | M14 | 28.04 / 218.89 | 51.96 | 16.45 | 14.83 | 9.73 | 3.43 |
| 128 | M13 | 3,227.77 / 3,175.19 | 755.13 | 19.05 | 16.99 | 10.02 | 288.36 |
| 128 | M14 | 108.05 / 268.90 | 72.64 | 15.44 | 14.14 | 9.86 | 4.03 |
| 512 | M13 | 4,907.92 / 4,658.77 | 959.97 | 22.97 | 19.85 | 34.25 | 252.37 |
| 512 | M14 | 236.68 / 296.90 | 66.33 | 18.01 | 15.91 | 21.29 | 9.14 |

At 128/s M14 reduced acknowledged-write-to-serve p99 from 3.20 s to
188 ms. Primary maintenance p99 was 738.35 ms for M13 and 516.00 ms for
M14 with the readers and follower active. The benchmark does not time
primary maintenance in isolation. Both arms preserved their held-out
ANN quality. Every M14 run scored 1.0 recall@10. M13 scored
0.99375–1.0, using its own accepted corpus as ground truth.

## WAL and footprint

These medians are in MiB. WAL growth starts after the checkpoint used
to seed the replica and includes the final drain. The runs at 32/s
admitted identical writes. Primary WAL growth, including repairs,
was 2,599 bytes per accepted edit for M13 and 2,603 for M14.
At higher rates the arms accepted different amounts of work.

| Offered/s | Engine | Primary WAL growth | Replica WAL growth | Primary allocated disk | Replica allocated disk | Process peak |
| --: | :-- | --: | --: | --: | --: | --: |
| 32 | M13 | 1.59 | 1.59 | 4.04 | 4.07 | 115.59 |
| 32 | M14 | 1.59 | 1.59 | 4.04 | 4.07 | 106.89 |
| 64 | M13 | 3.20 | 3.20 | 7.07 | 7.11 | 124.70 |
| 64 | M14 | 3.21 | 3.21 | 7.05 | 7.13 | 124.35 |
| 128 | M13 | 3.85 | 3.85 | 7.56 | 7.57 | 133.34 |
| 128 | M14 | 4.58 | 4.58 | 8.07 | 8.09 | 124.92 |
| 512 | M13 | 3.44 | 3.44 | 7.11 | 7.09 | 143.32 |
| 512 | M14 | 4.50 | 4.50 | 8.04 | 8.05 | 126.03 |

A 4,096-vector pilot failed during M13 primary seeding with a jank
`persistent_sorted_set is not indexable` error before replica traffic.
It was excluded and all scored trials use 1,024 vectors. One subsequent
short run per version with the same 4,096-vector seed schedule completed
and verified. The failure did not recur in those checks. The
[diagnostic logs](results/vector-replication/large-seed-diagnostic.tar.gz)
contain the failed attempt and both unscored follow-ups.

## Validation

All 93 jank test files passed, along with 113 JOB fixtures and 96
abrupt-exit recovery cases. The new crash cases stop after the replica
journal is durable and after its native replay batch commits, before
publishing the in-process root. Reopening and repeated sync converge to
the same patched graph and rows. Focused tests cover mixed row and patch
commits, same-revision graph updates, missing or corrupt patch data, and
old reader snapshots.

## Reproduce

From the repository root with jank and the pinned DLMDB build:

```sh
work="$PWD/target/jank/m14/vector-study"
mkdir -p "$work/m13-src"
git archive 7f3e99c2 src | tar -xf - -C "$work/m13-src"
script/build-jank-benchmark vector-replica "$work/m13-src/src" "$work/m13"
script/build-jank-benchmark vector-replica "$PWD/src" "$work/m14"
python3 benchmarks/search/vector_replica.py \
  "$work/m13/vector-replica-bench" "$work/m14/vector-replica-bench" "$work/runs" \
  --rows 1024 --rates 128 512 --seconds 20 --trials 2
for rate in 64 32; do
  python3 benchmarks/search/vector_replica.py \
    "$work/m13/vector-replica-bench" "$work/m14/vector-replica-bench" "$work/runs-$rate" \
    --rows 1024 --rates "$rate" --seconds 20 --trials 2
done
```
