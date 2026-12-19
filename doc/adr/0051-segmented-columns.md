# ADR-0051 · Store typed columns in immutable segments

**[M39](../../ROADMAP.md#m39-segmented-column-storage)** · [Decision records](README.md)

## What limits an import

The [JOB snapshot](../../benchmarks/JOB-bench/README.md) holds 277,878,454
facts in 3.29 GiB. One file in the original layout, the shared string
pool for the movie information table, accounts for 718,906,887 bytes.
Six copies of that payload would require 4,313,441,322 bytes. A single
[DLMDB value](https://github.com/datalevin/dlmdb/blob/32c59dd6e8eae08a7dd17ed8c2f0fa0a022bbec5/libraries/liblmdb/mdb.c#L755-L758)
can hold at most 4,294,967,295 bytes.

The [transactional importer](../../src/javelin/columns/transactional.jank)
writes one value per physical file. Increasing the database map size
lets it hold more files, but each file must still fit. Likewise, the
[journal](../../src/javelin/wal_frame.jank) can stream a mapping in
1 MiB chunks, yet recovery has to restore the original value.

## Separate physical boundaries from logical ones

The schema names one attribute and the query binds one entity ID.
Partition the attribute into ordered, disjoint ID ranges. Each segment
owns its typed cells, occupancy data and any pool needed to decode
them. An offset is meaningful only within the pool that supplied it.
Keep the physical layout out of Datalog and prepared query inputs.

Consider a join between a film's title and its studio. The title
column can change segments before the studio reference column does.
A scan must keep the film ID across that transition. A reference
can then land in any segment of the studio column. Equal offsets
into two string pools can name different strings.

### Import

The [importer](../../src/javelin/columns.jank) measures the fact stream
before choosing the layout. It keeps the original catalog if the
conservative size estimates for individual files and the shared pool
fit within 1 GiB and each multivalued attribute has at most 1,048,576
facts. The estimate allows eight bytes per cell even when four will do.

For larger inputs, partition the facts on disk by attribute and by
blocks of 1,048,576 entity IDs. This handles unordered input without
keeping all owners in memory. Split oversized blocks again, keeping
all values for one entity and attribute together. Reject the import if
one such set still exceeds the limits. These thresholds govern how the
importer chooses ranges. A reader uses the actual bounds in the catalog.

The segmented catalog lists the physical ranges for an attribute in
increasing order. Each range has its own cell width and pool. A scalar
range has a bitmap. A multivalued range has owner IDs and offsets into
the packed values. A lookup can binary-search the ranges. A scan
visits the intervals that intersect its requested bounds.

## Publication and readers

Before opening a write transaction, `d/fill-columns-lazy!` inspects the
files and [estimates the additional map space](../../src/javelin/columns/transactional.jank).
It rounds each file up to whole pages and allows for tree pages and
metadata. The [DLMDB wrapper](../../src/javelin/lmdb.jank) can extend
the mapping while the environment is idle. This avoids copying a large
group repeatedly as the map grows. The reservation is virtual address
space. The cost of dirty pages during a write still depends on group size.

Install all the files for one imported group and its catalog in the
same transaction as the revision that makes them visible. A reader
borrows the mappings for its own revision. A later edit can cover
part of a segment or cross a segment boundary. Apply the
[existing overlay rules](0005-column-overlays.md) to those ranges.
Compaction must preserve both the untouched ranges and the values
seen by an older reader.

The [large import writer](0004-column-writer.md) can admit columns
without constructing a map of every entity. The ordinary connection
still materializes indexes. Segmenting a column does not by itself
bound the size of a join result, an aggregate or an index.

### Count across segments

Small files do not guarantee small totals. In the first capacity trial,
the five group catalogs summed to 2,167,649,107 facts, but the persisted
header said `-2127318189`. The jank build used signed 32-bit arithmetic
for a sum of individually small counts. The same issue affected map
growth when doubling 1 GiB. Use width-preserving arithmetic for byte
offsets, map sizes and fact totals. Check the reopened header against
an independently calculated total as well as checking query answers.

## Bound work in the tree operators

Reading one segment at a time still leaves a problem for a join.
For example, an array with one byte per candidate needs 550 MB to
represent a single dense range of 550 million IDs. A count can also
need an eight-byte weight per candidate.

For eligible large trees, divide each alias's ID range into disjoint
windows. A required attribute supplies the occupied intervals, so the
operator can skip gaps between segments. Visit one combination of
windows at a time. Each complete set of variable bindings belongs to
exactly one combination. This lets the [count operator](../../src/javelin/query/count_tree.jank)
add partial counts and the [minimum operator](../../src/javelin/query/reduce_tree.jank)
combine each projected minimum using the query's value ordering.

The count operator divides a budget of 16,777,216 candidate IDs among
the aliases. The minimum operator can use 134,217,728 IDs because it
doesn't need the weights. A fused numeric minimum can scan the column
pieces directly. These budgets limit candidate arrays, while the
process also needs memory for mapped data and other working state.

When several aliases have wide domains, the operator can revisit the
same segment for different windows on another alias. This trades
additional scans for bounded candidate arrays. The number of matching
rows alone cannot predict the cost of such a join.

## Verification

The [storage tests](../../test/jank/segmented_columns.jank) force small
segments to exercise the ordinary fact importer. They compare scalar
and multivalued reads with the original EAV data across edits,
compaction and journal recovery. They also check that an oversized
owner or a missing physical file cannot publish a partial import.

The [query tests](../../test/jank/segmented_query.jank) mix four-byte
and eight-byte references, with a gap of more than 2³² IDs. A separate
offset test touches one page beyond the 2 GiB boundary. The
[regression results](../../benchmarks/JOB-bench/results/M39/qa/README.md)
include compiler plan checks and recovery from 96 abrupt exits.

### Measured capacity

In the [capacity study](../../benchmarks/JOB-bench/results/M39/README.md),
the first two groups contained 550 million ranks and 550 million names.
The rank data alone occupied 4.4 GB and the string pools occupied 8.8 GB.
Each logical column exceeded the single-value limit. The largest
individual value in DLMDB was 67,108,784 bytes.

Three more groups added references, a partially populated numeric
column and a dimension table. The [storage audit](../../benchmarks/JOB-bench/results/M39/preparation/storage-audit.tsv)
compares the stored revision header with the sum of the group catalogs.

| Revision | Facts | Nonempty segments | Database file |
| ---: | ---: | ---: | ---: |
| 2 | 1,100,000,000 | 264 | 14.47 GiB |
| 5 | 2,167,649,107 | 530 | 20.75 GiB |

The test used prebuilt physical segments and one small join target.
[M41](0053-query-locality.md) extends the test to a join between two
large domains. Converting a raw fact stream at this scale and
maintaining secondary indexes under sustained writes remain separate
capacity questions.
