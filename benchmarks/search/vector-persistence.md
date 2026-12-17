# Incremental vector graph persistence

This comparison measures publication on Javelin M11 (`2dd15385`) and M12.
Both arms seed and save a graph of 1,024 eight-dimensional vectors. The
fixed-edit arm commits 16 individual vector replacements, then repairs the
graph, for each cycle. There is no separate timed warm-up. The two trial orders
are M11–M12 and M12–M11. Each run uses a fresh store and reopens it at the
end. Restart verification compares reopened ANN top-10 membership with
pre-close membership for 16 held-out query points.

The `graph_bytes` metric counts the encoded graph or graph patch, excluding
the link and transaction framing. The WAL counters capture actual file growth
separately for the edit transactions and publication, including metadata and
marker writes. Preparation includes graph repair and encoding. Publication
includes writer admission, native writes, journal sync, durable commit and
return. Reopen includes loading rows and the persisted graph. Peak process
physical footprint is sampled throughout the run, including seeding and
verification. Final allocated disk bytes are measured separately.

## Fixed edit schedule

Two trials per arm on a MacBook Pro (Mac16,8), with a 14-core Apple M4 Pro,
24 GiB, and macOS 27.0.1 (26A434). Both executables used jank AOT with
`-O 3` and the same pinned DLMDB library. The table gives medians across trials.
The WAL columns exclude initial seeding and save. All runs verified ANN
results after reopen. [Repair traces](results/vector-persistence/repairs.csv)
and [reopen samples](results/vector-persistence/reopen.csv) contain all trials.

| Repair cycles | Engine | Encoded graph total (MiB) | Edit WAL (MiB) | Publication WAL (MiB) | Combined WAL (MiB) | Final allocated disk (MiB) | Peak process (MiB) | Reopen (ms) |
| --: | :-- | --: | --: | --: | --: | --: | --: | --: |
| 32 | M11 | 3.469 | 0.360 | 3.493 | 3.853 | 6.059 | 68.055 | 16.76 |
| 32 | M12 | 0.835 | 0.424 | 0.865 | 1.289 | 4.086 | 67.586 | 60.18 |
| 40 | M11 | 4.357 | 0.450 | 4.386 | 4.837 | 7.059 | 68.086 | 17.96 |
| 40 | M12 | 1.146 | 0.529 | 1.187 | 1.716 | 4.086 | 67.766 | 28.52 |

At 40 cycles, M12 cut combined WAL growth by 65% and final allocated disk
by 42%. The extra generation metadata increased edit WAL by 18%.
Both 40-cycle M12 trials published a full base at cycle 33, then reopened
with seven patches. At 32 cycles, reopen replayed all 32 patches and took
3.6× as long as M11. Reopen after rollover took 1.6× as long. The 32-record
cap limits replay and retirement work. The separate 16 MiB payload cap
limits durable chain size and each patch must be smaller than its root
generation. A full save reclaims the old records in the same transaction.

Across the 40-cycle runs, median per-call prepare time increased from 63.05
to 81.53 ms. Median time after preparation was 0.71 ms on M11 and 0.72
ms on M12. The preparation gap appears in both trial orders (16.7–19.9 ms
per matched trial across the two schedules). The rollover publication
itself took 1.44–1.46 ms.

A separate timing split used 12 cycles per run and two trials with the
same engine order and edit width. Median encoding time fell from 4.05 to
0.59 ms. The time from rebuild entry to encoding rose from 49.78 to
59.67 ms, including graph maintenance and its bookkeeping. These
medians are computed per stage across 24 repairs per arm. The pattern
held in both trial orders. The timing split cannot isolate individual
maintenance operations. See the [stage timings](results/vector-persistence/repair-stages.csv).

## Sustained ANN and writes

A separate comparison ran two ten-second trials per engine and offered
rate, ascending within each pass. The first pass ran M12 then M11. The
second used the reverse engine order. Each fresh process seeded and saved
1,024 eight-dimensional vectors, then began traffic without a separate
query warm-up. Both used the same durability, exact-delta cap (64 IDs),
maintenance trigger (24 IDs), fixed-rate write trace, and one reader
cycling through 16 held-out ANN points. The write trace revisits IDs,
so its offered rate does not always reflect the rate of new pending IDs.

Counts are ranges and latency is the median of the trial p99s. By-deadline
and total accepted counts coincided in every tabulated run. Two M12 runs
had one request complete after the deadline (including refusals). See the
[current trial results](results/vector-persistence/traffic.csv) and
[raw request traces](results/vector-persistence/traffic-raw.tar.gz).
The original Datalevin control is from the
[previous study](results/sustained-vector/runs.csv), which used the same
workload and host. The Datalevin results are historical.

| Offered/s | Engine | Accepted by deadline | Refused | ANN p99 (ms) |
| --: | :-- | --: | --: | --: |
| 64 | M11 | 640 | 0 | 5.04 |
| 64 | M12 | 640 | 0 | 7.72 |
| 64 | Datalevin (prior) | 640 | 0 | 0.28 |
| 128 | M11 | 1,083–1,095 | 185–197 | 6.58 |
| 128 | M12 | 869–879 | 401–411 | 9.06 |
| 128 | Datalevin (prior) | 1,280 | 0 | 0.27 |
| 512 | M11 | 1,115–1,127 | 3,993–4,005 | 6.11 |
| 512 | M12 | 775–801 | 4,319–4,345 | 10.03 |
| 512 | Datalevin (prior) | 5,120 | 0 | 0.32 |
| 2,048 | M11 | 1,305–1,307 | 19,173–19,175 | 7.59 |
| 2,048 | M12 | 1,305–1,308 | 19,172–19,175 | 11.80 |
| 2,048 | Datalevin (prior) | 20,480 | 0 | 0.40 |

Both Javelin arms sustained 64 offered writes/s with no misses and shed
load at 128/s. M12 accepted about 79/s at 512 offered/s, versus about
112/s for M11, and ANN p99 rose. At 2,048/s both accepted about 131/s
while refusing most offered work. These are ten-second observations
for this update distribution. They do not establish a production
saturation rate.

The following medians at 512/s include the peak sampled process physical
footprint over seeding, traffic and verification. Pending IDs is the
peak committed overlay count, separate from requests pending at the deadline.

| Engine | ANN reads/s | Write p99 (ms) | Response p99 (ms) | Pending IDs | Maintenance p99 (ms) | Final drain (ms) | Allocated disk (MiB) | Peak process (MiB) |
| :-- | --: | --: | --: | --: | --: | --: | --: | --: |
| M11 | 252.45 | 2.49 | 2.99 | 64 | 408.33 | 99.00 | 6.56 | 69.20 |
| M12 | 163.60 | 4.78 | 5.22 | 64 | 672.09 | 213.86 | 5.09 | 67.74 |
| Datalevin (prior) | 11,784.15 | 1.30 | 2.40 | — | — | — | 4.96 | 956.71 |

Write p99 covers accepted calls. Response p99 also includes the delay
from scheduled arrival to call start. Final drain times the explicit
maintenance call after any in-flight build joined. M11 and M12 reached
zero pending IDs in all runs, and each scored 1.0000 recall@10 before
and after final drain. The recall checkpoints are quiescent. Original
Datalevin scored 0.9875–1.0000 in the prior trials. Each arm uses its own
accepted corpus as the ground truth, so the scores do not imply the arms
accepted the same rows.

## Tracking diagnostic

A scratch variant used a transient set for touched IDs, recorded selected
neighbors as a batch, and skipped rewriting reverse adjacency when the
edge already existed. It matched the current implementation's encoded
patch and full-graph lengths and CRCs across 20 chained repairs.
On the same 12-cycle paired workload, the pre-encoding median moved from
61.52 to 60.91 ms. The two trial margins were 0.74 ms and 0.16 ms.
The variant stayed outside production and was not used in the sustained
trials. See the [diagnostic samples](results/vector-persistence/tracking-diagnostic.csv).

## Validation

The full jank suite passed, including 113 JOB fixtures and 94 abrupt-exit
cases. The incremental publication tests cover a stale candidate after a
concurrent save, old reader snapshots, same-revision replica replay,
rollover and reclamation, and fallback when a middle patch is missing.
The recovery driver exits after the incremental publication's durable
journal flush and after native commit. Both fresh opens recover the
expected patched graph and its edited vector. Replica transfers with a
graph publication use the existing full snapshot refresh path, which
loads the saved graph and repairs for the new revision. A damaged chain
falls back to building a derived graph from committed rows.

## Reproduce

From the repository root with jank and the pinned DLMDB build:

```sh
work="$PWD/target/jank/m12/vector-study"
mkdir -p "$work/m11-src"
git archive 2dd15385 src | tar -xf - -C "$work/m11-src"
for mode in vector-patch sustained-vector; do
  script/build-jank-benchmark "$mode" "$work/m11-src/src" "$work/m11"
  script/build-jank-benchmark "$mode" "$PWD/src" "$work/m12"
done
python3 benchmarks/search/vector_patch.py \
  "$work/m11/vector-patch-bench" "$work/m12/vector-patch-bench" "$work/repairs" \
  --rows 1024 --cycles 32 40 --width 16 --trials 2
python3 benchmarks/search/vector_patch.py \
  "$work/m11/vector-patch-bench" "$work/m12/vector-patch-bench" "$work/stages" \
  --rows 1024 --cycles 12 --width 16 --trials 2
python3 benchmarks/search/sustained_vector.py \
  "$work/m11/sustained-vector-bench" "$work/m11/sustained-vector-bench" \
  "$work/m11-src" "$work/traffic" --m12 "$work/m12/sustained-vector-bench" \
  --modes m11 m12 --rows 1024 --rates 64 128 512 2048 --seconds 10 --trials 2
```

Original Datalevin is the historical comparison arm in the
[M11 measurements](sustained-vector.md). It has no Javelin graph publication
or journal metric. The mixed driver and its 16 held-out query points are
shared with that report.
