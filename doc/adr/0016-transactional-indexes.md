# ADR-0016 · Make index visibility part of query planning

**Proposed · [M3](../../ROADMAP.md#m3-maintain-transactional-indexes)** · [Decision records](README.md)

## Problem

[Datalog search](0011-indexes-and-search.md) must see the facts in
the supplied snapshot. An index built asynchronously may omit a
newly added fact or include a retracted one. Rechecking candidates can
remove stale matches. It cannot recover a missing candidate.

## Proposal

Prefer transactional updates for the first indexes. Publish the revision
through which each index is complete. At snapshot N, use an exact index
at N or combine a compatible earlier generation with **all** intervening
additions and retractions. If the history is incomplete or only a newer
generation is available, use a snapshot scan. Explain that choice in
`d/explain`.

- Start with a value–attribute–entity (VAE) index for reference values.
  Measure incoming edges across attributes. For a known attribute and
  target, compare with the existing AVE lookup.
- Partition text postings by term and block or entity ID. Do the same
  for document paths and typed values. The [standalone text writer](../../src/javelin/search/lexical.jank)
  rewrites a term's entire posting map. Compare smaller keyed postings
  with immutable segments and deltas on frequent terms. Publish corpus
  statistics at the same revision as the postings, including backfills.
- Keep exact vector ranking as the default. For an explicit approximate
  query, try an immutable HNSW graph plus an exact distance scan of
  vectors added or replaced since its generation. Suppress deleted and
  superseded graph entries, deduplicate by entity and merge by distance
  with a stable tie-breaker. Measure recall against a full exact scan.
  An exact scan of the delta cannot recover neighbors the graph missed.

## Reverse references in the prototype

The [ordinary store](../../src/javelin/store.jank) publishes VAE and its
revision with each immutable snapshot, including intermediate reports
in a group commit. VAE maps each target ID to attributes and sets of
source IDs. Only direct `:db.type/ref` values participate. On open,
[index construction](../../src/javelin/index.jank) transposes the
reference subset of AVE and shares its sets. The journal and checkpoint
continue to store the authoritative data. No VAE contents or revision
stamp need separate persistence.

For a transaction containing `:db/retractEntity`, the
[transaction evaluator](../../src/javelin/transaction.jank) updates
VAE after each reference edit. A deletion therefore sees newly added
edges and skips edges already removed. Other transactions apply the
report once at publication. Each logical revision retains its own root.

`d/datoms` with `:vae` and a target reads one bucket and sorts matching
edges. Forward and reverse seeks currently order the whole index before
applying their bounds and limit. For Datalog with a bound value and
unknown attribute, [the evaluator](../../src/javelin/query.jank) also
probes indexed scalar attributes that can hold that value. A missing or
mismatched VAE, or an unindexed potential scalar match, requires a row
scan. Borrowed column views use their own revision's merged scan.

[Differential checks](../../test/jank/reverse_index.jank) cover both
directions of a revision mismatch, numeric collisions and ordered
limits. The [crash harness](../../test/jank/recovery.py) verifies
recovered edges from a checkpoint that predates the changes.

## Ranked search in the prototype

The [store](../../src/javelin/store.jank) publishes one immutable
[search index](../../src/javelin/search/snapshot.jank) per eligible
attribute with the rows for each logical revision. A grouped write
retains the intermediate indexes for its reports. By default, opening a
store rebuilds them from recovered facts. [M9](0022-persistent-search-indexes.md)
can load a saved base and apply later changes. The header holds descriptors
while the decoded maps belong to the snapshot. If a query lacks a matching
index, it scans the requested snapshot. `d/explain` reports the reason.

- [Full-text postings](../../src/javelin/search/fulltext.jank) map each
  term to ordered blocks of 1,024 entity IDs. A transaction reads the
  final value of each changed document once. It shares unchanged blocks
  and updates document frequencies and the corpus size. Stop-word-only
  documents still count toward the corpus size.
- [Vector search](../../src/javelin/search/vector_index.jank) stores
  single-valued vectors in an immutable HNSW graph with a map of edits
  keyed by entity. The default ranks every live vector by squared distance
  and breaks ties by ID. With `:approximate? true`, traversal can use
  replaced or deleted nodes for navigation but excludes them from results.
  Recent vectors compete by exact distance. If too few candidates survive,
  the search retries exactly. By default, a graph rebuild runs when the
  edit map exceeds the larger of 64 entries and a quarter of the graph,
  and when compacting a disk row snapshot with pending vector changes.
  [Deferred rebuilds](0023-vector-rebuilds.md) leave the exact delta
  in place until the caller publishes a replacement.

The [hybrid planner](../../src/javelin/query/hybrid.jank) intersects
independent ranked relations on a shared entity ID. Each search applies
its own result window before the join. It can also take hits from a
single search directly into a forward join on typed, single-valued
columns. The [column reader](../../src/javelin/columns/transactional.jank)
checks for a complete replacement per candidate, then probes the original
page only for unchanged rows. It releases its read transaction before
ordinary Datalog projection, ordering and limits. A retained snapshot
cannot borrow newer columns.

[Search lifecycle tests](../../test/jank/search_snapshot.jank) compare
the indexes with scans across simulated writes, rollback and reopen.
[Hybrid tests](../../test/jank/search_hybrid.jank) cover top-k joins,
reference traversal, retractions and prepared queries. The
[vector tests](../../test/jank/vector_index.jank) compare recall@10 with
exact results. One fixture uses 15 queries over 194 three-dimensional
vectors. A second uses 32 held-out queries against 512 vectors with
32 dimensions, then repeats after 32 deletions and 48 replacements.
At the default search width of 64, that fixture recovered 318 of 320
neighbors both times. These synthetic results describe the fixtures.
Real embedding corpora still need recall and latency tests.

## Ordering

U+10000 sorts before U+E000 in [Datalog's UTF-16 order](../../src/javelin/query/expression.jank)
and after it in UTF-8. Applying a limit in the wrong order can omit a row
that belongs on the first page.

The [format 2 codec](../../src/javelin/index.jank) uses
[CESU-8](https://www.unicode.org/reports/tr26/tr26-4.html) internally
for strings, keyword names and namespaces, including tuple components.
It encodes supplementary characters as two three-byte surrogate units.
This keeps ASCII at one byte per nonzero character and trades space for
some non-ASCII text compared with big-endian UTF-16. Values in rows and
query results retain their original representation.

Escape a zero byte as `00 01` and end each string field with `00 00`.
The terminator sorts before any continuation, so `"a"` precedes both
`"a\u0000"` and `"a "`. The entity ID still breaks ties in AVE order.
Numeric fields and entity IDs keep their fixed widths.

[Prepared scans](../../src/javelin/query/projection.jank),
[public seeks](../../src/javelin/core.jank) and
[disk snapshots](../../src/javelin/row_index.jank) use unsigned byte
order. The exclusive upper bound for a prefix increments its rightmost
byte below `ff` and drops any trailing `ff` bytes. An empty or all-`ff`
prefix has no upper bound. This includes values starting with `~` or a
higher byte. A value that cannot be encoded or exceeds the key limit
disables persistent range scans for that attribute.

### Upgrading a store

After journal recovery, [opening a format 1 store](../../src/javelin/store.jank)
through an ordinary connection rebuilds AVE from the current entity
records and recomputes overflow counts. Transactional column bases have
no persistent AVE to populate. The upgrade clears the retired-key cache
and its coverage interval while keeping the remote entity history.
The keys and format change commit together. A journaled upgrade advances
the log sequence without creating a logical revision. The format check
prevents older builds from writing hex keys into an upgraded store.

### Byte ordering check

An isolated byte comparison covered all 4,369 strings of length zero
through three over these Unicode code points, shown in hexadecimal.

```text
0000 0001 0020 0021 0061 007E 007F 0080
07FF 0800 D7FF E000 FFFF 10000 1F600 10FFFF
```

Sort the strings by UTF-16 code unit, encode each key with the same
entity suffix and compare adjacent keys as unsigned bytes. Both candidates
had 273 adjacent ordering violations with `!` and zero with `00 00`.
The [database test](../../test/jank/binary_keys.jank) assigns entity IDs
in reverse order and checks the same 4,369 strings through DLMDB and
the public API. [Projection tests](../../test/jank/projection.jank)
compare limited pages with the evaluator. The
[recovery driver](../../test/jank/recovery_driver.jank) checks binary
key insertion and removal across a checkpoint and journal replay.

## Acceptance

Compare indexed and scan results at old and new revisions during lag,
rebuild, restart and compaction. Include ranking ties, missing values,
inserts and tombstones. Compare ordered scans and limits with the
evaluator for empty strings, embedded NULs, prefixes, `~`, non-ASCII
leading bytes and supplementary characters. Exercise tuple components
and tied keys with different entity IDs. Feed candidates to a column
join and check full and top-k answers. Track write cost, bytes per
indexed fact and query latency as postings and vector deltas grow.
