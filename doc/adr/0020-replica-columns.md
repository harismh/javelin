# ADR-0020 · Refresh replicas between column compactions

**Proposed · [M7](../../ROADMAP.md#m7-replicate-during-column-compaction)** · [Decision records](README.md)

## Problem

A primary with imported columns can change one score by replacing a
single row and recording a fixed-width cell. In M6 the replica replayed
that edit, then read the entire column base and rebuilt every index.
That repeated scan can cost more than the time it takes the primary to
produce the next batch.

## Decision

Keep the [durable replay protocol](0019-independent-stores.md). Change how
the replica builds its next ordinary database value after replay.

1. During [journal replay](../../src/javelin/wal.jank), collect distinct
   entity IDs from complete row replacements. The journal also carries
   derived AVE entries and fixed-width cell deltas. Replay all of them.
   Only the replacement rows determine the logical changes.
2. Require the previously served position to match the start of the
   changes. Check the schema, layout and column base in the recovered
   header. If a fixed-width delta manifest is present, it must cover the
   new revision. A string edit can invalidate that optimization while
   leaving a complete replacement row.
3. In one [native read](../../src/javelin/store.jank), read the final
   replacement for each touched entity. An encoded empty map hides a
   base row. A missing replacement exposes the base and requires a full
   refresh. Apply the net differences to the persistent entity, AVE,
   VAE, identity and search indexes. Publish the completed value once.
4. Rebuild from storage on import, compaction, schema change, an unknown
   operation, a lost starting position or more than 32,768 touched IDs.
   A transfer that crosses a base change takes this path even if more
   edits follow in the same transfer. Reopening also rebuilds from disk.

The writer still owns compaction. An ordinary reader retains its old
immutable value. A scoped column reader retains the native pages it
pinned until it leaves the scope. Neither reader needs to follow the
replica's moving publication pointer.

## Evidence and limits

The [regression test](../../test/jank/replica_columns.jank) forbids a base
scan for eligible transfers. It checks cell reversals, entity deletion,
incoming references, search, an edit on each side of a compaction,
retained views and reopen. It also checks that two edits through the
restricted column writer can cancel within a transfer. The
[mixed workload](../../benchmarks/replication/mixed.md)
compares the same schedule and queries with M6 and measures both the
primary queue and acknowledged backlog through drain.

The experiment leaves a full rebuild at each compaction. A long-lived
native reader can also delay page reuse. Measure the cost of both as
the base grows before extending this result to larger working sets.
