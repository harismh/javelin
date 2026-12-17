# ADR-0024 · Bounded vector maintenance

**[M11](../../ROADMAP.md#m11-bounded-vector-maintenance)** · [Decision records](README.md)

## Decision

Offer opt-in caller-driven maintenance with `{:vector-opts {:rebuild :bounded
:max-pending-edits N}}`. The writer checks the number of distinct pending
entity IDs per vector attribute before committing. Exceeding the limit
rejects the transaction with `:vector-backlog`. The default synchronous
and unbounded deferred modes remain available.

The caller runs `d/rebuild-vector-index!` outside a transaction. The
maintenance step inserts new nodes and rewires moved nodes using HNSW
neighbor search and diversity selection. Incoming links to moved nodes
remain traversable. Deletions and windows larger than the greater of 64
and half the base node count use a full rebuild. The resulting graph has
an empty delta and uses the existing generation format.

Publication follows [ADR-0023](0023-vector-rebuilds.md). Concurrent edits
are rebased onto the replacement. If the rebased delta exceeds the cap,
publication returns `:stale` with reason `:vector-backlog`. A per-open-store
gate returns `:coalesced` for the active attribute and `:busy` for another
attribute. Neither status queues follow-up work. A failed build releases
the gate so the caller can retry. No background worker is started.

Expected backlog refusals cross the native writer and WAL boundaries as
data. The public call raises the refusal after leaving those scopes.
Grouped writes can therefore reject one request without discarding its
neighbors. An explicit transaction still rolls back on refusal.

An unsaved primary can repair its graph without emitting a journal frame.
If a replica still holds an older graph and replay would exceed its cap,
it refreshes from the durable rows at the applied revision. The refresh
keeps the replica's pending delta within the configured bound.

## Consequences

The cap bounds distinct pending IDs, including deletions. It does not
bound wall time, graph size, or the number of writes to one ID. A caller
must schedule maintenance and retry rejected writes. A transaction touching
more new distinct IDs than the cap must be split or the cap increased.
Full rebuilds and
durable generation publication can still be expensive. Approximate
results may change after rewiring; exact search remains the default.
Retained snapshots retain their original graph and delta.

## M11 measurements

The [sustained vector experiment](../../benchmarks/search/sustained-vector.md)
used 1,024 vectors and two 10-second trials per rate. At 64/s both trials
accepted all 640 writes, with peaks of 36 and 39 pending IDs. At 128/s
the trials rejected 11 and 51 writes. At 512/s they accepted 1,226–1,295
of 5,120 offered writes. The cap bounds pending work at the cost of
rejections under sustained pressure.

Both quiescent 16-probe recall@10 checkpoints scored 1.00 in all eight
M11 trials. These measurements do not establish recall during active
updates. See the report for matched controls and timing details.
