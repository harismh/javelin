# ADR-0087 · Follow incoming references

**Experiment · [M74](../../ROADMAP.md#m74-follow-incoming-references)** · [Decision records](README.md)

A customer report can start at the customer even though the order owns
the reference. When an order moves, both customers may have a new total.
When an order disappears, only the old snapshot can identify its owner.

The [maintenance planner](../../src/javelin/query/maintenance.jank)
records the direction of each reference on a connected tree. Discovery
walks those steps backwards from a changed entity in both snapshots.
An outgoing reference requires a reverse lookup. An incoming reference
requires reading the row that owns it. An ambiguous path or a disconnected
query can still use ordinary evaluation.

For a literal nested pull, the [tree compiler](../../src/javelin/subscription_pull.jank)
describes which attributes can change the result. The
[projection planner](../../src/javelin/subscription_projection.jank)
can reuse those routes and has a general walker for other eligible
patterns. During a full tree build, prepare the flat selectors once per
pattern within that rendering pass. A prepared projector captures a
specific database. Keeping it in the reusable plan could read an earlier
revision and keep that revision alive.

The [report checks](../../test/jank/subscription_reports.jank) move an
order across shops and remove tied amounts. The [membership checks](../../test/jank/subscription_membership.jank)
cover gaps in a child list and compare retained results with fresh pulls.
