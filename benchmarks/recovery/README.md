# Checkpoint and journal recovery

**A single compact DLMDB file was faster to publish and restore in all
three pairs.** Both formats restored all 16,384 facts, including 256
updates made after capture. The process exit tests also reconstructed
imported and compacted columns from a checkpoint of an empty database.
In a [second experiment](follow-up.md), sharing unchanged column files
cut storage across two backups by 49.3% on a sparse import with two edits.
Compact copies still restored faster.

[Recovery proposal](../../doc/adr/0015-checkpoints-and-recovery.md) ·
[How to take a checkpoint](../../examples/jank/README.md#checkpoints-and-recovery) ·
[Trial measurements](results/2026-12-15/checkpoints/checkpoints.csv) ·
[Column backup reuse and writer stalls](follow-up.md)

## Checkpoints while a writer commits

| Format | Publish | Export | Restore | Writes during capture | p99 during capture | p99 across all writes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| One file | 42.7 ms | 18.9 ms | 52.8 ms | 113 | 2.06 ms | 1.87 ms |
| 8 MiB blocks | 64.6 ms | 19.5 ms | 58.1 ms | 156 | 2.71 ms | 2.23 ms |

Each cell is the median of three fresh processes per format. The
[runner](checkpoints.py) alternated which format ran first. Each
[process](checkpoint_bench.jank) seeded 8,192 entities with a 4 KiB
string and a counter in batches of 128. The checkpoint captured
revision 64. A single writer started 256 synchronous counter updates
as soon as DLMDB pinned the snapshot. The export covered commits 65
through 320. After restoring to a new directory, the driver compared
the complete EAV contents and revision with the live database.

Publication includes the compact copy, checksums, sync and rename.
The block format also splits the image into eight transfer files and
verifies their checksums. Both keep columns inside DLMDB. The
[follow-up](follow-up.md) measures independent files across backups. Export
includes checking the live journal and sealing the suffix. Restore
includes reading and verifying the files, replay, sync and publication.
Reopening and comparing results happen outside the timed restore.

The overlap count includes updates started between snapshot preparation
and the return from `checkpoint!`. A longer checkpoint gives the writer
more time to start updates. The one-file runs ranged from 31 to 133 such
writes and the block runs from 104 to 174. In the shortest run the p99
is the slowest of just 31 writes. These samples are too small to conclude
that either format consistently improves tail latency.

Both formats retained a 63.8 MiB checkpoint and a 1.10 MiB sealed export.
The live journal occupied 33.6 MiB including the load. These are file
lengths. The [CSV](results/2026-12-15/checkpoints/checkpoints.csv) also
records allocated space. The measurements exclude archive deletion.
The median sampled physical footprint during publication was 49.9 MiB
for one file and 50.1 MiB for blocks. During restore it was 72.1 and
72.2 MiB respectively. The sampler runs every 20 ms and can miss short
peaks. The process peak also includes loading and the final EAV audit.

## What happens when the map fills?

The [map growth experiment](growth.jank) starts with a 9 MiB value in a
24 MiB map. Immediately after capture it tries to commit two more 9 MiB
values. The first value can be staged in the journal before the second
put runs out of space. DLMDB cannot remap memory while the copy owns a
reader. Javelin returned `MDB_MAP_FULL`, discarded the staged bytes and
left the committed revision intact in all three trials.

The caller retried once after publication. The map grew to 48 MiB and
the restored database contained all three values at LSN 2. The two warm
trials took 2.46–2.53 ms to return the error, another 3.29–3.39 ms to
finish publication and 9.02–9.10 ms for the successful retry. The
[raw timings](results/2026-12-15/checkpoints/growth.csv) include a cold
first trial with 1.87 s between refusal and publication. This diagnostic
uses the jank JIT, so first-use compilation can enter the measurements.
The caller controls the retry delay. A pinned reader causes the engine
to return an error immediately when a write requires remapping.

## What survived a restart

The [crash harness](../../test/jank/recovery.py) runs 96 process exit
cases. It stops a compiled [child](../../test/jank/recovery_driver.jank)
with `_exit` during import, edits, compaction, checkpoint publication,
rotation, archive retirement, journal export and restore. Both the
ordinary connection and [bounded writer](../../test/jank/journal_writer.jank)
recover in fresh processes. The ordinary fixture includes a unique upsert, a new
entity, a reference retraction and edits across sparse column pages.
It compares the expected entities, EAV and AVE reads, count queries,
schema, revision and applied log sequence number (LSN).

Two exits fall between journal sync and the native commit. One interrupts
a [search index save](../../doc/adr/0022-persistent-search-indexes.md),
the other a transaction that updates both indexed attributes. The harness
restarts twice after each exit and checks the loaded indexes, query results,
revision and LSN with both memory and disk snapshots. The save advances
only the LSN.

Two more exits interrupt [vector graph replacement](../../doc/adr/0023-vector-rebuilds.md)
after journal sync and after native commit. Reopening must recover the
replacement graph with both vectors, an empty delta and the original
Datalog revision. Replaying that frame a second time must leave the
same graph and LSN.

Two additional exits interrupt [incremental vector repair publication](../../doc/adr/0025-incremental-vector-persistence.md)
after journal sync and native commit. Reopening checks the repaired graph,
its patch depth and the recovered vector results.

Thirty cases exercise the [local replica](../../examples/jank/README.md#local-read-replicas).
Ten interrupt bootstrap of the two checkpoint formats before and after
publication. Six interrupt transfer or replay of an import, a grouped
transaction and compaction. One shortens an unflushed append to eight
bytes. Five interrupt a local journal trim. The follower must reopen
with exactly the original journal or its complete replacement and the
same served revision. The primary journal must remain byte-for-byte
unchanged. Both the replay and trim cases also follow a later write.

Two cases interrupt a transfer containing a vector repair. After journal
sync the native marker remains at LSN 3. After the first native replay
batch it is at LSN 5, before in-process publication. Recovery checks the
marker, repaired graph and final rows against the primary.

Three cases stop before, between and after the native replay batches
of a 20-commit transfer. Four more stop with a column reader still
holding the mapping. The [pressure fixture](../../test/jank/pressure_recovery.jank)
uses both a live pull and a sealed segment that overlaps the local
journal. It starts at LSN 2 and transfers through LSN 19.

| Exit point | Last durable LSN | Native marker on disk | LSN served before exit | LSN served after recovery |
| --- | ---: | ---: | ---: | ---: |
| Refusal before append | 2 | 2 | 2 | 2 |
| Map full during the second native batch | 19 | 18 | 2 | 19 |

The harness reads the marker before opening the replica for recovery.
It checks the journal byte for byte across restarts and duplicate
transfers, then compares entities, indexes and full-text answers. See
[replica map pressure](../replication/pressure.md#when-the-check-misses-a-failure)
for the conditions that can still exhaust a mapping.

A row-only fixture updates an unindexed string through a lookup reference.
It checks the recovered value, EAV and AVE counts and journal position
with both memory and disk snapshots. The same checks run after replay
onto older database pages and after checkpoint restore.

A reference fixture changes the target of an edge, deletes an entity
and adds new incoming edges in one transaction. It checks all VAE entries
and a single target on memory and disk snapshots. The checkpoint precedes
the edit, so restoring the sealed log must recover the new edges and omit
the retracted ones.

A process exit leaves the OS page cache intact. A complete commit can
survive even if the caller never received an acknowledgement. We also
truncate copies of the log before and after acknowledgement. Recovery
discards incomplete, unpublished chunks, refuses a journal behind the
database marker and rejects a repeated commit. A sealed export must
match its declared length and checksum chain exactly.

The harness also caps the child's file size to force a short journal
write. The failed transaction leaves the committed prefix readable and
the next write succeeds. Pairing an acknowledged log with a pre-commit
database image tests replay after loss of the native commit.

For both checkpoint formats the test restores to a new directory with
only the checkpoint and sealed export available. It also restores from
an empty base, so the log must reconstruct the imported columns, grouped
updates and compaction. A restored store accepts writes and can become
the source of a second restore.

Additional tests cover [missing and damaged files](../../test/jank/checkpoint.jank),
[divergent histories and named databases](../../test/jank/journal_segments.jank),
[full transaction reports](../../test/jank/journal_columns.jank) and
[Write and TPC-C-derived fixtures](../../test/jank/recovery_workloads.jank).
The latter exercise identity upserts, a new order, stock updates, rollback
on an invalid item and payment. They measure correctness only.

For both formats the harness interrupts [archive retirement](../../test/jank/journal_archives.jank)
before unlink, after unlink and after directory sync. Retrying the
operation and restoring the backup must both succeed. Rotation alone
retains the old file. Device power loss and filesystem reordering remain open. The
[usage example](../../examples/jank/README.md#checkpoints-and-recovery)
describes the artifact lifetime and journal format change.

## Datalog updates against Datalevin

The first pass completed 22,122,143 measured requests. Datalevin led
on throughput and p99 at every worker count. Javelin had the lower
peak physical footprint across each set of three worker counts. For
A the peaks were 353 MiB on Javelin and 856 MiB on Datalevin. For B
they were 328 MiB and 866 MiB.

| Mix | Workers | Javelin req/s | Datalevin req/s | Javelin p99 (ms) | Datalevin p99 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 2 | 5,049 | 32,830 | 1.195 | 0.222 |
| A | 4 | 8,092 | 63,206 | 1.590 | 0.208 |
| A | 8 | 11,766 | 85,452 | 2.079 | 0.298 |
| B | 2 | 53,709 | 204,799 | 0.689 | 0.134 |
| B | 4 | 64,584 | 295,746 | 0.941 | 0.203 |
| B | 8 | 40,407 | 608,997 | 1.621 | 0.200 |

Javelin's [eight-worker B windows](results/2026-12-15/ycsb/b/windows.csv)
delivered 30,641, 86,154 and 5,122 requests/s. The last window used
0.13 CPU cores and its sampled p99 reached 32.1 ms. The combined p99
of 1.62 ms weights faster windows more heavily because they completed
more requests.

We repeated B on fresh stores using the same binaries, input bytes,
worker order and durations. The repeat added 11,156,645 requests.
Peak footprint was 351 MiB on Javelin and 872 MiB on Datalevin.

| B repeat | Javelin req/s | Datalevin req/s | Javelin p99 (ms) | Datalevin p99 (ms) |
| --- | ---: | ---: | ---: | ---: |
| 2 workers | 18,994 | 103,314 | 0.783 | 0.140 |
| 4 workers | 34,389 | 179,384 | 0.996 | 0.171 |
| 8 workers | 51,091 | 357,534 | 1.671 | 0.227 |

From four workers to eight, Javelin fell 37.4% on the first pass and
rose 48.6% on the repeat. Datalevin scaled up on both passes, but its
eight-worker rate also varied substantially between them. The gap between
the engines persisted. The two passes do not establish a four-worker
limit or identify the cause of the stalls. The [follow-up](follow-up.md)
times journal sync, native commit and writer waits at eight workers.

### YCSB method

A has 50% updates and B has 5%. Each worker count used a new ordinary
10,000-record Datalog store with ten 100-byte fields per record. Both
engines used the same seeded trace, prepared reads and acknowledged
updates. Javelin used synchronous journaling. Datalevin used the strict
WAL profile with its result cache and background sampling disabled.
The [driver](../ycsb/steady_bench.cljc) checked the final records and
durable log positions. No checkpoint ran during YCSB. The separate
checkpoint trials above measure overlapping writes.

The runner launched one process at a time. Javelin went first for A and
Datalevin first for B. Each worker count had five seconds of warmup and
three consecutive five-second windows. Rates cover the full measured
interval. The p99 combines reads and writes sampled every 13th request
on A and every 41st on B. Peak footprint covers each process across all
three worker counts, sampled every 100 ms. This comparison cannot isolate
the cost of the new journal format or establish a change from the
[earlier contention runs](../ycsb/m0.md#mixed-reads-and-updates).

[A results and samples](results/2026-12-15/ycsb/a) ·
[B results and samples](results/2026-12-15/ycsb/b) ·
[B repeat](results/2026-12-15/ycsb/b-repeat)

## Measurement environment

Apple M4 Pro, 24 GiB, macOS 27.0.1, jank 0.1-alpha AOT at `-O 3` for
the timed drivers, DLMDB [`32c59dd6`](https://github.com/datalevin/dlmdb/tree/32c59dd6e8eae08a7dd17ed8c2f0fa0a022bbec5)
and Datalevin [1.2.11](https://github.com/datalevin/datalevin/tree/fc56446e29e0384e4ce5e373c29b6c524c263255)
with `-Xmx4g`. The YCSB manifests identify the measured M2 tree and
driver hashes. The timed builds preceded a final check that rejects
read-only views and unjournaled handles at the checkpoint API boundary
and an indentation change in the DLMDB wrapper.

## Reproduce

Run from the repository root on macOS with the [native prerequisites](../../README.md#run-locally)
and Clojure CLI. Each run uses a new directory. Keep the timed processes
sequential.

```sh
script/build-jank-dlmdb
work=$(mktemp -d "$PWD/target/jank/m2.XXXXXX")
script/build-jank-benchmark recovery
script/test-jank --recovery-binary target/jank/recovery/recovery-driver

script/build-jank-benchmark checkpoints
python3 -B benchmarks/recovery/checkpoints.py \
  target/jank/checkpoints/checkpoint-bench "$work/checkpoints" --rounds 3
mkdir "$work/growth"
script/jank run benchmarks/recovery/growth.jank -- "$work/growth"

mkdir "$work/datalevin"
git archive fc56446e29e0384e4ce5e373c29b6c524c263255 src resources deps.edn build.clj project.clj |
  tar -x -C "$work/datalevin"
(cd "$work/datalevin" && clojure -T:build compile-java)
script/build-jank-benchmark steady
for mix in a b
do
  python3 -B benchmarks/ycsb/steady.py prepare "$work/$mix" \
    --tree "$work/datalevin" --pair "datalog-$mix" --widths 2 4 8
  python3 -B benchmarks/ycsb/steady.py compare "$work/$mix" --tree "$work/datalevin"
done
mkdir "$work/b-repeat"
cp -R "$work/b/inputs" "$work/b/manifest.json" "$work/b/patterns.csv.gz" "$work/b-repeat/"
python3 -B benchmarks/ycsb/steady.py compare "$work/b-repeat" --tree "$work/datalevin"
```

To recheck a saved run without either database, run
`python3 -B benchmarks/ycsb/steady.py verify benchmarks/recovery/results/2026-12-15/ycsb/a`.
Use `b` or `b-repeat` in place of `a` for the other recordings.
