# ADR-0055 · Size dense scan windows in bytes

**[M43](../../ROADMAP.md#m43-adaptive-scan-planning)** · [Decision records](README.md)

## Why a smaller window can help

Each [read-ahead request](0054-scan-io.md) covers at most 32 MiB of
one column. Eight million 64-bit integers occupy about 61 MiB. A
reader that visits all eight million in one step can request only the
first part of that range. Splitting the step lets the reader request
the rest when it reaches that interval.

The same row limit would be wasteful for a column of four-byte
references. One request already covers 8,388,608 of those values.
The choice belongs in the physical plan. The application should be
able to run the same query after an edit or compaction.

## Separate planning from read-ahead

1. The [planner](../../src/javelin/query/scan_access.jank) estimates
   bytes per row across the attributes needed by one entity variable.
   It uses the widest segment for each attribute and allows eight
   bytes for an edited column. Limit each column to 32 MiB of logical
   values and the combined input to 1 GiB per window. These limits
   describe the input range. Only the masks, counters and other private
   state need working memory.
2. The [window iterator](../../src/javelin/query/reduce_tree.jank)
   follows the visible intervals of a required attribute. It can skip
   gaps where a binding would lack that fact. Each surviving entity
   belongs to one window. Counts add across windows and minima use the
   same ordering as a single scan.
3. Prune each physical interval against its bounds, then check the
   surviving mask before requesting pages. An edit can split an
   interval or replace it with a private page. Read-ahead can fail
   without changing which values the query reads.

For [counts](../../src/javelin/query/count_tree.jank) and general
minima, apply the new limit when each required column covers at least
three quarters of its ID range and every filter is a numeric range or
an inequality of the form `(not= ?v constant)`. An equality, a sparse
column or a small domain retains the existing plan. Inspect
`:preferred-access-plan` in `d/explain` for the selected `:window-rows`.

The [fused minimum](../../src/javelin/query/minimum.jank) can read a
pair of integer columns directly. Its paged kernel divides each
overlap into blocks, reported under `:kernel` as `:block-rows`. A
block whose output cannot improve the current minimum needs no reads.

Keep [packed joins](0053-query-locality.md) on their existing budget.
Splitting every input of a join independently can multiply the number
of window combinations and make the operator revisit the same data.

## Evidence

The [M42 experiment](../../benchmarks/JOB-bench/results/M42/README.md#single-table-slice-size-diagnostic)
changed one iterator in a diagnostic process. It establishes a candidate
window size for that store. The [sizing tests](../../test/jank/scan_access.jank)
cover heterogeneous widths and wide projections. The
[segmented query tests](../../test/jank/segmented_query.jank) force
small windows so that missing intervals and edits cross boundaries.

The same 85.10 GiB database provided a paired control. The input
manifest and DLMDB file both matched the archived M42 digests.

| Query | M42 | M43 | Answer |
| --- | ---: | ---: | ---: |
| 32 source predicates | 100.53 s | 31.25 s | 147,250,014 |
| 32 target predicates | 191.02 s | 31.00 s | 147,250,014 |
| Reference join across both sides | 62.67 s | 63.13 s | 144,875,020 |

In the [M43 study](../../benchmarks/JOB-bench/results/M43/README.md)
each scan switched from 16,777,216 rows per window to 4,194,304.
Physical reads differed by less than 0.03% within each pair. Sampled
peak physical footprint fell from about 154 MiB to 122 MiB. Clean
mapped pages can add substantially to resident memory.

The source pair ran M42 first, the target pair M43 first. Each build
ran once per shape. The earlier M42 diagnostic and the new M42 runs
show considerable timing variation. The packed join kept the same
4,063,232-row blocks in both builds.

The 13-column test used a different set of attributes. The median of
two runs per build went from 34.18 s to 12.60 s. All four executions
returned 150,070,318 matches. In a separate diagnostic run, visiting
39 windows instead of 20 increased the range covered by read-ahead
requests from 8.29 GB to 15.81 GB. These requests are advisory. The
operating system decides which pages to fetch.

All 113 JOB and 146 STATS-CEB answers matched in every pass.
Excluding warm-up, the [paired medians](../../benchmarks/JOB-bench/results/M43/evidence/relational.json)
changed by −0.13% and +0.38%. Some narrower queries changed direction
as the file cache warmed. A fresh process alone cannot reproduce a
cold disk read.

In the [warm recheck](../../benchmarks/JOB-bench/results/M43/README.md#targeted-resident-recheck)
M43 took 19% longer for a target prefix and 48% longer for a fused
minimum at the median. M43 read more bytes in both pairs. Even the
minimum pair with less than 1 MB of disk reads per build went from
194 ms to 258 ms. Additional work to request pages can cost time
when they are already in memory.
