# Column backup reuse and writer stalls

These experiments answer two [M2 questions](../../ROADMAP.md#m2-make-checkpoints-recoverable).
How much of an imported store can successive backups share? Where do
writers spend time when eight workers mix reads and synchronous updates?
The experiments use separate stores and drivers.

## Two generations of column backups

**The second backup added 0.76 MiB in shared files versus 21.23 MiB
for a new compact copy.** It reused all eight original files and added
six files for the changed pages. Keeping both generations took 21.13 MiB
with sharing and 41.66 MiB with compact copies, a **49.3% reduction**.
Compact copies restored faster in all eight pairs.

| Revision | Format | Capture | Restore with one commit | Additional storage |
| --- | --- | ---: | ---: | ---: |
| 1 | Compact copy | 7.10 ms | 4.97 ms | 20.42 MiB |
| 1 | Column files | 8.72 ms | 6.00 ms | 20.36 MiB |
| 3 | Compact copy | 19.34 ms | 5.09 ms | 21.23 MiB |
| 3 | Column files | 4.31 ms | 6.46 ms | 0.76 MiB |

Times are [medians of four trials](results/2026-12-15/columns.csv).
The [runner](columns.py) alternated capture and restore order in fresh
processes. Capture includes verification, sync and publication. Restore
includes rebuilding the database, replaying the export and publishing
the result. Reopening and auditing are outside the timer. Storage counts
file lengths including manifests and checksums, excluding the identical
journal exports. Filesystem allocation and device writes can differ.

The [driver](column_backup_bench.jank) builds a sparse import of 1,024
entities over IDs 1 through 1,047,553. Two integer attributes and a
string give 3,072 facts. It captures revision 1, changes a score and a
label on two existing entities, then compacts to revision 3 and captures
again. Each capture pairs a compact DLMDB checkpoint with an
[experimental manifest](column_backup.jank) of immutable files. Both must
agree on store identity, applied log sequence number and checksum chain.

For each generation the driver seals the first transaction after capture
in a journal export. After closing the source, it restores each backup into a
new directory using that generation's export. It reopens each destination
and compares the revision and complete EAV and AVE results against the
source at revision 2 or 4. Removing or damaging a shared file must prevent
publication of an incomplete restore.

The experiment gives each column value, bitmap, pool and page its own
file. Under one pinned read transaction it checks the previous file's
length and CRC, then compares every byte before reusing it. New files
are synced and verified before publishing a checksummed manifest. The
manifest contains the fixture's remaining text records. This approach
still reads the full base on every capture.

Only two attributes on two entities changed. More widespread edits
could leave fewer bytes to reuse. This is a backup experiment with no concurrent
writers. The live database and its write-ahead log still use the normal
DLMDB layout. The prototype assumes this fixture's keys and text metadata.
It leaves reference tracking, orphan cleanup, interruption during file
publication and recovery of a live external store open.

## Eight-worker Datalog B

The earlier [YCSB B run](README.md#datalog-updates-against-datalevin)
fell to 5,122 requests/s in its last five seconds. That collapse did
not recur in either follow-up pass. The six uninstrumented Javelin
[windows](results/2026-12-15/write-stalls/windows.csv) ranged from
80,975 to 100,990 requests/s.

| Pass | Javelin req/s | Datalevin req/s | Javelin p99 | Datalevin p99 | Traced Javelin req/s |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 96,984 | 568,419 | 1.529 ms | 0.215 ms | 107,735 |
| 2 | 91,356 | 563,460 | 1.677 ms | 0.225 ms | 108,359 |

[Process totals](results/2026-12-15/write-stalls/summary.csv) use
15 measured seconds after five seconds of warmup. Each process used a
fresh 10,000-record store and eight workers with the [same inputs](README.md#ycsb-method).
Both engines use synchronous journals and [different data-file sync policies](../ycsb/sync.md#what-each-engine-syncs).
The first pass ran Javelin,
traced Javelin and Datalevin in sequence. The second reversed that order.
The Javelin engine was `87365e5e`. These runs exercise ordinary Datalog
transactions. There was no backup, compaction or archive removal during
the measurements. Instrumentation changed the observed throughput, so
the engine comparison uses the uninstrumented runs only.

### Writer time

| Measured interval | Pass 1 | Pass 2 |
| --- | ---: | ---: |
| Apply transactions | 8.260 s | 8.454 s |
| Encode journal frames | 0.814 s | 0.752 s |
| Append frames | 0.609 s | 0.135 s |
| Sync journal | 0.441 s | 0.447 s |
| Native commit | 4.092 s | 4.333 s |
| Of which DLMDB data sync | 3.173 s | 3.393 s |
| Publish snapshot | 0.011 s | 0.012 s |
| Worker time waiting in the writer queue | 43.245 s | 42.434 s |

The [trace analysis](../ycsb/contention/write_trace.py) counts each
physical batch once and splits its elapsed time across the same five-second
[windows](results/2026-12-15/write-stalls/phase-windows.csv) as the driver.
DLMDB data sync is part of native commit. Requests can wait in parallel
while a different batch commits. Combined queue time was **35.7%** of
roughly 240 worker-seconds. It overlaps the writer phases above.

The [slowest writes](results/2026-12-15/write-stalls/outliers.csv) in
both traces occurred in the first measured window. In pass 1, request
45,962 waited 225.944 ms, including 224.136 ms during the preceding
batch's journal append. In pass 2, request 46,137 waited 146.194 ms,
including 145.692 ms during the preceding DLMDB data sync. The
[per-request distributions](results/2026-12-15/write-stalls/phases.csv)
include warmup. The table above excludes it.

Applying transactions consumed the most writer time across both traces.
The [transaction comparison](../ycsb/application.md) breaks down that time
and tests changes to snapshot reuse, scalar transactions and index writes.
The two long waits point to different storage calls. A longer run that
captures the original multi-second stall is needed to explain it. The
[run manifest](results/2026-12-15/write-stalls/manifest.json) records
engine and driver hashes, input digests and process order. The repository
keeps the validated summaries and outlier rows. The runner also produces
per-request traces locally.

## Reproduce

Use the [measurement environment and build prerequisites](README.md#measurement-environment)
from the checkpoint experiments. Run the commands from the repository
root with a fresh working directory. Run the two experiments serially.

```sh
script/build-jank-dlmdb
work=$(mktemp -d "$PWD/target/jank/m2-follow-up.XXXXXX")
script/build-jank-benchmark column-backup
python3 -B benchmarks/recovery/columns.py \
  target/jank/column-backup/column-backup-bench "$work/columns"

mkdir "$work/datalevin" "$work/full" "$work/drivers"
git archive fc56446e29e0384e4ce5e373c29b6c524c263255 src resources deps.edn build.clj project.clj |
  tar -x -C "$work/datalevin"
(cd "$work/datalevin" && clojure -T:build compile-java)
git archive 87365e5e src | tar -x -C "$work/full"
cp benchmarks/ycsb/generate.clj benchmarks/ycsb/steady_bench.cljc \
   benchmarks/ycsb/ycsb_bench.cljc "$work/drivers/"
python3 -B benchmarks/ycsb/steady.py prepare "$work/fixture" \
  --drivers "$work/drivers" --tree "$work/datalevin" --pair datalog-b --widths 8
JAVELIN_YCSB_BENCH="$work/drivers" script/build-jank-benchmark \
  steady "$work/full/src" "$work/bin-full"
sh benchmarks/ycsb/contention/build-write-trace "$work"
python3 -B benchmarks/ycsb/contention/matrix.py "$work" trials recovery \
  full trace datalevin --runs 2 --window-ms 5000
python3 -B benchmarks/ycsb/contention/write_trace.py "$work/trials"
```

To recheck the local traces, repeat the matrix command with `--verify`
and run the final analysis command again.
