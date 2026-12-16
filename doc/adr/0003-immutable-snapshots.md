# ADR-0003 · Publish ordinary database values as immutable maps

**Accepted · Current design** · [Decision records](README.md)

## Context

A query may retain its database value while another connection commits.
A transaction report also needs stable values for both sides of the write.

## Current decision

By default, [the store](../../src/javelin/store.jank) materializes entity,
attribute–value–entity (AVE) and identity maps. Transactions produce new
maps. A caller holding an old database value can keep reading it after a
later commit or connection close.

When [decoding a column base](../../src/javelin/columns/transactional.jank),
rows with the same value can share one immutable singleton set. The
decoder remembers up to 1,024 distinct values per attribute while reading
its pages, then discards the lookup table. Doubles keep their original
representation, including the sign of zero. A [write to one row](../../test/jank/snapshot_sharing.jank)
replaces its set without changing other rows or earlier snapshots.

For a fully indexed snapshot, `count-datoms` can sum the sizes of the AVE
postings. When an attribute is unindexed, a count across all attributes
still visits the rows. Borrowed column views use their own counts.

The [M1 prototype](../snapshot-lifetime.md) also supports
`{:snapshot-storage :disk}`. It moves base rows into private files and
shares the in-memory indexes and changes between immutable snapshots.

`@conn` reads the last locally published value. `d/db` also checks for
external commits. A value borrowed through `d/with-db` expires when the
callback returns. [ADR-0006](0006-snapshot-publication.md) covers the
publication order.

## Consequences

Retained values make point lookups independent of a live cursor. Opening
a large store requires memory for the full maps. On
[transactional STATS-CEB](../../benchmarks/stats-ceb/transactions.md#column-writer)
the ordinary run reached a peak process footprint of 2,970 MiB.

The [snapshot tests](../../test/jank/core.jank) and
[post-close read](../../test/jank/column_overlay.jank) define behavior
that [disk-backed snapshots](0014-revision-bound-storage.md) must preserve.
