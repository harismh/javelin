# Owning disk-backed snapshots

**M1 prototype** · [ADR-0014](adr/0014-revision-bound-storage.md) · [Roadmap](../ROADMAP.md#m1-make-snapshots-disk-backed)

A transaction report can be the only remaining reference to an intermediate
revision. Its next read might happen after cache eviction, compaction and
connection close. The [disk snapshot checks](../test/jank/disk_rows.jank)
compare those reads with the default materialized snapshots.

## Implemented scope

Pass `{:snapshot-storage :disk}` when opening an ordinary local store.
The setting lasts for this open environment. DLMDB still stores the
latest committed state. Opening or refreshing an external commit streams
its rows into an anonymous temporary file and rebuilds the indexes. A
snapshot owns the file through an immutable [generation](../src/javelin/generation.jank).
A cold point read uses the entity's offset and a positional read. File
handles remain valid even if the original directory now names another store.

Each transaction request layers changed rows and tombstones over that
base. The [ordered AVE](../src/javelin/row_index.jank) merges sorted
base keys with visible additions and retractions. Long and reference
keys contain the full datom. Other ranges retrieve the matching row from
the same root. Identity and AVE maps, ordered keys, offsets, changes
since the last compaction and up to 256 decoded rows per file still use
memory. The writer commits the changes to DLMDB before publishing the root.

`d/compact-rows!` rewrites affected 65,536-ID blocks and shares the
remaining block descriptors. The old file stays open while any live block
or retained reader uses it. The optional `:max-retired-bytes` limit
applies to process-wide retired file bytes, including files awaiting the
collector. Compaction can fail with `:retention-limit` while existing
values remain usable. Explicit scopes release their leases on exit.
`d/row-stats` counts file bytes once across shared roots. Metrics for a
particular snapshot describe its backing files, which may also support
other revisions.

The [report comparison](../benchmarks/ycsb/revisions.md) measures
reclamation with a prepared query alive. The [column experiment](../benchmarks/stats-ceb/pages.md)
uses DLMDB-backed pages and scoped reads. The [replica experiment](../benchmarks/replication/retention.md)
counts the native pages that a scoped reader prevents DLMDB from reusing
and checks which page IDs return to use after release.
[Checkpoints](adr/0015-checkpoints-and-recovery.md)
include the current committed column generation. Combining these storage
modes and recovering historical revisions after a restart remain open.

## What a value owns

| Object | Lifetime and contents |
| --- | --- |
| Store | Owns the write handle and publishes the current root with its native transaction ID. Closing the last connection releases the writer. |
| Generation | Owns a manifest of immutable files or blocks, their dictionaries and an independent read handle. Its identity includes a unique store ID and generation ID. |
| Root | Retains one generation, logical revision, schema, high entity ID and the changes visible at that revision. A database value or report retains its root. |
| Read lease | Pins a root and any mapped addresses in use through the last borrowed byte. Closing a cursor or leaving a scope releases the lease, including on exceptions. |
| Cache | Owns evictable decoded data. Key a base block by immutable identity and a merged result by root identity. A cache entry must never be the only copy of a visible edit. |

For the first experiment, open immutable block files once and retain their
read handles with the generation. A cold read can map a slice again using
that handle. Resolving the connection's directory again could open a
different store. A long-lived DLMDB read transaction would also pin pages
for the lifetime of the oldest ordinary value.

An ordinary read takes a strong reference to the published root, checks the
native ID for freshness when requested by `d/db`, then validates publication
as in [ADR-0006](adr/0006-snapshot-publication.md). A mismatch retries
before using any block. An explicitly supplied snapshot uses its own root
throughout, including planner fallback. The reader acquires the mapping
lease while holding that root. Eviction can detach a mapping from the
cache, but unmapping waits for the last lease.

A prepared query following a connection owns a plan, schema assumptions,
the connection and any scope or thread guards. Bind the root at execution
and release it when the result owns its data. A fixed simulated database
retains its root. Expiring a `d/with-db` scope invalidates its views even
if an ordinary value still holds the same generation.

## One physical commit, several logical roots

Start at revision 99 with order 7 at total 5. The writer validates each
request against the preceding successful root in queue order.

| Request | Report roots | Visible total for 7 | AVE changes relative to revision 99 |
| --- | --- | ---: | --- |
| Set total to 10 | 99 → 100 | 10 | Remove (5, 7) and add (10, 7) |
| Invalid total | Error | 10 | Unchanged |
| Set total to 20 | 100 → 101 | 20 | Remove (5, 7) and add (20, 7) |

Use persistent maps with structural sharing over a common immutable base.
Each accepted change replaces only the affected paths in the row,
identity, ordered AVE and typed column maps. A missing key falls through
to the base. A tombstone hides a base fact. For a range, merge sorted
base entries with additions, removing retractions and duplicates before
applying the limit. A delete followed by reuse of a unique value must
resolve to the entity visible at each root. A read at 100 never walks
through 101 to reconstruct 10.

The writer stages reports privately. The first `:db-after` and second
successful `:db-before` reference the same logical root, even if their
connection metadata differs. An acknowledgement-only request still
advances the working root. A validation failure leaves it intact.
A persistence failure discards the entire tentative batch. A resize retry
must preserve outcomes without exposing an intermediate publication.
Only after the configured durability boundary may the writer publish
the final root and release the waiting callers. The live store need only
persist the final state for this experiment. Historical reads by revision
after a process restart would require a separate retention contract.

## Compaction and release

1. Retain the source root and stream changed entity ranges into a fresh
   generation. Share unchanged blocks by identity. Keep each pool segment
   alive for every block that references it.
2. Validate the source identity again under the publication guard. If a
   writer advanced it, discard the candidate and retry in this prototype.
   A successful swap keeps the logical revision and changes the physical
   generation. Readers already holding the old root finish on it.
3. Retirement removes the store's ownership. Ordinary roots can outlive
   retirement. Explicit leases release deterministically. A finalizer can
   enqueue release of an unreachable root owner for a reclaimer, which
   rechecks live block and mapping references before unlinking anything.
   Count shared bytes once. Include checkpoint and replica references
   before extending this scheme to journaled stores.
4. Report pinned bytes, reclaimable bytes, oldest retained revision and
   active leases separately. If a retention budget would be exceeded,
   defer compaction or reject a new write before admission. Preserve
   existing values and allow lease release and close to make progress.

## Choosing a retention model

The [batch test](../test/jank/datalog_batch.jank) checks intermediate AVE
results after eviction, compaction, close and reopen. The
[row tests](../test/jank/disk_rows.jank) cover a held reader, deletion,
reuse of a unique key, an explicit prepared view and a different store at
the original path. The [generation tests](../test/jank/generation.jank)
check reclamation after releasing the last lease.

Compare commit p99, bytes written, retained bytes and cold point and
range costs across larger retention windows before choosing a default.
See the [recovery decision](adr/0015-checkpoints-and-recovery.md) for
publication of journaled columns and retention of earlier logs.
