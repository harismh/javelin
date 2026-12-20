# ADR-0073 · Reuse unchanged proofs across snapshots

**Experiment · [M60](../../ROADMAP.md#m60-reuse-unchanged-proofs-across-snapshots)** · [Decision records](README.md)

## Who still uses this fact?

Invoices 101 and 102 both belong to Acme, an East customer. Move
the invoices to a West customer, one per transaction. Acme stays
in the East throughout.

```clojure
[:find ?invoice
 :where [?invoice :sale/customer ?customer]
        [?customer :customer/region "East"]]
```

| After | Invoices in the result | Invoices using Acme's region | Did the region fact leave the explanation? |
| --- | --- | ---: | --- |
| Initial load | 101, 102 | 2 | |
| Move 101 | 102 | 1 | No |
| Move 102 | None | 0 | Yes |

On the second move, the reader can check that Acme's East assignment
still exists. Only the invoice link was retracted. Looking at invoice
101 alone on the first move would have missed the continuing use of
Acme's region by invoice 102.

[M59](0072-differential-provenance.md) answered this question by
walking all proofs in both snapshots. For packed proofs this required
decoding even the parts shared unchanged between revisions.

## Decision

A reader that repeatedly explains a query can build a private index
over the [retained proofs](../../src/javelin/query/provenance_storage.jank).
Each root is the entity where a proof starts, an invoice in this
example. Count each fact once per root, even if two alternatives for
the same root use it. A fact enters the explanation when its count
becomes positive and leaves when the count reaches zero.

The [reader](../../src/javelin/query/provenance_diff.jank) tracks
proof multiplicity separately. Two proofs of the same distinct input
can contribute once to a sum. Removing either proof changes the
explanation even if the sum stays the same. The reader can consult
the [aggregate index](../../src/javelin/query/provenance_aggregate.jank)
for the value and tied winners of a changed group.

For an incremental refresh the retained state records its starting
state's identity token and the root IDs affected by the edit. It
holds no pointer to the previous state. A reader can use those IDs
only when the token matches the state it indexed. Two readers that
reach the same revision through different steps can have different
sets of changed roots.

A reader at A can advance directly to C when the refresh began at A.
If the target was built by advancing B to C, the reader at A cannot
rely on that last step alone. It compares the full endpoints and
rebuilds the index. [Exact tracking](0063-committed-changes.md)
can accelerate a refresh within its bounded window. The database
still follows the [same history policy](0071-history-policy.md).

The reader also uses the full comparison after a dense rebuild, when
change records expire, or when a floating-point sum requires
recomputation. A new index is built over the target in each case.
An ordered result can still require a comparison of every output row.

The index belongs to the experimental reader. Applications can still
run ordinary queries, retain a query or compare two snapshots once
without building it. No transaction writes this index to disk.

## When reuse pays

In the [matched benchmark](../../benchmarks/provenance/M60/README.md),
one customer moved eight invoices between regions. Increasing the
report from 1,024 to 4,096 invoices left the indexed reader with eight
roots to visit and two facts to check. It decoded 16 packed proofs
across both snapshots. The previous comparison decoded 8,208 at the
larger size, counting the additional pass over all contributors.

| Reader over 4,096 invoices | Refresh and compare | Including all preparation | Process footprint |
| --- | ---: | ---: | ---: |
| M59 in-memory graph | 99.76 ms | 192.43 ms | 211 MiB |
| M60 in-memory graph without index | 106.64 ms | 181.52 ms | 226 MiB |
| M60 in-memory graph with index | 0.52 ms | 117.60 ms | 211 MiB |
| M59 packed proofs | 462.34 ms | 603.35 ms | 197 MiB |
| M60 packed proofs without index | 432.04 ms | 548.45 ms | 229 MiB |
| M60 packed proofs with index | 1.33 ms | 337.87 ms | 245 MiB |

Times are medians of four runs. The indexed packed refresh ranged
from 1.21 to 13.37 ms. Preparation includes planning,
building the original proof state and, when requested, indexing it.
Footprint comes from three separate processes per case, each holding
both snapshots and the reference data. The packed comparison used
more memory even with indexing off. [M61](0074-packed-proof-memory.md)
investigates the increase.

The packed index alone cost 203 ms to build. A one-off fresh
explanation took about 307 ms on the default M60 build, less than
preparing a packed reader for a single comparison. Repeated small
edits are the strongest case for keeping the index. When all 1,024
invoices moved, rebuilding and comparing took 75.28 ms with indexing
and 61.03 ms without it, before charging for the initial state.

The [witness tests](../../test/jank/provenance_witnesses.jank)
compare 647 reader updates with fresh evaluations. The
[reader tests](../../test/jank/provenance_diff.jank) cover a shared
fact losing its last user, independently built snapshots, skipped
steps and floating-point sums.
