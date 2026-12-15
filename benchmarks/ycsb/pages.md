# Scalar updates, unindexed fields and DLMDB page writes

**Peak physical footprint fell 6–15% in all four paired comparisons.**
The combined build also used less CPU per request in three of four
comparisons. Throughput varied between passes. Datalevin remained faster
on both workloads. Javelin kept its existing row layout and synchronous
journal and database commits.

## Eight-worker Datalog results

Each cell shows **pass 1 / pass 2** on uninstrumented builds. Baseline is
`cf3e68cb`. Scalar changes the transaction code alone. Combined also skips
in-memory value indexing for attributes declared `:db/noindex true`.

| Workload | Baseline req/s | Scalar req/s | Combined req/s | Datalevin req/s |
| --- | ---: | ---: | ---: | ---: |
| A · 50% updates | 16,611 / 6,075 | 18,625 / 16,238 | 17,263 / 15,336 | 94,684 / 100,226 |
| B · 5% updates | 128,174 / 125,370 | 131,614 / 83,207 | 136,842 / 113,108 | 551,869 / 568,889 |

| Measure | Workload | Baseline | Scalar | Combined | Datalevin |
| --- | --- | ---: | ---: | ---: | ---: |
| Peak footprint (MiB) | A | 330 / 309 | 331 / 359 | 311 / 279 | 844 / 836 |
| | B | 321 / 324 | 325 / 321 | 274 / 275 | 919 / 871 |
| CPU per request (µs) | A | 83.34 / 85.64 | 75.42 / 78.71 | 71.00 / 81.49 | 18.79 / 17.90 |
| | B | 16.06 / 16.11 | 15.38 / 19.97 | 14.63 / 16.59 | 7.20 / 7.31 |
| Sampled p99 (ms) | A | 1.356 / 12.798 | 1.120 / 1.417 | 1.363 / 1.621 | 0.265 / 0.235 |
| | B | 1.149 / 1.178 | 1.113 / 1.986 | 1.096 / 1.377 | 0.226 / 0.216 |

The [16 runs](results/2026-12-15/pages/summary.csv) covered 19,115,365
requests and 2,055,177 updates. The [footprint](results/2026-12-15/pages/footprint.csv)
comparison was particularly consistent on B, saving 47–49 MiB. On A
the baseline fell to 2,398 requests/s in its [last window](results/2026-12-15/pages/windows.csv)
of pass 2. On B the combined build gained 6.8% throughput in pass 1 and
lost 9.8% in pass 2. Two passes do not establish a repeatable throughput gain.

## What changed

The [transaction code](../../src/javelin/transaction.jank) reuses the
entity row and constructs report entries directly for attributes that hold
one value. Replacing a value still reports its retraction before the
addition. Retractions of absent values and additions of an existing value
remain no-ops. The [transaction checks](../../test/jank/transaction.jank)
cover repeated operations, including replacement and retraction of `false`.

The ten mutable YCSB fields have `:db/noindex true`. They already skipped
persistent AVE writes. The [in-memory index](../../src/javelin/index.jank)
now omits those values on initial load and during transactions. An update
touching only those fields can share the previous snapshot's entire
immutable AVE map. The unique key still has an index. Reads find an
entity through that key and project all ten fields from its row.

There is a trade-off for [queries](../../src/javelin/query.jank) with
both the entity and attribute unbound. When the schema has unindexed
fields, those scans visit the snapshot's rows to include every visible
fact. Disk snapshots may read more rows for such queries. This benchmark
measures point reads. The [snapshot tests](../../test/jank/disk_rows.jank)
check wildcard scans before and after replacements, insertions, retractions,
compaction and reopen.

## How much work did each update take?

The [snapshot control](contention/apply_rows.jank) applies all 4,981
updates from the A stream on one thread with `db-with`. Each replay
starts from the original snapshot. The timer excludes input preparation,
read requests, persistence and verification. We check every final field
after each pass and the original snapshot at the end. Each build ran in
two fresh processes in opposite orders, with one warmup and five measured
passes per process.

The median [process CPU time per update](results/2026-12-15/pages/snapshots.csv)
across ten passes was **42.64 µs** on the baseline, **43.01 µs** on scalar
and **40.82 µs** on combined. The combined change saved 4.3% here. The
scalar change alone showed no clear win in isolation.

The traced eight-worker runs gave a different result. These timings
include row serialization, index work, header persistence and pauses
during those operations.

| Workload | Build | Updates per group | Data pages per update | Median application µs per update |
| --- | --- | ---: | ---: | ---: |
| A | [Baseline](results/2026-12-15/pages/trace-base/pages.csv) | 4.85 | 1.988 | 34.50 |
| A | [Combined](results/2026-12-15/pages/trace-updated/pages.csv) | 5.12 | 1.938 | 40.83 |
| B | Baseline | 4.10 | 2.143 | 65.37 |
| B | Combined | 4.23 | 2.113 | 71.67 |

Page counts stayed close. The median elapsed application cost increased
on both mixes. Large pauses also occurred elsewhere. One [journal append](results/2026-12-15/pages/trace-updated/outliers.csv)
on combined A took 3.318 seconds, leaving just 24 requests in that
[window](results/2026-12-15/pages/trace-updated/windows.csv). Baseline B
spent 3.929 seconds in data sync during a [4.596-second window](results/2026-12-15/pages/trace-base/phase-windows.csv).
The traces identify pauses in those processes. They cannot establish
the cause of a slowdown in a separate uninstrumented run. A
[follow-up trace](io-stalls.md) times the journal write itself and
checks for simultaneous waits on a separate file.

## Would clustering writes reduce page traffic?

We kept direct row writes. A [native control](contention/page-layout.c)
compared two placements for 1 KiB rows in a single DLMDB tree. The direct
case replaces each entity at its existing key. The clustered case appends
one group of replacements to a temporary range of keys. Every 64 groups
the writer reads those replacements in order, updates the primary rows
and deletes the temporary keys in the same transaction.

Each case ran 512 commits with the same sequence of entity IDs. That
includes eight complete merges in the clustered case. Both layouts
updated representative header and applied-position keys. The control
verified every row and checked that no temporary entries remained after
each block of 64 commits. Counts are 16 KiB **data pages**, excluding
DLMDB metadata. This isolates page placement. It omits the Javelin
journal, secondary indexes and application logic, and measures no latency.

| Updates per commit | Direct pages | Clustered pages | Direct p99 | Clustered p99 |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 2,048 | 2,486 | 4 | 63 |
| 4 | 3,578 | 3,885 | 7 | 212 |
| 5 | 4,086 | 4,239 | 8 | 257 |
| 8 | 5,609 | 4,917 | 11 | 364 |

The table shows total pages and p99 pages per commit over 10,000 rows.
At widths four and five, writing the temporary range and eventually
merging it cost more pages overall. At width eight the total fell 12%,
but p99 rose from 11 to 364 pages. The [other sizes](results/2026-12-15/pages/row-tail-native.csv)
show why locality matters. Four updates per group over only 256 rows
saved 37% of all page writes. With 20,000 rows the same width saved
less than 1%.

## Method

We used an Apple M4 Pro with 24 GiB of memory on macOS 27.0.1, jank
0.1-alpha at `-O 3`, DLMDB `32c59dd6` and Datalevin 1.2.11 on the JVM
with `-Xmx4g`. The [driver](steady_bench.cljc) ran the same seeded
Datalog streams against fresh 10,000-record stores with eight workers.
Each store ran five seconds of warmup, then three consecutive three-second
windows. Reads return all ten fields. Each update uses a unique lookup
reference to replace one unindexed field. A targets 50% updates and B
targets 5%. Other schemas can have different indexing costs.

The [process order](results/2026-12-15/pages/manifest.json) was baseline,
scalar, combined and Datalevin for A, then the reverse order for B.
The second pass reversed the entire sequence. Both engines waited for
journal durability. Their [native sync policies](sync.md#what-each-engine-syncs)
differ. The [harness](steady.py) checks worker counters, sampled latency
counts, all final fields and durable journal positions. Latency samples
include reads and writes. The footprint sampler runs every 100 ms.

The separate [private trace builds](contention/build-write-trace)
ran A then B once each. The [analysis](contention/write_trace.py)
counts physical writes only on the group leader. It excludes groups
crossing the warmup boundary, divides total pages by total logical
updates and computes median stage costs by dividing each group's time
by its own update count. Application includes constructing the new
snapshot and issuing row and index writes. Its duration excludes
journal encoding, sync, native commit and publication.

## Reproduce

Follow the [native prerequisites](../../README.md#run-locally) and run
from the repository root on macOS with Clojure CLI.

```sh
script/build-jank-dlmdb
work=$(mktemp -d "$PWD/target/jank/pages.XXXXXX")
suite=benchmarks/ycsb
tools="$suite/contention"
mkdir "$work/drivers" "$work/datalevin" "$work/base" "$work/updated"
cp "$suite/generate.clj" "$suite/ycsb_bench.cljc" "$suite/steady_bench.cljc" "$work/drivers/"
git archive fc56446e29e0384e4ce5e373c29b6c524c263255 src resources deps.edn build.clj project.clj |
  tar -x -C "$work/datalevin"
(cd "$work/datalevin" && clojure -T:build compile-java)
git archive cf3e68cb src | tar -x -C "$work/base"
cp -R "$work/base" "$work/scalar"
cp src/javelin/transaction.jank "$work/scalar/src/javelin/"
cp -R src "$work/updated/"
python3 -B "$suite/steady.py" prepare "$work/fixture" \
  --tree "$work/datalevin" --drivers "$work/drivers" --pair datalog-b --widths 8
for build in base scalar updated
do
  JAVELIN_YCSB_BENCH="$work/drivers" script/build-jank-benchmark steady \
    "$work/$build/src" "$work/bin-$build"
done
for build in base updated
do
  trace="$work/trace-$build"
  mkdir "$trace"
  ln -s "$work/$build" "$trace/full"
  for dir in drivers fixture datalevin
  do
    ln -s "$work/$dir" "$trace/$dir"
  done
  sh "$tools/build-write-trace" "$trace" --sync
done
lib="$work/trace-base/trace-lib"
cc -std=c11 -O2 -I "$lib" "$tools/page-layout.c" "$lib/libdlmdb.dylib" -o "$work/page-layout"
python3 -B "$tools/page_layout.py" "$work/page-layout" > "$work/row-tail-native.csv"
python3 -B "$tools/matrix.py" "$work" trials pages base scalar updated datalevin --runs 2
for build in base updated
do
  trace="$work/trace-$build"
  python3 -B "$tools/matrix.py" "$trace" trials pages trace --runs 1
  python3 -B "$tools/write_trace.py" "$trace/trials"
done
echo 'trial,build,pass,updates,cpu_ns' > "$work/snapshots.csv"
export XDG_CACHE_HOME="$PWD/target/jank/cache"
for item in 1-base 1-scalar 1-updated 2-updated 2-scalar 2-base
do
  build=${item#*-}
  jank -O 3 --module-path "$work/$build/src:$work/drivers" \
    --target-dir "$work/bin-$build" --build-dir "$work/bin-$build/_cache/"* \
    -I "$PWD/target/jank/dlmdb/libraries/liblmdb" -l "$PWD/target/jank/libdlmdb.dylib" \
    run "$tools/apply_rows.jank" -- "$work/fixture/inputs" "${item%-*}" "$build" >> "$work/snapshots.csv"
done
```

Append `--verify` to each matrix command to check its saved run again.
The [recovery harness](../recovery/README.md#what-survived-a-restart)
separately checks ordinary unindexed updates across interrupted commits
and checkpoint restores.
