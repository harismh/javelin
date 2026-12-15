# Scans and joins after column edits

The [first paged replay](pages.md#transactional-replay) exposed a
slowdown on edited columns that persisted after compaction. The
[255-commit workload](transactions.md#column-writer) changes an integer
or a date on 257,460 entities, spread across eight attributes. Each pass
opens one typed view and runs the 146 STATS-CEB counts.

At 25% changed rows the optimized paged build took **530 ms**, down
from **681 ms** for M1. The contiguous writer took **546 ms** on the
same trace. The improvement held after compaction. Writes and peak
footprint still cost more than the contiguous baseline. A
[follow-up replay](column-writes.md) isolates both costs.

## Measurements

Each time below includes one fresh view and all 146 counts, in
milliseconds. We show the mean of two runs. Each run reports the
median of three timed passes after a warm-up.

| Changed rows | Contiguous | M1 paged | Optimized paged |
| ---: | ---: | ---: | ---: |
| 0% | 523.5 | 535.4 | 517.3 |
| 0.1% | 523.9 | 645.6 | 516.6 |
| 1% | 525.0 | 674.6 | 517.1 |
| 5% | 535.1 | 673.4 | 524.0 |
| 10% | 538.0 | 683.2 | 516.8 |
| 25% | 545.7 | 680.6 | 530.4 |
| After compaction | 550.7 | 674.3 | 523.7 |

| Other costs | Contiguous | M1 paged | Optimized paged |
| --- | ---: | ---: | ---: |
| Open view at 25% | 8.27 ms | 10.25 ms | 9.98 ms |
| Time in 255 commits | 13.70 s | 15.14 s | 15.28 s |
| Compact | 148 ms | 150 ms | 152 ms |
| Peak physical footprint through 25% | 291–292 MiB | 353–370 MiB | 357–371 MiB |

The footprint range gives both process peaks, sampled every 100 ms.
The two optimized runs took 528.4 and 532.4 ms at 25%, compared with
688.6 and 672.5 ms for M1. Two trials support the observed recovery
on this trace. They give limited evidence for a speed advantage over
contiguous columns.

We used an Apple M4 Pro, macOS and jank 0.1-alpha with `-O 3`. Each
run started a new process and a fresh store. The first sequence used
the [contiguous writer](results/2026-12-15/paged-queries/flat-a)
at `afc0d3ec`, [M1](results/2026-12-15/paged-queries/paged-a) at
`493e647a`, a [diagnostic build](results/2026-12-15/paged-queries/scan-a)
and the [optimized writer](results/2026-12-15/paged-queries/fix-a).
The second sequence reversed the three main builds, starting with
[optimized](results/2026-12-15/paged-queries/fix-b), followed by
[M1](results/2026-12-15/paged-queries/paged-b) and
[contiguous](results/2026-12-15/paged-queries/flat-b). Both paged
implementations used 65,536 IDs per page.

Every run matched the [recorded Datalevin 1.2.11 answers](results/2026-12-13/transactions)
on all 2,628 timed counts and the 438 additional counts after compaction.
The reference run took 5,290 ms at 25%. It used ordinary transactions
with full reports. The Javelin column writer acknowledges explicit edits.

The mixed-edit fixture also passed all 18,688 checks, including warm-ups,
across four page sizes measured in [ascending](results/2026-12-15/paged-queries/fix-pages)
and [descending](results/2026-12-15/paged-queries/fix-pages-reverse)
order. Both runs matched the earlier copy counts and verified all nine
edits after commit, compaction and reopen.

## Where the time went

The fresh comparison between the contiguous writer and the first paged
build put the largest increase in queries that filter on
`:postLinks/CreationDate`. The attribute has only 11,102 values across
more than 3.3 million possible entity IDs. A lower and an upper bound on
the same date could each trigger another walk over the column's pages.
At 25% changed rows, the sum of the 20 individual query medians was
116 ms for contiguous columns, 194–199 ms for M1 and 113–114 ms for
the optimized build. These sums exclude view setup.

The [scan implementation](../../src/javelin/query/masks.jank) now reuses
an ordered list of visible intervals for the lifetime of a borrowed
column. A scan skips intervals outside its range. The presence bitmap
and numeric comparisons update the same mask using offsets into that
mask. A deleted interval still hides the original values. Compaction
discards the cached list before writing any page.

The [planner](../../src/javelin/query/semijoin.jank) combines adjacent
lower and upper bounds on the same numeric attribute when both are
inclusive or both are strict. The executor computes the bounds once and
checks each candidate in a single pass. It can reuse the presence check
already performed for the node's required attributes.

For a [compiled count branch](../../src/javelin/query/count_tree.jank),
each intersection of the filter and presence pages contributes to the
same parent counts. With a contiguous reference column, a page boundary
no longer forces a separate array of weights for the child. A paged
reference can have different integer widths in different intervals and
still uses the general weighted join.

The diagnostic build with interval reuse and direct presence checks
alone took 618 ms for a complete pass at 25%. That single observation
helped identify remaining work on predicates and joins.

## Reproduce

Use the [prepared STATS-CEB inputs](README.md) and an optimized jank
build. Run the following from the repository root with a fresh directory
for each recording. The optional `--binary` argument selects a separate
build without changing the data directory.

```sh
script/build-jank-benchmark transactions src target/jank/paged-build
python3 -B benchmarks/stats-ceb/transactions.py prepare target/jank/paged-run
python3 -B benchmarks/stats-ceb/transactions.py javelin target/jank/paged-run \
  --lazy --binary target/jank/paged-build/transaction-bench
python3 -B benchmarks/stats-ceb/verify_transactions.py target/jank/paged-run \
  --datalevin benchmarks/stats-ceb/results/2026-12-13/transactions
```

The verifier checks the input and edit hashes, revision and fact counts,
each answer, and the compacted view. The column writer also checks each
batch's changed cells at the next checkpoint outside the timed pass.
The [mixed edit test](pages.md) separately covers reference, string,
double and tuple changes and verifies the reopened store.
