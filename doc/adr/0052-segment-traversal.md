# ADR-0052 · Traverse segmented columns during query execution

**[M40](../../ROADMAP.md#m40-segment-traversal)** · [Decision records](README.md)

## Why look at traversal?

[Segmented storage](0051-segmented-columns.md) allows an attribute
to exceed DLMDB's limit on a single value. It also changes how often
an operator has to set up a scan. In the [M39 trace](../../benchmarks/JOB-bench/results/M39/diagnostics/focus/per-query.csv),
JOB query 31c allocated 11 candidate masks for 66,658,304 IDs on
both layouts. On the segmented layout, 29 requests for column ranges
returned 410 slices. A single physical interval can be visited by
several operators in the same plan.

## Locate the first and last pieces

The [column view](../../src/javelin/columns.jank) stores disjoint
intervals in entity order. Find the first interval whose end reaches
the requested lower bound. If that interval starts above the upper
bound, the request lies in a gap. If the interval covers the upper
bound too, the scan needs only that piece.

For a longer scan, find the last intersecting interval. The internal
`piece-range` function returns the original vector and two indices.
The entity bounds are inclusive, while the second index points just
past the final piece. Each operator can now walk the same immutable
vector and clip the first and last intervals to its own mask.
Callers that need a collection of pieces still use `pieces-between`.

## Keep three offsets distinct

Suppose a mask covers entity IDs 100 through 119. A physical segment
starts at 96, but a transaction has replaced its first 12 cells with
an overlay. The first visible ID from the base segment is now 108.

| Address | Calculation for entity 108 | Offset |
| --- | --- | ---: |
| Candidate byte and count weight | 108 − 100 | 8 |
| Physical cell and presence bit | 108 − 96 | 12 |
| String in the local pool | Read the offset stored in cell 12 | Depends on the value |

An operator that starts its cell counter at the visible boundary
reads the wrong value. An operator that starts its weight counter
there credits the wrong entity. Keep the physical column, visible
interval and candidate mask together for the duration of the scan.
Borrowed addresses remain valid only inside the snapshot's read scope.

## Follow references in both directions

Suppose a query asks for films released in 2020 with a credit for Jo.
The planner can first restrict films by year. To filter credits,
`gather!` reads each credit's film ID and tests the corresponding film
candidate. To restrict the films to those with a surviving credit,
`scatter!` marks every film reached by those credits.

Both [operations](../../src/javelin/query/masks.jank) reuse the target
mask across source intervals. A target that already failed its own
filters must stay excluded. A target reached by any surviving source
must keep its mark until all intervals have contributed. Finishing the
scatter after each interval would discard matches from later intervals.

The inner loops read the source and target mask addresses once per
operation. For each interval they adjust the source address and look
up its physical reference width. Dense four-byte references can use
the existing SIMD loop. Sparse inputs and eight-byte references use
the scalar loop. Neither path needs a new mask object for each piece.

The [count executor](../../src/javelin/query/count_tree.jank) uses the
same range walk. It advances the source weights by the candidate offset
and accumulates incoming references in the same array across intervals.
String predicates and projected minima keep their existing handling
of local pools. A separate trial changing those loops produced no
consistent benefit across the six profiled queries.

## Measure the same work

Run the original and segmented IMDb snapshots on each revision.
Keep the Datalog forms, segment boundaries, query order and reference
answers fixed. Compare timings with tracing disabled. Use a separate
instrumented run to check plan selection, candidate domains and
physical traversal. Verify every answer against the original archive.

Some early runs took much longer immediately after switching files.
The [M40 study](../../benchmarks/JOB-bench/results/M40/README.md)
therefore uses two schedules. The first balances the four combinations
of build and layout across positions in each round. The second holds
one file fixed while alternating the builds. Both schedules include
every timed pass.

The [range tests](../../test/jank/segmented_columns.jank) compare the
index bounds against a linear scan, including gaps and intervals
changed by a transaction. The [mask tests](../../test/jank/mask_simd.jank)
compare both directions of a join with independently computed results
across clipped intervals with different reference widths. The
[regression suite](../../benchmarks/JOB-bench/results/M40/qa/README.md)
also checks reads across compaction and journal recovery.

## Decision on 19 December 2026

Use the indexed walk for presence and numeric filters, reference
joins and weighted counts. Keep the existing string loops.

The six profiled queries made the same 136 range requests across
1,540 slices in [M39](../../benchmarks/JOB-bench/results/M40/diagnostics/m39-focus/per-query.csv)
and [M40](../../benchmarks/JOB-bench/results/M40/diagnostics/m40-focus/per-query.csv).
Query 31c still traversed 410 slices and allocated the same 11 masks.
Its median on segmented columns fell from 51.82 ms to 46.24 ms.

Across four balanced rounds the median time for all 113 queries on
segmented columns fell from 4.095 s to 3.854 s. On the original layout
the median rose from 3.895 s to 4.263 s. Two of the four M40 passes
on that file read over 200 MiB each from disk.

With each file held fixed, the median on the original layout rose
0.6% (3.899 s to 3.923 s). The median on segmented columns fell from
4.123 s to 3.862 s, with lower per-query medians for 107 of the
113 queries. The median peak physical footprint on that layout
was about 233 MiB in both builds. These measurements cover the
IMDb snapshot. The larger synthetic capacity result belongs to M39.
