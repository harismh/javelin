# ADR-0011 · Separate ordered keys, value encoding and snapshot search

**Accepted · Current design** · [Decision records](README.md)

## Context

A range cursor needs a consistent sort order. A value decoder needs an
unambiguous representation. A Datalog search needs all matching facts
visible to its snapshot. Each has a different correctness condition.

## Current decision

[AVE keys](../../src/javelin/index.jank) encode strings as hex digits in
unsigned UTF-8 byte order. [Projection](../../src/javelin/query/projection.jank)
limits ordered pushdown to a safe subset because Datalog compares strings
in UTF-16 order. The [KV codec](../../src/javelin/kv_codec.jank) uses
tagged JKV2 bytes for supported values and an EDN path for other data.

When the reference attribute and target are bound, [ordinary lookups](../../src/javelin/query.jank)
can use AVE. [Column directories](../../src/javelin/columns/source.jank)
can use optional `.refs` files. [Datalog search](../../src/javelin/search.jank)
scans the snapshot for text, document and exact vector queries.
[Standalone text search](../../src/javelin/search/lexical.jank) maintains
its own persistent postings.

## Consequences

Binary string keys could save space while retaining the same collation
problem. [Search tests](../../test/jank/search.jank) provide a reference
for [transactional indexes](0016-transactional-indexes.md), including
which rows match and how they rank.
