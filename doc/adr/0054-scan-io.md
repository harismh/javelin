# ADR-0054 · Read large columns efficiently

**[M42](../../ROADMAP.md#m42-scans-of-data-larger-than-ram)** · [Decision records](README.md)

## Which pages does a scan need?

A query that counts credits on recent films can skip a whole segment
if the newest film in it is too old. A query that tests every credit
for a missing value may need every page of a presence bitmap. These
two scans benefit from different read patterns, even on the same
immutable revision.

The [M41 join](0053-query-locality.md#how-to-check-the-decision) makes
the difference measurable. It tests 32 numeric columns on each side
of a reference join. The predicate requires every value to be nonzero.
Every large segment contains zeros and nonzeros, so its bounds cannot
settle the predicate. The [original run](../../benchmarks/JOB-bench/results/M41/README.md#combined-out-of-core-join)
read 73.08 GiB from disk in 418 seconds, about 179 MiB/s across the
whole query. That rate includes filtering and following references.

## Does the mapping policy matter?

M41 opened a [standalone transactional column reader](../../src/javelin/store.jank)
with `MDB_NORDAHEAD`. DLMDB uses this flag to request random access
for the mapping. A point lookup can use a single page. A dense scan
may soon need the next several thousand pages in order.

The [read-ahead experiment](../../benchmarks/JOB-bench/results/M42/diagnostics/readahead/)
used one M41 executable. It changed just that flag before opening the
same revision and checked the flags on the native handle. The query
counted 147,250,014 matching rows on the source side in both runs.

| Mapping policy | Elapsed time | Disk reads | Peak physical footprint |
| --- | ---: | ---: | ---: |
| Operating system default | 83.33 s | 36.25 GiB | 138.3 MiB |
| M41 with `MDB_NORDAHEAD` | 118.53 s | 36.25 GiB | 138.1 MiB |

The default saved 29.7% in this pair while reading almost exactly
the same number of bytes. A [prototype](../../benchmarks/JOB-bench/results/M42/diagnostics/pilot/)
kept the M41 mapping policy and requested just the ranges needed by
the scan. It completed the same count in 73.35 s. These are single
observations at revision 11. The test reads one side of the eventual
join, so it cannot tell us how much a different join block size helps.

## Request pages for the next dense interval

Keep the existing policy for the shared mapping. A query that needs
to stream data can ask the operating system to fetch a bounded range
with `MADV_WILLNEED`. A reader doing point lookups on the same store
continues to follow its usual path.

The [scan policy](../../src/javelin/query/scan_access.jank) makes this
decision after the operator has checked the segment bounds. For
example, a [reference join](../../src/javelin/query/local_join.jank)
first discards blocks whose references cannot reach any selected
target. For a surviving interval of at least 65,536 rows, it samples
64 positions in the candidate mask. At least 48 must be live for the
reader to request pages. The sample affects only the request. The
query still tests every candidate needed to establish the answer.

For [numeric filters](../../src/javelin/query/masks.jank), a positive
range has to cover at least a quarter of the segment's known value
span. This heuristic estimates how much of the interval may survive.
It cannot tell how the values are distributed. For a
[string inequality](../../src/javelin/query/text_scan.jank), the
reader can request the array of offsets. It makes no assumptions
about the order of the strings in the pool.

Each request covers between 256 KiB and 32 MiB of values in a borrowed
column. Compute the byte offset from the physical segment's original
start, even when an edit clips the visible interval. Check the range
against the mapping before aligning the start to an operating system
page. The first or last page can also contain neighboring values.

## Size the join block separately

The [packed join](0053-query-locality.md#when-to-use-the-packed-join)
keeps one bit per covered target ID and, for a target projection, a
second bit per ID reached by a matching source. Those bytes stay live
across blocks. The masks used to scan a block can be released as soon
as its results have been folded into the count or minima.

The planner starts with 1,048,576 rows for ordinary joins. It considers
larger blocks when the two sides together have at least eight required
attributes, the columns are at least three quarters occupied and the
filters permit a broad scan. For these plans, allow up to 32 MiB per
value array and 1 GiB across the arrays on the wider side. Use an
eight-byte estimate for a segmented column whose cell width can vary.
The executor reads these mapped values in place.

Next subtract the packed selections and interval descriptors from
the 256 MiB join budget. Limit the row count to what the remaining
space can hold in simultaneous mask buffers. Round down to a multiple
of 4,096. If even one such block would exceed the budget, use the
existing windowed join. This avoids allocating millions of tiny
masks when a large target selection consumes nearly the entire budget.

`d/explain` separates `:fixed-bytes` and `:scratch-bytes` and shows
the chosen `:block-rows`. For example, the [64-column count](../../benchmarks/JOB-bench/results/M42/combined/out-of-core-join-m42-0.ednl)
reads 32 payload attributes and a reference on the source side.
Dividing 1 GiB by 33 × 8 bytes per row and rounding down to a multiple
of 4,096 gives **4,063,232 rows per block**.

| Part of the plan | Estimated bytes |
| --- | ---: |
| One bit for each of 152 million targets | 19,000,000 |
| Two interval descriptors | 256 |
| Two masks of one byte per row | 8,126,464 |
| **Total** | **27,126,720** |

That estimate covers the join's working memory. The process also
uses memory for the runtime and the rest of the query. In this run
its [peak physical footprint](../../benchmarks/JOB-bench/results/M42/combined/out-of-core-join-m42-0.memory.json)
was 128.0 MiB. Peak resident memory reached 6.36 GiB, including pages
of the mapped database.

## How much data did each query read?

Both builds opened [the same file](../../benchmarks/JOB-bench/results/M42/storage.json).
The new plan improved the rate at which the query consumed the data.
It read almost as many bytes as the previous plan.

| Query | M41 | M42 | Disk reads on M41 / M42 |
| --- | ---: | ---: | ---: |
| [64-column join](../../benchmarks/JOB-bench/results/M42/combined/) | 281.00 s | 62.08 s | 73.09 / 73.06 GiB |
| [Same join with a rank filter](../../benchmarks/JOB-bench/results/M42/wide-range/) | 58.16 s | 12.66 s | 10.43 / 10.51 GiB |
| [Source alone](../../benchmarks/JOB-bench/results/M42/scans/payload-source-broad-m42-0.ednl) | 125.57 s | 75.35 s | 36.29 / 36.27 GiB |
| [Target alone](../../benchmarks/JOB-bench/results/M42/scans/payload-target-broad-m42-0.ednl) | 148.07 s | 89.82 s | 36.27 / 36.26 GiB |

The rank filter limits the targets to the first 19 million of 152
million entities. Both builds counted 18,109,386 matches. A separate
[execution trace](../../benchmarks/JOB-bench/results/M42/diagnostics/final-access/wide-prefix-join-m42-access-trace.ednl)
shows that M42 could skip 127,620,608 source rows before filtering.
The operating system accepted 491 read-ahead requests. It can choose
how many pages to fetch for each request, so the table uses sampled
physical reads to measure traffic.

Each time covers a single query in a fresh process. The M42 build ran first
for the full join and the target, second for the other two. The
operating system could retain pages between runs. The M41 join took
281 s in this comparison and 418 s in the earlier study, so use the
matched pair for the **4.53×** speedup.

The [SQL comparison](../../benchmarks/JOB-bench/results/M42/README.md)
shows why file format matters. The 64 payload columns repeat every
1,024 values. DuckDB stored them with bit packing by default. Its
single-threaded join read 19.67 GiB in 51.87 s. With compression
disabled, it read 79.27 GiB in 193.19 s. Javelin reads the mapped
native values directly. The storage savings from compression will
depend on the distribution of the values.

## How do block size and read-ahead interact?

In a [separate check](../../benchmarks/JOB-bench/results/M42/diagnostics/ablation/),
we varied the block size and the read-ahead request on the join with
a rank filter. All four runs counted 18,109,386 matches and read
10.44–10.52 GiB from disk.

| Build | Rows per block | Read-ahead | Time |
| --- | ---: | --- | ---: |
| M41 | 1,048,576 | Off | 57.85 s |
| M42 | 4,063,232 | On | 11.19 s |
| M42 with smaller blocks | 1,048,576 | On | 9.15 s |
| M42 with requests disabled | 4,063,232 | Off | 51.35 s |

At the same block size on M42, read-ahead made the largest difference.
Smaller blocks were fastest here. Each variant ran once. The best
size can depend on how much data a filter rules out.

Why can one table take longer than the join? Both single-table counts
use the [windowed plan](../../src/javelin/query/reduce_tree.jank).
Here a window usually spans a physical segment of about eight million
rows. One 32 MiB request covers only the first 4,194,304 eight-byte
values in a dense interval. Across 32 columns and 19 large segments
per column, the reader can request at most **19 GiB of 36.24 GiB**
of values. In the packed join a block fits in one request per column
unless a segment boundary splits the block.

A [diagnostic run](../../benchmarks/JOB-bench/results/M42/diagnostics/slice/source-4m.ednl)
limited the single-table iterator to 4,194,304 rows per window. The
operating system accepted requests covering 99.92% of the source
payload. Counting the same 147,250,014 rows took 34.92 s instead
of 75.35 s, with 4% fewer physical reads by volume. This override
applied only to the diagnostic process. A general policy would also
need to handle narrower values, sparse edits and selective filters.

## What must stay true?

- A reader uses only the physical intervals visible at its revision.
  An edit can split one segment into two visible pieces with a
  replacement page between them.
- The result is independent of which pages are resident. A failed
  read-ahead request must leave the ordinary scan available.
- A query owns its masks and selection bits. It can borrow addresses
  from a mapping only while it holds the corresponding read lease.
- The same Datalog form works for point lookups, selective filters and
  broad scans without a storage hint from the caller.

The [scan tests](../../test/jank/scan_access.jank) check dense and
sparse masks, mixed cell widths, extreme integer bounds and clipped
byte ranges. The [join tests](../../test/jank/local_join.jank) cover
shrinking a block and falling back when the packed selection would
leave too little memory. The [regression suite](../../benchmarks/JOB-bench/results/M42/qa/README.md)
also exercises recovery and compares generated queries with the
general evaluator.

On a copy of the same store, a writer changed a reference while a
[reader counted matches](../../benchmarks/JOB-bench/results/M42/mixed/m42-concurrent.ednl).
The commit completed 167 ms into the 805 ms read. That reader still
counted 71,529,411 matches at revision 16. A new reader at revision 17
counted one fewer. This checks the visibility of the write during
a scan. Measuring sustained write throughput requires a longer test.
