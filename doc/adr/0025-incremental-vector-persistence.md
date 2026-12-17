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

## M13 · Reduce repair and replay work

Graph construction and repair read normalized, immutable component vectors.
A narrow native loop traverses their numeric leaves, accumulates squared
differences in double precision with contraction disabled, and rounds the
result to float32. The general public distance function remains available
for ordinary sequences. Diversity selection reuses distances already
computed by the layer search and ranks any remaining old neighbors normally.
The degree, search width, tie order and selection rules remain unchanged.

On reopen, the codec validates each repair and its links in chain order.
For chains of up to eight repairs, it collects adjacency as it validates.
For longer chains, it retains offsets into checked payloads and materializes
only the final adjacency for each changed node. Unchanged graph data
remains shared. Payloads and temporary maps are private to replay and are
released after the immutable generation is constructed. The existing patch
limits and full-generation fallback still apply.

[Distance and graph tests](../../test/jank/vector_incremental.jank) and
[patch tests](../../test/jank/vector_patches.jank) cover close values,
ties, multi-leaf vectors, graph updates and replay. The
[replay experiment](../../benchmarks/search/vector-replay.md) measures
preparation and reopen costs.

In the matched experiment, median preparation fell from 77.64 to
26.73 ms at 32 cycles and from 85.57 to 28.21 ms at 40 cycles.
Reopen fell from 61.38 to 41.25 ms at depth 32 and from 28.45 to
20.50 ms at depth 7. A matched M11 full-base reopen remained faster
at 17.84 ms versus 39.37 ms for M13.

At 512 offered writes/s, M13 accepted 1,960–2,048 writes by the
deadline versus 763–792 on M12. The matched M11 comparison still showed
higher ANN p99 for M13. All scored runs verified their final values and
both quiescent recall checkpoints.
