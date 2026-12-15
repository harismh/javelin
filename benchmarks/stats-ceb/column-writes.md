# Column writer latency and memory

On the [255-commit STATS-CEB replay](transactions.md#column-writer), the
paged writer spent **9.19 s** committing edits, down from **14.14 s**
in the [previous paged build](paged-queries.md). The 95th percentile
for a full batch fell from **66.5 ms to 46.1 ms**. Peak physical footprint
fell in both trials but remained above the contiguous writer.

| Build | 255 commits | Median batch | p95 batch | Peak footprint | Read at 25% | Read after compaction |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Contiguous `afc0d3ec` | 12.81 s | 53.5 ms | 61.2 ms | 290 MiB | 529 ms | 525 ms |
| Paged `78d1ef84` | 14.14 s | 59.0 ms | 66.5 ms | 367–369 MiB | 507 ms | 503 ms |
| Paged with writer and allocator changes | 9.19 s | 39.5 ms | 46.1 ms | 334–351 MiB | 513 ms | 507 ms |
| [Datalevin 1.2.11](results/2026-12-13/transactions) | 14.25 s | 56.2 ms | 61.5 ms | 3,793 MiB | 5,290 ms | — |

We averaged the two Javelin trials for each timing and rounded both
footprint peaks to the nearest MiB. The Datalevin figures come from
the original recording. Its ordinary transaction API returns full
reports, while the Javelin column writer acknowledges edits to existing
entities. The replay measures one writer and scattered changes. It does
not measure concurrent throughput or journal durability.

## Isolating the costs

Three diagnostic builds used the same trace once each. Range lookups
account for the largest observed improvement in commit time. Skipping
the full transaction report on eligible writes reduced the time further.

| Changes from `78d1ef84` | 255 commits | p95 batch | Peak footprint |
| --- | ---: | ---: | ---: |
| [View allocation only](results/2026-12-15/column-writes/arena-only) | 14.58 s | 67.0 ms | 335 MiB |
| [Range lookup only](results/2026-12-15/column-writes/lookup-only) | 10.98 s | 53.8 ms | 355 MiB |
| [Both, still building full reports](results/2026-12-15/column-writes/both-test) | 10.86 s | 53.0 ms | 334 MiB |

The [first trial](results/2026-12-15/column-writes/final-a/javelin-events.csv)
shows why peak and retained memory differ. At the 10% checkpoint,
the writer used 297.5 MiB around the last commit and 333.7 MiB when
the view opened. At 25%, the process used 249.2 MiB when the last
view opened and 212.9 MiB after it closed. The second run ended
that checkpoint at 218.7 MiB. The two earlier paged runs ended it at
270 and 293 MiB, and the contiguous runs at 215 and 216 MiB.

Opening a view at 25% took 11.4 ms, up from 9.8 ms. A complete read
took about 6 ms longer on average. With only two trials, these small
differences warrant checking on longer runs.

## Allocation experiments

Four additional runs kept the writer changes and varied how the overlay
allocated its buffers. The first grouped fixed-width values and bitmaps
by attribute. The others used zeroed heap blocks with different minimum
sizes. Each row below is a single diagnostic run. The last column covers
compaction and the subsequent reads.

| Allocation strategy | Peak through 25% | After the last read at 25% | Compaction stage peak |
| --- | ---: | ---: | ---: |
| [By attribute](results/2026-12-15/column-writes/column-test) | 333 MiB | 241 MiB | 244 MiB |
| [4 MiB heap blocks](results/2026-12-15/column-writes/heap-4) | 344 MiB | 232 MiB | 242 MiB |
| [16 MiB heap blocks](results/2026-12-15/column-writes/heap-16) | 307 MiB | 297 MiB | 317 MiB |
| [1 MiB heap blocks](results/2026-12-15/column-writes/heap-1) | 401 MiB | 295 MiB | 296 MiB |

We kept private mappings. The 16 MiB heap blocks had the lowest peak
through 25%, but their process still used 297 MiB at the end of that
checkpoint. The two mapped runs were down to 213–219 MiB and peaked
at 227–234 MiB during the compaction stage.

## What changed

The [column writer](../../src/javelin/columns/transactional.jank) used
to look up every requested entity in every column. It now sorts the batch's
distinct IDs once and finds the slice that overlaps each column's inclusive
ID range. A bitmap still determines which cells exist. A persisted row
replacement, including an empty row for a deletion, takes precedence over
the imported cells.

For explicit scalar edits, [transaction processing](../../src/javelin/transaction.jank)
uses the same value checks and add or retract rules as ordinary writes.
The writer records the affected entity and attribute pairs. The delta
code compares each pair's initial and final values. The public receipt
still contains only a revision and a count of changed entities. Typed
tuple schemas use the general transaction path, as do ordinary connections.

The [overlay](../../src/javelin/columns/overlay.jank) now packs private
values, occupancy bitmaps and pools into anonymous mappings. It reserves
at least 1 MiB per block and touches the bytes needed for the edit.
Each view releases its mappings on callback exit, including exceptions.
Compaction releases them after each page. The copy counters measure
logical buffer sizes. They exclude alignment, unused virtual address
space, runtime allocations and DLMDB pages.

## Method

Each run uses a fresh process and store on an Apple M4 Pro running macOS,
with jank 0.1-alpha compiled at `-O 3`. Paged builds use 65,536 IDs per
page. The [transaction trace](transactions.md#column-writer) edits 257,460
distinct entities in 255 commits. Write time sums the calls to
`transact-columns!`, excluding batch decoding, view setup, queries,
verification and compaction. Latency statistics use the 250 full batches
of 1,024 edits. Each read measurement is the median of three timed passes after
one warm-up. Each pass opens a fresh view and runs 146 counts.

The [driver](transactions.py) samples macOS physical footprint every
100 ms from launch through the 25% checkpoint. Compaction is measured
separately. With `--events` it also samples when it receives a marker
from the child process. These observations can lag the marker. They
help locate changes in memory use and stay out of the reported peak.

The first sequence ran [contiguous](results/2026-12-15/column-writes/flat-a),
[paged](results/2026-12-15/column-writes/base-a), the three diagnostic
builds in table order and the [combined build](results/2026-12-15/column-writes/final-a).
The second ran [combined](results/2026-12-15/column-writes/final-b),
[paged](results/2026-12-15/column-writes/base-b) and
[contiguous](results/2026-12-15/column-writes/flat-b) in reverse order.

Each recording matched the saved Datalevin answers on 2,628 timed counts
and 438 more after compaction. At 25%, 121 of the 146 answers differed
from the original data. The separate [mixed edit run](results/2026-12-15/column-writes/mixed)
matched all 9,344 counts including warm-ups and the [original page and
copy counts](pages.md#page-size) across four page sizes.

## Reproduce

Start with [prepared inputs](README.md) and a fresh run directory.

```sh
script/build-jank-benchmark transactions
python3 -B benchmarks/stats-ceb/transactions.py prepare target/jank/column-writes
python3 -B benchmarks/stats-ceb/transactions.py javelin target/jank/column-writes \
  --lazy --events
python3 -B benchmarks/stats-ceb/verify_transactions.py target/jank/column-writes \
  --datalevin benchmarks/stats-ceb/results/2026-12-13/transactions
```

Use `--binary` to run an isolated build as in the
[paged query comparison](paged-queries.md#reproduce). To check an
archived run, pass its directory to the verifier in the last command.
