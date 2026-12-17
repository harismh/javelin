# ADR-0030 · Compile typed relation projections

**[M18](../../ROADMAP.md#m18-compile-typed-relation-projections)** · [Decision records](README.md)

## Decision

Compile ordinary positive relation projections over the existing typed row
source. A validated plan binds output variables to slots once and selects
a reusable fixed-slot reader for common projections. These readers use
precompiled Jank functions without additional per-query JIT compilation.
The source supplies its row key and schema for the current snapshot.
Prepared queries bind inputs afresh on each invocation.

Existing point, range, selective index and aggregate paths retain priority.
The compiler accepts directed reference trees with supported scalar
predicates and typed values. It declines unsupported shapes, bindings,
unpublished snapshots and unindexed attributes. The ordinary evaluator
remains available for these cases.

## Semantics and bounds

A projection whose variables include the source key is unique. Otherwise
the result deduplicates projected tuples, or the combined projection and
`:with` basis before projecting. Ordered and distinct intermediate stages
use the existing bounded external operators. Small ordered windows retain
the top-k path, with the existing capacity estimate for retained tuples.
Variable-width values can exceed that estimate. Pagination requires ordering
that determines either the projected tuple or the complete source key.
Ambiguous windows fall back to the ordinary evaluator.

Returned collections occupy memory. Oversized spill records decline to the
ordinary path. Explain reports the eligible plan, including a separate
basis stage when needed. Snapshot or record checks may still decline at
runtime. No user options are required. The
[focused differential checks](../../test/jank/project_rows.jank) compare
direct and prepared execution against the general evaluator, including
edits, retained snapshots, compaction and forced external ordering.

The [projection experiment](../../benchmarks/relations/README.md) records
measured behavior and tradeoffs. Warm direct projection improved from
479.1 to 143.9 ms and the filtered join from 205.3 to 35.5 ms against M17.
Datalevin remained faster on these warm cases. The implementation is in
[project_rows.jank](../../src/javelin/query/project_rows.jank).

The optional all-disk property sweep runs every generated case through
disk import, edits, compaction and retained reads. Run it from the repository
root with a fresh scratch directory.

```sh
scratch=$(mktemp -d)
script/jank run test/jank/compiler_properties.jank -- "$scratch" all-disk 5000 100
```

All 100 cases passed. Instrumentation observed at least one completed
compiled projection in 94 of the 100 seeded cases. The remaining cases did
not complete that operator. An optional final argument names a new EDN
failure file for shrinking and replay.
