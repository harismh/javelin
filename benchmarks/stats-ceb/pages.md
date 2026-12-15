# Sparse edits and typed pages

Javelin matched the Datalevin reference on **all 18,688 count checks**
across two runs in opposite page-size orders. Each run covers four sizes,
four stages and 146 queries with one warm-up and three timed passes per
stage. The [fixture](pages.edn) has nine edits.
We checked every affected cell against the requested value or absence
after the commit, after compaction and after closing and reopening the
store. All Javelin views retained typed columns.

## What changed

The original STATS-CEB data contains 4,945,922 integer and reference
facts. We added four fixture facts on existing IDs so both engines
could exercise strings, a double and a two-long tuple. These facts are
outside the 146 queries. Their presence left every published answer intact.

One transaction changes `postLinks/PostId`, `postLinks/CreationDate`,
`postLinks/LinkTypeId` and a dense `posts/Score`. It inserts a string
below the fixture column's first ID, replaces another with “東京”,
retracts a third, and changes the double and tuple. Datalevin 1.2.11
independently executed the same changes and the complete corpus.
Four answers changed, so reading the original columns would fail.

| Query | Original | After commit, compaction and reopen |
| ---: | ---: | ---: |
| 7 | 699,302 | 699,331 |
| 18 | 63,500 | 63,498 |
| 28 | 16,049,150 | 16,052,665 |
| 139 | 4,231,593 | 4,244,025 |

## Page size

Each configuration built eight private pages. The [old copy model](overlay-analysis.md#sparse-ranges-and-fallback)
requires 81,819,126 bytes for the three sparse columns alone, exceeding
the old 64 MiB limit. At 65,536 IDs the three columns copied **1,181,522
bytes**, a 98.6% reduction from the model. The dense page added 532,480
bytes and the fixture pages added 59. The following counts include
values, occupancy bitmaps and page-local pools.

| IDs per page | Sparse bytes | Dense bytes | All copied bytes per edited view | Peak private page bytes during compaction | Peak process footprint |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 4,096 | 83,282 | 33,280 | 116,621 | 33,280 | 266.3–272.4 MiB |
| 16,384 | 382,802 | 133,120 | 515,981 | 133,120 | 268.6–272.1 MiB |
| 65,536 | 1,181,522 | 532,480 | 1,714,061 | 532,480 | 267.9–268.1 MiB |
| 262,144 | 5,973,842 | 937,447 | 6,911,348 | 2,129,920 | 272.0–272.1 MiB |

A borrowed read holds all the changed pages for its callback. Compaction
streams one replacement at a time. Its peak above counts private native
page buffers. The process column also includes the runtime, patch
metadata, DLMDB and query working memory. The sampler reads macOS
physical footprint every 100 ms across the process lifetime and can miss
short peaks.

## Fresh reads

Times are in milliseconds. Each pair shows the ascending run followed
by the descending run. A full pass opens one fresh view and runs all
146 queries. View times and full passes show separate medians. Each run
times admission, compaction and reopening the writer once per size.
Admission loads both prepared column groups and opens the writer on a
pre-sized store. Input preparation is outside the timer.

| IDs per page | Admission | Edited view | Edited full pass | Compact | Compacted full pass | Reopen writer | Reopened full pass |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4,096 | 52.55 / 51.98 | 3.74 / 3.26 | 659 / 550 | 4.66 / 3.77 | 673 / 547 | 0.74 / 0.66 | 676 / 567 |
| 16,384 | 53.17 / 51.51 | 3.85 / 3.20 | 657 / 555 | 6.27 / 5.71 | 584 / 548 | 0.66 / 0.63 | 561 / 552 |
| 65,536 | 52.17 / 51.71 | 3.63 / 3.42 | 560 / 559 | 3.72 / 3.77 | 559 / 555 | 0.61 / 0.60 | 558 / 558 |
| 262,144 | 51.94 / 51.68 | 3.59 / 5.51 | 562 / 556 | 5.07 / 5.12 | 557 / 557 | 0.60 / 0.69 | 559 / 550 |

Each configuration used a fresh store and shared prepared inputs. The
operating system's file cache was uncontrolled. The 4,096-ID layout
consistently copied the fewest bytes, but its edited pass varied by
109 ms between runs. The two 65,536-ID passes differed by 1.4 ms.
We keep 65,536 as an experimental setting pending more workloads.

[Ascending run and reference](results/2026-12-15/pages) ·
[Descending run and reference](results/2026-12-15/pages-reverse)

## Transactional replay

We also replayed the [original 255 commits](transactions.md#column-writer)
twice at 65,536 IDs per page. These modify 257,460 entities through
integer edits and retractions on the unmodified STATS-CEB input. Each
replay matched Datalevin on 2,628 timed counts before compaction and
438 after, plus warm-ups. At 25% updated, 121 of 146 answers changed.

| Measurement | [Paged run 1](results/2026-12-15/replay) | [Paged run 2](results/2026-12-15/replay-repeat) | [Previous column writer](results/2026-12-13/transactions/column-writer) | [Datalevin](results/2026-12-13/transactions) |
| --- | ---: | ---: | ---: | ---: |
| Load prepared input | 308 ms | 50 ms | 298 ms | 5,140 ms |
| Total time in 255 commits | 16.019 s | 15.137 s | 12.892 s | 14.252 s |
| Peak process footprint through 25% | 354 MiB | 353 MiB | 308 MiB | 3,793 MiB |
| Fresh view at 25% | 10.17 ms | 10.04 ms | 7.30 ms | 0.002 ms |
| Fresh view and 146 counts at 25% | 683 ms | 684 ms | 532 ms | 5,290 ms |
| Compact | 147 ms | 150 ms | 145 ms | — |
| Fresh view and 146 counts after compaction | 687 ms | 677 ms | 525 ms | — |

The paged writer regressed on this workload. Before any edits the
two passes took 544 ms each, compared with 522 ms previously. At 25%
the gap widened to about 152 ms. Only about 3 ms of that difference
was view setup. The gap persisted after compaction. A
[follow-up experiment](paged-queries.md) measures changes to scans and
joins over many page boundaries. The original comparison
uses archived December 13 baselines. It cannot isolate the cost of
page boundaries from other changes between builds. Datalevin builds
indexes at admission and returns full reports. The Javelin column writer
loads prepared columns and returns acknowledgements.

## Reproduce

Use the [prepared inputs](README.md) and compiled Datalevin source at
`fc56446e29e0384e4ce5e373c29b6c524c263255`. The JVM driver runs the two
reference passes without caching. Its timings serve only to check the
answers. The Javelin measurements used optimized jank 0.1-alpha on an
Apple M4 Pro running macOS.

```sh
script/build-jank-benchmark transactions
python3 -B benchmarks/stats-ceb/pages.py run target/jank/pages --tree "$DATALEVIN_TREE"
mkdir -p target/jank/pages-reverse
cp target/jank/pages/reference.csv target/jank/pages-reverse/
python3 -B benchmarks/stats-ceb/pages.py run target/jank/pages-reverse --descending
python3 -B benchmarks/stats-ceb/pages.py verify benchmarks/stats-ceb/results/2026-12-15/pages
python3 -B benchmarks/stats-ceb/pages.py verify benchmarks/stats-ceb/results/2026-12-15/pages-reverse
```

The verifier needs only Python and the recorded results. To reuse the
JVM reference, copy `reference.csv` into a fresh directory and omit
`--tree`. For the transactional replay, use a fresh directory for
each recording and the original Datalevin reference.

```sh
python3 -B benchmarks/stats-ceb/transactions.py prepare target/jank/m1-replay
python3 -B benchmarks/stats-ceb/transactions.py javelin target/jank/m1-replay --lazy
python3 -B benchmarks/stats-ceb/verify_transactions.py target/jank/m1-replay \
  --datalevin benchmarks/stats-ceb/results/2026-12-13/transactions
```
