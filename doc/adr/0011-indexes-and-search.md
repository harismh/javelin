# ADR-0011 · Separate ordered keys, value encoding and snapshot search

**Accepted · Current design** · [Decision records](README.md)

## Context

A range cursor needs a consistent sort order. A value decoder needs an
unambiguous representation. A Datalog search needs all matching facts
visible to its snapshot. Each has a different correctness condition.

## Current decision

[AVE keys](../../src/javelin/index.jank) encode text as binary fields
whose byte order matches Datalog's UTF-16 comparison. [Projection](../../src/javelin/query/projection.jank)
can stop a Unicode range scan as soon as it finds enough complete rows.
Rows retain their original strings. The [KV codec](../../src/javelin/kv_codec.jank) uses
tagged JKV2 bytes for supported values and an EDN path for other data.

When the reference attribute and target are bound, [ordinary lookups](../../src/javelin/query.jank)
can use AVE. [Column directories](../../src/javelin/columns/source.jank)
can use optional `.refs` files. [Datalog search](../../src/javelin/search.jank)
uses revision-matched full-text and vector indexes on ordinary snapshots.
It falls back to a scan when an index is unavailable. Document queries
still scan the requested attribute.
[Standalone text search](../../src/javelin/search/lexical.jank) maintains
its own persistent postings.

## Consequences

[Store format 2](0016-transactional-indexes.md#ordering) requires a one-time
rebuild of format 1 AVE keys. An oversized field can still force a scan
of its attribute. [Search tests](../../test/jank/search.jank) provide a reference
for [transactional indexes](0016-transactional-indexes.md), including
which rows match and how they rank.
