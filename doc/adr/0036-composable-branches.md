# ADR-0036 · Compose branches with joins and aggregates

**[M24](../../ROADMAP.md#m24-compose-branches-with-joins-and-aggregates)** · [Decision records](README.md)

## Decision

Let a disjunction extend an incoming row with zero or more distinct
tuples of new values. A join, projection or aggregate can then read those
values from the row like any other binding. When all exported variables
are already bound, the [M23 filter](0035-logical-filters.md) can still
stop at the first match.

Consider a query for the people who wrote or directed each film.

```clojure
[:find ?film ?person ?name
 :where [?film :film/title ?title]
        (or-join [?film ?person]
          [?film :film/writer ?person]
          [?film :film/director ?person])
        [?person :person/name ?name]]
```

The title scan supplies `?film`. Either branch can supply `?person`,
which becomes the starting point for the name lookup. The query uses
the same `d/q` and prepared query APIs as a single join.

## Where duplicates matter

Suppose Jo wrote and directed *Night Train*, and Kai also wrote it.
The two branches yield three credits. The next join sees two people.
If Jo also directed a different film, that film still gets its own row.

The branch compares the complete tuple it exports for **one incoming
row**. It ignores bindings private to a branch. Later, the projection or
aggregate decides which of those rows are distinct for the requested
`:find` and `:with` variables. For example, `(count ?person)` across
both films counts two people. Adding `:with ?film` counts three distinct
film and person pairs.

## How the compiler connects the operators

The [planner](../../src/javelin/query/pipeline.jank) tries the existing
filter first. When a branch has to produce bindings, the
[row planner](../../src/javelin/query/row_extension.jank) starts with a
typed scan and adds steps as their inputs become available. It schedules
each comparison as soon as both sides are known. A filter on the film
can therefore reject it before either credit lookup. In the film query,
`d/explain` reports `:logical-method :row-extension` and
`:branch-outputs [?person]` on the source. The name lookup reads
`?person` from the same row as `?film`.

An `or-join` shares the variables in its declaration. Scalar query inputs
remain visible in every arm. Each arm can also introduce private names.
For example, a branch can find a writer and check that the same person
didn't direct the film. Nested negation can stop after finding one
matching director credit. A failed attempt leaves the next arm's
inputs intact.

The source records which variables together identify a row. This set
includes the scan's entity, bindings introduced by multivalued lookups
and the values exported by branches. If the aggregate keeps all of them,
it can consume each row once. Otherwise the existing aggregate operator
removes duplicates on the requested basis before counting or summing.

## Memory and fallback

The plan stores instructions and slot numbers. Each execution borrows
the selected revision's columns under a read lease. The
[native loop](../../src/javelin/query/fused_rows.jank) keeps temporary
bindings and a table of exported tuples for each active branch stage.
It compares strings by content and reuses the table on the next input
row. In the example, the table holds one film's credits at a time,
even when the scan covers a million films.

The stages divide the configured spill budget among themselves, with
a ceiling of 65,536 distinct tuples per stage per incoming row. This
limit covers the branch tables. Grouping, sorting and the final result
have their own storage costs. If a table fills, the query discards the
partial result and starts over with the general evaluator. If only the
fused consumer declines, the same source can supply owned rows to the
ordinary projection or aggregate.

The compiled path needs a connected scan and forward lookups over
long, reference or string columns. Every arm must supply compatible
types for the exported tuple. Queries that need a reverse lookup,
an unsupported expression inside a branch or a larger logical program
can still use the general evaluator. The planner accepts up to 24 outer
fact patterns and 64 nodes across the logical clauses. Each stage has
64 private slots.

## Verification

The [focused tests](../../test/jank/composable_branches.jank) exercise
overlapping pairs, several branches in sequence, branch-local names
and nested negation. They compare direct and prepared queries with
evaluation over the snapshot's facts before and after edits and
compaction. A forced retry exhausts the branch budget after a full
batch has reached the consumer.

The [plan fixtures](../../test/reference/compiler-plans/README.md)
check the selected plan and record which operators finish. The
[generated cases](../../test/jank/compiler_properties.jank) check
results against a separate model.

The [composition study](../../benchmarks/relations/composition.md)
reserved one query until the compiler was frozen. Both arms of
[`heldout-rollup`](../../benchmarks/relations/composition-workload.edn)
return an owner and a measurement. The owner determines the group
through two joins. A region exclusion filters the rows before the
query sums the measurements and counts each group's contributions.
When the two measurements for a reading differ, both contribute.
When they agree, the reading contributes once.
The first trial returned all three expected groups. An untimed replay
confirmed that the row extension fed the fused aggregate directly.

Removing `:with ?owner ?group ?rank` gives the same answer on this
fixture. Each reading has one owner and rank, and each owner belongs
to one group. The compiler doesn't yet prove those dependencies across
the branches. It therefore runs a separate distinct step for this form.

That check [exposed a failure](../../benchmarks/relations/results/2026-12-18/m24/reduced-basis-first.log)
in the shared aggregate sort. The [sort](../../src/javelin/query/spill.jank)
now encodes each key once, keeps the original entries reachable and
sorts their positions. The regression test checks the same grouped
answer in memory and with a budget that forces disk runs.

After the fix, the original query took 3.89 ms warm at 32,768
readings (median of four calls). The [version without `:with`](../../benchmarks/relations/results/2026-12-18/m24/reduced-basis.log)
took 143.86 ms in one warm call. Both compiled the branches. Only the
first fed the fused aggregate. In this example both arms read the same
single-valued owner attribute from the same reading. A future planner
could use that fact to prove uniqueness even when the owner is absent
from the aggregate's inputs.
