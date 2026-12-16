# ADR-0022 · Persist Datalog search indexes

**Proposed · [M9](../../ROADMAP.md#m9-persist-datalog-search-indexes)** · [Decision records](README.md)

## Problem

After recovery the rows already describe one committed revision. By
default Javelin analyzes every text value and constructs the vector
graph again before serving the first query. A faster open is useful
only if it preserves the [search semantics](0016-transactional-indexes.md#ranked-search-in-the-prototype)
of that revision. In particular a deletion must disappear from the
results, even when the original graph still uses that node for navigation.

## Decision

Let the owner of a local on-disk store choose when to
[save the current indexes](../../examples/jank/README.md#saving-search-indexes).
The operation runs under the existing writer. It replaces the previous
bases, clears the change markers and writes a manifest in the same DLMDB
transaction. A failed save leaves the previous generation usable. A
successful save advances the native transaction ID and, when journaling
is enabled, the log sequence number. The Datalog revision stays the same.

The [manifest](../../src/javelin/search/generation.jank) names one base per
eligible attribute. It records the schema entry, base revision, byte count,
CRC32 and number of changed IDs. A separate revision tracks the last
commit covered by the whole manifest. Each base has a fresh identifier
so a marker from a previous generation cannot enter the new one.

* [JFT1](../../src/javelin/search/fulltext.jank) stores documents in entity
  order, then terms and their postings. The reader reconstructs block
  boundaries and per-document frequencies without tokenizing the text.
  Empty documents and those containing only stop words still contribute
  to the corpus size.
* [JVI1](../../src/javelin/search/vector_index.jank) stores sorted IDs, raw
  vectors, the HNSW entry point, neighbors by level and the exact delta,
  including tombstones. The reader restores the float32 vectors used in
  distance calculations from the original components. A graph load
  avoids reinserting every node into HNSW.

## From a save to a later revision

Suppose a save at revision 12 includes document 7. Revision 13 edits its
text, revision 14 edits it again and revision 15 deletes it. The writer
records one marker for that document and attribute. On reopen the reader
loads the base, reads document 7 at revision 15 and removes its old
postings. No intermediate text needs to be recorded. A snapshot retained
at revision 13 still owns the result of its first edit.

The [store](../../src/javelin/store.jank) commits a marker with its row
and advances the manifest even on unrelated writes. Each changed ID
appears at most once per attribute until replacement. A new durable
vector graph replaces just that base and its markers. A second explicit
save folds the outstanding markers for all attributes. Importing another
column group or changing stored options discards the saved bases.

On open, Javelin checks the manifest version and revision against the
recovered header. It then checks each base, the structure of the decoded
index, the marker keys and their count in that same read transaction.
If a base fails validation, it rebuilds that attribute from rows. If
the manifest is stale, it rebuilds all attributes. Native storage errors
still propagate. The next explicit save replaces damaged derived data.
Decoded indexes own their data and older snapshots survive close.

[Physical replay](../../src/javelin/wal.jank) transports the bases and
markers. A replica can apply ordinary edits incrementally from the
corresponding complete rows. A replacement base causes a full snapshot
refresh before publication. The new root is visible only after the
entire transaction has been applied.

## Costs and limits

A save holds the writer while it encodes a whole value per attribute.
The journal must fit the transaction in one frame. A replica's transfer
budget must accommodate that frame. Storing a base also duplicates
some of the row data on disk. Reopening still loads rows and decodes
the indexes into memory. The number of distinct changed text documents
can grow to the size of the corpus between saves.

By default, graph construction runs synchronously when the delta exceeds the
larger of 64 entries and a quarter of the graph. A committed rebuild
also encodes and journals the replacement. Compacting a disk row snapshot
can separately rebuild its in-memory graph. Call the save operation to
retain that layout. Approximate matches can change across graph builds.
Exact queries must continue to agree with a scan.
[M10](0023-vector-rebuilds.md) adds a deferred mode that builds and
encodes the next graph outside the writer.

The [integration tests](../../test/jank/search_persistence.jank) cover
rollback, graph replacement, retained snapshots, both row representations,
typed column compaction, damaged data, checkpoint restore and replica
refresh. The [crash harness](../../benchmarks/recovery/README.md#what-survived-a-restart)
interrupts the initial save and the first edit after sync but before
native commit. The [benchmark](../../benchmarks/search/README.md) measures
open, first queries, memory, journal growth and the cost of replacing a
graph separately.

## M9 outcome on December 16, 2026

Keep persistence explicit. In [four rounds](../../benchmarks/search/README.md#fresh-process-results),
opening a mixed store of 1,024 entities took 117.5 ms with saved
indexes and 2.39 s with the default rebuild. The directory grew
by 68%. Replacing 257 vectors still took 1.54 s with persistence
enabled. A workload with frequent restarts benefits from the saved
graph. A write-heavy workload still pays the full cost of building it.
