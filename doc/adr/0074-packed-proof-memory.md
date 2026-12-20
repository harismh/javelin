# ADR-0074 · Limit memory use during packed comparisons

**Experiment · [M61](../../ROADMAP.md#m61-limit-memory-use-during-packed-comparisons)** · [Decision records](README.md)

## What has to stay alive?

A post has 32 tags. It changes owners, and both owners are in the
same category. This query still returns the post, with the same number
of proofs.

```clojure
[:find ?p
 :where [?p :post/owner ?who]
        [?p :post/tag ?tag]
        [?who :person/kind "x"]]
```

An explanation needs the old and new owner links. It also has to know
whether another post still uses the first owner's category. The reader
can answer that second question with the set of contributing facts.
It need not keep every expression that led to those facts.

## The memory question

[Packed proofs](0065-factorized-provenance.md) store the graph for
each root entity in a separate package. Compression limits the space
occupied by that package between reads. A comparison also needs
temporary memory to decode it.

In the [M60 measurements](../../benchmarks/provenance/M60/README.md),
refreshing a report on 4,096 invoices and explaining the change left
the process at 197 MiB on M59, 229 MiB on M60 with indexing off and
245 MiB with indexing on. These were whole-process observations after
verification. They included both snapshots, the independent reference
model and memory held by the allocator. They could not tell us how
much of the difference arose during comparison.

The [M61 controls](../../benchmarks/provenance/M61/README.md)
measured the process immediately before and after comparison. In
one series the collector ran on its own schedule and the reference
answers were already in memory. Comparing two independently built
snapshots started near 181 MiB on both M59 and M60. They finished
at 233 and 285 MiB respectively. Each allocated about 1.75 GiB on
the garbage-collected heap over the course of the comparison. The
heap recycled much of that memory during the run.

On the indexed refresh, the M60 comparison itself added no measurable
physical footprint at those boundaries. With the reference calculation
deferred, the median rose from 110 MiB after comparison to 204 MiB
after validation. The original measurement included that work. A
collection after releasing the results reduced heap use without a
corresponding drop in process footprint.

## Decision

Keep temporary expression data local to a root. Previously the
[comparison](../../src/javelin/query/provenance_diff.jank) remembered
which expressions it had visited across all roots. It also cached
normalized expressions for the entire comparison. Both collections
could keep decoded graphs reachable long after the reader finished
comparing them.

Collect contributing facts and compare expressions during the same
visit. When the two snapshots share a package, its facts contribute
to both snapshots. When the proofs differ, retain the expressions the
explanation returns. Repeated factors and alternative proofs still
count separately. Each fact counts once per root for the purpose of
tracking its presence in the explanation.

For a one-off comparison, mark each fact in a temporary map as
present in the old proofs, the new proofs or both. A shared package
marks its facts on both sides in one visit. Build two fresh sets
containing only the facts that entered or left the explanation.
This lets the temporary map go away while the caller keeps the
result. A separate database lookup tells whether a fact that left
was actually retracted.

The [packed reader](../../src/javelin/query/provenance_storage.jank)
can now answer “which facts?” without reconstructing a symbolic
expression for every node. It checks the dictionary and record
references, then follows the graph backwards from the query's
projected inputs. A fact in the dictionary counts only if one of
those inputs reaches it. Unused records still have to be well formed.
The packed format stays the same.

The optional indexed reader stores each root's distinct facts in a
vector. It can reuse counts across roots instead of building a new
map on every comparison. When the last post leaves the first owner,
the count for that owner's category falls to zero. The category
leaves the explanation even though the database still contains it.

| What the reader needs | Work on a packed root |
| --- | --- |
| A single comparison, shared package | Read the contributing facts once for both sides. |
| A single comparison, distinct packages | Decode each present package once for both the proof and its facts. |
| Initial reader index | Read the contributing facts without rebuilding expressions. |
| An indexed refresh from the expected state | Visit the affected roots and decode changed packages. |
| An indexed comparison without a direct refresh | Build the target index and compare its fact counts with the original index. Compare distinct proofs in full. |

The largest individual root still matters. A compressed package needs
space for the uncompressed bytes, the dictionary and a traversal of
its nodes and edges. The reader also keeps the facts needed across
roots, and a large change can return many expressions. Scoping the
temporary work to a root places no fixed limit on the size of the
explanation or the process.

## Results

In the [matched runs](../../benchmarks/provenance/M61/README.md),
eight of 4,096 invoices changed groups. A refresh left 4,088 root
packages shared. Without an index, M60 decoded 8,208 packages. M61
decoded 16 and read the contributing facts in the other 4,088 once.
With the index already built, both versions decoded just 16 packages.

In the original measurement protocol, both snapshots and the
reference answers stay in memory through verification. The following
medians come from three processes per case. Allocation counts bytes
allocated on the garbage-collected heap during comparison. Footprint
measures the entire process after verification and collection.

| Packed comparison | M60 allocated | M61 allocated | M60 footprint | M61 footprint |
| --- | ---: | ---: | ---: | ---: |
| Two independently prepared snapshots | 1,792 MiB | 1,023 MiB | 284.5 MiB | 227.7 MiB |
| Same pair, including a new index for the target | 2,323 MiB | 1,381 MiB | 361.6 MiB | 280.0 MiB |
| After refreshing without an index | 936 MiB | 466 MiB | 214.4 MiB | 193.9 MiB |
| After refreshing with an index | 2.1 MiB | 2.2 MiB | 228.8 MiB | 211.5 MiB |

The [benchmark guide](../../benchmarks/README.md#memory-during-packed-comparisons)
shows the series where the benchmark built its reference answers
after comparison. The indexed refresh used more memory at setup
in that series. In separate timing runs it took 1.43 ms, up from
1.26 ms. Building the initial packed index cost 201 ms.
Keeping it makes the most sense for repeated small edits.

One further check caught a problem that the comparison clock missed.
An earlier draft reduced allocation yet left 30 to 55 MiB of extra
heap in use after collection while the result was held. With the
temporary map and fresh difference sets, the median increase over
setup was 0.36 MiB for a refresh and 0.39 MiB for independent
snapshots without indexing. This measures a change in heap use
while the result is live. It cannot identify every object that the
collector kept.

## Checking the result

[The witness tests](../../test/jank/provenance_witnesses.jank) compare
fresh evaluation, retained states and the [indexed reader](0073-reuse-unchanged-proofs.md)
across 657 transitions. They exercise the 32-tag query after the
connection closes and compare packed and in-memory representations
in both directions.
The [storage tests](../../test/jank/provenance_storage.jank) cover
unreachable facts and malformed packages.
