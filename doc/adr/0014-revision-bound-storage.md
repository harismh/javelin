# ADR-0014 · Bind disk-backed rows and column blocks to one revision

**Draft · Proposal for [M1](../../ROADMAP.md#m1-make-snapshots-disk-backed)** · [Decision records](README.md)

## Problem

At revision 100 a reader retains a database value. At 101 a writer changes
a row, and the old row leaves the cache. Fetching the current value from
DLMDB would silently mix revisions. Keeping every row in memory avoids
that problem at the [cost of eager materialization](0003-immutable-snapshots.md).

## Proposal

Give each published snapshot an immutable root identifying the store,
schema, logical revision, base generation and visible changes. All row
lookups, AVE ranges, column blocks and later secondary indexes resolve
through that root. A cache miss must reach data for the requested
revision. A logical revision can fall inside a group commit, so a native
transaction ID alone cannot identify every transaction report.

- Retain access to a generation while an ordinary snapshot or transaction
  report can read it, including after the originating connection closes.
  Keep borrowed views scoped. Never cache a native pointer beyond its lease.
- Partition columns by entity ID range. Skip empty ranges, share unchanged
  blocks and copy only affected blocks and pool segments. Start with
  65,536 IDs per block as an experiment. Compare smaller and larger blocks
  on dense and sparse attributes before fixing the format.
- Compact from a stable base and its changes in bounded chunks. Publish
  the new root atomically. Include concurrent commits or retry if the
  source changed. Reclaim retired data only after its last reader releases it.

## Acceptance

Retain a snapshot, update and delete rows, evict all cached values, compact
and close the connection. Compare old and new point, range, join and
prepared results with materialized references. Repeat with two reports
from one batch. Verify that releasing old readers permits reclamation.

Run the [M1 sparse case](../../ROADMAP.md#m1-make-snapshots-disk-backed)
without reverting any change. Include values below the base ID range,
strings, doubles and tuples. A formerly scan-only view must compact and
reopen with every edit intact.

## Open choice

Compare retaining immutable generations with storing versioned rows and
blocks. Measure disk growth under a long-lived reader as well as peak
memory. Journaled publication depends on [ADR-0015](0015-checkpoints-and-recovery.md).
