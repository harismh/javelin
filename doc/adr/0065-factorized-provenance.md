# ADR-0065 · Compile factorized provenance

**Experiment · [M53](../../ROADMAP.md#m53-test-a-shared-provenance-compiler)** · [Decision records](README.md)

[M54](0066-shared-join-graph.md) follows up on the coverage and
execution costs measured here.

## What can a plan share?

A film has 20 actors and 10 directors. Consider this projection.

```clojure
[:find ?film
 :where [?film :film/actor ?actor]
        [?film :film/director ?director]]
```

The answer is one film. To check membership, both lists must be
nonempty. To count the ways to derive the row, multiply their sizes.
To explain the result, give every fact a token and keep the product
of two sums.

```text
(a₁ + a₂ + … + a₂₀) × (d₁ + d₂ + … + d₁₀)
```

That expression has 30 fact references. Listing 200 pairs would take
400 references. The saving comes from keeping independent choices
separate, before any byte compression. Projecting the actor and the
director as well would require returning all 200 pairs.

The [weighted join tree](0008-join-trees.md) already exploits this
independence for counts. [Incremental maintenance](0064-incremental-positive-queries.md)
keeps the number of derivations for each output key. The question for
M53 is how much of that reasoning a shared compiler can express and
what keeping the actual derivations costs.

## Interpret one positive plan three ways

The [experimental compiler](../../src/javelin/query/provenance.jank)
associates a value with each binding. A choice between derivations
combines their values by addition. A conjunction of independent
factors combines them by multiplication. The operations depend on what
the consumer needs, following the [provenance semiring model](https://www.cs.ucdavis.edu/~green/papers/pods07.pdf).

| Interpretation | Input fact | Alternatives | Joint requirements |
| --- | --- | --- | --- |
| Membership | True | Either | Both |
| Support | 1 | Add counts | Multiply counts |
| Explanation | Entity, attribute and value | Sum of expressions | Product of expressions |

The compiler keeps variables that distinguish requested rows. It
can sum away an unobserved choice within a factor before combining
it with another factor. The visible answer uses the distinct
[Datalog basis](0039-distinct-aggregation.md). In the film example,
`(count ?film)` gives 1. Adding `:with ?actor` gives 20. Each of the
20 keys has support 10. A deletion can change the support without
changing the visible count.

The implementation keeps this experiment internal. The public planner
does not load the prototype, modify stored facts or allocate explanation
state. A plan contains no borrowed column addresses. A fact token names
a logical EAV triple in a snapshot. It cannot identify the transaction
that first asserted the triple or distinguish two historical assertions
of the same triple.

## Where specialization happens

The compiler expands up to 64 positive alternatives. Each arm must
form a connected tree of indexed facts directed away from the same
root variable. It attaches eligible numeric comparisons to individual
leaves and checks which variables the projection or aggregate needs.
The prototype supports relations, counts and sums. Cycles, negation,
recursion, ranked search and arbitrary expressions remain outside it.

A jank macro emits separate walkers for the three interpretations.
Each visits the same tree, so a caller chooses the algebra once.
The walkers still manipulate maps of bindings on the row path. A
successful compilation therefore says little about the cost of a
scan. It also does not establish that a native loop exists for that
query.

For an eligible typed count, the compiler first proves that the
distinct basis determines the full binding through single-valued
attributes. Only then can the [native tree](../../src/javelin/query/count_tree.jank)
count all combinations. The prototype can also ask the existing
[grouped count operator](../../src/javelin/query/group_count.jank)
to execute an eligible group. These paths reuse the existing kernels.
Building an explanation requires reading the contributing facts.

## What survives a commit?

The [retention experiment](../../src/javelin/query/provenance_storage.jank)
groups explanations by root entity. Unchanged roots can share the
same immutable package with the previous revision. The graph form
keeps the expressions in memory. The packed form interns repeated nodes
within each root, writes a dictionary of facts and basis keys, and
refers to earlier nodes by variable-length integers. It uses zlib only
when the result is smaller. Packing separate roots permits replacing
one without rewriting a global dictionary. It can also repeat a fact
that many roots share.

Both forms keep support by root and across roots. A reader uses the
[exact committed changes](0063-committed-changes.md) to follow reference
paths in both snapshots. It can then remove old contributions and add
the replacements without decoding unrelated roots. The answer still
depends on the global set of supported keys. A missing interval,
different store or broken revision chain requires a fresh build.
The prototype rechecks every affected root on covered changes and
recomputes the answer from global support. Its refresh cost can still
grow with the entire result. M52's [adaptive selector](0064-incremental-positive-queries.md#choosing-a-refresh-route)
has a separate cost model for maintaining counts alone.

## How to judge the experiment

* Compare all interpretations with ordinary queries. Independently
  verify the actual facts in each proof, including repeated factors.
  Recheck retained results after edits and after a history gap.
* Reserve a new combination of operators until the implementation is
  frozen. Record successful execution separately from unsupported plans,
  simplified queries and reuse of an existing native kernel.
* For equivalent analytical work, target warm time within 5% of the
  existing native path. Account separately for building a plan,
  constructing retained state, refreshing it and returning the answer.
* Compare packed payload size, the size of the uncompressed graph
  encoding and the cost of retaining the whole state. Support maps,
  snapshot references and allocation overhead can outweigh the payload.

The [independent test](../../test/jank/provenance_witnesses.jank)
enumerates the 128 subdatabases of the overlapping union from M52.
It compares each small expression with a prescribed multiset of
products of fact tokens. The category arm uses the owner fact twice.
A proof that drops the second use would pass a test that simply sets
all present facts to one.

## A combination held back from the compiler

The [reserved query](../../benchmarks/provenance/M53/tools/heldout.edn)
counts distinct pairs of label and owner category. A post can supply a
label through a tag or through its owner. The category participates
in the basis via `:with`, and multiple posts can support the same pair.
The first native trial used the frozen compiler and 128 posts.

| Edit | Distinct pairs | Derivations | Unchanged roots reused |
| --- | ---: | ---: | ---: |
| Initial result | 8 | 384 | — |
| Change one owner's category from x to y | 9 | 384 | 120 |
| Retract tag x on one of those posts | 9 | 383 | 127 |
| Retract tag x on the other seven | 8 | 376 | 121 |
| Restore the original category | 8 | 376 | 120 |

The new pair `["x" "y"]` first had eight derivations, then seven,
then none. It disappeared only after the last retraction. The graph
and the packed form shared the same number of roots by object identity.
Both still returned the original answer from the retained snapshot.

## Where the plan stops generalizing

The [workload inventory](../../benchmarks/provenance/M53/README.md)
tests the original query forms. The first reason for declining a
query matters when choosing the next compiler change.

| Workload | Compiled | First obstacle |
| --- | ---: | --- |
| [JOB](../../test/reference/job/expected.edn) | 0 of 113 | Every projection asks for minima. |
| [STATS-CEB](../../benchmarks/stats-ceb/README.md#run-javelin) | 5 of 146 | Several patterns can refer to the same value variable. |
| [M24](../../benchmarks/relations/composition-workload.edn) | 1 of 3 | Two queries use negation. |
| [M27](../../benchmarks/relations/distinct-aggregation-workload.edn) | 3 of 4 | One query binds the result of an arithmetic expression. |

For example, STATS-CEB query 58 joins badges, votes, post history
and posts through the same user. A directed walk through outgoing
references has no single starting point that reaches all four.
The [existing planner](../../src/javelin/query/semijoin.jank) can group
the incoming edges around the user. It can also introduce a shared
key when the query never asks for any facts about that user.

The distinction shows up throughout the [generated workload](../../benchmarks/stats-ceb/prepare.py).
Of the 141 declined counts, 126 share a value variable that also
appears as an entity, nine share only a value key, and six do both.
The five accepted counts have no repeated value variable. This makes
join direction and shared keys the first issue to test before adding
more interpretations. Other restrictions can still apply after the
first one is removed.

## Decision

Keep the [prototype](../../src/javelin/query/provenance.jank) as an
opt-in experiment. The held-out query demonstrates that the same
description of a join and an overlapping union can produce distinct
answers, support counts and explanations across edits. The cost of
executing that description depends heavily on the physical operators.

The [M53 comparison](../../benchmarks/provenance/M53/README.md)
shows both effects. For 1,024 posts with eight tags and 16 badges
per owner, the query projects each post once. Keeping the choices
separate reduced median execution from 856.06 ms to 28.63 ms.
Across ten refreshes, including a gap of 33 commits, M52 took
3,830 ms to maintain support on this workload. The experimental graph
took 127 ms and the packed version took 253 ms while retaining the
explanations as well. For a simpler join M52 took 19.86 ms, the graph
took 38.77 ms and the packed form took 61.59 ms.

The benefit of packing depended on how much the derivations shared.
For tags and badges, packed explanations occupied 241,478 bytes against
603,195 bytes for compressed lists of the same derivations. For the
overlapping union, the lists were smaller at 96,621 bytes against
112,472 bytes for the packed graph. Both comparisons count payloads
only. The experiment keeps all state in memory.

On tags and badges, packing reduced the estimated increase in heap use
after collection from 22.60 to 12.90 MiB. Yet the median sampled peak
physical footprint of the process rose from 90.97 to 107.44 MiB.
Measuring only the encoded explanations would miss the cost of building
and retaining the rest of the state.

All five accepted STATS-CEB counts stayed within 5% of both prepared
and direct execution by reusing the native weighted tree. The four
accepted M24 and M27 queries went through the row walkers and took
72–115 times as long as direct execution. These walkers allocate
binding maps and perform logical fact lookups where the existing
compiler can operate on typed batches. The timings cover each path
end to end and do not isolate individual sources of overhead.

Keep the specialized operators in the public planner. The next
experiment should reuse its join graph, including incoming references
and shared keys, and lower a factored plan to the same typed operators.
Use the symbolic interpretation to check derivations on small cases.
Measure explanation retention separately for applications that need it.
