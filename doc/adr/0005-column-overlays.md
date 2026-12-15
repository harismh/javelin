# ADR-0005 · Overlay cell changes and compact explicitly

**Accepted · Current design** · [Decision records](README.md)

## Context

A fresh view needs to include writes after import without rebuilding
every column. A reader holding the previous revision must keep its data.

## Current decision

Keep current entity replacements and, when eligible, an
[18-byte value per changed cell](../../src/javelin/columns/delta.jank)
for cardinality-one integers and references. Restoring the base value
removes its delta. If an edit such as a string change invalidates the
delta manifest, the reader can reconstruct patches from entity records.
For in-range edits on contiguous eight-byte integer and reference
columns, the reader seeks to each affected page in the ordered delta
keys and applies its changes directly to private buffers. Other layouts
use decoded patches.

The [overlay](../../src/javelin/columns/overlay.jank) partitions each
edited attribute by entity ID. The first page layout fixes the block
size and alignment for that attribute. Changed pages shadow their whole
interval, including any absent cells. An empty page hides a deleted
interval. Untouched intervals still refer to the original buffers.
String and tuple offsets are local to the physical page that owns them.

For a [multivalued edit](../../test/jank/many_transactions.jank), the
writer saves the entity's updated set in its replacement record. The
reader repacks the affected page's entity IDs, offsets and values together.
Removing the last value drops that ID from the page. Compaction publishes
all three buffers in the same transaction.

Each borrowed view builds an ordered list of visible intervals for a
paged column on first use. Scans seek to the intervals that overlap
their entity range and write directly into the query's candidate mask.
The list contains borrowed addresses. Compaction drops it when detaching
the plan, and later views resolve their own mappings. A compiled count
branch can accumulate across page intersections when the reference
column is contiguous. Its code cache retains only the branch shape.

[Compaction](../../src/javelin/columns/compact.jank) detaches its plan
from the borrowed mappings. After each write it borrows the source of
the next page again because a write can invalidate native pointers.
It persists one private page at a time. The descriptors, replacement
pages and removal of obsolete page keys and pending records commit in
one DLMDB transaction. Prior readers retain their versions through MVCC.

## Consequences

Copying three entire sparse `postLinks` columns would require
[81,819,126 bytes](../../benchmarks/stats-ceb/overlay-analysis.md#sparse-ranges-and-fallback).
The [page experiment](../../benchmarks/stats-ceb/pages.md) measures the
replacement ranges. A borrowed read retains all changed pages for the
callback. The overlay packs its buffers into private anonymous mappings
and unmaps them when the callback exits. Compaction does this one page
at a time. Copy counters include values, bitmaps and pools. Process
footprint also reflects the runtime, the change set, the manifest and
DLMDB dirty pages.

An incompatible value still needs the general scan and prevents typed
compaction. A supported edit outside the old base range now survives
[compaction and reopen](../../test/jank/column_pages.jank). A query
that exceeds its mask budget uses the general evaluator even if the
underlying view has typed pages. On a journaled store either writer
publishes page contents and prefix deletions in one logical commit.
Borrowed reads require an open, recovered connection or column writer.
