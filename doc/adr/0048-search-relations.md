# ADR-0048 · Project search results from typed relations

**[M36](../../ROADMAP.md#m36-typed-search-relations)** · [Decision records](README.md)

## Decision

Represent eligible [search candidates](../../src/javelin/query/candidate_relation.jank)
as a relation with ordered variables, a key that proves uniqueness and
a synchronous row producer. A document lookup that binds only `?movie`
can deliver its IDs directly. A forward join can use those same IDs to
read each movie's rating and its studio's name. Both producers can use
the same [projection](../../src/javelin/query/project_rows.jank).

A ranked search computes its own window before intersections. If a
document filter rejects the highest-ranked movie, the query cannot
substitute a movie outside that window. Only document membership can
be restricted to a previously selected domain. A search that binds
a score, document or distance needs all those values and retains its
ordinary binding semantics.

## Scalar forward joins

A single-valued chain produces at most one row per candidate entity.
The [gather](../../src/javelin/query/forward_gather.jank) keeps the entity
as its key, tracks intermediate variables needed by later steps and
emits only the slots required by projection and its basis. A field used
only to establish existence needs a presence check. Repeated variables
still require equality.

Sparse inputs can use point probes. A dense selection applies supported
root predicates to a bounded mask and runs the scalar steps over the
surviving IDs. The [fused reader](../../src/javelin/query/fused_rows.jank)
resolves values in the current physical pages. Values that leave the
read scope must be owned by the result. Arbitrary expressions and
unproven shapes retain the ordinary evaluator.

## Why keep the key

If two movies share a studio, finding only the studio name produces one
distinct value. Retaining the movie ID in the basis with `:with` permits
two equal names in the result. The key tells the consumer when it can
skip a duplicate check. Ordering, pagination and prepared counts still
apply to the requested result.

## Eligibility and checks

For a paginated projection, the order must determine the returned
tuple or the source key. Unsupported windows stay with the general
evaluator. The plan can report eligible operators before execution.
Only a measured trace can report the actual candidate count and the
choice between point reads and a dense mask.

[Candidate tests](../../test/jank/candidate_relation.jank) compare
search intersections, labels, counts and distinct bases with ordinary
evaluation. [Forward tests](../../test/jank/forward_gather.jank) cover
sparse and dense routes, repeated variables, string equality across
pools, wide references and retained snapshots. The [M36 study](../../benchmarks/analytics/M36.md)
compares freshly measured M35, M36 and Datalevin.

At 5,000 films the forward trace shows 4,616 candidates, 3,229
qualifying movies and three result fields per movie. The fourth
register holds a studio ID needed only to follow the reference.
The matched median fell from 24.507 to 3.468 ms. The broad grouped
count changed from 14.774 to 14.930 ms. That query already used its
own accumulator and has only four output rows.
