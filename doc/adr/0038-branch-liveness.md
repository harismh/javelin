# ADR-0038 · Prune unused branch outputs

**[M26](../../ROADMAP.md#m26-prune-unused-branch-outputs)** · [Decision records](README.md)

## Decision

For each typed `or` or `or-join`, keep only the outputs that another
operator needs. A binding is **live** at the end of a branch if a later
step can use its value. When no outputs are live, the first successful
arm lets the input row pass. When some are live, the branch emits each
distinct combination of their values once per input row.

Consider a catalog where each film has one release year. How many films
in each year have at least one writing or directing credit?

```clojure
[:find ?year (count ?film)
 :where [?film :film/year ?year]
        (or [?film :film/writer ?person]
            [?film :film/director ?person])]
```

Jo and Kai wrote *Night Train*, and Jo also directed it. Finding Jo's
writing credit is enough to count the film once. A film with no credits
still fails the test. The same two patterns can do different work when
the rest of the query changes.

| What the query asks for | What the branch must supply |
| --- | --- |
| Count films with a credit | One successful match per film |
| Add `:with ?person` to that count | Both Jo and Kai, with Jo counted once |
| Add `[?person :person/country "JP"]` after the branch | Every distinct person the next join might match |

In the last case, stopping at Jo could miss a film if only Kai matches
the country. The aggregate can still need duplicate removal if both
people match.

## When only some outputs survive

Suppose each person has one country. This query counts each film once
in every country represented by its writers or directors.

```clojure
[:find ?country (count ?film)
 :where [?film :film/year ?year]
        (or-join [?film ?person ?country]
          (and [?film :film/writer ?person]
               [?person :person/country ?country])
          (and [?film :film/director ?person]
               [?person :person/country ?country]))]
```

Each arm still binds `?person` to look up the country. Only `?country`
leaves the branch. If Jo and Kai share a country, the branch emits it
once. If their countries differ, both survive.

This matters for the [M25 dependency proof](0037-branch-dependencies.md).
Each person determines one country, but a film can have several.
Once the planner removes the person from the output, it must prove
uniqueness again for the remaining fields. Here the row key contains
both `?film` and `?country`.

## Planning and execution

The [branch planner](../../src/javelin/query/row_extension.jank) starts
with the variables used by `:find`, `:with`, ordering, arithmetic and
predicates. As it schedules each branch it also checks which names the
remaining clauses can read. A later pattern can use an existing value
on either side of the attribute. A later `or-join` or `not-join` shares
only its declared variables. A private variable with the same name as
an earlier output doesn't keep that output alive.

The planner compiles each arm in full before choosing which values to
export. A lookup can fail, and a nested negation may still reject a
candidate. The [native loop](../../src/javelin/query/fused_rows.jank)
waits for a complete match. With zero exported fields it stops at the
first match and allocates no table of branch results. Otherwise it uses the
[existing per-row table](0036-composable-branches.md) with one field
per live output.

The [source description](../../src/javelin/query/row_source.jank) in
`d/explain` shows which fields crossed the branch boundary. For the
first query it includes the following entries.

```clojure
{:logical-method :row-extension
 :branch-outputs []
 :pruned-outputs [?person]}
```

This optimization applies to typed disjunctions. Other input rows
can still reach the same aggregate key. The [aggregate](../../src/javelin/query/aggregate.jank)
and [projection](../../src/javelin/query/project_rows.jank) operators
continue to check whether the query retains enough fields to tell
those rows apart.

## Verification

The [focused tests](../../test/jank/branch_liveness.jank) compare
direct and prepared calls with evaluation over the same facts.
The [plan fixtures](../../test/reference/compiler-plans/README.md)
cover a count, a page of ordered results and two queries that differ
only in which variables `:with` retains. The [generated tests](../../test/jank/compiler_properties.jank)
check the number of fields kept and dropped across edits and compaction.

The [M25 counterexample](../../benchmarks/relations/dependencies-workload.edn)
chooses a rank or units value and then discards it. The query already
requires a rank, so one arm always succeeds. The [M26 study](../../benchmarks/relations/liveness.md)
held back two [new queries](../../benchmarks/relations/liveness-workload.edn)
until the compiler was frozen. Either arm can fail in each query.
A [second check](../../benchmarks/relations/liveness_facts_oracle.py)
reconstructed all twelve expected results for the new queries and
their controls directly from the stored facts.

* The first query counts readings that pass either test. At one million
  readings, 32,902 candidates failed both tests and 76,413 passed both.
  The result included 316,612 readings. Adding `:with ?w` kept the
  distinct values that passed and raised the count to 391,772.
* The second query uses the owner in a later join and discards another
  binding. The branch emitted just the owner. M25's proof that each
  reading determines its owner still applied. All four group totals
  matched the [independent model](../../benchmarks/relations/liveness_oracle.py).

Changing the first query to count ranks instead of readings leaves only
684 distinct tag and rank pairs. The branch can stop at the first match,
but different readings can produce the same pair. The execution trace
confirmed that the aggregate still checked for duplicates.

## Follow-up

[M27](0039-distinct-aggregation.md) keeps exact duplicate removal inside
the typed aggregate loop when the remaining basis is not proven unique.
