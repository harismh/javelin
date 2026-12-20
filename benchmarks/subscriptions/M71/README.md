# M71 · Shared listener delivery workers

This study compares M70's dedicated listener threads with
[M71's store-local delivery pool](../../../doc/adr/0084-listener-scheduling.md).
Both source snapshots descend from M68 at
`2f72a7171a61a67827fa6b1a6f19927697f926d2`.

## Final results

M71 delivered every required report to **2,048 listeners with five additional
native threads**. Two fresh aligned runs each delivered 16,384 exact
reports, including warmup. The median last callback entry was 57.358 ms
from the start of each write, and the median writer clock was 0.116 ms.
At 512 listeners, the comparable last callback entry was 13.763 ms.
These timings reflect a small eight-row query.

In paired trials at 32 and 64 listeners, the median complete service over
23 measured writes fell from 41.533 to 23.081 ms and from 85.108 to 52.690
ms respectively. There was a cost at low concurrency. At one reader it
rose from 2.219 to 3.944 ms, at four readers from 3.849 to 4.878 ms and
with no readers from 0.638 to 0.678 ms. A single listener adds five
threads, up from one in M70.

At 32 listeners a blocked callback and 64 writes took a median of
102.209 ms to reach the last callback in M70 and 20.456 ms in M71.
The median number of delivered reports changed from 1,902.5 to 223 as the
automatic cursors coalesced more intermediate writes. At 2,048 listeners
and 16 writes, all 2,047 peers reached their exact final answers while
the held callback was still blocked. The blocked reader delivered exactly
two reports in total, one before and one after release. The sum of writer clocks
was 4.685 ms and the total from first write to last callback entry was
169.326 ms.

An idle 2,048-listener run reached an 85.83 MiB physical peak and
67.93 MiB collected active heap. Closing every listener returned the
native thread count to 14, the starting count. Creating a fresh
listener on the same store restored the five worker/waiter threads,
delivered an exact next answer and retired them again. Released collected
heap was 31.68 MiB compared with 26.41 MiB loaded. At 64 idle listeners,
M70 had 78 process threads and M71 had 19, with similar measured physical
footprints. Each idle measurement uses one process.

## Workload and measurement

The [driver](tools/m71_bench.jank) creates one in-memory store of eight
entities with a simple relation query returning all entity/value pairs.
Every reader subscribes to the same query and registers one automatic
listener. Every write changes the value of one entity and the driver
checks both the receipt and the exact relation report against the
independent plain-map model. Startup verifies each first answer.
Aligned cases wait for all listeners to report the new revision before
validating reports, discarding captured events and initiating the next
write. The visible work is identical across the paired builds.

The paired aligned cases use two fresh alternating processes per arm
at 0, 1, 4, 32 and 64 listeners, with one warmup and 23 measured writes.
Candidate-only scale cases use two fresh processes each at 512 and 2,048
listeners, one warmup and seven measured writes. Limiting the M70
thread-per-listener control to 64 avoids intentionally creating thousands
of operating-system threads.

Write time brackets `d/transact!`. Entry time measures from write start
to the first timestamp recorded inside each callback. Aligned service uses
the maximum of the write clock and the last callback entry. The complete
service per process sums those clocks over measured steps. Startup setup,
registration, answer checking and cancellation are outside service clocks.
The reported p99 is nearest rank from pooled measured steps. With these
small samples, p99 may equal the observed maximum. Raw steps include
first, median, p99 and last entry across listeners.

The separate blocked-reader case holds reader zero's first callback on
an explicit latch. A writer commits all remaining edits while that latch
is still closed. Every peer must deliver the exact final revision before
the latch is released. The blocked listener must then deliver exactly
one additional report, spanning all edits since its first callback.
The independent reference validates every received report, including
coalesced endpoint differences and revision continuity. The number of
observed callbacks can differ because each reader may skip intermediate
revisions. There are two fresh M70/M71 pairs at 32 listeners and 64 writes
and one M71 run at 2,048 listeners and 16 writes. The first-write-to-last
clock includes the time waiting for peers and the release barrier.

The separate idle memory arm creates 64 listeners in each engine and
2,048 listeners in M71. It verifies zero idle deliveries, closes all
subscriptions, waits up to five seconds for native thread retirement,
writes again and checks there were no further callbacks. It creates one
new subscription on the same connection, checks its first newly delivered
result, closes it and checks thread retirement again. The driver verifies
that exact history retention is released after closure. Collected heap
includes the test driver and captured reader records until they go out
of scope. The sampled physical maximum includes the whole process.
These memory and restart measurements are one observation per size
and engine. The thread count is a process-wide native count on macOS.

This workload measures tiny query answers and many identical listeners
on a single store. It does not directly measure large independent queries,
slow callbacks in all worker slots, or loads across many stores.

### Aligned

| Listeners | Engine | Processes | Scored steps/process | Service median (ms) | First entry median (ms) | Median reader entry (ms) | Last entry median/p99 (ms) | Writer median/p99 (ms) | Startup median (ms) | Close median (ms) | Active threads |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | m70 | 2 | 23 | 0.638 | 0.000 | 0.000 | 0.000 / 0.000 | 0.027 / 0.049 | 0.001 | 0.000 | 14,14 |
| 0 | m71 | 2 | 23 | 0.678 | 0.000 | 0.000 | 0.000 / 0.000 | 0.028 / 0.046 | 0.001 | 0.001 | 14,14 |
| 1 | m70 | 2 | 23 | 2.219 | 0.090 | 0.090 | 0.090 / 0.171 | 0.036 / 0.078 | 5.534 | 0.030 | 15,15 |
| 1 | m71 | 2 | 23 | 3.944 | 0.163 | 0.163 | 0.163 / 0.454 | 0.052 / 0.132 | 0.993 | 0.039 | 19,19 |
| 4 | m70 | 2 | 23 | 3.849 | 0.135 | 0.149 | 0.163 / 0.292 | 0.043 / 0.083 | 1.119 | 0.059 | 18,18 |
| 4 | m71 | 2 | 23 | 4.878 | 0.162 | 0.191 | 0.203 / 0.374 | 0.043 / 0.084 | 0.595 | 0.046 | 19,19 |
| 32 | m70 | 2 | 23 | 41.533 | 0.597 | 1.525 | 1.593 / 3.621 | 0.080 / 0.146 | 1.331 | 1.736 | 46,46 |
| 32 | m71 | 2 | 23 | 23.081 | 0.208 | 0.543 | 0.865 / 2.508 | 0.053 / 0.086 | 1.970 | 0.145 | 19,19 |
| 64 | m70 | 2 | 23 | 85.108 | 1.019 | 3.058 | 3.441 / 7.539 | 0.121 / 2.254 | 3.250 | 2.001 | 78,78 |
| 64 | m71 | 2 | 23 | 52.690 | 0.295 | 1.181 | 2.061 / 4.364 | 0.078 / 0.111 | 4.771 | 0.242 | 19,19 |
| 512 | m71 | 2 | 7 | 94.646 | 0.942 | 7.933 | 13.763 / 15.784 | 0.109 / 0.145 | 25.596 | 1.712 | 19,19 |
| 2048 | m71 | 2 | 7 | 398.459 | 3.049 | 30.204 | 57.358 / 66.501 | 0.116 / 0.140 | 115.587 | 8.328 | 19,19 |

| Listeners | Engine | Service by process (ms) | Last entry max by process (ms) |
| ---: | --- | --- | --- |
| 0 | m70 | 0.648, 0.629 | 0.000, 0.000 |
| 0 | m71 | 0.661, 0.696 | 0.000, 0.000 |
| 1 | m70 | 2.317, 2.120 | 0.171, 0.144 |
| 1 | m71 | 4.528, 3.360 | 0.454, 0.201 |
| 4 | m70 | 3.957, 3.741 | 0.292, 0.239 |
| 4 | m71 | 4.568, 5.189 | 0.374, 0.314 |
| 32 | m70 | 40.897, 42.170 | 3.193, 3.621 |
| 32 | m71 | 21.343, 24.818 | 2.243, 2.508 |
| 64 | m70 | 85.786, 84.429 | 6.990, 7.539 |
| 64 | m71 | 55.465, 49.914 | 4.364, 3.584 |
| 512 | m71 | 98.038, 91.254 | 15.784, 14.290 |
| 2048 | m71 | 392.475, 404.443 | 58.465, 66.501 |

### Blocked

| Listeners | Engine | Round | Writes | Callbacks | Writer total (ms) | Write p99 (ms) | Last commit to last peer (ms) | Release to last (ms) | First write to last (ms) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 32 | m70 | 0 | 64 | 1885 | 65.955 | 3.712 | 1.753 | 0.150 | 104.427 |
| 32 | m70 | 1 | 64 | 1920 | 62.630 | 3.827 | 1.701 | 0.151 | 99.991 |
| 32 | m71 | 0 | 64 | 227 | 9.719 | 1.747 | 0.650 | 0.134 | 19.125 |
| 32 | m71 | 1 | 64 | 219 | 11.371 | 1.633 | 0.999 | 0.114 | 21.786 |
| 2048 | m71 | 0 | 16 | 2715 | 4.685 | 0.626 | 89.970 | 40.632 | 169.326 |

### Idle and release

| Listeners | Engine | Physical peak (MiB) | Collected heap loaded / active / closed / released (MiB) | Threads loaded / active / closed / restart / restart-closed / released | Restart entry (ms) | Startup / close (ms) |
| ---: | --- | ---: | ---: | --- | ---: | ---: |
| 64 | m70 | 41.38 | 26.60 / 26.76 / 26.67 / 26.63 | 14 / 78 / 14 / 15 / 14 / 14 | 0.484 | 2.800 / 1.158 |
| 64 | m71 | 40.03 | 26.40 / 26.61 / 26.51 / 26.42 | 14 / 19 / 14 / 19 / 14 / 14 | 0.273 | 4.048 / 0.322 |
| 2048 | m71 | 85.83 | 26.41 / 67.93 / 40.20 / 31.68 | 14 / 19 / 14 / 19 / 14 / 14 | 0.282 | 116.578 / 8.814 |

## Extending the blocked burst beyond the history window

One additional unscored final-native run held a callback among 2,048
listeners across **128 writes**. The scorer verified all 2,998 received
reports, exact cursor continuity through the retained-history gap and
each final answer. All 2,047 peers reached revision 129 before release,
the blocked reader received two reports total, and the thread count
returned from 19 to 14. The summed write clock was 38.460 ms and the
first-write-to-last callback time was 197.777 ms. This is a separate
correctness observation with one process.
See the [summary](evidence/long-burst.json.gz) and
[raw report recording](evidence/long-burst-raw.tar.gz).

## First-cut scheduling and FIFO follow-up

The first implementation used a sorted map as its ready queue.
It passed all the same workloads, including 2,048 aligned and blocked
listeners. Its drain time scaled poorly with listener count. The FIFO
follow-up replaced that queue with persistent hash maps and retained
the same public delivery and cancellation contract. The following
comparison uses the same workloads in successive independent timing
windows. Native thread counts remained 19 at these fan-outs.

| Listeners | Pilot first entry median (ms) | Final first entry median (ms) | Pilot last entry median (ms) | Final last entry median (ms) | Pilot writer median (ms) | Final writer median (ms) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 512 | 2.135 | 0.942 | 27.613 | 13.763 | 0.103 | 0.109 |
| 2048 | 38.177 | 3.049 | 447.089 | 57.358 | 0.119 | 0.116 |

The final 2,048-listener median last entry was about 7.8 times faster than
the pilot. The 512 to 2,048 listener increase now raised last-entry latency
about 4.17 times. The 2,048-listener blocked trace fell from 995.036 ms to
169.326 ms end-to-end, with 2,676 and 2,715 deliveries respectively.
The writer total fell from 8.239 to 4.685 ms.

Small aligned cases were slower in the final run than the pilot. The
complete 64-listener service was 38.143 ms in the pilot and 52.690 ms
in the final run, while M70 gave 86.402 and 85.108 ms in their respective
timing windows. At one listener M71's complete service was 2.756 ms in
the pilot and 3.944 ms in the final run. The full pilot raw recordings,
source/build identities and all six summaries are archived separately.
These differences can include process variability.

## Reproduction

The benchmark uses jank 0.1-alpha at `-O 3` on an Apple M4 Pro (14 cores,
24 GiB memory) and the same companion entrypoint for both source trees.
Reconstruct the frozen M70 and M71 sources from their cumulative M68
patches. Optional seeding uses the existing M70 native build and verifies
all reused object bytes. A clean clone can skip those two seed commands
after building DLMDB using the normal project setup.

```sh
scratch=target/jank/m71/reproduce
tools=benchmarks/subscriptions/M71/tools
old=target/jank/m70/sol/final-build
mkdir -p "$scratch/baseline-source" "$scratch/final-source"
git archive 2f72a7171a61a67827fa6b1a6f19927697f926d2 src | tar -xf - -C "$scratch/baseline-source"
git archive 2f72a7171a61a67827fa6b1a6f19927697f926d2 src | tar -xf - -C "$scratch/final-source"
gzip -dc benchmarks/subscriptions/M70/evidence/m70-source.patch.gz > "$scratch/m70.patch"
gzip -dc benchmarks/subscriptions/M71/evidence/m71-source.patch.gz > "$scratch/m71.patch"
git apply --directory="$scratch/baseline-source" "$scratch/m70.patch"
git apply --directory="$scratch/final-source" "$scratch/m71.patch"
python3 -B benchmarks/authorization/M51/tools/seed.py "$scratch/baseline-source/src" "$scratch/baseline-source/src" "$old" "$scratch/baseline-build"
python3 -B benchmarks/authorization/M51/tools/seed.py "$scratch/baseline-source/src" "$scratch/final-source/src" "$old" "$scratch/final-build"
sh benchmarks/subscriptions/M69/tools/build.sh "$scratch/baseline-source/src" "$scratch/baseline-build" m71-bench "$PWD/$tools"
sh benchmarks/subscriptions/M69/tools/build.sh "$scratch/final-source/src" "$scratch/final-build" m71-bench "$PWD/$tools"
baseline="$scratch/baseline-build/m71-bench"
candidate="$scratch/final-build/m71-bench"
for suite in aligned blocked scale; do
  python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/$suite" --suite "$suite" --rounds 2 --baseline-source "$scratch/baseline-source/src"
done
for suite in idle scale-blocked scale-idle; do
  python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/$suite" --suite "$suite" --rounds 1 --baseline-source "$scratch/baseline-source/src"
done
python3 -B "$tools/tables.py" "$scratch"
python3 -B "$tools/long_burst.py" "$baseline" "$candidate" "$scratch/long-burst" --baseline-source "$scratch/baseline-source/src"
```

The earlier scheduler can be reproduced using the [pilot cumulative patch](evidence/pilot/m71-source.patch.gz)
in place of the final patch, with a fresh candidate source/build and
output directory. Its complete first-cut results are archived separately.

## Evidence

- [Final native build identities](evidence/build.json), [M70 source manifest](evidence/source-m70.sha256), [M71 source manifest](evidence/source-m71.sha256), [tool hashes](evidence/tools.sha256), [cumulative M71 patch](evidence/m71-source.patch.gz).
- [Paired aligned](evidence/aligned.json.gz), [paired blocked](evidence/blocked.json.gz), [paired idle](evidence/idle.json.gz), [large aligned](evidence/scale.json.gz), [large blocked](evidence/scale-blocked.json.gz) and [large idle](evidence/scale-idle.json.gz).
- [Raw final numeric data and memory samples](evidence/raw.tar.gz).
- [Pilot native build identities](evidence/pilot/build.json), [pilot source manifest](evidence/pilot/source-m71.sha256), [pilot raw archive](evidence/pilot/raw.tar.gz) and [pilot aligned scale summary](evidence/pilot/scale.json.gz). All six pilot summary files are in the pilot evidence directory.

The 32 final scored processes verify 819 write receipts, including
warmup, post-close and restart writes, and 57,625 callback reports.
The separate long-burst process verifies 129 receipts and 2,998
callback reports. The first-cut pilot includes 32 processes with
819 verified receipts and 57,485 callback reports. Both cumulative
source patches reconstruct their 118 frozen source modules. All 38
final and 38 pilot raw archive members, plus the separate long-burst
recording, match the original scratch data byte-for-byte.
