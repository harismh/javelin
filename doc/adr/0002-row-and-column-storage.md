# ADR-0002 · Store rows and import typed columns

**Accepted · Current design** · [Decision records](README.md)

## Context

Entity lookups need all attributes for a few IDs. A join over millions
of entities may read only two attributes. Decoding each entity for those
two values would add work to every scan.

## Current decision

Ordinary stores persist entity records and eligible AVE entries in DLMDB.
The [bulk importer](../../src/javelin/columns.jank) also accepts
cardinality-one facts. It measures each attribute's ID range, then fills
arrays indexed by entity ID relative to the lower bound. A bitmap
distinguishes absence from zero. Strings and integer pairs use a pool.
References and pool offsets use 32 or 64 bits according to the range.

An immutable `JAVELIN-COLUMNS-LE-V1` directory can be mapped directly or
loaded as [transactional column groups](../../src/javelin/columns/transactional.jank).
On a transactional column store the base plus entity replacements supply
the facts. The ordinary connection builds AVE in memory.

## Consequences

Each [column catalog](../../src/javelin/columns.jank) accepts 1–256
attributes. A bulk fact encodes its attribute number in one byte.
A transactional store can combine several compatible catalogs.

Typed loops can skip absent values and decode strings late. The cost of
a sparse column depends on its ID span. Ordinary imports can use the
[journal](0007-journal-and-group-commit.md). The bounded writer still
requires a non-journaled store. [Importer tests](../../test/jank/columns.jank)
and the [sparse layout analysis](../../benchmarks/stats-ceb/overlay-analysis.md)
cover the format and its space cost.
