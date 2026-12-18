# ADR-0037 · Infer functional dependencies across branches

**[M25](../../ROADMAP.md#m25-infer-functional-dependencies-across-branches)** · [Decision records](README.md)

## Decision

When every successful arm obtains an output through the same sequence
of single-valued lookups from the same input, the input determines the
output. The compiler can use this functional dependency to shorten the
key that identifies a row. Projection and aggregation can then skip a
duplicate check if the query retains that key.

Consider a catalog where a film has one studio and several tags. Which
countries produced films tagged as debuts or festival selections, and
how many minutes of film did each country produce?

```clojure
[:find ?country (sum ?minutes) (count ?film)
 :where [?film :film/minutes ?minutes]
        (or-join [?film ?company]
          (and [?film :film/studio ?company]
               [?film :film/tag "debut"])
          (and [?film :film/studio ?company]
               [?film :film/tag "festival"]))
        [?company :company/country ?country]]
```

Suppose *Night Train* runs for 90 minutes and has both tags. Both
branches return the same studio. The [M24 branch operator](0036-composable-branches.md)
already collapses the two matches into one. A later join still needs
`?company` to find the country. But the film ID alone identifies the
row, and `(count ?film)` keeps that ID in the aggregate's input.
The reducer can add 90 minutes and one film directly.

## When distinct still matters

Change the second arm to read `:film/distributor`. Even if each film
has only one distributor, the studio and distributor can be different
companies in the same country. Both companies now reach the country
lookup. The aggregate must count *Night Train* once for that country.
Adding `:with ?company` would deliberately count both contributions.

The compiler keeps the usual Datalog rules for `:find` and `:with`.
The query author can choose which contributions to count without
supplying an execution hint.

## How the compiler proves the dependency

The [branch planner](../../src/javelin/query/row_extension.jank) follows
the instructions that bind new values. It works with the slots assigned
to each variable after resolving scope. Two arms can use different names
for the same intermediate lookup, or reuse a name for unrelated values.

1. Start a path at an incoming value or another output of this branch.
   Extend it through single-valued attributes. A multivalued lookup can
   produce several answers, so the proof stops there.
2. At each disjunction, keep only paths that agree in every arm. A
   test inside `not` cannot establish a binding outside that test.
3. Keep all outputs in the row. Remove a proven output from the key
   that identifies the row. If it depends on a second output that can
   vary, that second output stays in the key.

The planner only follows instructions that bind a new variable. It
doesn't infer a dependency from a literal entity ID, an equality test
or two different incoming variables that happen to refer to the same
entity. These cases retain the existing row key.

For the studio query, the [source](../../src/javelin/query/row_source.jank)
in `d/explain` includes these fields.

```clojure
{:basis #{?film}
 :branch-outputs [?company]
 :dependencies {?company [?film :film/studio]}}
```

The [projection](../../src/javelin/query/project_rows.jank) and
[aggregate](../../src/javelin/query/aggregate.jank) operators already
check whether their inputs cover this key. An aggregate that keeps
only the country and the runtime still needs to check for duplicates.
Two different films can have the same runtime and country.

## Snapshot and execution

The planner reads cardinalities from the columns of the selected
snapshot. A prepared query repeats the proof when it binds to a
snapshot. The proof doesn't inspect stored values or depend on how
often the arms overlap. The branch operator still compares the complete
exported tuple for each incoming row. Its memory budget and retry
behavior stay the same.

## Verification

The [focused tests](../../test/jank/branch_dependencies.jank) check
overlapping arms, different paths through private variables, nested
branches, ordered pages and retained snapshots. They also reuse a
prepared query on a second database where an item can have several
owners. The query must then count an item only once when two owners
belong to the same team.

The [plan fixtures](../../test/reference/compiler-plans/README.md)
record the proof and the remaining row key. The [generated cases](../../test/jank/compiler_properties.jank)
compare answers to an independent model across changes in schema,
query order and data.

The [benchmark](../../benchmarks/relations/dependencies.md) includes
an unseen combination of two disjunctions. The first finds a reading's
owner, and the second finds that owner's group. The first M25 trial
returned all four expected groups. The operator trace confirmed two
dependencies and a fused aggregate.

As a counterexample, another query selects a reading's rank or its
units and omits the selected value from the aggregate. At one million
readings, 167,480 readings produced two different values. The trace
showed no dependency for this output and confirmed that the distinct
step ran. Both the sum and count matched the expected result. [M26](0038-branch-liveness.md)
recognizes when the rest of the query needs only the existence of a
match and can discard the selected value inside the branch.
