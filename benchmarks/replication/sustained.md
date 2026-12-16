# Sustained local replication

This experiment measures M5. The [M6 follow-up](coordination.md)
compares per-store coordination and bounded replay against this cursor build.

Javelin used to scan every retained primary commit at each sync. Now a
[verified cursor](../../doc/adr/0018-replicas-and-transport.md#local-implementation)
lets each replica resume at its last batch boundary. The replica also
reuses the verified start offset when a sealed segment begins at its
durable position. The comparison measures both changes together.

## Same writes, same schedule

At **1,024 writes/s for 12 seconds**, the previous replica accumulated
about **521 more commits per second**. The new build reduced median growth
to **zero** and median p99 lag from **17.05 s to 152 ms**. Three of four
cursor runs finished the schedule one batch behind. The fourth had
a long stall.

![Backlog over time and the cost of publishing each group of 1,024 commits](results/sustained/backlog.svg)

| Metric | Full scan · `5f3e86ab` | Verified cursor |
| --- | ---: | ---: |
| Primary commit reads across 384 syncs | 3,149,423 | 12,288 |
| Median sync, first quarter of batches | 33.04 ms | 17.71 ms |
| Median sync, final quarter of batches | 92.78 ms | 16.84 ms |
| Backlog growth | +520.7/s | 0.0/s |
| Backlog at 12 s | 5,760 | 32 |
| Lag p50 | 4,585 ms | 34.8 ms |
| Lag p99 | 17,049 ms | 151.8 ms |
| Final acknowledgement to full catch-up | 17,220 ms | 10.5 ms |

Cells show medians of four runs. The left panel samples each second.
On the right, each trial contributes the median duration of 32 syncs
per group. All runs continued until the final commit was visible.

The old exporter read through the captured tip, then read the outgoing
batch again to find its end. Since both builds rotated immediately
before the test, we can count those reads as the captured commit count
plus 32 per batch. The older binary reports `-1` in the raw `scanned`
column. The new receipt reports `:scanned-commits` directly. All 15,456
syncs on the new build across the matched and one-minute runs read
exactly 32 primary commits each. Both builds still verify
the staged segment and check it on the replica. The counter excludes
those checks, replay and physical disk I/O.

### What the writer experienced

| Primary | Write p50 | Write p99 | Scheduled arrival to acknowledgement p99 |
| --- | ---: | ---: | ---: |
| Javelin alone | 0.393 ms | 0.877 ms | 170.6 ms |
| Datalevin alone | 0.205 ms | 0.598 ms | 15.2 ms |
| Javelin with full scans | 0.525 ms | 8.038 ms | 154.9 ms |
| Javelin with cursor | 0.449 ms | 0.839 ms | 125.5 ms |

The first two timings cover the synchronous call. The last includes
time waiting to issue it. Datalevin runs the same embedded writer with
strict WAL. Its [sync policy](../ycsb/sync.md#what-each-engine-syncs)
differs. Only Javelin runs a local replica.

**The fourth cursor trial stalled on both sides.** At 12 seconds,
3,614 scheduled writes lacked an acknowledgement and another 3,426
acknowledged commits awaited publication. Lag p99 reached 12.86 s,
compared with 124–155 ms in the other three runs. The standalone Javelin
writer also slowed in round four, with write p99 at 8.06 ms. The trace
rules out repeated scans in that run. It cannot identify the cause of
the stalls.

[Matched trials](results/sustained/trials.csv) ·
[One-second windows](results/sustained/windows.csv) ·
[Per-batch measurements](results/sustained/batches.csv)

## One-minute streams

These runs used the cursor build. We offered 1,024, 1,280, 1,536 and
2,048 writes/s in order, then tested 512 and repeated 1,024. Each row
is a single trial. The two queue columns are snapshots at 60 seconds.
Peak backlog includes the period after the schedule ended. Finish time
runs from the first scheduled write through the last publication.

| Offered/s | Pending writes | Replica backlog | Growth/s | Peak backlog | Lag p99 | Drain | Finish |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 512 | 0 | 32 | +0.0 | 1,866 | 2.784 s | 0.011 s | 60.01 s |
| 1,024 (first) | 650 | 886 | +14.2 | 3,578 | 3.202 s | 0.409 s | 62.83 s |
| 1,024 (repeat) | 5,513 | 30,935 | +523.8 | 34,560 | 32.493 s | 22.504 s | 85.50 s |
| 1,280 | 10,199 | 40,969 | +693.1 | 47,261 | 48.648 s | 26.867 s | 101.47 s |
| 1,536 | 30,971 | 38,597 | +650.3 | 58,559 | 52.059 s | 38.874 s | 124.71 s |
| 2,048 | 62,747 | 36,389 | +602.7 | 69,760 | 65.751 s | 52.040 s | 169.57 s |

![Pending writes and acknowledged commits awaiting publication in six 60-second streams](results/sustained/queues.svg)

**The one-minute results do not establish a sustainable rate.** At
1,024 writes/s the first run spent 45 of 60 samples within one batch
of the primary. The repeat managed that at only two samples. Median
sync time during writing went from 15.8 to 40.8 ms. At 512 writes/s
the replica finished just one batch behind, but lag p99 was still
2.78 s. A low ending backlog can hide long pauses.

**A smaller replica queue can hide a slower writer.** At 1,280 writes/s,
51,168 scheduled writes had yet to reach the replica by the end of the
minute. At 2,048 writes/s that rose to 99,136, even though the replica
backlog alone looked smaller. More work was still waiting on the primary.

At the three highest rates a typical 32-commit sync took 41–45 ms while
the primary was writing, then 11–13 ms during drain. These medians
exclude the one sync spanning the final acknowledgement. Individual
syncs still took up to 3.9 s after the writer stopped. The next useful
measurement is how much time each thread spends waiting for the shared
lifecycle lock, syncing its journal, committing to DLMDB and publishing
the snapshot.

[First four trials](results/sustained/minute-trials.csv) ·
[Windows](results/sustained/minute-windows.csv) ·
[Batches](results/sustained/minute-batches.csv) ·
[Follow-up trials](results/sustained/repeat-trials.csv) ·
[Windows](results/sustained/repeat-windows.csv) ·
[Batches](results/sustained/repeat-batches.csv)

## Measurement and reproduction

The [shared writer](writes.cljc) seeds 8,192 entities and performs
256 warm-up writes. Each subsequent transaction updates one indexed
score and reference. After reaching the end of the table the writer
starts another lap with fresh values. It precomputes the requests and
schedules write number `i`, starting at zero, at
`start + floor(i × 1,000,000,000 / rate)` nanoseconds. The writer
keeps late requests and never waits for the reader. The
[runner](sustained.py) rejects missed samples and early writes.

The [reader](replication_driver.jank) waits for each 32nd acknowledgement,
then calls `d/sync-replica!` with a 32-commit limit. We use one local
replica, one synchronous writer and no periodic trim. Lag starts at the
acknowledgement and ends at the return of the sync covering that write.
It includes batch fill time. Percentiles use nearest rank within each
trial. Before and after reopening, the driver compares the replica's
revision and entity, AVE, VAE and identity maps with the primary.
It also checks a pinned old value, every final row and journal progress.

- **Pending writes** are scheduled requests without an acknowledgement,
  including the call in progress.
- **Backlog** counts acknowledged commits the replica has yet to
  publish. Peak backlog checks every acknowledgement. Growth is the
  change from second 1 to second 12 or 60, divided by 11 or 59 seconds.
  A spike near either endpoint affects it.
- **Drain time** starts at the final acknowledgement, which can come
  after the schedule ends. The windows include the remaining work
  until both queues reach zero.

Each trial used a fresh process and database on an Apple M4 Pro with
24 GiB, macOS 27.0.1, jank 0.1-alpha compiled at `-O 3` and GraalVM
OpenJDK 25.0.2 with a 5 GiB heap limit. The four matched runs rotated
each build through each position. The [build fingerprints](results/sustained/hashes.json)
identify the source trees, drivers and binaries.

From the repository root, run the current driver against both source trees.

```sh
work=$(mktemp -d)
script/build-jank-dlmdb
mkdir "$work/base" "$work/datalevin"
git archive 5f3e86ab src | tar -xf - -C "$work/base"
git archive fc56446e29e0384e4ce5e373c29b6c524c263255 | tar -xf - -C "$work/datalevin"
(cd "$work/datalevin" && clojure -T:build compile-java)
script/build-jank-benchmark replication "$work/base/src" "$work/old"
script/build-jank-benchmark replication src "$work/current"
python3 benchmarks/replication/sustained.py "$work/current/replication-bench" "$work/matched" \
  --base "$work/old/replication-bench" --writer --datalevin "$work/datalevin" \
  --rates 1024 --seconds 12 --rounds 4
python3 benchmarks/replication/sustained.py "$work/current/replication-bench" "$work/minute" \
  --rates 1024 1280 1536 2048 --seconds 60 --rounds 1
python3 benchmarks/replication/sustained.py "$work/current/replication-bench" "$work/repeat" \
  --rates 512 1024 --seconds 60 --rounds 1
python3 benchmarks/replication/test_sustained.py
```
