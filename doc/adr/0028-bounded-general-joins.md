# ADR-0028 · Bound intermediate storage for general joins

**[M16](../../ROADMAP.md#m16-bound-general-query-intermediates)** · [Decision records](README.md)

## Decision

Keep the existing query API and planner. When a general positive EAV query
has a large estimated intermediate relation, use bounded blocks and private
disk spools. Small queries, selective indexed probes and small ordered windows
keep their existing paths. Typed operators and compiled count paths retain
their usual priority.

A join block hashes the complete tuple of shared variables. The right spool
is replayed for each block, and candidate matches are checked with ordinary
value equality. A frequent key can produce arbitrarily many matches without
requiring a bucket containing all of them. Bound entity patterns use direct
probes. Multiway joins pass their intermediate rows through one stage at a
time, and the first and last stages can stream directly.

Projected distinctness and ordering use the [external row sorter](../../src/javelin/query/external_sort.jank).
With `:with`, the full Datalog basis is deduplicated before projection.
The result of `d/q` retains its ordinary shape and is collected in memory.
The merge preserves the sort producer's encounter order for equal keys.
For repeatable pagination across different access paths, include a unique
tie-breaker in `:order-by`.

## Budget and boundaries

The internal spill budget estimates resident records and hash entries per
stage. The default is 16 MiB with merge fan-in eight. The estimate is a
planning and accounting bound, not a process memory limit. Encoded records,
I/O buffers, runtime allocation, and the returned result also occupy memory.
A single record that exceeds a stage limit cannot use the bounded path.

The automatic path currently supports positive patterns, scalar comparisons,
variable projections and their windows. Unsupported clauses, projections,
custom scan sources and unsupported or oversized spill values use the
existing evaluator. I/O failures propagate. No user option or query hint is
required. `d/explain` reports `:bounded-join` and its stages when selected.
Private files are removed after success or failure.

When the ordering covers every projected column, has no `:with`, and
the projected values are supported scalars, the sorter can combine
distinctness and ordering in one sort stage. The stage can perform multiple
merge passes. It removes adjacent duplicates within runs and during merges,
keeping the first representative in
producer order. The runtime checks values before delivering any output.
An unsupported value discards the tentative runs and retries the ordinary
two-stage path. The `d/explain` projection reports
`:ordered-distinct-fusion :checked-at-runtime` for eligible shapes.
Partial orderings and `:with` queries retain the separate stages.
For fixed-width integer ordering keys, the fused comparator reads the
signed values directly. Other values use the ordinary ordering comparator.
Encounter serials preserve the order of equal keys across merge runs.
The initial run target is 256 KiB. The default 16 MiB admission estimate
and eight-reader merge fan-in remain unchanged.

Scalar `d/q` counts use `[:find (count ?entity) . ...]`. Add variables
to `:with` when they distinguish contributing tuples, such as a badge
for each comment–badge pair. Eligible scalar counts retain the compiled
count path without requiring a separate public count operation.

## Consequences

Disk use and repeated right-side reads can be substantial for skewed or
Cartesian joins. The bounded path trades I/O for predictable intermediate
storage. Estimation can choose a conservative plan. Results larger than
available memory can still exhaust memory when returned by `d/q`.

[Focused differential tests](../../test/jank/join_spill.jank) cover multikey
joins, skew, scalar and collection inputs, value equality, windows, retained
snapshots and cleanup. The [bounded-query experiment](../../benchmarks/bounded/README.md)
records the workload and measurements.

## Measured tradeoffs

In the [matched experiment](../../benchmarks/bounded/README.md), the
automatic skewed join reduced peak process footprint from 156.7 to
67.1 MiB and median elapsed time from 893.9 to 832.7 ms against M15.
The 100,000-row ordered result reduced footprint from 375.9 to
216.4 MiB and increased elapsed time from 1.57 to 5.79 s.
The 30,000-row sort stayed on the in-memory path by default.
All 102 passes verified output and scratch cleanup. These measurements
include materialized results and use in-memory inputs.

The [optimized follow-up](../../benchmarks/bounded/optimization.md) measured
the 100,000-row ordered query at 1.442 s and 193.2 MiB, compared with
1.576 s and 354.7 MiB on M15 and 7.176 s and 208.7 MiB on frozen M16.
Original Datalevin took 0.102 s and 773.9 MiB. The duplicate-heavy case
remains slower than M15. Repeated values can land in separate runs and
require additional merge work. All 144 passes verified output and cleanup.
