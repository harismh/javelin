# ADR-0018 · Restore read replicas and bound remote queries

**Proposed · [M5](../../ROADMAP.md#m5-replicate-and-serve-snapshots)** · [Decision records](README.md)

## Context

The [loopback service](0012-loopback-service.md) keeps query state in a
local session. A remote reader also needs to know which writes are
visible, how long a cursor can hold storage and what happens on reconnect.

## Proposal

Use [verified checkpoints and journal positions](0015-checkpoints-and-recovery.md)
to bootstrap a read-only replica. Verify the store identity and replay a
contiguous sequence of committed frames. Publish a revision only after
the corresponding data is readable. Resume from the last applied position,
reject gaps and request a fresh base if required history has expired.

If a manifest references external column blocks, pools or search segments,
fetch missing objects into staging and verify their lengths and checksums.
Persist the objects before publishing the manifest and advancing the
replica's visible revision. Track the last received, durable and applied
log positions separately. A replica may receive later frames while a
block is missing. It must keep serving the last complete revision.

Expose the served revision. A client that requires a minimum revision
can wait up to a deadline or receive an explicit lag response. Pin one
revision for all pages of a query. Bound buffers, outstanding requests and
cursor lifetimes. Cancellation and disconnect must release pinned resources.

Enforce a server-wide budget on bytes of retired data retained by readers
in addition to per-session limits. Count shared blocks once. Record the
oldest pin, its owners and reclaimable bytes. Under pressure, reject new
pins, expire cursors at their declared deadlines and apply backpressure
if needed. Never switch an active cursor to a newer revision.

Keep loopback as the default. Require authenticated, encrypted transport
and per-store authorization before enabling remote listeners. Decide on
binary result encoding after measuring framing and serialization costs.

## Local implementation

The [embedded API](../../examples/jank/README.md#local-read-replicas)
implements the first part of this proposal. A current-format Datalog
checkpoint contains the columns inside its DLMDB image. Bootstrap
checks the manifest, image and journal position in staging and publishes
the directory with a read-only marker. Each replica owns a journal
starting at that checkpoint. A single caller at a time can advance it
from a sealed export or a live local primary.

For a [live transfer](../../src/javelin/wal_segment.jank), the replica
remembers the start and end of its last verified batch. Each byte
offset belongs to an exact store ID, applied LSN and checksum chain.
The primary assigns a fresh generation when it opens or rotates the
journal. Within that generation, the writer only appends to the
committed prefix. This lets the replica resume or retry without
retaining a mapping or a growing table of offsets.

On a miss, the exporter walks from the retained origin to prove the
replica's marker. It then checks each commit in the requested batch,
checks any sealed boundary it crosses and compares the terminal chain
when it reaches the captured tip. It verifies the staged export before
publishing it. Damage beyond the batch may surface on a later sync.
Recovery, backup export and rotation still verify the entire history
they capture. [Cursor tests](../../test/jank/replica_cursor.jank) cover
independent readers and stale positions.

The [replay path](../../src/javelin/wal.jank) verifies the whole segment
and its overlap with local history before syncing unseen commits.
When the sealed origin matches the durable replica marker, verification
already locates the first unseen byte. An exact duplicate can likewise
prove its endpoint against that marker. Older endpoints need the
retained local history.

Each native transaction applies a [bounded group of commits](0019-independent-stores.md)
and writes its final marker atomically. The
[store](../../src/javelin/store.jank) publishes one immutable snapshot
after replay and index construction. Separate applied and served
positions make a failure during a batch observable. A read that requests
a newer revision receives an immediate lag error.

For ordinary row changes the [incremental path](../../test/jank/replica_incremental.jank)
keeps the IDs of touched entities and reads their final values once.
It applies the net changes to the previous immutable rows and indexes.
The change set must begin at the exact published marker. Unknown
operations, a different layout or schema, and more than 32,768 touched
IDs trigger a full rebuild. Reopening also uses the authoritative store.
[ADR-0020](0020-replica-columns.md) extends the same rule to imported
columns and transfers that cross a recognized column compaction.

A caller can [trim the replica journal](../../test/jank/replica_retention.jank)
when its received, durable, applied and served positions agree. The
replica syncs DLMDB, verifies its retained journal and stages a new
origin containing the applied LSN and chain. Atomic replacement leaves
the live data file in place. A duplicate ending before the retained
origin lacks a local proof and returns a gap error. Primary archive
retirement still requires separate coordination with every consumer.

The [integration checks](../../test/jank/replica.jank) cover grouped
transactions, prepared queries, search, pinned readers, replay gaps
and recovery. The [crash harness](../../test/jank/recovery.py) also
interrupts an import, compaction and local journal retirement.
Automatic retirement, shared retention budgets, remote cursors and
authenticated transport remain open. The local replica has no promotion path.

## Acceptance

Restore into an empty directory while the primary continues writing.
Interrupt transfer and replay, retry duplicate segments, withhold a
segment and disconnect mid-query. Compare primary and replica answers
at a common revision. Repeat with missing, corrupt and out-of-order
blocks. Verify session isolation, denied access, timeouts and resource
release with slow clients. Stagger cursor openings across sessions
during compaction. Check admission at the global budget and reclamation
after the last reader and replica release the old generation.

Report restore duration, lag, retained log size, throughput and p99
against equivalent embedded operations. Replica promotion and automatic
failover need a separate decision on exclusive write ownership.
