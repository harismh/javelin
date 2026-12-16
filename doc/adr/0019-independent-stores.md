# ADR-0019 · Coordinate independent stores

**Proposed · [M6](../../ROADMAP.md#m6-coordinate-independent-stores)** · [Decision records](README.md)

## Problem

A [verified cursor](0018-replicas-and-transport.md) bounds the work of
locating the next transfer. It does little to help a replica waiting
for the primary to finish an unrelated native commit. In M5 the two
stores shared a lifecycle lock. The follower reacquired it for every
journal entry. At 1,024 writes/s, 32 new commits arrive every 31.25 ms.
[Two minute-long runs](../../benchmarks/replication/sustained.md)
ended 886 and 30,935 commits behind despite reading each frame once
to locate and fill transfers.

## Ownership

Give each open [DLMDB environment](../../src/javelin/lmdb.jank) its
own recursive mutex. Connections to one store share that environment.
The mutex guards writer admission, DBI changes, map growth, publication
and the transition to native close. Pinned readers and immutable query
snapshots keep their existing lifetimes. Native close still waits for the
last pin, including a reader using a cached transaction.

Keep a process-wide registry for opening stores and reserving canonical
paths. Validate that the same store is still registered when joining it.
A new store can still delay another open during initialization. A live
export needs the primary's guard to capture its committed journal extent.
A replica can check, sync and replay those bytes independently once the
mapping pins them.

A callback can reenter its store. It can acquire another guard only
if immediately available. Otherwise it receives `:op :lifecycle-busy`,
which prevents two callbacks holding different guards from waiting
for each other. A nested write owns its own mutation recorder. Its
commit survives an abort of the calling transaction. Cross-store
atomicity would need a separate protocol.

## Durable replay and publication

1. Check the entire incoming segment against the replica's store ID,
   checksum chain and applied position. Append only the unseen suffix
   and sync the replica journal before the first native write.
2. Replay up to 16 entries or 8 MiB of encoded frames per native
   transaction. A single larger entry runs alone. These bounds limit the
   replay group, while the caller's transfer limit controls admission.
3. Write the group's final LSN and checksum chain in the same transaction
   as its mutations. A map growth retry repeats the same group. On a
   restart, the persisted marker tells recovery where to resume.
4. Rebuild the affected rows and indexes or take the full refresh path.
   Publish one complete immutable snapshot per transfer. A reader holding
   an older value can continue using it throughout.

A transfer containing 32 small entries therefore uses two native commits
and one publication. The primary's acknowledgement boundary stays the
same. Changes in the replica's applied LSN never authorize a query to
read a partially refreshed snapshot.

## Acceptance

- Show that a follower can apply a sealed transfer while a primary
  callback holds its write scope. Check same-store reentry, busy nested
  calls, independent journals and cleanup in the
  [isolation test](../../test/jank/store_isolation.jank).
- Interrupt [replay](../../test/jank/replica_batch.jank) before the
  first group, between groups and before publication. Check the previous
  served value, recover from the durable suffix and retry duplicates.
  Repeat with [process exits](../../test/jank/recovery.py).
- Offer 1,024 synchronous writes/s for three one-minute trials.
  Check for sustained growth in both the primary queue and the replica
  backlog. Report transient peaks, lag, drain and the fraction of time
  spent acquiring locks, syncing journals, committing and publishing.
  Compare a writer alone, an idle primary with a replaying replica,
  and live replication in [separate runs](../../benchmarks/replication/coordination.md).

## Evidence

The [three paired trials](../../benchmarks/replication/coordination.md#live-replication)
met the replica backlog target. The largest M6 backlog was 80 acknowledged
commits. The three runs ended one batch or less behind. Primary queues
still spiked to thousands of writes. A separate instrumented run placed
the longest pause inside native commit even with no replica. Sustained
end-to-end latency remains open.
