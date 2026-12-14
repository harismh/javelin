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

The [overlay](../../src/javelin/columns/overlay.jank) copies affected
arrays within a 64 MiB budget per view. Both paths can retain typed
access. An incompatible layout or excessive copy cost selects a
streaming scan. [Compaction](../../src/javelin/columns/compact.jank)
requires a complete typed view and publishes the changed columns,
catalogs and removal of pending records in one transaction.

## Consequences

Three sparse `postLinks` fields alone require a modeled 81,819,126 bytes
to copy. The [larger mixed workload](../../benchmarks/stats-ceb/overlay-analysis.md#sparse-ranges-and-fallback)
would require 92,053,655 bytes. Both exceed the budget.

A scan-only view remains readable. [Reverting a wide edit](../../test/jank/column_overlay_delta.jank)
can restore typed access. [Compaction tests](../../test/jank/column_compact.jank)
check that rejection leaves the revision intact. [M1](0014-revision-bound-storage.md)
would allow compaction while retaining every edit.
