# Sustained vector reads and updates

M11 kept its exact vector delta within 64 IDs in all eight measured runs.
It accepted every write at 64 writes/s and began shedding load at 128/s.
M11 had lower ANN p99 than M10 at every offered rate in this harness
and accepted fewer writes under pressure.
See the [per-trial measurements](results/sustained-vector/runs.csv).

The driver uses the original Datalevin at
[fc56446e](https://github.com/datalevin/datalevin/tree/fc56446e29e0384e4ce5e373c29b6c524c263255),
Javelin M10 at `3c0c0cd3`, and Javelin M11 with bounded maintenance.
Each fresh process seeds 1,024 eight-dimensional vectors in batches of
32 before timing. Both Javelin arms build the initial graph during
seeding and save it before the clock starts. The timed ANN loop starts
without a separate query warm-up. The workload updates the same rotating
entity IDs and runs one concurrent
closed-loop ANN reader. A writer follows absolute deadlines. It attempts
every offered write, including overdue ones. The summary distinguishes
successful writes acknowledged by the deadline, requests still pending
at the deadline, rejected writes, and writer drain time. The ANN reader
stops at the deadline. Overdue writes drain with maintenance still running
and the query load ended.

Both Javelin arms persist an initial graph before measurement. They
schedule maintenance at 24 pending entity IDs. M11 caps the published delta
at 64 per attribute. Datalevin uses its ordinary vector maintenance
with strict journal durability. Its internal delta and maintenance
statistics are unavailable through this driver. All engines receive the
same eight-dimensional vectors and held-out query points. If bounded
admission rejects an update, its final corpus differs from an engine that
accepted that update. The reader cycles through 16 query vectors and
leaves each engine's normal query caching in place.

Recall@10 compares ANN results against brute-force Euclidean distance over
the vectors accepted by each arm. The first recall checkpoint is quiescent,
after writes stop and any in-flight maintenance completes, before an
explicit final drain. The second is after that drain. Both checkpoints
measure quiescent recall. The sampled peak process physical
footprint includes seeding and verification, and excludes disk allocation,
which is measured separately after close via allocated file blocks.

## Measurements

Two 10-second trials per engine and rate ran on the same Mac (Mac16,8)
with a 14-core Apple M4 Pro, 24 GiB of memory, and macOS 27.0.1 (26A434).
The counts are ranges across trials. ANN p99 is the median of the two trial p99s.

The interrupted comparison supplied the first 128/s controls in M10,
then Datalevin order. The first controls at 64, 512, and 2,048/s followed
in that same engine order. After the refusal fix, both scored M11 passes
ran at 512, 64, 128, and 2,048/s in that order. The second control pass
ran Datalevin before M10 at each rate, ascending from 64 to 2,048/s.
The incomplete attempts and the pre-fix M11 run were excluded.

| Offered/s | Engine | By deadline | Accepted total | Refused | Pending at deadline | ANN p99 (ms) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 64 | M11 | 640 | 640 | 0 | 0 | 4.51 |
| 64 | M10 | 640 | 640 | 0 | 0 | 6.32 |
| 64 | Datalevin | 640 | 640 | 0 | 0 | 0.28 |
| 128 | M11 | 1,229–1,269 | 1,229–1,269 | 11–51 | 0 | 5.45 |
| 128 | M10 | 1,280 | 1,280 | 0 | 0 | 8.79 |
| 128 | Datalevin | 1,280 | 1,280 | 0 | 0 | 0.27 |
| 512 | M11 | 1,226–1,295 | 1,226–1,295 | 3,825–3,894 | 0 | 6.31 |
| 512 | M10 | 5,120 | 5,120 | 0 | 0 | 13.25 |
| 512 | Datalevin | 5,120 | 5,120 | 0 | 0 | 0.32 |
| 2048 | M11 | 1,306–1,328 | 1,306–1,336 | 19,144–19,174 | 0–8 | 7.20 |
| 2048 | M10 | 16,145–16,558 | 20,480 | 0 | 3,922–4,335 | 17.23 |
| 2048 | Datalevin | 20,480 | 20,480 | 0 | 0 | 0.40 |

M10 accepted all writes by the deadline at 512/s. At 2,048/s it took
another 1.47–1.67 s to finish the offered writes, with response p99
of 1.90–2.11 s. Datalevin completed every write by both 2,048/s
deadlines, with response p99 of 216–287 ms during those runs. M11
accepted about 123–134 writes/s at the two highest offered rates
and promptly refused most of the rest.

At 512 offered writes/s, the table gives medians across the two trials,
including the sampled peak physical footprint. Peak pending IDs are
shown as a range when the trials differ.

| Engine | ANN reads/s | Write p99 (ms) | Response p99 (ms) | Peak pending vector IDs | Maintenance p99 (ms) | Final maintenance (ms) | Allocated disk (MiB) | Peak process (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| M11 | 286.40 | 2.63 | 3.13 | 64 | 394.91 | 166.02 | 8.05 | 68.83 |
| M10 | 113.90 | 2.50 | 2.92 | 1,024 | 4,749.87 | 1,812.93 | 5.59 | 85.98 |
| Datalevin | 11,784.15 | 1.30 | 2.40 | — | — | — | 4.96 | 956.71 |

Write p99 covers accepted requests. Response p99 also includes time
from the scheduled arrival to write start. The final maintenance
column times the explicit drain call, after any in-flight build joined.
M10 ran three maintenance calls in each 512/s trial, so its p99 is its
slowest call per trial.
Durable publication still writes a complete graph generation, even
when repair changed few nodes.

All final rows were verified. M11 and M10 each scored 1.0000 at both
held-out recall checkpoints. Datalevin scored 0.9875–1.0000 before and
after drain.
These short trials use low-dimensional vectors with repeated updates.
They bound the tested service point for this setup and show the cost
of rejecting work in this workload.

## Reproduce

From the repository root on macOS with jank, the pinned DLMDB build, and
Clojure installed:

```sh
work="$PWD/target/jank/m11/vector-study"
mkdir -p "$work/m10" "$work/datalevin"
git archive 3c0c0cd3 src | tar -xf - -C "$work/m10"
git archive fc56446e29e0384e4ce5e373c29b6c524c263255 | tar -xf - -C "$work/datalevin"
(cd "$work/datalevin" && clojure -T:build compile-java)
script/build-jank-benchmark sustained-vector "$work/m10/src" "$work/baseline"
script/build-jank-benchmark sustained-vector "$PWD/src" "$work/current"
python3 benchmarks/search/sustained_vector.py \
  "$work/current/sustained-vector-bench" "$work/baseline/sustained-vector-bench" \
  "$work/datalevin" "$work/run" --rows 1024 --seconds 10 --rates 64 128 512 2048 --trials 2
```

To stress the refusal path, use the same binaries with
`--modes m11-reject --rows 1024 --seconds 10 --rates 2048 --trials 2`
and a fresh output directory. This keeps the ANN reader running and
disables maintenance during writes. The driver verifies final rows before
close. Two development runs and the [published-mode verification](results/sustained-vector/refusal.csv)
each handled 19,200 refusals out of 20,480 attempts and drained the
remaining delta. Earlier diagnostic builds sometimes crashed under
repeated refusals. Only completed runs on the final refusal path
contribute to the M11 comparison. The final implementation carries
the refusal out of the native write and raises the existing error at
the API boundary.
