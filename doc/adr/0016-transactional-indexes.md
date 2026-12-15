# ADR-0016 · Make index visibility part of query planning

**Proposed · [M3](../../ROADMAP.md#m3-maintain-transactional-indexes)** · [Decision records](README.md)

## Problem

[Datalog search](0011-indexes-and-search.md) currently examines facts
from the supplied snapshot. An index built asynchronously may omit a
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

## Ordering

U+10000 sorts before U+E000 in [Datalog's UTF-16 order](../../src/javelin/query/expression.jank)
and after it in UTF-8. Compare [CESU-8](https://www.unicode.org/reports/tr26/tr26-4.html)
as an internal sort key with big-endian UTF-16. Keep the original string
as the value. For both candidates, escape a zero byte as `00 01` and
terminate the field with `00 00` before appending the entity ID.

Two assumptions in the [hex codec](../../src/javelin/index.jank) need
to change for binary keys.

1. With the current `!` terminator, a CESU-8 key for `"a "` sorts before
   `"a"` because space is byte `20` and `!` is `21`. The proposed
   terminator sorts before every encoded continuation of the string.
2. The [prepared scan](../../src/javelin/query/projection.jank) and
   [AVE seek](../../src/javelin/core.jank) use `prefix + "~"` as an upper
   bound. That excludes keys starting with `~` or a higher byte. Use the
   exclusive successor of the attribute prefix or stop at the first key
   outside the prefix.

Version the encoding and rebuild the affected indexes before using the
new order. Retain fallback for incompatible collations and oversized keys.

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
This check covers framing only. Cursor bounds and end-to-end ordering
still need database tests.

## Acceptance

Compare indexed and scan results at old and new revisions during lag,
rebuild, restart and compaction. Include ranking ties, missing values,
inserts and tombstones. Compare ordered scans and limits with the
evaluator for empty strings, embedded NULs, prefixes, `~`, non-ASCII
leading bytes and supplementary characters. Exercise tuple components
and tied keys with different entity IDs. Feed candidates to a column
join and check full and top-k answers. Track write cost, bytes per
indexed fact and query latency as postings and vector deltas grow.
