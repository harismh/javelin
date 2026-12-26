# ADR-0089 · Bound incremental work

**Experiment · [M76](../../ROADMAP.md#m76-bound-incremental-work)** · [Decision records](README.md)

One changed row can touch every customer. Conversely, a single
customer can have 300 tags and 300 visits. A query returning just that
customer can have 90,000 witnesses. Counting changed rows alone misses
both costs.

The [maintenance planner](../../src/javelin/query/maintenance.jank)
budgets the work of finding affected roots and following indexed
probes. Stop discovery if the roots become dense or the postings cost
too much to visit. Discard partial work and rebuild from the target
snapshot. Coverage and lineage checks always come first.

For a branching query, the root can determine the entire distinct
contribution even when independent leaves have many matches. If the
probe budget expires and both compilers agree on the root and basis,
use the [factorized walker](0065-factorized-provenance.md) to count
support. In the example, one more tag adds 300 witnesses. It adds no
new customer. The same guard applies at startup. A linear scan can
build the result directly.

These budgets limit speculative work. A full rebuild or a query
returning all 90,000 pairs can still be expensive. The
[resource checks](../../test/jank/subscription_resources.jank) verify
the product and its update. The [rebuild checks](../../test/jank/subscription_rebuild.jank)
compare incremental and full evaluation.
