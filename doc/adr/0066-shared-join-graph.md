# ADR-0066 · Share the join graph and native operators

**Experiment · [M54](../../ROADMAP.md#m54-share-the-join-graph-and-native-operators)** · [Decision records](README.md)

[M55](0067-deferred-provenance-planning.md) measures how much of the
planning cost a caller can avoid when it needs only an answer.

## One query, two directions

Which posts have an author with a badge?

```clojure
[:find ?post
 :where [?post :post/author ?author]
        [?badge :badge/user ?author]]
```

Starting from a post, the query follows its author and then looks up
badges that refer to the author. Both facts point towards the same ID.
The query works even when the database has no facts *about* the author.
The ID connects the two facts.

```text
?post ── :post/author ──▶ ?author ◀── :badge/user ── ?badge
```

[M53](0065-factorized-provenance.md) could walk a tree of outgoing
references. This query has two possible starting points and neither
can reach the other by following outgoing references alone. That
limitation excluded 141 of the 146 STATS-CEB counts.

## Share the rules for joins

The [semijoin planner](../../src/javelin/query/semijoin.jank) already
recognizes both kinds of join. A shared value such as `?author` can be a
key with no attributes of its own. Adding `[?author :user/name ?name]`
turns it into an ordinary entity variable. The logical and typed planners
share the checks for reference edges and a connected, acyclic graph.
Repeated scalar values alone cannot establish a reference join.

The [provenance compiler](../../src/javelin/query/provenance.jank) chooses
a root and records the direction of each step. A reverse lookup changes
the direction of travel. The explanation still contains the original
fact, such as `[42 :badge/user 7]`. There is no invented inverse fact or
extra token for the shared key.

When a badge changes owners, one set of posts can lose support and
another can gain it. The retained plan traces paths from the changed fact
back to candidate roots in **both** the old and new snapshots. It can
then recompute those roots and share the others. The existing
[revision checks](0063-committed-changes.md) still govern which updates
can use the change history.

## Choose the work the answer requires

For one post and three badges, the example returns one row with three
derivations. Changing the projection to `(count ?post) .` still gives
one. Adding `:with ?badge` gives three. A weighted join can sum all
three assignments only when each contributes a different basis tuple.

* The compiler starts with the variables in the distinct basis. Knowing
  an entity determines the value of a single-valued attribute. Knowing
  a unique value determines its owner. The compiler repeats these steps
  until it learns no new variables. Only a single branch whose full
  binding follows from the basis can use the
  [weighted tree](../../src/javelin/query/count_tree.jank).
* Eligible projections and grouped aggregates use the existing
  [typed pipeline](../../src/javelin/query/pipeline.jank). Its internal
  native mode reports success only if the typed operator returns an
  answer. A decline leaves the logical evaluator available. The public
  planner retains its ordinary retry behavior.
* Computing support or explaining an answer still requires the logical
  facts. The native timings cover answer-only execution. An application
  that retains explanations pays separately for the graph and its upkeep.

The plan holds the logical graph, the result of that uniqueness check
and templates for the grouped and fused operators. Each experimental
plan binds its scalar inputs at compilation. Changing an input requires
another plan. Ordinary `d/prepare-q` can reuse its template across inputs.
Physical eligibility still depends on the current snapshot.
The [native adapter](../../src/javelin/query/provenance_native.jank)
requires a column view with the schema used to compile the plan.
The kernels bind column buffers inside the read scope. This experiment
adds no hints or options to `d/q` and changes no persisted facts.

## Verification

The [graph tests](../../test/jank/provenance_graph.jank) compare graph
traversal with ordinary queries. The [witness tests](../../test/jank/provenance_witnesses.jank)
combine a shared depot ID and a driver with a rating. They vary the
references and ratings over 32 states, reverse clause order and check
each product of input facts. The original reader must still give its
initial explanation after all the edits.

The [native tests](../../test/jank/provenance_native.jank) force physical
operators to decline and forbid a boxed retry from acquiring a native label.
The [benchmark](../../benchmarks/provenance/M54/README.md) checks the
original query forms, accepted execution paths and warm times. The M53
target allows 5% overhead for the same answer.

## Decision

Keep the shared reference rules and typed execution paths in the
experiment. Coverage grew from 9 to 150 of the same 266 queries.
The 141 additional queries were all STATS-CEB counts. All 146 counts
used the weighted tree and met the 5% target against ordinary and
prepared execution. The median combined time was 479.52 ms, compared
with 488.60 ms for ordinary queries and 483.89 ms for prepared queries.

The three M27 grouped queries also met both targets. For M24's
`reading-values`, the fused projection took 3.97 ms against 3.69 ms
for ordinary execution and 3.76 ms for prepared execution. That is
a large improvement over the [M53 row evaluator](../../benchmarks/provenance/M53/README.md)
at 435.26 ms and the only miss in the primary comparison. Five
additional processes ran 21 repetitions per path on the same build.
All five met both targets. The primary miss remains in the score.

**Plan construction is still expensive.** Across the 146 STATS queries,
M54 spent 99.80 and 96.20 ms compiling plans in the two runs. Ordinary
`d/prepare-q` spent 6.07 and 5.72 ms. M54 validates the query, expands
branches, builds the graph, records paths for updates and proves which
variables determine the rest. The two operations prepare different
capabilities. The measurements do not isolate the cost of each step.
For one-off queries, that extra work matters more than the small
difference in warm execution. Keep ordinary queries on the existing
planner while testing which work can be deferred until requested.

The [shared-key control](../../benchmarks/provenance/M54/tools/shared_bench.jank)
exercises the complementary case. Its 128 posts contribute 2,048 proofs
of 256 distinct post and tag pairs. Moving one post between owners
revisits 16 posts and shares the other 112 across revisions. Removing
one tag then revisits nine. Both the graph and its packed form reuse all
128 packages after an unrelated edit.

The in-memory results were mixed. On the 1,024-post tag and badge
query, M54 took 32.28 ms against 839.42 ms for ordinary `d/q`.
That is still a 26-fold advantage, though the M53 median was 28.63 ms.
For a simple 128-post count, the logical evaluator took 1.40 ms
against 0.51 ms for `d/q`. The native column results do not predict
the cost of walking individual facts.

The experiment still excludes minima, negation and calculated
bindings. All 113 original JOB queries require minima. The existing
[minimum operator](0008-join-trees.md) can identify a lowest value
without enumerating every joined row. An explanation must also define
which facts support a tied minimum and how a retraction changes that
support. Those semantics need a separate test before widening coverage.
