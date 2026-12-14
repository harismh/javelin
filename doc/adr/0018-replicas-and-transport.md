# ADR-0018 · Restore read replicas and bound remote queries

**Draft · Proposal for [M5](../../ROADMAP.md#m5-replicate-and-serve-snapshots)** · [Decision records](README.md)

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

Expose the served revision. A client that requires a minimum revision
can wait up to a deadline or receive an explicit lag response. Pin one
revision for all pages of a query. Bound buffers, outstanding requests and
cursor lifetimes. Cancellation and disconnect must release pinned resources.

Keep loopback as the default. Require authenticated, encrypted transport
and per-store authorization before enabling remote listeners. Decide on
binary result encoding after measuring framing and serialization costs.

## Acceptance

Restore into an empty directory while the primary continues writing.
Interrupt transfer and replay, retry duplicate segments, withhold a
segment and disconnect mid-query. Compare primary and replica answers
at a common revision. Verify session isolation, denied access, timeouts
and resource release with slow clients.

Report restore duration, lag, retained log size, throughput and p99
against equivalent embedded operations. Replica promotion and automatic
failover need a separate decision on exclusive write ownership.
