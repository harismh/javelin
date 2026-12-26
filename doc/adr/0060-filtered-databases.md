# ADR-0060 · Filter snapshots and live connections

**Accepted interface · [M48](../../ROADMAP.md#m48-filtered-databases)** · [Decision records](README.md)

The [current contract](README.md#accepted-interfaces) covers a fixed
predicate snapshot and a live principal bound to a local connection.
[M78](0091-paged-subscriptions.md) extends row access to paged snapshots.
The measurements below describe the original implementation.

## Which facts can a report use?

Jo manages East and audits West. She can see totals in East and audit
notes in West. If a filter combines the two branches into one set and
the two attributes into another, Jo also gains West's totals and East's
notes. Both are wrong.

Have each policy select existing facts. Take the union of those facts,
keeping each entity, attribute and value together. Two policies that
select the same total contribute it only once. This also lets a policy
admit one value of a multivalued attribute and exclude another.

## One function, two lifetimes

The first argument to [`d/filter`](../../src/javelin/core.jank) determines
the lifetime of the result.

* **Snapshot.** A predicate receives the snapshot and a datom. The
  resulting database contains the selected facts. Filtering that value
  again can only narrow the selection. A prepared query over it stays
  at that selection after the original connection changes or closes.
* **Connection.** Trusted code supplies a principal and gets a read-only
  source. Each operation pins one revision, checks the principal's
  identity and applies the policies for that revision. A prepared query
  repeats this step every time it runs. Closing the source retires its
  prepared reads and leaves the tenant connection open.

The [sales example](../../examples/jank/README.md#authorized-reads)
moves a manager and edits an order in one transaction. A concurrent
report may see the entire old state or the entire new state. It must
never use yesterday's permission to read today's order.

## Policy declarations

Keep the attribute schema flat. The store separates the reserved
`:db/policies` entry from the attributes before building indexes and
persists both in the same database header. Assignments, clearance
levels and relationships are ordinary facts. A trusted writer can
change them in the same transaction as the data they govern.

Each named read policy declares three things.

* `:in [$ ?who]` binds the snapshot and the authenticated principal's
  entity ID. Variable names belong to one policy. The report's query
  parameters cannot substitute a different principal.
* `:read [?order :order/total ?amount]` selects matching facts with a
  specific attribute. It cannot manufacture a value.
* `:where` narrows that selection using indexed facts and comparisons.
  The policy can test a fact without disclosing it to the reader.

The [schema validator](../../src/javelin/filter/schema.jank) accepts
positive patterns with a literal indexed attribute and binary comparisons
using `=`, `<`, `<=`, `>` and `>=`. Use a variable in the entity position
of `:read`. Its value can be a variable, a scalar literal or `_` for any
value of this attribute. A policy cannot expose tuple attributes, run
arbitrary functions, invoke rules or query another source.

Default to no visible facts. Check reference visibility before building
the forward and reverse indexes. A hidden link must also disappear
from reverse pulls. The policy stage owns these decisions.

## Boundary with query execution

The [M47 projection](0059-authorized-reads.md) showed that ordinary
indexes over visible facts give counts, joins and search the same
input. M48 keeps that boundary. A query over a filtered source should
produce the same answer as the same query over a separate database
loaded with exactly those facts and the same entity IDs.

Resolve the source before planning the application query. Supply the
filtered rows, counts, identity lookups, ordered indexes and search
data together. Operators need no policy flags or per-principal masks.
Cache reuse must preserve the visible facts for the selected revision.

## How an edit reaches a report

The [policy evaluator](../../src/javelin/filter/policy.jank) turns the
`:read` pattern and conditions into an ordinary Datalog query. The
first read builds the selected rows and their indexes. The live handle
can reuse that snapshot while the revision stays the same.

For an adjacent transaction, the store supplies changed entity IDs and
the attributes it touched. If only an order's total changes, the
evaluator can bind the order ID and rerun the policies for that order.
If a target enters or leaves the permitted set, incoming links on other
entities also need attention. The [index update](../../src/javelin/auth/projection.jank)
shares unchanged rows with the previous selection.

Changing the manager of a branch can affect every order in it. A
change to an attribute used on another entity therefore triggers a
fresh evaluation. A gap in the available history, a schema change, a
transaction over 4,096 changed entities, or a policy whose dependencies
cannot be bounded also causes a rebuild. [M51](0063-committed-changes.md)
extends the original one-transaction summary to a bounded window
without retaining a chain of past snapshots.

In the [M48 study](../../benchmarks/authorization/M48/README.md),
each live handle built its own filtered snapshot. A second handle for
the same principal took 881 ms on its first lookup for the wide grant.
[M49](0061-policy-reuse.md) shares that work when both readers can
see exactly the same facts at the revision being read.

## Where to put tenant boundaries

Use a separate store when the tenant owns the whole database. Trusted
code checks membership before selecting the connection. The selected
store determines the universe of facts for the query. It needs no
tenant field on each order and no wildcard policy for the planner to
remember. A store boundary still requires authorization within that
store. For instance, the sales policy checks whether the manager's
local account is active.

For a shared database, the [membership example](../../examples/jank/README.md#tenant-access)
joins a membership to a branch by tenant. An order reaches that tenant
through its branch. This works if the application enforces one owner
per order and checks any ownership transfer. Every policy that grants
access in a shared store must enforce the boundary. A second grant that
ignores the tenant would widen the visible set.

## Verification

The [view tests](../../test/jank/filtered_views.jank) cover composed
predicates, reassigned identities, multiple grants, per-value comparisons
and vector search. The [persistence tests](../../test/jank/filtered_persistence.jank)
open two stores with overlapping IDs, reopen them and try to run a
prepared query with the wrong source. The [benchmark](../../benchmarks/authorization/M48/README.md)
checks live and fixed results against databases built independently
from the permitted facts.

## Limits

This is a trusted embedded API. The application authenticates users,
selects the tenant connection and controls all writes, including writes
to role assignments. Use stable principal identifiers. Keep connections
and policy definitions in trusted code. A predicate on a raw snapshot
can inspect all its input, and a caller can retain any data already
returned. Revocation applies to subsequent reads.

The supported sources are local databases with in-memory indexes
over ordinary or [paged rows](0091-paged-subscriptions.md).
Authorizing imported columns, remote sessions and writes
requires separate work. A live read uses one source. A prepared query
cannot switch to a different reader or to a raw snapshot.
