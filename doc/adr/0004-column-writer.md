# ADR-0004 · Offer a restricted writer for large column imports

**Accepted · Current design** · [Decision records](README.md)

## Context

Building every entity and index entry in memory makes a few updates to
a large import expensive.

## Current decision

[`d/fill-columns-lazy!` and `d/open-column-writer`](../../src/javelin/store.jank)
install and open a column store without the ordinary
snapshot maps. For explicit adds and retractions on existing IDs, the
writer reads only the affected rows, applies the edits and persists
replacements and eligible cell deltas together. It returns the revision
and number of changed entities. Only one kind of writer can own that
directory at a time. Passing `{:wal? true}` at import enables the
[journal](0007-journal-and-group-commit.md). On reopen, the bounded
writer recovers the store before it serves reads or accepts edits.

## Consequences

Callers use the ordinary connection for new IDs, upserts, derived tuples,
full reports or indexed search schemas. Readers borrow a revision inside
a callback. The [writer tests](../../test/jank/column_writer.jank)
exercise these limits. The [journal tests](../../test/jank/journal_writer.jank)
cover checkpoints, compaction and reopening with the ordinary connection.

In the [STATS-CEB replay](../../benchmarks/stats-ceb/transactions.md#column-writer),
peak footprint fell from 2,970 to 308 MiB. Median batch latency rose
from 50.43 to 54.84 ms. The load timer starts with prepared columns.
These measurements describe different write APIs with journaling disabled.
