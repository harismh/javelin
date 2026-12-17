# ADR-0025 · Persist incremental vector graph repairs

**[M12](../../ROADMAP.md#m12-persist-incremental-vector-repairs)** · [Decision records](README.md)

## Decision

Track every node whose vector or adjacency is touched during incremental
maintenance, including neighbors whose vectors did not change. Encode
those nodes in a JVP1 repair record. The record includes the entry node,
dimensions, raw vector values when changed, and complete layer links for
each changed node. Links-only records reuse the existing vector. Nodes
whose final links and vector are unchanged are omitted. Applying a repair
preserves untouched graph structure and folds the
source's exact delta into the new base.

The saved generation owns a full base and a bounded chain of repairs.
The Datalog header contains a constant-size head descriptor. Each repair
links to its predecessor, with checksums for both the record and link.
The store validates the chain and uses the existing journal and native
transaction to publish a repair and its new delta markers atomically.
On reopen, replay repairs in order before applying the remaining logical
edits. The [codec](../../src/javelin/search/vector_index.jank) validates
dimensions, record tags, ordering, layer limits, references and trailing bytes.
The storage layer binds each repair to its predecessor.

Full rebuilds, including deletions and oversized windows, use a full
generation. The chain permits at most 32 patches and 16 MiB of patch
payload. A patch must also be smaller than the full base. Crossing any
limit selects a full generation and retires the old chain. Publication
receipts report `:persistence :patch` or `:base`, graph bytes and patch
depth. Existing snapshots retain their immutable graphs.

## Consequences

Small repairs avoid encoding the entire graph. The number of touched
neighbors can exceed the number of changed vectors. A full save still
costs time and space, and reopening a chain requires applying its
repairs. Approximate results follow the restored topology; exact search
continues to include the remaining delta.

[Codec tests](../../test/jank/vector_patch.jank) cover neighbor-only
changes, a source with an existing delta, reversions, entry changes,
chained repairs, wide vectors, malformed records and full-build fallback.
The [persistence tests](../../test/jank/vector_patches.jank) exercise
publication and reopen. The [benchmark](../../benchmarks/search/vector-persistence.md)
compares durable publication costs and journal growth.

## M12 measurements

In 40 fixed repair cycles, combined WAL growth fell 65%. Median preparation
increased from 63.05 to 81.53 ms, with publication near 0.72 ms in both
arms. At the 32-patch limit, reopening took 60.18 ms versus 16.76 ms
for the full-base arm. In mixed traffic at 512 offered writes/s, M12
accepted 775–801 of 5,120 writes versus 1,115–1,127 on M11 and had
higher ANN p99. These results favor the patch format for write volume
with a measurable preparation and recovery cost.
