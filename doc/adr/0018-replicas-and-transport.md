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
