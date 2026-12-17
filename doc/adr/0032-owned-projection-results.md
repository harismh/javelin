# ADR-0032 · Construct owned projection results efficiently

**[M20](../../ROADMAP.md#m20-construct-owned-projection-results-efficiently)** · [Decision records](README.md)

## Decision

Keep the M19 typed producer and eligibility rules. Build narrow output
tuples directly as ordinary immutable Jank vector leaves, copying strings
while the column read lease is held. Widths above 32 use the general
reader. Returned vectors and sets support the usual equality, hashing,
iteration, persistent updates and transient conversion. Labels are still
assembled as ordinary maps.

Unlabeled unique streams fold each batch directly into a private
transient set. A small stack-local, GC-visible cache reuses owned strings
for identical pool addresses within that batch. It expires before the
next batch, and returned values contain no pool addresses.

Store distinct entries densely in insertion order. Start with a small
active bucket array and double it at 75% occupancy. Rehash the dense
entries into the larger bucket region. Entries and buckets share one
budgeted allocation, so growth does not require a second table or a
second scan. The allocation reserves the maximum permitted space, but
only initializes active buckets and written entries. The insertion
ordinal still breaks ordering ties.

The [implementation](../../src/javelin/query/fused_projection.jank)
keeps planning and result collection in Jank. Small native helpers construct
owned vector leaves, insert a batch into the standard transient set and
manage the bounded hash layout. No borrowed addresses escape the read lease.

## Boundaries

The stage budget bounds the reserved table and its metadata. The output
layout uses up to 512 additional bytes per call, and the batch-local
string cache uses fixed stack space. The budget does not bound the
producer's separate 4,096-row batch, the returned collection, or the
runtime's allocation overhead. The existing bounded heap remains
limited to unique small ordered windows. The general reader handles wide
outputs, including repeated slots. If the table cannot grow within its
budget, execution discards the private result and retries through M18.
Full virtual reservation can still be large even when few pages are
touched.

[Focused tests](../../test/jank/project_rows.jank) cover repeated
rehashing across batches, duplicate keys, late retry, wide repeated
slots, ordinary vector operations, and retained string results. The
[result-materialization experiment](../../benchmarks/relations/result-materialization.md)
records measured results and limitations.

At one million readings, warm projection, filtered join and held-out chain
improved 1.41×, 1.28× and 1.24× respectively. Managed allocation fell
46.7%, 44.0% and 50.1%. The 2–4× warm latency target remained unmet.
The duplicate query removed the roughly 12 MiB footprint penalty, while
the ordered window and some small-result cases showed small regressions.
The measured report separates pilot observations from scored runs.
