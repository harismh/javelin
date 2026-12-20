# ADR-0059 · Authorize reads before query execution

**[M47](../../ROADMAP.md#m47-authorized-reads)** · [Decision records](README.md)

## Which facts can a query see?

Two branches share a store. A manager can read the orders at one
branch and see their totals, but cannot read customer notes. An order
may refer to a reviewer at the other branch. A count, a reverse
lookup and a full-text search must all agree on which facts exist
for that manager. Removing a row after aggregation or ranking is
too late. Even a count that returns a single number can include a
hidden order.

Use a physically filtered copy of the store as the reference. Keep
the original entity IDs, the allowed attributes of visible entities
and only those references whose targets are in scope. Run the same
query against both sources. Changing a hidden value must leave the
answer unchanged.

## Bind access to one store

The trusted application authenticates the principal and selects a
connection for the tenant. It owns that connection and the policy
resolver. A [bound read handle](../../src/javelin/auth.jank) belongs
to that store and principal. Two tenants can use the same entity IDs,
role names and revision numbers without sharing a cache.

Resolve the principal's current grant at the start of each operation,
including each execution of a prepared query. Pin one immutable
database value for that operation. A policy change affects subsequent
operations. It cannot withdraw data already returned to a caller.
An application can also retire a handle permanently with
`auth/unbind!`. A prepared query accepts only the original handle.
It prepares against an empty database with the visible schema so
that the plan does not pin the first snapshot.

An unrestricted grant reads the original snapshot. A restricted
grant specifies visible attributes and, optionally, a set of allowed
values for an indexed attribute. The attribute used to decide
membership can itself be private. A missing or malformed grant
denies access.

## Maintain the visible facts

Use the attribute-value index to find members and build the visible
rows and indexes on the first read. The protected store caches up
to 32 [projections](../../src/javelin/auth/projection.jank), keyed
by the effective grant including the optional policy revision.
Principals with identical grants can reuse a projection. The planner
and evaluator can then use their existing joins, aggregates and index
shortcuts. Query text and arguments stay independent of the policy.

On an adjacent revision, use the [changed entity IDs](../../src/javelin/store.jank)
from the transaction. If the reviewer moves out of the manager's
branch, revisit the orders pointing to that reviewer even when those
orders did not change. The original reader rebuilt after a skipped
revision. [M51](0063-committed-changes.md) can combine the IDs across
several commits. A missing summary, a schema change or more than 4,096
changed entities in one transaction still requires a rebuild. Keeping
the summaries lets a snapshot release its predecessor.

## Cost of a membership change

In the [authorization study](../../benchmarks/authorization/README.md),
one person moved outside a grant covering 40,960 entities. The next
point lookup revisited nine entities and took **0.436–0.444 ms** in
two runs. The same lookup through a fresh cache took **547–605 ms**.
Both returned the same answer as a physically filtered store.

The reader then skipped two commits that changed only hidden data.
Without a complete list of changes it had to reconstruct the visible
indexes. That lookup took **576–619 ms**. Frequent writes can erase
the benefit of incremental maintenance if readers regularly miss
the immediately preceding revision.

The [regression tests](../../test/jank/auth.jank) exercise changes of
role, revoked prepared queries, overlapping group memberships,
cache eviction and stores with identical entity IDs. The
[application example](../../examples/jank/README.md#authorized-reads)
shows how the same sales report follows a change of branch.

## Limits

This first implementation targets trusted applications with local
row stores. A bound handle grants read access. The application
authorizes writes separately. The [loopback service](0012-loopback-service.md)
continues to enforce its own store permissions.

Keep handles and diagnostics inside the application. Code in the same
runtime can inspect internal state. Validate query parameters as plain
data and keep connections out of them. A query can return a value
supplied by its caller. The policy limits the database facts available
to the query.

The cost of this approach is greatest when many distinct grants can
see almost the whole store. A future column implementation could
intersect visibility masks with ordinary scan predicates. It will
need equivalent checks for references, search candidates, aggregates
and every fallback before it can replace the row implementation.
