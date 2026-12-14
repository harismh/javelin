# ADR-0004 · Offer a restricted writer for large column imports

**Accepted · Current design** · [Decision records](README.md)

## Context

Building every entity and index entry in memory makes a few updates to
a large import expensive.

## Current decision

[`d/fill-columns-lazy!` and `d/open-column-writer`](../../src/javelin/store.jank)
install and open a non-journaled column store without the ordinary
snapshot maps. For explicit adds and retractions on existing IDs, the
writer reads only the affected rows, applies the edits and persists
replacements and eligible cell deltas together. It returns the revision
and number of changed entities. Only one kind of writer can own that
directory at a time.

## Consequences

Callers use the ordinary connection for new IDs, upserts, derived tuples,
full reports or indexed search schemas. Readers borrow a revision inside
a callback. The [writer tests](../../test/jank/column_writer.jank)
exercise these limits.

In the [STATS-CEB replay](../../benchmarks/stats-ceb/transactions.md#column-writer),
peak footprint fell from 2,970 to 308 MiB. Median batch latency rose
from 50.43 to 54.84 ms. The load timer starts with prepared columns.
These measurements describe different write APIs.
