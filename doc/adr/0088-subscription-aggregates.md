# ADR-0088 · Maintain aggregate subscriptions

**Experiment · [M75](../../ROADMAP.md#m75-maintain-aggregate-subscriptions)** · [Decision records](README.md)

A shop sells two tickets for 8 each. If the first ticket has three
labels, a join with labels can yield four matches. A sum over the price
alone gives 8. With `:with ?ticket` it gives 16. Removing one label
should leave both totals alone.

Use the [provenance compiler](../../src/javelin/query/provenance.jank)
to choose the grouping variables, aggregate inputs and `:with` variables
that identify a distinct contribution. Each root owns its counts of
those tuples. Combine all affected roots before changing a group. A
tuple enters on its first match and leaves on its last. Moving a match
between roots in one transaction can leave the answer unchanged.

The [aggregate evaluator](../../src/javelin/query/provenance_aggregate.jank)
builds and advances eligible counts and integer sums together. A
separate minimum plan retains candidates so the next winner is available
when the last tie disappears. Scalar `count-distinct` and `max` can use
a value index in [maintenance](../../src/javelin/query/maintenance.jank).
Other shapes can use ordinary query evaluation. A scalar with no matches
must agree with `d/q`, including when the answer is `nil`.

The [ledger tests](../../test/jank/subscription_reports.jank) check
group moves, ties, duplicate witnesses, empty groups, large integers
and a return to a previously empty result.
