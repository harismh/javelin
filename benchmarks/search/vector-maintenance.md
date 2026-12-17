# Vector maintenance under sustained replica traffic

M15 compares against Javelin M14 (`c20a2d23`) using the
[local replica workload](vector-replication.md). A paced primary writer,
caller-driven vector repair, a bounded follower, and live and retained
ANN readers share the same process. The writer still offers the same
update sequence. The maintenance trigger is 24 pending IDs and the
exact edit cap is 64 IDs. No timed branch alters the ANN parameters,
durability, polling intervals, replica transfer bounds, or arrival
schedule.

## Baseline diagnosis

Opt-in diagnostic wrappers time graph construction, repair encoding,
writer entry through durable publication, and graph installation inside
that write. CPU time uses the maintenance thread clock. Every attempt
records its source edit count so graph costs can be normalized per
repaired ID. The wrappers are disabled in scored runs.

In the M14 1,024-vector diagnostic at 128 offered writes/s, the graph
phase took a median 379.69 ms wall and 205.43 ms on the maintenance
thread. The median repair covered 32 edits, at 6.52 CPU ms per edit.
Encoding took 9.00 ms and writer entry through durable publication
1.15 ms. The slowest graph took 559.10 ms wall and 318.76 ms thread CPU.
Of 930 refusals, 873 started during graph work and 57 during encoding.
None started during the measured writer phase.

A separate diagnostic lowered the trigger from 24 to 12 and left
everything else fixed. It refused 896 writes compared with 930, and
graph CPU remained comparable at 6.46 ms per edit. This single paired
control does not establish a repeatable trigger effect. The scored
comparison retains the trigger at 24, and publication and scheduling
semantics are unchanged.


## Traversal diagnostic

The pure jank heap and native workspace pilots held the 24-ID trigger
fixed. Each was one instrumented 20-second run at 128 writes/s. The
[phase measurements](results/vector-maintenance/repair-phases.csv)
and [raw profiles](results/vector-maintenance/profiles-raw.tar.gz)
include the baseline, separate trigger control, and both prototypes.

| Implementation | Edits per repair, median | Graph wall p50 (ms) | Graph thread CPU p50 (ms) | Thread CPU per edit p50 (ms) | Accepted by deadline | Live ANN calls | Pinned ANN calls |
| :-- | --: | --: | --: | --: | --: | --: | --: |
| M14 baseline | 32 | 379.69 | 205.43 | 6.52 | 1,630 | 2,461 | 2,862 |
| Pure jank heap | 32 | 358.45 | 202.71 | 6.28 | 1,782 | 2,646 | 3,037 |
| Native workspace pilot | 24 | 118.37 | 68.64 | 2.85 | 2,514 | 8,199 | 9,094 |

The native pilot moved the candidate heap, retained best heap and
visited IDs into private traversal-local storage. It retained the
distance and entity-ID ordering. The scored implementation also caps
initial allocation for large search limits. All three pilots verified
their replica state and scored 1.0 held-out recall@10.

The native pilot's final sample landed during a full rollover sync at
LSN 2,615. It showed 31 unapplied and 32 unserved LSNs. The preceding
four one-second samples had gaps of zero or one. Five bounded transfers
drained the received work in about 12 ms, after the rollover sync
completed. This pilot illustrates why the scored comparison reports
both ordinary and rollover syncs and includes the backlog timeline.


## Scored 1,024-vector traffic

Both binaries use jank AOT `-O 3` and the same stock DLMDB library on
a MacBook Pro (Mac16,8), 14-core Apple M4 Pro, 24 GiB, macOS 27.0.1
(26A434). For each cohort the run order is 64/s then 128/s. Each rate
runs M14→M15 then M15→M14, with 20 seconds of identical offered
traffic per arm. The stores are seeded and checkpointed before the
clock starts. Pinned answers are captured before timing. The reader
loops run without pacing.

| Offered writes/s | Engine | Accepted by deadline | Refused | Applied LSN gap at end | Served LSN gap at end | Latter-half applied growth (commits/s) |
| --: | :-- | --: | --: | --: | --: | --: |
| 64 | M14 | 1,246–1,280 | 0–34 | 0 | 0 | 0.00 |
| 64 | M15 | 1,280 | 0 | 1–2 | 1–2 | 0.10 |
| 128 | M14 | 1,703–1,917 | 643–857 | 1 | 1 | 0.00 to 0.10 |
| 128 | M15 | 2,521–2,560 | 0–39 | 0–2 | 0–3 | −0.10 to 0.20 |

M15 admitted every write at 64/s in both trials and 98.48% and 100% at
128/s. End gaps remained small. The 128/s M15 trials had three rollovers
each, and the final replica drain took 3.12–3.48 ms. Both arms verified
the complete graph and rows. Recall@10 was 1.0 on every accepted corpus.

The following latencies and counts per second are medians across trials.
Read throughput and latency both improved with both readers running.

| Offered writes/s | Engine | Live ANN/s | Pinned ANN/s | Live ANN p99 (ms) | Pinned ANN p99 (ms) | Repair p99 (ms) | Write-to-serve p99 (ms) |
| --: | :-- | --: | --: | --: | --: | --: | --: |
| 64 | M14 | 168.03 | 185.40 | 15.89 | 14.31 | 511.03 | 86.75 |
| 64 | M15 | 646.43 | 705.48 | 7.43 | 7.23 | 142.33 | 13.24 |
| 128 | M14 | 138.55 | 161.05 | 14.70 | 13.18 | 446.10 | 100.46 |
| 128 | M15 | 447.53 | 495.03 | 12.01 | 11.43 | 232.67 | 94.27 |

At 128 offered writes/s M15's median sampled process peak was 142.38 MiB
versus 124.61 MiB for M14. Median write response p99, including wait
from the scheduled arrival, rose from 8.83 to 11.01 ms. Each primary
and follower logged a median 6.90 MiB of WAL growth in M15 versus
4.77 MiB in M14, including drain. Across both trials, primary WAL was
2,846 bytes per accepted edit in M15 versus 2,763 in M14, including
graph repair. The arms handled different accepted work and reader
volumes. At 64/s the
respective median process peaks were 115.90 and 124.42 MiB, with 3.32
and 3.30 MiB of WAL growth. Accepted-write p99, full and patch-only sync
p99, footprint and ordered trial results are in the
[1,024-vector CSV](results/vector-maintenance/runs-1024.csv).
[Watermarks](results/vector-maintenance/watermarks-1024.csv) and the
[raw trial traces](results/vector-maintenance/traffic-original-seed.tar.gz)
retain the time series and response outcomes.

The diagnostic wrappers measure thread CPU and decompose stages. They
can perturb scheduling and are absent in these scores. For example, at
128/s the diagnostic admitted 1,630 M14 and 2,514 native-pilot writes
by the deadline, versus 1,703–1,917 for uninstrumented M14 and
2,521–2,560 for uninstrumented final M15.


## Larger initialization checks

The original 4,096-vector scored cohort completed all eight trials.
An additional short M15 check aborted during fixture seeding. Its
stack reaches jank `nth` while the driver destructures sorted map
entries in `mapv`. A separate older M14 attempt failed with a
`persistent_sorted_set` error during seeding in the prior study.
The traces do not establish a common cause.

The updated driver writes ascending integer-ID ranges of up to 32 rows,
looking up each vector in the seed map. It independently recomputes the
input at each ID and compares it to the starting row and graph value
before enabling traffic. Both engines passed three corrected 4,096
starts and one 4,097 start with a final one-row batch. Every corrected
short check also verified the final primary and replica state.
[Initialization traces](results/vector-maintenance/seed-diagnostics.tar.gz)
retain all six original follow-ups and eight corrected checks, including
the abort. The original
[4,096 trial results](results/vector-maintenance/runs-4096-original-seed.csv)
are archived separately from the corrected scoring.


## Scored 4,096-vector traffic after the setup change

The corrected cohort repeated both rates and both arm orders. All
eight arms checked their complete seed before the timer and verified
final rows, graph equality, and the pinned reader. Recall@10 was 1.0
in every trial. The
[checked trials](results/vector-maintenance/runs-4096.csv),
[watermarks](results/vector-maintenance/watermarks-4096.csv), and
[raw traces](results/vector-maintenance/traffic-4096-checked.tar.gz)
contain results for this repeat.

| Offered writes/s | Engine | Accepted by deadline | Accepted total | Refused | Applied LSN gap at end | Served LSN gap at end |
| --: | :-- | --: | --: | --: | --: | --: |
| 64 | M14 | 1,280 | 1,280 | 0 | 0–1 | 0–1 |
| 64 | M15 | 1,280 | 1,280 | 0 | 1 | 1 |
| 128 | M14 | 1,564–1,566 | 1,565–1,566 | 994–995 | 0 | 0–1 |
| 128 | M15 | 2,481–2,558 | 2,481–2,558 | 2–79 | 3–39 | 5–47 |

M15 met the 95% admission goal in both 128/s trials (96.91% and
99.92%). It served more reads at lower median p99 in both cohorts.

| Offered writes/s | Engine | Live ANN/s | Pinned ANN/s | Live ANN p99 (ms) | Pinned ANN p99 (ms) | Repair p99 (ms) | Rollover sync p99 (ms) |
| --: | :-- | --: | --: | --: | --: | --: | --: |
| 64 | M14 | 152.40 | 167.03 | 19.92 | 18.51 | 480.77 | 900.28 |
| 64 | M15 | 598.30 | 628.33 | 13.98 | 13.81 | 258.83 | 454.55 |
| 128 | M14 | 117.98 | 134.65 | 21.61 | 20.17 | 579.94 | 902.44 |
| 128 | M15 | 327.13 | 361.73 | 18.58 | 17.99 | 336.74 | 842.02 |

Full rollovers still interrupt replica catch-up. At 128/s M15 had two
and three rollovers, compared with one per M14 trial. Per-trial
write-to-serve p99 was 834 and 663 ms in M15 versus 770 and 823 ms in
M14. The M15 trace that ended 39 applied and 47 served LSNs behind
started its final full rollover at 19.107 s. That sync finished at
19.867 s, taking 759 ms. Earlier samples from 14 through 19 seconds
had gaps of zero to four. After final primary maintenance, five bounded
transfers took 12.42 ms and the replica caught up at 20.041 s. The
other M15 trial ended three applied
and five served LSNs behind and drained in 4.91 ms. Its latter-half
applied backlog grew by 0.20 commits/s versus 3.90 in the late-rollover
trial. The largest mid-run gaps, 65 and 71 applied LSNs, also coincided
with full rollovers. The gap data show rollover bursts and catch-up
within these windows.

At 128/s median write response p99 increased from 14.54 to 17.66 ms.
Sampled peak process footprint was 295.61 MiB for M14 and 338.79 MiB
for M15. WAL grew 5.24 and 8.95 MiB respectively in each store,
including the final drain. This was 3,510 and 3,723 primary WAL bytes
per accepted edit respectively. Median primary allocated disk was
11.29 and 15.78 MiB, with 10.51 and 14.61 MiB on the replica. At
equal admitted work (64/s), M15 used
4.34 MiB of WAL growth per store versus M14's 4.38 MiB, and sampled
process peaks were 278.45 versus 294.40 MiB. Space, lag and latency
summaries include the extra accepted updates and different reader
volumes at 128/s.

## Verification and reproduction

All 93 jank test files passed on the final engine, including 113 JOB
fixtures and 96 abrupt-exit recovery cases. Focused vector coverage
includes exact and approximate scoring, a reference frontier with ties
and sparse IDs, a 4,096-node heap-growth case, persisted repairs and
replica refresh. Benchmark parser tests cover incomplete traces, and
the runner rejects duplicate or unsafe output labels.

From the repository root with jank and the pinned DLMDB build:

```sh
work="$PWD/target/jank/m15/vector-study"
mkdir -p "$work/m14-src"
git archive c20a2d23 src | tar -xf - -C "$work/m14-src"
script/build-jank-benchmark vector-replica "$work/m14-src/src" "$work/m14"
script/build-jank-benchmark vector-replica "$PWD/src" "$work/m15"
for rows in 1024 4096; do
  python3 benchmarks/search/vector_replica.py \
    "$work/m14/vector-replica-bench" "$work/m15/vector-replica-bench" "$work/runs-$rows" \
    --labels m14 m15 --rows "$rows" --rates 64 128 --seconds 20 --trials 2
done
for trigger in 24 12; do
  fixture="$(mktemp -d "$work/profile-$trigger.XXXXXX")"
  "$work/m14/vector-replica-bench" "$fixture" 1024 128 20 "$trigger" profile \
    > "$work/profile-$trigger.log"
done
python3 benchmarks/search/vector_maintenance.py "$work/profile-24.log" "$work/profile-12.log"
```

The final driver verifies every starting row outside timing at both
sizes. The archived 1,024-vector scores predate that setup check. The
scored traffic schedule and reader policy are identical.
