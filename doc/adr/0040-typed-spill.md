# ADR-0040 · Spill distinct bases as typed runs

**[M28](../../ROADMAP.md#m28-spill-distinct-bases-as-typed-runs)** · [Decision records](README.md)

## Decision

For nonunique sum, count and average queries over integer, reference and text
basis fields, restart against the same pinned snapshot when the typed reducer
fills its basis or group table. Restarting discards the private partial totals
and reconstructs the complete logical basis. Partial sums alone cannot identify
which later tuples have already contributed.

Group fields come first in the sorted basis, followed by aggregate inputs and
retained `:with` fields. Stream each unique tuple into the group reducer once.
The unique reducer remains unchanged. Arithmetic guards and unsupported plans
retain the checked exact fallback.

## Representation and ownership

The private run format stores signed integers in sortable big-endian form
with the sign bit flipped. Text is copied by length, with zero bytes escaped
and a terminator per field. The encoding preserves full tuple equality and
lexicographic order. No address is written to disk. Output batches reconstruct
length-prefixed strings in an owned arena. Their pointers remain valid until
the next batch is requested. The caller retains any group text needed across
batches in its own storage.

## Bounds and cleanup

The initial sort buffer is charged conservatively for string capacity and
vector growth and limited to half the spill budget. Sorting is in place.
Each encoded record is capped at the integer quotient of the remaining budget
by `4 * (fan-in + 2)`. File buffers are capped at 64 KiB each and share a
separate allowance within that budget. The merge holds at most the configured number of input heads and buffered file
handles, plus an output handle and the last emitted key. Run IDs are
compacted at each level and the number of levels is bounded. The final merge
materializes a single run before the output phase reads it. This requires
scratch disk space and adds one write and read of the final unique basis.
The output phase releases the sort buffer and uses bounded word and text arenas.

The bounds cover working buffers. Allocator metadata, runtime objects,
path bookkeeping and filesystem caches can add to the physical footprint.
The `:peak-buffer-bytes` statistic reports the maximum charged initial sort
buffer, including conservative string and vector allowances. It excludes
merge heads, file buffers, output arenas and caller scratch. Caller scratch
must be deducted before passing the remaining budget to the spill engine. Very small budgets and records
that exceed the supported bound trigger the exact fallback.

Runs use exclusive creation inside a private staging directory. A mandatory
end marker detects truncation at record boundaries. Short reads, write
failures and close failures are surfaced. The staging helper removes the
directory on success and on exceptions. The no-spill path creates no stage.

## Verification

[Focused engine tests](../../test/jank/typed_spill.jank) cover multilevel merges,
duplicates across runs, equal text at distinct addresses, embedded zero
bytes, signed extremes, cleanup and small budgets.
[Reducer integration tests](../../test/jank/fused_aggregate.jank) and
[generated compiler checks](../../test/jank/compiler_properties.jank)
compare typed spilling with the general exact path. The
[typed spilling study](../../benchmarks/relations/typed-spilling.md)
records query validation, controls and measurements.

At one million readings, the owner-witnesses direct-query warm median was
895.87 ms on M28 and 1,511.89 ms on original Datalevin. Each median uses four
warm calls across two processes, with full oracle equality. Maximum warm
physical footprint was 63.5 MiB and 1,455.5 MiB respectively. The archived
M27 observation was 80.85 s and 320.8 MiB from a single warm call.
The cross-run holdout retained 250,496 of one million input tuples, exercising
deduplication across runs. See the study for controls and raw traces.
