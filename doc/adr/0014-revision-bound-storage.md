# ADR-0014 · Bind disk-backed rows and column blocks to one revision

**Proposed · [M1](../../ROADMAP.md#m1-make-snapshots-disk-backed)** · [Decision records](README.md)

## Problem

At revision 100 a reader retains a database value. At 101 a writer changes
a row, and the old row leaves the cache. Fetching the current value from
DLMDB would silently mix revisions. Keeping every row in memory avoids
that problem at the [cost of eager materialization](0003-immutable-snapshots.md).

## Proposal

The [row prototype](../snapshot-lifetime.md) and [paged column writer](0005-column-overlays.md)
implement separate parts of this proposal. See the [retained report
comparison](../../benchmarks/ycsb/revisions.md) and [STATS-CEB page measurements](../../benchmarks/stats-ceb/pages.md).
The default row representation and a shared recovery contract remain open.

Give each published snapshot an immutable root identifying the store,
schema, logical revision, base generation and visible changes. All row
lookups, AVE ranges, column blocks and later secondary indexes resolve
through that root. A cache miss must reach data for the requested
revision. A logical revision can fall inside a group commit, so a native
transaction ID alone cannot identify every transaction report.

The [prototype design](../snapshot-lifetime.md) specifies ownership,
cache misses, batch visibility and reclamation for the first experiment.

### Generation ownership

The connection owns write access and publication. Each ordinary database
value or transaction report retains its generation independently. Closing
the connection stops new work on it. Existing values can still read their
generation after eviction, even if a different store opens at the same
path. Identify a generation by store identity and generation ID. Release
native mappings only when no active read needs their addresses.

Use explicit leases for readers that need deterministic release. Keep
`d/with-db` and borrowed columns scoped. Ordinary values have no required
close call, so garbage collection can delay reclamation. Track the oldest
retained revision, bytes held by retired generations and bytes eligible
for reclamation. Apply backpressure to new work under a retention budget.
An existing ordinary value must never silently advance or expire.

A prepared query that follows the connection should retain its plan,
connection and any scope checks it needs. Avoid pinning the generation
used to compile it. An explicitly supplied snapshot still governs that
execution.

### Reports within one commit

Suppose two requests in one [batch](0007-journal-and-group-commit.md)
set the same order total to 10 at revision 100 and 20 at 101. The
persisted row ends at 20. Prototype immutable changes per request over
the shared pre-batch root. The first report's `:db-after` and the second
report's `:db-before` share the root at 100. Both must still return 10
after eviction. Include additions, retractions, schema and index changes
so a range scan agrees with a point read. Publish the final root only
after commit and discard provisional roots on failure.

### Block layout and compaction

Partition columns by entity ID range. Skip empty ranges, share unchanged
blocks and copy only affected blocks and pool segments. Start with
65,536 IDs per block as an experiment. Compare smaller and larger blocks
on dense and sparse attributes before fixing the format.

Build a replacement generation from a stable base and its changes in
bounded chunks. Publish the new root atomically. Include concurrent
commits or retry if the source changed. Reclaim blocks only when no
retained root, active lease, checkpoint or replica needs them.

## Acceptance

Retain a snapshot, update and delete rows, evict all cached values, compact
and close the connection. Compare old and new point, range, join and
prepared results with materialized references. Extend the
[batch tests](../../test/jank/datalog_batch.jank) with AVE lookups for
both totals. Hold a reader through compaction and measure retained bytes.
Verify reclamation after the last reference and lease disappear. Keep
a prepared query open throughout to detect accidental retention of
its initial root.

Run the [M1 sparse case](../../ROADMAP.md#m1-make-snapshots-disk-backed)
without reverting any change. Include values below the base ID range,
strings, doubles and tuples. A formerly scan-only view must compact and
reopen with every edit intact.

## Open choice

Compare the per-request changes with durable row and index versions
keyed by logical revision. Measure retained bytes, commit cost and read
cost after eviction. Journaled publication depends on
[ADR-0015](0015-checkpoints-and-recovery.md).
