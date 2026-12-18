# ADR-0042 · Durable document postings

**[M30](../../ROADMAP.md#m30-save-document-postings)** · [Decision records](README.md)

## Decision

Save Idoc postings in the search generation through the existing explicit
`persist-search-indexes!` operation. Restore typed postings directly and replay
dirty entities from the current rows. A missing or invalid generation uses the
existing rebuild path. The authoritative documents remain in the store.

Store structural paths with a marker for each array level. A directory maps
ordinary paths to their structural paths. Keep singleton postings as entity IDs
and promote them to sets when a second entity shares the term. Reverse terms
share canonical paths and values. Updates preserve unchanged structures for
retained snapshots.

The binary JID1 format stores paths and scalar types, typed values, and sorted
entity IDs with deltas. Longs and doubles use eight bytes. Other scalars use
checked EDN fields. Restore validates field extents, types, ordering, duplicate
entries and trailing bytes. Numeric trees are built from sorted values.
Reverse terms are derived from postings without scanning source documents.
The current jank reader does not support `#inst` parsing. An instant field
that cannot round-trip through EDN is rejected when saving. The codec checks
non-numeric scalar round trips before publishing a generation.

## Query behavior

Single-leaf wildcard matches can use structural postings for exact ID results.
Explicit positions and conjunctions that may cross array elements require
document verification. Range wildcards remain conservative, and terminal
recursive wildcard ranges use the matcher. The standard `d/q` interface
remains unchanged.

## Validation

[Lifecycle tests](../../test/jank/idoc_index.jank) cover save, reopen, updates,
rollback and retained snapshots. [Query tests](../../test/jank/idoc_query.jank)
check exact wildcard traces and scan equivalence.
[Search persistence tests](../../test/jank/search_persistence.jank) cover mixed
saves, restoration without rebuilding, corruption and replay.
[Recovery tests](../../test/jank/recovery_driver.jank) cover crash cases. The
[M30 study](../../benchmarks/idoc/M30.md) records the measured costs and limits.

## Results

The [M30 study](../../benchmarks/idoc/M30.md) includes 16 serial trials,
with two processes per arm and size and 24 sealed timed observations per
shape, arm and size. At 10,000 documents the median recursive wildcard
times were 58.730 ms on M29, 3.352 ms on unsaved M30, 3.261 ms on saved
M30 and 1.002 ms on Datalevin. Both M30 arms measured these queries before
saving. Across M30 runs, 304 exact wildcard traces fetched zero documents.

Median reopen times in the same order were 1,803.828, 2,149.919, 916.211
and 68.726 ms. Saved M30 replayed 60 distinct changed entities. Its explicit
save took 901.177 ms and wrote 963,649 bytes. Peak process footprint during
save reached 1,038.8 MiB. Initial query peak footprints were 915.6, 898.6,
898.6 and 863.1 MiB in the same order.

Saved M30 loaded in 1,790.765 ms versus 1,443.934 ms for M29. Array matching
took 5.082 ms versus 3.884 ms, an increase of 31%. Patch and replacement
costs increased by 15% and 11%. Saved restoration reduced reopen time
while retaining these load and update costs.
