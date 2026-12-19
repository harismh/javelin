# ADR-0002 · Store rows and import typed columns

**Accepted · Current design** · [Decision records](README.md)

## Context

Entity lookups need all attributes for a few IDs. A join over millions
of entities may read only two attributes. Decoding each entity for those
two values would add work to every scan.

## Current decision

Ordinary stores persist entity records and eligible AVE entries in DLMDB.
The [bulk importer](../../src/javelin/columns.jank) measures each typed
attribute's ID range. For cardinality one, it fills an array indexed by
entity ID relative to the lower bound. A bitmap distinguishes absence
from zero. Strings and integer pairs use a pool.
References and pool offsets use 32 or 64 bits according to the range.

For cardinality many, the catalog adds an owner count. The importer writes
sorted IDs of entities with values to `.e`, their starting offsets and an end
offset to `.o`, and the packed cells to `.v`. IDs and offsets use 64 bits.
Offsets count cells, so the difference between consecutive offsets gives
the number of facts for one entity. The importer rejects duplicate values
within an entity's set. A missing attribute occupies no cells.

For large inputs, the importer can split each attribute into
[segments](0051-segmented-columns.md) with independent widths and pools.
Both the original `JAVELIN-COLUMNS-LE-V1` directory and a
`JAVELIN-COLUMNS-SEGMENTS-V1` directory can be mapped directly or
loaded as [transactional column groups](../../src/javelin/columns/transactional.jank).
On a transactional column store the base plus entity replacements supply
the facts. The ordinary connection builds AVE in memory.

## Consequences

Each [column catalog](../../src/javelin/columns.jank) accepts 1–256
attributes. A bulk fact encodes its attribute number in one byte.
A transactional store can combine several compatible catalogs.

Typed loops can skip absent values and decode strings late. The cost of
a single-valued column depends on its ID span. A [multivalued column](../../test/jank/many_columns.jank)
scales with populated IDs and facts. A point lookup binary-searches the IDs.
Ordinary and bounded imports can use the [journal](0007-journal-and-group-commit.md).
[Importer tests](../../test/jank/columns.jank)
and the [sparse layout analysis](../../benchmarks/stats-ceb/overlay-analysis.md)
cover the format and its space cost.
