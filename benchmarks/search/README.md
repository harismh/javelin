# Reopening Datalog search indexes

Saving indexes sped up opening the database by **5.4× for text, 98.6×
for vectors and 19.5× for both together**. We divided the default open
time by the saved open time in each round and took the median of those
four ratios.
The clearest use case is reopening an existing vector collection.
The expensive part of maintaining it still falls on the writer in
this build. [M10 measures deferred rebuilds](rebuild.md).
[M11 measures bounded maintenance under sustained ANN reads and writes](sustained-vector.md).
[M12 measures incremental graph publication and its reopen cost](vector-persistence.md).
[M13 measures faster graph repair and deep-chain reopen](vector-replay.md).
[M14 measures incremental vector repair under local replica traffic](vector-replication.md).
[M15 measures faster vector maintenance and ANN under replica traffic](vector-maintenance.md).

## Fresh process results

The values below are medians of four rounds on December 16, 2026.
The text store held 4,096 documents. The vector store held 1,024
vectors. The mixed store held 1,024 entities with both a document and
a vector. Each store received one transaction changing eight entities
after the initial load. Combined times are medians of per-trial sums.
The open range spans the minimum and maximum across the four rounds.

| Workload | Build | Open (ms) | Open range (ms) | First queries (ms) | Combined (ms) | Footprint (MiB) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Text | Previous | 2,219.04 | 2,207.9–3,185.3 | 0.27 | 2,219.39 | 85.7 |
| Text | Default | 2,234.57 | 2,204.5–4,918.4 | 0.25 | 2,234.81 | 85.7 |
| Text | Saved | 413.24 | 409.3–816.3 | 0.23 | 413.47 | 85.1 |
| Text | Datalevin | 116.24 | 109.2–155.4 | 32.51 | 148.75 | 756.7 |
| Vector | Previous | 1,571.45 | 1,544.9–2,027.1 | 3.05 | 1,574.49 | 51.6 |
| Vector | Default | 1,605.29 | 1,515.6–2,041.0 | 2.16 | 1,607.45 | 51.6 |
| Vector | Saved | 16.49 | 15.9–20.7 | 3.23 | 19.55 | 39.7 |
| Vector | Datalevin | 89.90 | 86.9–106.8 | 26.00 | 115.90 | 759.5 |
| Mixed | Previous | 2,157.04 | 2,132.5–2,626.8 | 2.44 | 2,159.32 | 67.8 |
| Mixed | Default | 2,392.30 | 2,155.3–4,256.4 | 3.56 | 2,394.86 | 67.8 |
| Mixed | Saved | 117.54 | 111.6–134.2 | 2.07 | 119.56 | 67.7 |
| Mixed | Datalevin | 108.33 | 104.1–126.7 | 36.24 | 144.31 | 785.2 |

Datalevin opened the text store faster than either Javelin path. On
vectors, Javelin opened the store and completed the first lookup in
19.55 ms with saved indexes, compared with Datalevin's 115.90 ms. On
the mixed store, open and both searches took 119.56 ms and 144.31 ms,
respectively.

The default build slowed during the third mixed run. All four text
configurations took longer to open in round four than in any of the
first three. We kept every run. The cause is unknown. These
runs cannot establish whether M9 changed default open performance.

The physical footprint at open changed little for text and mixed data.
For vectors it fell from 51.6 to 39.7 MiB. The JVM process includes
the cost of loading Datalevin and Clojure. The numbers here cannot
separate that cost from the database.

## Preparing and changing the store

Each insert loads the whole fixture in one transaction. The save time
includes encoding and the journaled commit. Encoded bytes count just the
index payloads. Store bytes include the database, journal and any other
files in the directory. The edit changes eight existing entities in
one transaction. Dashes indicate work the driver did not request or a
metric it did not collect.

| Workload | Build | Insert (ms) | Save (ms) | Encoded (KiB) | Edit 8 (ms) | Store (KiB) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Text | Previous | 2,251.68 | — | — | 3.80 | 1,343.2 |
| Text | Default | 2,225.60 | — | — | 3.90 | 1,343.2 |
| Text | Saved | 2,227.98 | 27.75 | 511.2 | 3.96 | 2,383.9 |
| Text | Datalevin | 303.95 | — | — | 22.69 | 7,436.4 |
| Vector | Previous | 1,499.48 | — | — | 0.47 | 470.4 |
| Vector | Default | 1,523.99 | — | — | 0.47 | 470.4 |
| Vector | Saved | 1,521.54 | 6.41 | 110.9 | 0.55 | 710.7 |
| Vector | Datalevin | 103.89 | — | — | 10.00 | 1,269.9 |
| Mixed | Previous | 2,109.50 | — | — | 4.04 | 731.3 |
| Mixed | Default | 2,175.24 | — | — | 4.79 | 731.3 |
| Mixed | Saved | 2,081.69 | 13.62 | 238.2 | 4.25 | 1,228.2 |
| Mixed | Datalevin | 194.34 | — | — | 21.61 | 3,250.0 |

Saving increased the store size by 77% for text, 51% for vectors and
68% for mixed data. The journal and the database both retain the saved
payload. Datalevin inserted every fixture faster. Javelin completed
the eight edits faster on all three. These are single transactions,
so the measurements say little about sustained write throughput.

## When the graph changes

A final transaction updates 257 different vectors, crossing the
threshold of 256 entries in Javelin's delta. The mixed case leaves
text untouched. The driver verifies a new graph in every Javelin run
and a new persisted base in saved mode. Datalevin receives the same
transaction and uses its own index maintenance strategy.

| Workload | Build | Replace 257 vectors (ms) | Javelin WAL growth (KiB) |
| --- | --- | ---: | ---: |
| Vector | Previous | 1,678.30 | 24.2 |
| Vector | Default | 1,695.02 | 24.2 |
| Vector | Saved | 1,708.56 | 135.3 |
| Vector | Datalevin | 118.76 | — |
| Mixed | Previous | 1,782.88 | 49.3 |
| Mixed | Default | 1,904.01 | 49.3 |
| Mixed | Saved | 1,538.65 | 160.6 |
| Mixed | Datalevin | 114.95 | — |

The saved vector store added 135.3 KiB to its journal, compared with
24.2 KiB on the default path. The graph build itself is expensive
in both modes. With persistence enabled, the transaction took 1.71 s
on Javelin and 119 ms on Datalevin. The next experiment should move
graph construction outside the writer and measure the remaining pause.

[Individual trials](results/trials.csv) · [Medians](results/summary.csv) ·
[Build fingerprints](results/hashes.json)

## What the clock covers

Each [trial](benchmark.py) creates a disposable store, closes it, then
opens it in a **fresh process**. The operating system can cache file
pages. This measures a process restart on the same machine, with no
cache flush. Runtime startup and namespace loading finish before the
timer starts. There is no warm-up query.

The [shared workload](reopen_workload.cljc) runs on four configurations.

| Configuration | Source and behavior |
| --- | --- |
| Previous | [Javelin at c2d1d4a6](https://github.com/harismh/javelin/tree/c2d1d4a60b4bf2677f5f35e1d539db6b2ae21d8c) rebuilds from rows. |
| Default | M9 with no save call uses the same strategy. |
| Saved | The same M9 binary calls `d/persist-search-indexes!` once after insertion. |
| Datalevin | [Original Datalevin at fc56446e](https://github.com/datalevin/datalevin/tree/fc56446e29e0384e4ce5e373c29b6c524c263255) uses its own text and vector indexes. |

Both engines use a local journal with strict durability. Datalevin runs
with background sampling disabled. Every indexed attribute has
`:db/noindex true` so the benchmark can isolate search from ordinary
value indexing. Javelin uses its default memory snapshots.

1. Prepare all documents before timing one insert transaction. Each
   text value contains common words and varying studio, score and title
   tokens. Each vector has eight deterministic double components. Time
   any explicit save separately. Then replace the first eight documents
   in one transaction. Check the answers before closing.
2. Start a new process. Time `d/create-conn` through the first dereference
   of the connection. Pause the child while the parent samples its macOS
   physical footprint with `proc_pid_rusage`. This is a single observation
   of the whole process, including the runtime. It measures neither peak
   memory nor the size of the index alone.
3. Resume the child and time the first search calls. The text query must
   find only document 1 for the replacement word. The nearest-neighbor
   query must return document 1 for its updated vector. Mixed runs execute
   both in that order. The combined time adds the two measured intervals
   within each trial, excluding the sampling pause. Datalevin can defer
   work until first use. Javelin ranks exactly by default. Matching a
   single vector here establishes neither approximate recall nor general
   search throughput.
4. Outside those timers, check the fact count, the absence of the old
   word, Javelin index origins and the eight markers on each saved
   attribute. Then measure a separate vector update large enough to
   replace the graph. Verify the new vector, graph identity and, in saved
   mode, the replacement generation ID. Journal growth measures the
   change in Javelin's WAL length from before reopen through close.
   The directory size uses logical file lengths after preparation.

The Mac has a 14-core Apple M4 Pro, 24 GiB of memory and macOS 27.0.1.
Javelin used jank 0.1-alpha with `-O 3` and DLMDB with 16 KiB pages.
Datalevin used Clojure 1.12.6 and GraalVM CE OpenJDK 25.0.2. Each round
runs text, vector and mixed stores in that order. The first round uses
the configuration order above. Each successive round moves the first
configuration to the end. Trials run one at a time.

## Reproduce

Run from the Javelin root with the [native build prerequisites](../../examples/jank/README.md#build-and-run),
Clojure CLI and a JDK capable of compiling the original Datalevin checkout.
The historical commits must be present locally.

```sh
set -eu
work=$(mktemp -d)
mkdir "$work/previous" "$work/datalevin"
git archive c2d1d4a60b4bf2677f5f35e1d539db6b2ae21d8c src | tar -xf - -C "$work/previous"
git archive fc56446e29e0384e4ce5e373c29b6c524c263255 | tar -xf - -C "$work/datalevin"
(cd "$work/datalevin" && clojure -T:build compile-java)
script/build-jank-dlmdb
script/build-jank-benchmark search-base "$work/previous/src" "$work/base-bin"
script/build-jank-benchmark search src "$work/current-bin"
python3 -B -m unittest discover -s benchmarks/search
python3 -B benchmarks/search/benchmark.py \
  --previous "$work/base-bin/reopen-base" --binary "$work/current-bin/reopen-bench" \
  --datalevin "$work/datalevin" --rounds 4 --text-rows 4096 --vector-rows 1024 \
  --out "$work/results"
```

See [ADR-0022](../../doc/adr/0022-persistent-search-indexes.md) for the
format and [the failure cases](../../test/jank/search_persistence.jank)
for recovery, compaction and replica checks.
