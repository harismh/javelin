# Faster vector graph repair and reopen

This study compares Javelin M13 with the incremental persistence baseline
M12 (`a42f119d`) and the full-generation persistence baseline M11
(`2dd15385`). The fixed-repair and mixed-traffic workloads are the same as
the [M12 study](vector-persistence.md). Original Datalevin is a historical
control from the [M11 study](sustained-vector.md).

Native binaries use jank AOT `-O 3` and the same stock DLMDB library. The
machine is a MacBook Pro (Mac16,8) with a 14-core Apple M4 Pro, 24 GiB and
macOS 27.0.1 (26A434). Each process seeds 1,024 eight-dimensional vectors
and saves the initial graph. There is no separate timed warm-up. Each
fixed-repair cycle commits 16 individual replacements followed by one
graph repair. Reopen includes row loading, validation and reconstruction of
the graph, and is checked against the pre-close ANN top-10 membership for
16 held-out query points. Mixed trials have one ANN reader and scheduled
writes for ten seconds. Recall samples are taken before and after the
explicit final drain with writes stopped and any in-flight repair joined.

## Fixed repairs and verified reopen

Two trials per configuration used reversed pair order. Reopen latency,
disk allocation and sampled peak process physical footprint are medians
across trials. Repair phase medians pool calls across both trials.
Preparation includes graph repair and encoding. Publication covers writer
admission, journal sync, native commit and return. WAL includes every
ordinary edit and repair after the initial save. See the
[per-repair measurements](results/vector-replay/repairs.csv),
[reopen trials](results/vector-replay/reopen.csv), and
[matched M11 reference](results/vector-replay/m11-repairs.csv) with its
[open timings](results/vector-replay/m11-reopen.csv).

| Cycles | Engine | Depth at open | Preparation (ms) | Encoding (ms) | Publication (ms) | Edit + repair WAL (MiB) | Open (ms) | Disk (MiB) | Peak process (MiB) |
| --: | :-- | --: | --: | --: | --: | --: | --: | --: | --: |
| 32 | M12 | 32 | 77.64 | 0.60 | 0.71 | 1.289 | 61.38 | 4.09 | 67.62 |
| 32 | M13 | 32 | 26.73 | 0.56 | 0.43 | 1.289 | 41.25 | 4.09 | 67.71 |
| 40 | M12 | 7 | 85.57 | 0.59 | 0.63 | 1.716 | 28.45 | 4.09 | 67.74 |
| 40 | M13 | 7 | 28.21 | 0.56 | 0.40 | 1.716 | 20.50 | 4.08 | 68.05 |

M13 cut reopen time by 33% at depth 32 and by 28% at depth 7 after rollover.
Median preparation fell about 3× in both schedules, with nearly unchanged
encoding time. M12 and M13 emitted identical graph payload lengths at
every corresponding repair and rolled over at repair 33. The sampled
peak process footprint includes seeding, repairs, open and verification.

In the paired M11 reference, M13 took 39.37 ms to reopen a depth-32
chain and M11 took 17.84 ms to reopen a full base. Median preparation was
25.17 ms for M13 and 58.49 ms for M11. Edit and repair WAL was 1.290 MiB
for M13 and 3.853 MiB for M11. The full-base path still has the
shortest open latency.

## Replay attribution

Separate [replay pilots](results/vector-replay/replay-pilots.csv) found
that transient replay took depth-32 open from 60.1 to 43.3 ms, and the
subsequent span variant took it from 45.6 to 39.3 ms in another pair.
The first span implementation [regressed at depth 7](results/vector-replay/shallow-control.csv).
A [bounded presence lookup](results/vector-replay/shallow-lookup.csv)
did not close that gap and stayed outside production.

The final implementation uses one edge scanner for both collection modes.
At up to eight patches, it collects adjacency as it validates the links
after seeing all nodes in the current patch. With longer chains, it
validates links in revision order and collects only the last adjacency
for each touched node. Eight is a performance heuristic. Both modes
perform the same checks and fully materialize the final graph before
open returns. On a [paired diagnostic](results/vector-replay/eager-diagnostic.csv),
collecting during validation cut depth-1 reopen from 18.32 to 14.62 ms and
depth-7 reopen from 31.78 to 20.46 ms, with depth 32 at 40.18 and 39.87 ms.
These measurements selected the strategy. The fixed results above use
separate scored runs of the promoted implementation.

## Mixed ANN reads and updates

Each offered rate ran twice, with M13 then M12 on the first pass and M12
then M13 on the second. Both passes ran rates in ascending order. The
live M13 binary preceded the final replay-only refinement. The repair
and query code is identical, and the traffic driver starts a new store
and never reopens it. Counts
are ranges and ANN p99 is the median of the two trial p99s.
[Matched trial results](results/vector-replay/traffic.csv) include counts
and timing for every arm.

| Offered/s | Engine | Accepted by deadline | Accepted total | Refused | ANN p99 (ms) |
| --: | :-- | --: | --: | --: | --: |
| 64 | M12 | 637–640 | 637–640 | 0–3 | 9.67 |
| 64 | M13 | 640 | 640 | 0 | 6.76 |
| 128 | M12 | 800–841 | 800–841 | 439–480 | 9.74 |
| 128 | M13 | 1,280 | 1,280 | 0 | 7.37 |
| 512 | M12 | 763–792 | 764–792 | 4,328–4,356 | 10.70 |
| 512 | M13 | 1,960–2,048 | 1,960–2,051 | 3,069–3,160 | 10.15 |
| 2,048 | M12 | 1,305–1,307 | 1,305–1,307 | 19,173–19,175 | 12.95 |
| 2,048 | M13 | 1,652–1,664 | 1,652–1,664 | 18,816–18,828 | 11.25 |

M13 accepted every offered write through 128/s. At 512/s it accepted
2.6× as many writes as M12 by the deadline. At 2,048/s both matched Javelin
arms shed most offered work. The driver rotates through the same IDs,
so admitted writes need not translate one-to-one into new pending IDs.
The workload points show admission under those loads for ten seconds.

At 512/s, M13 handled 292 versus 157 ANN reads/s. Median maintenance
p99 fell from 667 to 249 ms and the final drain from 162 to 53 ms.
Accepted-write p99 rose from 5.00 to 6.36 ms, and median response p99
including scheduled wait rose from 5.43 to 59.92 ms. Sampled peak
process physical footprint rose from 67.68 to 91.74 MiB, and allocated
disk from 5.09 to 9.08 MiB. At fixed edits, WAL and disk were roughly
unchanged from M12. The mixed arms admit different amounts of work.
All matched runs verified their final values and scored 1.0 recall@10
both times on their own accepted corpus. Both Javelin arms stayed
within the 64-ID delta cap and reached zero pending edits after drain.

In the [matched 512/s M11 comparison](results/vector-replay/m11-traffic.csv),
M11 accepted 1,137–1,141 writes by the deadline and M13 accepted
2,092–2,094. ANN p99 was 6.09 ms for M11 and 9.73 ms for M13. The
historical original Datalevin control at the same offered rate accepted
all 5,120 writes by the deadline at 0.32 ms ANN p99, with a 956.71 MiB
median sampled peak process footprint. It used the same workload and
host in the [prior measurements](results/sustained-vector/runs.csv).
[Raw traffic samples](results/vector-replay/traffic-raw.tar.gz) cover
both current comparisons.

## Validation

All 92 jank test files in the regression suite passed on the final engine,
along with the remote and example checks, the 113 JOB fixtures, and 94
native abrupt-exit recovery cases. The vector tests cover a missing middle
patch, a superseded malformed patch, and a historical edge to a node that
exists only in a later patch. The latter is rejected on both collection
paths. Fixed benchmark opens verify ANN membership before and after
rollover.

## Reproduce

From the repository root with jank and the pinned DLMDB build:

```sh
work="$PWD/target/jank/m13/vector-study"
mkdir -p "$work/m11-src" "$work/m12-src"
git archive 2dd15385 src | tar -xf - -C "$work/m11-src"
git archive a42f119d src | tar -xf - -C "$work/m12-src"
for mode in vector-patch sustained-vector; do
  script/build-jank-benchmark "$mode" "$work/m11-src/src" "$work/m11"
  script/build-jank-benchmark "$mode" "$work/m12-src/src" "$work/m12"
  script/build-jank-benchmark "$mode" "$PWD/src" "$work/m13"
done
python3 benchmarks/search/vector_patch.py \
  "$work/m12/vector-patch-bench" "$work/m13/vector-patch-bench" "$work/repairs" \
  --labels m12 m13 --rows 1024 --cycles 32 40 --width 16 --trials 2
python3 benchmarks/search/vector_patch.py \
  "$work/m11/vector-patch-bench" "$work/m13/vector-patch-bench" "$work/m11-repairs" \
  --labels m11 m13 --rows 1024 --cycles 32 --width 16 --trials 2
python3 benchmarks/search/sustained_vector.py \
  "$work/m11/sustained-vector-bench" "$work/m11/sustained-vector-bench" \
  "$work/m11-src" "$work/traffic" --m12 "$work/m12/sustained-vector-bench" \
  --m13 "$work/m13/sustained-vector-bench" --modes m12 m13 \
  --rows 1024 --rates 64 128 512 2048 --seconds 10 --trials 2
python3 benchmarks/search/sustained_vector.py \
  "$work/m11/sustained-vector-bench" "$work/m11/sustained-vector-bench" \
  "$work/m11-src" "$work/m11-traffic" --m13 "$work/m13/sustained-vector-bench" \
  --modes m11 m13 --rows 1024 --rates 512 --seconds 10 --trials 2
```
