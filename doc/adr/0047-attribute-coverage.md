# ADR-0047 · Track column changes by attribute

**[M35](../../ROADMAP.md#m35-attribute-level-column-changes)** · [Decision records](README.md)

## Why

A movie's document and vector can change while its rating, genre and
studio stay the same. The [unified search fixture](../../benchmarks/analytics/unified_search.cljc)
imports the scalar columns first, then adds documents and vectors in
transactions. Those edits used to invalidate the fixed-width change
manifest for the whole snapshot. A query that needed only genre and
credit references compared every replacement row with the base. This
work grew with the number of documents even when the answer needed
zero patches.

## Decision

Use the attribute set from the plan to restrict the work of opening a
[typed view](../../src/javelin/columns/transactional.jank). A transaction
publishes change metadata with its entity replacements at the same
revision. Only a manifest covering the requested attributes from the
current base through the pinned revision can justify skipping a scan.
Retain a complete fallback whenever that evidence is missing.

The [manifest](../../src/javelin/columns/delta.jank) distinguishes three cases.

* For single-valued integers and references, retain original and current
  values. Restoring the original value removes its pending record.
* For other supported columns, remember the edited entity IDs by attribute.
  A marker can outlive a reverted edit. Compare each marked value to the
  base before constructing patches.
* For unsupported values, record that coverage for that attribute is
  unknown. Queries needing it can still reconstruct changes from the
  authoritative entity records. A document edit need not add a marker
  for every document.

Version 2 ties coverage to the base revision, its import groups, the
schema and the revision through which edits are recorded. A scoped
projection checks only the requested attributes. A full snapshot and
compaction consider the base, the schema and every recorded change,
including attributes introduced by a transaction. A matching legacy
fixed-width manifest can still be extended. A gap in the history keeps
the reader on the replacement path.

A [reference patch](../../src/javelin/columns/overlay.jank) can copy a
compact input page and edit the affected cells and presence bits directly.
For a contiguous four-byte reference page, a width check permits
direct application of the ordered changes. Larger IDs take the widening
path. A retraction clears presence, including when it removes the last
reference on a page. Compaction and reopen preserve both page widths.

The view and its working buffers belong to one read scope. A retained
database value still resolves its own revision. Reopening a connection
or compacting a base must preserve the logical contents of every field.

## Checks

[Coverage tests](../../test/jank/attribute_coverage.jank) compare the
requested fields with ordinary snapshot datoms and fail if a covered
field read walks the replacement prefix. [Reference tests](../../test/jank/reference_patches.jank)
exercise bitmap boundaries, unsigned IDs, mixed edits, widening and
reopen. The [M35 measurements](../../benchmarks/analytics/M35.md)
include loading and updating the store so the cost of maintaining the
manifest is visible.

## Tradeoffs

On the 5,000-film fixture, [the field controls](../../benchmarks/analytics/results-m35/diagnostics/)
found zero replacements to read for either broad join after the
document and vector writes. After a mixed transaction each query needed
one fixed-width edit. The matched broad group median fell from 36.611
to 14.748 ms. The median peak physical footprint during sealed queries
increased from 207.2 to 212.4 MiB. Initial load rose by 1.37 seconds.
Both arms used two processes per size, so load and footprint estimates
have fewer samples than the query medians.
