# ADR-0053 · Skip irrelevant segments and reuse join selections

**[M41](../../ROADMAP.md#m41-scale-aware-query-planning-and-data-locality)** · [Decision records](README.md)

## Why count reads as well as bytes in memory?

[Windowed execution](0051-segmented-columns.md#bound-work-in-the-tree-operators)
limits the number of rows a tree operator keeps in memory. Consider
two inputs that each need eight windows. Trying every pair of windows
can evaluate the same filters eight times per window, even for a join
where each source row points to at most one target.

A second cost appears before the join. In the [M39 capacity study](../../benchmarks/JOB-bench/results/M39/README.md),
finding the rank for one exact name took 42.23 seconds. The store
contained 550 million names. The predicate selected one row, but
evaluating it still required a scan of the string pools.

## Which segments can a query skip?

Suppose a film segment contains release years from 1990 through 1999.
A predicate for years from 2020 onward can skip that segment. A
predicate for 1995 still needs to inspect the rows. The bounds alone
cannot establish that any film was released in 1995.

The [column writer](../../src/javelin/columns/transactional.jank)
computes [bounds](../../src/javelin/columns/stats.jank) when it admits
a group. It writes the summaries and the column data in the same
transaction. The optional `stats.edn` record is limited to 16 MiB
per group. A transactional reader checks its version, checksum and
column descriptors without scanning the cells again. If a summary is
absent or fails validation, the reader can still run the ordinary scan.
Standalone exports and older stores can be read without these records.

The extra pass over the values costs time at import. In the
[paired admission tests](../../benchmarks/JOB-bench/results/M41/overhead/),
the median for a group of 32 million numeric facts rose from 99 to
174 ms. For four million labels it rose from 31 to 53 ms. Each test
used two fresh stores per build. At the full study size, the summaries
occupied 189,123 bytes across 1,394 segments.

- Signed integers and references use the minimum and maximum present
  values. If all values qualify, the operator can leave the existing
  candidate mask intact. A missing cell must still fail a required
  attribute pattern. A [filtered minimum](../../src/javelin/query/minimum.jank)
  can also skip an output segment if its lower bound is at least
  as large as the best value seen so far.
- For exact string equality, compare the first 16 bytes of the UTF-8
  literal with the segment's smallest and largest padded prefixes.
  A prefix outside those bounds rules out a match. Matching prefixes
  still require the full equality check, including when two long names
  share their first 16 bytes. For a set of literals the segment can
  be ruled out only if every literal is outside the bounds. String
  minima retain their usual comparison rules.

Bounds belong to the physical data that supplied them. If a transaction
changes a year to 2024, the replacement page must be evaluated separately.
The untouched pieces can retain the original bounds because a subset
of the original values cannot extend their range. A reader pinned
before the edit must continue to see the old year. The same rule applies
after [compaction](0005-column-overlays.md).

## How can a join share work across windows?

Consider a query that counts credits on films released since 2020.

```clojure
(d/q '[:find (count ?credit) .
       :with ?film
       :where [?credit :credit/film ?film]
              [?film :film/year ?year]
              [(>= ?year 2020)]]
     db)
```

Each credit has one film reference. First evaluate the release year
filter in bounded windows. A bit for each eligible film lets every
credit window reuse that selection. A credit referring to a film
outside the selected set contributes nothing. Three credits referring
to the same eligible film contribute three to the count.

Projecting a minimum from the film side needs a second check. A film
that passes the year filter may have no matching credits. Mark the
films that surviving credits reach and reduce over those marks. Both
the selection and the marks belong to a single execution on a single
revision. A reusable plan must retain neither.

## When to use the packed join

The [planner](../../src/javelin/query/local_join.jank) considers this
path for a windowed tree with two real entity variables and one
single-valued reference between them. The existing rules for
[counts](../../src/javelin/query/count_tree.jank) and
[minima](../../src/javelin/query/reduce_tree.jank) still determine
which Datalog forms qualify.

For each variable, take the visible intervals of a required attribute,
clip them to the variable's domain and merge adjacent intervals. A gap
between intervals needs no storage. The executor keeps a table of
target intervals and their byte offsets in the packed selection. It
can reuse the last interval for nearby references or binary-search
the table when a reference crosses a boundary.

Each input must cover more than half the [window budget](0008-join-trees.md#consequences),
so the threshold per side is 8,388,608 rows for a count and 67,108,864
for minima. Each side can have up to 65,536 disjoint intervals.
The planner estimates memory for the target bits, a second set of
bits when projecting from the target, interval descriptors and one
block of masks. M41 used 1,048,576 rows per block.
[M42](0054-scan-io.md#size-the-join-block-separately) adjusts that
count to the inputs and available memory. The planner keeps the existing
windowed execution if that estimate exceeds 256 MiB. This budget
covers the join's working data. Runtime allocations and mapped
database pages also contribute to process memory.

For example, a single interval of 152 million target IDs needs
19,000,000 bytes for membership. Counting credits needs just that
selection. Finding the earliest release year among matching films
needs another 19,000,000 bytes for the films reached by a credit.

If a source segment's references all fall outside the lowest and
highest selected target IDs, the join can skip that segment. An
overlap still requires an exact bit test. This works for references
in any order, including repeated references and references into gaps.

Trees with more than two variables keep their earlier execution paths.
Two sources can also share a reference variable without reading any
attribute of that target. Such a variable has no column of its own to
supply intervals. Discovering its domain can still require a scan of
the reference values.

## How to check the decision

The [segment tests](../../test/jank/segment_stats.jank) check the
proofs used to skip reads, including after a transaction. The
[join tests](../../test/jank/local_join.jank) cover gaps, repeated
and dangling references, projections from either side and the memory
limit. The [full test run](../../benchmarks/JOB-bench/results/M41/qa/README.md)
also checks existing queries and recovery.

The [M41 study](../../benchmarks/JOB-bench/results/M41/README.md)
compares M40 and M41 on the same 85.10 GiB store. A predicate selected
1,000,003 of 152 million targets. M40 visited 380 pairs of windows.
M41 built a single 19,000,000-byte selection. The order of the
references determined how much more work it could skip.

| Source references | Source rows in blocks visited | Source rows in blocks skipped | Matches |
| --- | ---: | ---: | ---: |
| [Clustered](../../benchmarks/JOB-bench/results/M41/diagnostics/cluster-selective-count-m41-trace41.ednl) | 9,437,184 | 142,562,816 | 941,178 |
| [Shuffled](../../benchmarks/JOB-bench/results/M41/diagnostics/shuffle-selective-count-m41-trace41.ednl) | 152,000,000 | 0 | 941,180 |

The counters describe whole blocks before row filtering. Every
seventeenth source lacks a required value, so shuffling changes which
matches survive. Even when no block can be skipped, filtering the
targets once avoids repeating the work across pairs of windows.

On the same data, an exact label search ruled out 36 of 38 slices
at the prefix check. A pattern ending in a literal zero (`%0`)
required reading all 38. The [numeric interval query](../../benchmarks/JOB-bench/results/M41/diagnostics/numeric-selective-m41-trace41.ednl)
ruled out 18 of 19 slices. A slice is the intersection of a query
window with a physical segment, so one segment can contribute several.

A large file can still have a small working set. A separate
[64-column join](../../benchmarks/JOB-bench/results/M41/out-of-core/)
on M41 exercised 72.48 GiB of payload values on a 24 GiB machine.
The process read 73.08 GiB from disk and counted 144,875,020 matches
in 418 s. Peak sampled physical footprint was 128 MiB. Peak resident
memory, which includes mapped pages, was 5.46 GiB.

In the [overlap test](../../benchmarks/JOB-bench/results/M41/mixed/concurrent.ednl),
a reference edit committed 364 ms into a 1.60 s count. The reader at
revision 16 saw 71,529,411 matches. A fresh reader at revision 17
saw one fewer. This checks the visibility of one concurrent edit.
Sustained write throughput remains a separate question.
