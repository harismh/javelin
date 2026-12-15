# Transactional overlay cost model

This records the whole-column implementation from December 13. The
[M1 experiment](pages.md) measures the replacement page layout and
checks the sparse case described below.

The [transactional benchmark](transactions.md) measures the cost of opening
a fresh view. This model uses the imported STATS-CEB catalog, the
[workload generator](transactions.py) and the original overlay copy
planner at `afc0d3ec` to explain how much data
each view copies. The byte counts below come from the source layout and
the copy algorithm. We did not instrument memory traffic.

## Modeled overlay copies

The copy planner charges each patched column `span × width + ceil(span / 8) + pool bytes`. All eight workload fields are long columns with width 8 and no value pool. The source columns retain their original `lo` and `hi` bounds after these changes. One tenth of the operations retracts a value, which clears its presence bit and leaves the range unchanged.

| Workload field | Rows | Span | Value bytes | Bitmap bytes | Copy bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| `:badges/Date` | 79,851 | 92,240 | 737,920 | 11,530 | 749,450 |
| `:comments/Score` | 174,305 | 221,292 | 1,770,336 | 27,662 | 1,797,998 |
| `:postHistory/CreationDate` | 303,187 | 386,848 | 3,094,784 | 48,356 | 3,143,140 |
| `:postLinks/CreationDate` | 11,102 | 3,356,682 | 26,853,456 | 419,586 | 27,273,042 |
| `:posts/Score` | 91,976 | 115,378 | 923,024 | 14,423 | 937,447 |
| `:tags/Count` | 1,032 | 1,869 | 14,952 | 234 | 15,186 |
| `:users/Reputation` | 40,325 | 55,749 | 445,992 | 6,969 | 452,961 |
| `:votes/CreationDate` | 328,064 | 386,258 | 3,090,064 | 48,283 | 3,138,347 |
| **Total per changed snapshot** | | | **36,930,528** | **577,043** | **37,507,571** |

The prepared change set draws one seeded sample of 257,460 distinct entities, then uses cumulative prefixes. Every target field is touched at the first checkpoint of 1,030 changes. This makes the modeled copy size the same at each nonzero rate. At zero changes, the reader skips replacement processing and returns the borrowed base.

| Changed entities | Rate | Retracts | Updated values | Base bytes copied | Within 64 MiB budget |
| ---: | ---: | ---: | ---: | ---: | --- |
| 0 | 0% | 0 | 0 | 0 | Yes |
| 1,030 | 0.1% | 103 | 927 | 37,507,571 | Yes |
| 10,298 | 1% | 1,029 | 9,269 | 37,507,571 | Yes |
| 51,492 | 5% | 5,149 | 46,343 | 37,507,571 | Yes |
| 102,984 | 10% | 10,298 | 92,686 | 37,507,571 | Yes |
| 257,460 | 25% | 25,746 | 231,714 | 37,507,571 | Yes |

The copied arrays occupy 37,507,571 bytes per view. Each copy reads and writes that amount. The patcher then writes 8 bytes for each non-retracted change and updates one bitmap byte for every changed entity. For example, the 25% stage writes 1,853,712 value bytes and performs 257,460 bitmap-byte updates after the base copy.

Each positive checkpoint builds four views, including the warm-up. Five positive checkpoints therefore model 750,151,420 bytes copied across the 20 changed views. This total is derived from the planner formula and catalog spans. View assembly timings are reported separately by the transaction driver.

## Sparse ranges and fallback

The 64 MiB limit is 67,108,864 bytes across all changed attributes in one view. The sparse `postLinks` entity IDs span 3,356,682 slots although the table has 11,102 rows. Each of its five fields costs 27,273,042 bytes to patch. All five fields occupy 136,365,210 bytes in the imported column arrays, about 70% of the complete 43-column array footprint, while holding about 1.1% of the facts.

The measured mix requires 37,507,571 bytes. Adding one more `postLinks` field raises this to 64,780,613 bytes and remains under the budget. Adding two more raises it to 92,053,655 bytes and makes `copy-plan` decline before allocation. That view uses the streaming scan source and does not expose typed columns. For these edits to existing rows, the set of affected columns determines
whether the view can keep using typed access. A single change to each of
three `postLinks` attributes would exceed the budget on its own.

## What changed in the reader

The original reader decoded one EDN replacement per changed entity and
compared it with all 43 base attributes. That meant 44,290 probes at 0.1%
and 11,070,780 at 25%. The copy budget alone could not explain the
[original timing curve](results/2026-12-13/transactions/previous/read-times.svg).

The [writer](../../src/javelin/store.jank) now records the differences
when it knows which datoms changed. For a cardinality-one long or
reference, [each record](../../src/javelin/columns/delta.jank) identifies
one attribute and entity. It holds two presence flags, the original
value and the latest value. An update followed by a revert leaves no
record for that cell. The header records the base and latest revisions,
the number of outstanding differences and the net change in fact count
for each attribute.

When this metadata covers the entire revision, the
[reader](../../src/javelin/columns/overlay.jank) checks the ID bounds of
the edits, computes the buffer sizes and scans the ordered differences
directly into private arrays. At 25% that is 257,460 differences for
this workload. The eight copied arrays and their presence bitmaps still
cost 35.77 MiB.

The writer retains current entity records under `e/` for reopening the
store and for edits outside this representation. An incompatible edit
such as changing a string makes the reader use those records for the
whole overlay until the next successful compaction. The in-memory AVE
index remains complete. Transactional column stores no longer write an
incomplete on-disk AVE or duplicate each replacement under
`column-history/`. DLMDB read transactions pin older versions.

## Compaction

[`d/compact-transactional-columns!`](../../src/javelin/columns/compact.jank)
opens the current view inside a write transaction. It serializes the
affected catalogs before any write can invalidate borrowed addresses.
Only the private buffers for changed columns are written. When a string
or tuple column needs an extended pool, it gets its own pool so unchanged
columns in the same group can retain their offsets.

The new base revision, counts and removal of pending changes commit
together. The next write compares against that base. A clean store needs
no work. A scan-only view fails before any changes are published.
Compaction is explicit. For the measured cost of compacting the final
revision and the cost of reopening it, see the
[transactional experiment](transactions.md#compaction).

## Further measurements

- Patch individual blocks for sparse ranges such as `postLinks`. Check
  whether a change to three wide attributes can stay within the copy budget.
- Test a mix of pooled strings, repeated edits to hot rows and new entity
  IDs. Each stresses a path the current scattered integer updates miss.
- Separate the cost of constructing the writable entity and AVE maps
  from copying the column blobs into DLMDB. Compare the current eager
  maps with a writer that can retrieve untouched entities on demand.
