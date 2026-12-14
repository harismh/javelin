# ADR-0016 · Make index visibility part of query planning

**Draft · Proposal for [M3](../../ROADMAP.md#m3-maintain-transactional-indexes)** · [Decision records](README.md)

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
- Maintain text postings and document path/value entries. Recompute
  ranking statistics for the same revision. Include updates, deletions
  and backfills before advertising a complete generation.
- Keep exact vector ranking as the default. Make approximate nearest
  neighbors explicit and measure recall against exact results. Filter
  candidates for visibility at N in both modes.

## Ordering

Replacing hex with binary UTF-8 would shrink string keys. Ordered scans
would still need to respect [Datalog's UTF-16 order](../../src/javelin/query/projection.jank).
U+10000 sorts before U+E000 in UTF-16 and after it in UTF-8. Require a
compatible sort key or retain fallback before applying a limit.

## Acceptance

Compare indexed and scan results at old and new revisions during lag,
rebuild, restart and compaction. Include ranking ties, missing values,
Unicode, inserts and tombstones. Feed candidates to a column join and
check both full results and ordered top-k answers. Track write cost
and bytes per indexed fact alongside read latency.
