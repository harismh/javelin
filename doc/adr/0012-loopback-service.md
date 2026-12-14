# ADR-0012 · Keep remote handles scoped to a loopback session

**Accepted · Current design** · [Decision records](README.md)

## Context

Local processes need access to embedded Datalog and KV stores. A
snapshot or prepared query can outlive one request, but a native pointer
cannot be passed safely to the client.

## Current decision

The [server](../../src/javelin/server.jank) listens on `127.0.0.1` and
checks per-user store permissions. Each session owns its view, query
and reader handles. Closing the session invalidates them.
[The JVL1 protocol](../../src/javelin/remote_wire.jank) carries bounded
EDN frames up to 16 MiB.

Writable remote Datalog sessions enable [revision history](../../src/javelin/sparse.jank)
on eligible stores. Replaced entities and retired AVE entries can support
older reads. This path excludes transactional column bases.

## Consequences

Session limits bound handle counts. Large retained views still consume
memory. Credentials travel in clear text, so deployments are restricted
to trusted local machines. Revision history serves reads within a store.

[Remote tests](../../test/jank/remote.jank), [wire tests](../../test/jank/wire.jank)
and [history tests](../../test/jank/history.jank) cover the current
contract. [ADR-0018](0018-replicas-and-transport.md) describes the
additional requirements for remote deployment.
