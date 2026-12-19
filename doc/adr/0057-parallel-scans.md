# ADR-0057 · Split a reduction within one read transaction

**[M45](../../ROADMAP.md#m45-parallel-query-execution)** · [Decision records](README.md)

## Divide the input

A count over one entity variable has a useful property. Once the
planner establishes that each entity contributes at most one match,
the count for IDs 1–100 is the sum of the counts for 1–50 and 51–100.
A minimum can likewise combine the smallest qualifying values. An
empty range contributes no value, even if another range contains
the largest representable integer.

Keep the [scan window](0055-adaptive-scans.md) as the unit of work
owned by the query. Split a suitable range into disjoint intervals
and let workers produce private partial answers. Combine them in
interval order. A projection with duplicate elimination across
intervals would need a different proof before applying this rule.

The [planner](../../src/javelin/query/parallel_scan.jank) checks the
intersection of the required columns. The initial threshold is
1,048,576 positions and at least 75% coverage per column. Only
single-valued columns qualify. Comparisons use signed integers.
Equality, optional projections and joins keep their existing paths.
The planner checks these conditions against the current snapshot.

## When to keep a column scan

The first version visited several columns for each qualifying row.
That works well when their pages are resident. A dense 32-column
query over the raw store had to fetch about 39 GB. The
[initial comparison](../../benchmarks/JOB-bench/results/M45/evidence/raw-source.json)
took 26.82 s with the M44 column scan, 348.45 s with one worker in
the new loop and 49.69 s with eight. Splitting the work helped the
new loop, yet the column scan was still faster.

Estimate the input after pruning before selecting the parallel loop.
First bound the values and bitmaps over the shared ID range. If the
bound is large, walk the intersecting physical segments and exclude
those whose statistics rule out a match. Use stored sizes for encoded
values. A column used only to require a fact can contribute just its
presence bitmap. Stop as soon as the estimate exceeds the budget.

Allow up to half the host's physical memory, with a 512 MiB allowance
when its capacity is unknown. Larger reads retain the existing
[windowed column scan](0055-adaptive-scans.md). The estimate describes
which input pages the query might visit. It cannot tell whether
another process has evicted them or how much free memory remains.

With the check in place, the raw query used 4,194,304-row column
windows and took 27.67 s. The paired M44 control took 27.26 s.
A range predicate on a different column let the planner eliminate
most of the same table. That filtered scan still ran in parallel
and took 0.20 s with the relevant pages resident.

## Keep the read lease on the caller

The caller selects the snapshot, checks the physical inputs and
holds their mappings live. Workers receive only native descriptors
and bounds. A worker can read an [encoded value](0056-column-encoding.md)
directly. It never opens a transaction, resolves a Datalog variable
or publishes a result to the application.

The caller participates in the scan. Additional workers draw from
a shared allowance so that simultaneous queries cannot each claim
the whole machine. If no worker is available the caller can finish
on its own. On failure, stop assigning work and join all started
threads before propagating the error or releasing the read lease.

Each interval has at most 64 tasks. With the default grain of
262,144 positions, a window of 4,194,304 positions gives 16 tasks.
The process can lend up to seven additional workers across its callers,
subject to the number of hardware threads. A query can therefore use
up to eight workers including its caller. Those workers share the
immutable input. A partial result contains a count and space for up to
eight minima.

Use `(d/explain {:run? true} query db)` to distinguish the worker
limit from the number of workers that actually processed a task.
The latter depends on the amount of qualifying work and on
concurrent readers.

## How to check the decision

The [parallel tests](../../test/jank/parallel_scan.jank) force smaller
intervals on a fixture with missing values. They compare counts and
minima with the general evaluator and exercise the native reducer
under contention. An injected worker exception must return every
permit before the caller can begin another query.

In the [final worker comparison](../../benchmarks/JOB-bench/results/M45/README.md#final-four-budget-worker-sweep)
the 13-column count ran over 152 million source entities and returned
150,070,318 matches. Each row is the median of two observations in
the same executable, with the second round in reverse order. Each
scored call read less than 280 kB from disk.

| Workers including caller | Elapsed | Process CPU |
| ---: | ---: | ---: |
| 1 | 4.9483 s | 4.9626 s |
| 2 | 2.5728 s | 4.9565 s |
| 4 | 1.3305 s | 5.0305 s |
| 8 | 0.6850 s | 5.0612 s |

The [32-column scan](../../benchmarks/JOB-bench/results/M45/README.md#encoded-full-source-follow-up)
also shows why the cache matters. With eight workers it took 1.78 s
and 1.76 s. One worker took 70.92 s with 6.02 GB of reads and 14.33 s
with 160 MB of reads. Compare the 13-column sweep above for a cleaner
measure of parallel execution.

In the [overlap test](../../benchmarks/JOB-bench/results/M45/README.md#final-native-readpublication-overlap)
a writer committed revision 16 while eight workers read revision 15.
The original reader saw 147,250,014 matches and the original value
of 5. The next reader saw 147,250,013 matches and a value of 0.
