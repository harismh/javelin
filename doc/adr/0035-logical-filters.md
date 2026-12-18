# ADR-0035 · Compile disjunctions as row filters

**[M23](../../ROADMAP.md#m23-compile-disjunctions-as-row-filters)** · [Decision records](README.md)

## Decision

Extend the [typed existence probes](0034-typed-negation.md) to answer
whether **any** branch matches an existing row. Once one branch succeeds,
the row can pass. When a `not` encloses the disjunction, the same match
rejects the row. Both cases avoid building an intermediate union of results.

For example, find readings that carry a particular tag or belong to
someone in the west.

```clojure
[:find ?r ?rank
 :where [?r :reading/rank ?rank]
        (or-join [?r]
          [?r :reading/tag "tag-5"]
          (and [?r :reading/owner ?person]
               [?person :person/region "west"]))]
```

The rank pattern supplies `?r` and `?rank`. The `or-join` shares `?r` with
the branches and keeps `?person` local to the second branch. A reading
with `"tag-5"` can pass without looking up its owner. Even if the owner
lives in the west too, the projection or aggregate receives the row once.

## Scope and lifetime

An implicit `or` exposes the variables in its branches. An `or-join`
names the variables it shares. Scalar query inputs remain available in
both forms. A branch may follow a reference and test several facts about
the same entity. All those facts must match for the branch to succeed.
A failed attempt must leave the next branch with its original bindings.

The [planner](../../src/javelin/query/anti_join.jank) keeps a tree of
logical operators. Each leaf tests whether a group of connected fact
patterns has a match. The example has two probes, one for the tag and
one for the owner and region together. The source in `d/explain` reports
`:logical-probes 2` and `:logical-method :pinned-probe`.

The [fused loop](../../src/javelin/query/fused_rows.jank) tests the tree
before copying a row into the next batch. The [ordinary row producer](../../src/javelin/query/row_source.jank)
interprets the same tree if the fused path declines. All branches read
the same revision as the outer scan. Temporary bindings and borrowed
column data belong to the execution. Direct and prepared queries use
the existing Datalog API.

## Boundaries

When a branch supplies a new variable to the outer query, different
branches may produce different values for it. Stopping after one match
could lose results. These queries retain the general evaluator, which
can combine the bindings and remove duplicates.

The general evaluator also handles local bindings that cross a logical
boundary. For example, replacing the region test above with
`(not [?person :person/region "west"])` would require the nested probe to
receive the exact `?person` chosen by its parent. Testing two independent
conditions could give the wrong answer when a reading has several owners.

The new logical path accepts up to 64 operators and fact patterns in
total. Each leaf follows the existing limit of 24 connected patterns
over long, reference and string columns. Flat negations keep their
M22 path. These bounds apply to plan selection, so callers can use the
same query forms when a plan falls back.

## Verification

The [focused tests](../../test/jank/logical_branches.jank) compare
direct, prepared and fallback results across edits and compaction.
The [plan fixtures](../../test/reference/compiler-plans/README.md)
check which operators actually run. The [generated cases](../../test/jank/compiler_properties.jank)
use a separate model to check overlapping matches, variable scope and
counts.

On December 18, 2026, the [benchmark](../../benchmarks/relations/disjunction.md)
measured a 4.54 ms warm median for the nested exclusion at 32,768
readings. All four warm calls finished below the 10 ms target. The
same query took 1,497 ms on M22 in this comparison.

All 21 execution checks for the three disjunctions ran the fused probes
and built the result set in bulk. At one million readings, 44,338 rows
matched both branches of the overlap query. Its result contained exactly
846,115 rows. The sampled warm process footprint was 1,740 MiB on M23,
down from 3,747 MiB on M22. Datalevin used 1,310 MiB. Each engine had
one warm observation at that scale.
