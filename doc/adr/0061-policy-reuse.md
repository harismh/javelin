# ADR-0061 · Share the work of filtering a database

**[M49](../../ROADMAP.md#m49-policy-construction-and-reuse)** · [Decision records](README.md)

## When can two readers share a result?

Jo and Kai both belong to the East sales team. They can read the
amount and payment status of each order assigned to East. Both
policies ask the same question about team membership. One lookup
should suffice, even when there are many attributes to read.

Now move Jo to West and change an East order in the same transaction.
Jo's next report must use West's orders. Kai should see the updated
East amount. A query that started before the transaction can finish
against the old revision. Reusing the old permissions with the new
amount would expose data to Jo.

In [M48](0060-filtered-databases.md), each live handle built its own
indexed snapshot. In the [wide case](../../benchmarks/authorization/M48/README.md#reuse-and-memory)
the first point lookup through a second handle took 881 ms for the
same person and 844 ms for another person with the same permissions.
The second person kept another 9.09 MiB of heap live.

## Resolve team membership once

These two rules grant different facts about the same orders.

```clojure
{:amount  {:read [?order :order/amount _]
           :in [$ ?person]
           :where [[?person :person/enabled? true]
                   [?person :person/team ?team]
                   [?order :order/team ?team]]}
 :settled {:read [?order :order/settled? _]
           :in [$ ?person]
           :where [[?person :person/enabled? true]
                   [?person :person/team ?team]
                   [?order :order/team ?team]]}}
```

The [policy evaluator](../../src/javelin/filter/policy.jank) reads the
enabled flag and team assignments from the principal's row. For each
team it looks up the orders in the attribute–value index. Both rules
can use the same traversal. An order without a payment status still
contributes its amount.

If a rule grants only tags below a person's clearance, the evaluator
tests each tag against that clearance. An overlapping grant for one
of those tags still produces a single fact. A policy with another join,
such as the [tenant membership example](../../examples/jank/README.md#tenant-access),
goes through the ordinary Datalog evaluator. All paths produce the
same kind of indexed snapshot for the application query.

## What stays private

The trusted application chooses a tenant connection and binds an
authenticated principal. Each call, including a prepared execution,
checks that the original identity still resolves to the same entity.
Two handles can share immutable data while retaining separate lifetimes.
Closing Jo's handle retires Jo's prepared report. Kai can keep reading.

Each rule contributes only the existing facts selected by its own
`:read` and `:where` clauses. If a manager can read East's totals and
West's audit notes, sharing work must preserve those two pairings.
Rules that select individual values of an attribute must preserve the
value restriction too.

## What the connection can share

For each supported rule, keep the complete set of bindings that the
principal contributes. That can include several team IDs and clearance
levels. Preserve the principal ID itself when a rule uses it to match
an owner, test a value or select the visible fact. Two users with the
same role name can still have different bindings.

The [connection cache](../../src/javelin/filter/cache.jank) matches
the revision, schema, policy definitions and bindings for every rule.
If any rule requires the general evaluator, the cache limits reuse to
the same verified principal. This also covers rules that would expand
to more than 4,096 intermediate matches in a principal lookup. The
evaluator falls back for the whole rule so no matches are lost.

The cache keeps up to 32 selections for one revision. Publishing a
selection for a later revision drops the older entries. A slow reader
can finish on its own revision without replacing the newer entries.
Closing the last live filter or its base connection clears the shared
cache. An open handle can still hold its most recent selection until
it refreshes or closes.

On a miss, the M49 reader could [apply one transaction](0060-filtered-databases.md#how-an-edit-reaches-a-report)
to its previous selection. [M51](0063-committed-changes.md) extends
that path to several transactions when it has complete coverage.
[M68](0081-shared-policy-projections.md) lets listeners with matching
bindings share the construction of a selection that is still in progress.

## How to check the result

The [policy tests](../../test/jank/filtered_policy_reuse.jank) compare
the indexed path with the ordinary evaluator on a whole snapshot and
on individual changed entities. They also cover rules that refer to
the principal in the selected value, as well as eviction and late
publication of an older selection.

The [reader tests](../../test/jank/filtered_views.jank) move Jo between
teams while two prepared reports run. They also check a policy whose
65 groups and 65 flags generate 4,225 matches for just 65 visible
facts. Cutting off the matches before accounting for duplicates would
hide a permitted group.

In the [M49 comparison](../../benchmarks/authorization/M49/README.md),
opening a second reader for 22,784 visible facts and reading the first
value took 0.78 ms, including binding. A rule with an extra join kept
different principals on separate selections even when their answers
matched. A reader also kept returning the right facts after 33 other
grants pushed its entry out of the connection cache.
