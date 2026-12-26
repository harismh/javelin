# ADR-0091 · Follow paged rows

**Experiment · [M78](../../ROADMAP.md#m78-follow-paged-rows)** · [Decision records](README.md)

An order can move between two baskets after the page holding its old
row has been evicted. Finding both baskets requires reading each end
of the transition at its own revision. A live filter also needs the
principal's row and the grants that hold at the new revision.

Use the [query row and fact readers](../../src/javelin/query.jank)
and the indexes of the pinned snapshot. The [policy evaluator](../../src/javelin/filter/policy.jank)
can follow the same local rows whether the database holds an entity
map or a paged row root. Resolve a bound identity again before serving
a live result. A reused name must never grant the original reader the
new principal's access.

The base rows can live on disk. The indexes, selected visible facts
and per-reader results still consume memory. The live filter requires
a local row store with the necessary indexes. Column imports, sparse
overlays and remote connections remain outside this experiment.

The [storage parity test](../../test/jank/subscription_disk.jank)
replays one trace on both stores. It checks transfers to a hidden
basket, grant changes, eviction, compaction, old reads after close,
reopening and identity reuse.
