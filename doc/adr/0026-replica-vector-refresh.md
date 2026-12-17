# ADR-0026 · Refresh replica vector graphs incrementally

**[M14](../../ROADMAP.md#m14-incremental-replica-vector-refresh)** · [Decision records](README.md)

## Decision

The follower can advance a saved vector graph through verified incremental
repairs. The replay receipt records an ordered, bounded list of repair
descriptors and predecessor identities. The journal classifier accepts only
recognized physical mutations. Unknown operations and full generations
discard the hint.

After replay, the follower checks the prior head, descriptor chain, link and
payload fingerprints against its own native snapshot. It applies only the
unseen repairs to the matching immutable graph. Repairs absorb the old exact
delta. The follower then reads the final generation's verified edit markers
and obtains their current values from the refreshed rows, including
retractions and reversions. Unchanged rows and other search indexes remain
shared with the previous snapshot.

A graph publication can advance the physical journal position without
advancing the logical revision. The head identity and predecessor stamps
distinguish those publications. The follower publishes the completed
snapshot only after all checks succeed. Missing or damaged evidence, a
full-generation rollover, incompatible headers, or an excessive bounded
delta selects the existing full refresh.

## Consequences

Small verified repairs avoid rebuilding the entire snapshot. The bounded
receipt carries descriptors rather than graph bodies. A rollover still
rebuilds the snapshot, and a long suffix may exceed the evidence bound.
Pinned readers retain their original graphs and rows.

[Replica tests](../../test/jank/vector_patches.jank) cover same-revision
publication, rebased markers, multiple heads, mixed edits, retractions,
reversions and invalid evidence. The implementation is in
[search generation](../../src/javelin/search/generation.jank) and
[store](../../src/javelin/store.jank).
The [replica vector experiment](../../benchmarks/search/vector-replication.md)
measures refresh and reader costs.

Across 16 scored runs, all 350 M14 patch-only batches refreshed
incrementally, covering 356 patches. Six rollover batches used full
refresh. At 32 offered writes/s both versions accepted all writes;
write-to-serve p99 fell from 268–290 ms to 11–16 ms. At 128/s M14
accepted 1,716–1,768 of 2,560 writes, so the lag results at that rate
describe the admitted work.
