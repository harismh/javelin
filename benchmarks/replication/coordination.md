# Independent stores and bounded replica replay

**At 1,024 scheduled writes/s the M6 replica stayed within 80
acknowledged commits of the primary throughout three one-minute runs.**
Its ending backlogs were 32, 8 and 32 commits. The previous build
ended 32, 11,284 and 26,940 commits behind. Median p99 lag across
the three runs fell from **16.52 s to 191 ms**.

**The primary still stalled.** In the third M6 run, as many as 5,075
writes were waiting for acknowledgement. A write at the 99th percentile
took 4.78 s from its scheduled deadline to acknowledgement. The replica
kept up with commits as they arrived, but a client would experience that
delay before replica lag even started.

![Scheduled writes missing from each replica during the three pairs of runs](results/coordination/queues.svg)

## Live replication

M5 used the [verified cursor](sustained.md) with one shared lifecycle
lock and a native commit for every journal entry. M6 gives each open
environment its own lock and applies up to 16 entries or 8 MiB per
native transaction. Both builds sync the unseen journal suffix before
application and publish once per transfer. This comparison measures
the two changes together.

| Round | Build | Write p99 | Lag p99 | Mean sync | Pending at 60 s | Backlog at 60 s | Peak backlog | Drain |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | M5 | 0.84 ms | 169 ms | 19.21 ms | 0 | 32 | 307 | 11.9 ms |
| 1 | M6 | 0.70 ms | 43 ms | 5.57 ms | 0 | 32 | 56 | 5.0 ms |
| 2 | M6 | 0.80 ms | 191 ms | 6.46 ms | 88 | 8 | 49 | 4.8 ms |
| 2 | M5 | 7.99 ms | 16.52 s | 30.52 ms | 2,476 | 11,284 | 12,546 | 9.61 s |
| 3 | M5 | 15.45 ms | 29.64 s | 41.67 ms | 3,972 | 26,940 | 29,037 | 18.67 s |
| 3 | M6 | 8.10 ms | 281 ms | 11.22 ms | 0 | 32 | 80 | 4.5 ms |

Rows follow execution order. The [trials](results/coordination/live/trials.csv)
label M5 as `previous` and M6 as `follow`. Both read 61,440 primary
commits in 1,920 syncs per trial. The mean includes syncs after the
primary stopped, which can be faster. Peak backlog checks every
acknowledgement. The [one-second samples](results/coordination/live/windows.csv)
show the replica within one batch at 160 of 180 scheduled samples on M6
and 79 of 180 on M5. All six runs drained both queues.

## Isolating the two sides

**The replica can drain faster than the offered rate when the writer
is idle.** After the primary finished 61,440 writes, the
[idle-source run](results/coordination/controls/replay.csv) published
all of them in 12.78 s, or **4,808 commits/s**. A 32-commit sync took
3.76 ms at the median and 39.96 ms at p99. This is a catch-up rate for
a ready journal. Live traffic also competes for storage and CPU.

**The primary can stall on its own.** The [writer controls](results/coordination/controls/trials.csv)
each ran once for a minute at the same arrival rate. Both finished the
schedule with zero pending writes. The [sampled queues](results/coordination/controls/windows.csv)
show how much work accumulated in between.

| Writer alone | Write p50 | Write p99 | Response p99 | Peak pending |
| --- | ---: | ---: | ---: | ---: |
| Javelin M6 | 0.330 ms | 8.038 ms | 4,537 ms | 5,026 |
| Original Datalevin 1.2.11 | 0.408 ms | 0.651 ms | 44 ms | 130 |

Both use synchronous journals. Javelin also syncs the native data
file, while Datalevin uses [native `:nosync` with strict journal durability](../ycsb/sync.md#what-each-engine-syncs).
The Datalevin run disables result caching and background sampling.
It supplies a primary-only comparison. These controls ran after the
live pairs in the order Javelin writer, idle-source replay, Datalevin
writer. One run per control cannot establish typical tail latency.

## Where the time went

We repeated the live comparison once with [phase timers](results/coordination/timings/phases.csv)
on both threads. These are mean milliseconds per 32-commit sync, over
1,920 calls per build. Each phase includes all its invocations during
one sync.

| Phase | M5 | M6 |
| --- | ---: | ---: |
| Acquire lifecycle locks | 21.885 | 0.526 |
| Export the segment | 1.393 | 1.539 |
| Append the unseen suffix | 0.031 | 0.034 |
| Sync the replica journal | 0.089 | 0.175 |
| Commit to DLMDB | 12.215 | 3.664 |
| Refresh rows and indexes | 1.019 | 1.092 |
| Publish the snapshot | <0.001 | <0.001 |
| Other work | 3.487 | 1.983 |
| **Total** | **40.119** | **9.013** |

Lock acquisition fell from 54.6% to 5.8% of sync time. The replica
still acquires the primary's guard briefly to capture the journal.
Native commits fell from 61,440 to 3,840, or from 32 to two per sync.
The replica still synced its journal 1,920 times on each build.

On the primary, time spent acquiring locks fell from 23.6% to 0.6%
of write service time. Native commit accounted for 73.4% of M6 write
time. Its slowest call took 3.12 s. The slowest primary journal flush
took 158 ms. The [diagnostic trials](results/coordination/timings/trials.csv)
and [windows](results/coordination/timings/windows.csv) include drain.

With the writer alone, native commit still accounted for 76.0% of
write time. Its p99 was 7.85 ms and its maximum was 3.51 s. The longest
lock acquisition took 5.9 µs. A [separate native probe](native/README.md)
timed dirty-page writes, data sync and metadata writes on wall and
thread clocks. It found long waits in data sync and one metadata write.
Those runs did not reproduce the multi-second pauses here.

## How we measured

The [driver](replication_driver.jank) runs the same [writer](writes.cljc)
on each build. It seeds 8,192 indexed entities, warms up with 256 writes,
then updates one score and one reference per transaction. Each Javelin
process checkpoints and rotates its journal before the measured writes.
Every process starts with a fresh store.

A one-minute schedule at 1,024 writes/s offers **61,440 writes**. The
writer waits for absolute deadlines and retains every late request. A
reader pulls 32 entries as soon as the next full batch is acknowledged.
It verifies the batch position and the changed row on every return.
After catch-up the driver compares all rows, AVE, VAE and identity maps,
checks a pinned old snapshot and reopens the replica to repeat the
comparison. Every run checks the primary's durable position and final
query answers.

- **Pending** counts scheduled writes awaiting acknowledgement.
  Write latency covers the call itself. Response time starts at the
  scheduled deadline and includes queueing.
- **Backlog** counts acknowledged commits awaiting publication. Lag
  starts at acknowledgement and ends when the covering sync returns.
  It includes the wait to fill a batch. At this rate a batch arrives
  every 31.25 ms.
- **Drain** starts at the final acknowledgement. The one-second windows
  include all later work through catch-up. A zero final queue after
  draining says little about how far behind either side fell during
  the scheduled minute.

The idle-source control completes all writes before the first sync.
Its throughput spans first sync start to final publication, including
export, staging, verification, follower journal sync, native application,
refresh and checks between calls. The primary stays open and idle.
The [runner](coordination.py) rejects overlap with the writer in this mode.

The [diagnostic build](build_trace.py) adds thread-local monotonic timers
to disposable copies. It charges nested scopes to the innermost phase
and records counters outside the timed calls. Lock time includes the
cost of acquiring an uncontended outer guard. Export includes staging
and verification on the primary. Refresh includes building the next
immutable root. Publication covers installing the finished root.
Unattributed time includes decoding, applying mutations before commit,
allocation and other execution costs. A thread can be descheduled in
any phase. The uninstrumented binaries supply the headline results.

We used an Apple M4 Pro with 24 GiB, macOS 27.0.1, jank 0.1-alpha
compiled at `-O 3` and GraalVM OpenJDK 25.0.2 with a 5 GiB heap limit.
[Build fingerprints](results/coordination/hashes.json) include SHA-256
digests of the binaries and drivers. Each source digest hashes the
sorted paths of all `.jank` files relative to `src`, each followed by
a zero byte and the file contents.

## Reproduce

Run from the repository root. Keep each output directory separate.

```sh
work=$(mktemp -d)
script/build-jank-dlmdb
mkdir "$work/m5" "$work/datalevin"
git archive 7631f0bc src | tar -xf - -C "$work/m5"
git archive fc56446e29e0384e4ce5e373c29b6c524c263255 | tar -xf - -C "$work/datalevin"
(cd "$work/datalevin" && clojure -T:build compile-java)
script/build-jank-benchmark replication "$work/m5/src" "$work/m5/bin"
script/build-jank-benchmark replication src "$work/m6/bin"
bench=benchmarks/replication
python3 "$bench/build_trace.py" "$work/m5/src" "$work/m5/trace"
python3 "$bench/build_trace.py" src "$work/m6/trace"
python3 "$bench/coordination.py" "$work/m6/bin/replication-bench" "$work/live" \
  --previous "$work/m5/bin/replication-bench" --modes follow --rate 1024 --seconds 60 --rounds 3
python3 "$bench/coordination.py" "$work/m6/bin/replication-bench" "$work/controls" \
  --modes writer replay --rate 1024 --seconds 60 --datalevin "$work/datalevin"
python3 "$bench/coordination.py" "$work/m6/trace/replication-bench" "$work/timings" \
  --previous "$work/m5/trace/replication-bench" --modes follow writer --rate 1024 --seconds 60 --trace
python3 "$bench/test_sustained.py"
```
