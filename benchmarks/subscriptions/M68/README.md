# M68 · Sharing filtered snapshots during delivery

Four listeners received all 49 expected updates in every run. Median
time for the 18 writes and automatic delivery fell from **1,098 ms**
on [M67](../M67/README.md) to **356 ms** on M68. Across three matched
rounds with 1,024 posts, automatic delivery took 67.5% less time and
remained 14.5% slower than refreshing the four readers in sequence.

[Sharing each authorized snapshot](../../../doc/adr/0081-shared-policy-projections.md)
removed duplicate work. The listeners built 38 snapshots in the
instrumented run, down from 73. Each reader still checked its own
permissions. The median time from the start of a write to the last
expected answer fell from 44.5 to 11.6 ms. The p99 fell from 123.8
to 44.8 ms.

## Final results

| What else changed? | Observation |
| --- | --- |
| [Writes with no subscribers](#no-subscriber-writer-diagnosis) | The slowdown in the short M67 runs did not recur over 100 writes. Dense writes still varied widely. We left the writer unchanged. |
| [Unfiltered delivery](#unfiltered-and-blocked-listener-controls) | Automatic delivery took 1.0% longer at 1,024 posts and 2.6% longer in one pair at 8,192 posts. |
| [A blocked listener](#blocked-callback-and-catch-up) | The paused reader received two callbacks across 128 commits. All readers reached the correct final answer. |
| [Memory and threads](#filtered-memory-and-idle-worker-release) | In one matched pair, peak physical footprint fell from 86.50 to 69.11 MiB. Both builds added one native thread per idle listener and released those threads on close. |

All 38 final benchmark processes passed, covering 1,764 write receipts
and 3,482 deliveries. The [evidence](#evidence) includes the raw records
and manifests for the measured binaries. The baseline commit was
`3c6d2484b5ef1d8e2fd161b9673918476b66408f`.

### Fresh matched filtered policy delivery

The unchanged [M67 driver](../M67/tools/m67_bench.jank) runs four independent
live policy handles. Readers 0 and 1 use the same principal, reader 2 starts
with a distinct principal in an equivalent group-1 scope, and reader 3 starts
in group 2. Eighteen transactions cover three cycles of single-value edits,
dense replacements, transfer of reader 2's membership to group 2, a row
transfer, scope restoration, and an all-visible barrier. Readers with hidden
changes produce zero visible callbacks. Each exact private version,
replacement report, observable permission change and final cached answer is
checked independently against the plain reference model. All four arms use
the same benchmark entrypoint and transaction forms, including sequential
manual and automatic push modes. Three rotating fresh rounds produce 216
verified receipts and 588 deliveries (49 per process).

Write clocks bracket receipt return. Last answer is the final required callback
entry (manual capture after synchronous refresh for manual), and complete
service covers write and required visible delivery, including completion of
the sequential manual refresh loop. Independent exact checks and setup are
outside these clocks. Hidden worker refreshes can coalesce or execute after a
visible step's last answer, with the subsequent visible barrier establishing
the required endpoint. The service clock measures the observable delivery
contract. All table clocks are milliseconds and totals are medians of fresh
processes. P99 pools nearest-rank operation samples.

| Posts | Readers | Engine / mode | Processes | Writes | Callbacks | Service total (ms) | Startup (ms) | Write median / p99 (ms) | Last answer median / p99 (ms) | Postcommit wait median / p99 (ms) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1024 | 4 | M67 manual | 3 | 54 | 147 | 310.119 | 9.674 | 0.099 / 16.018 | 6.896 / 40.228 | 6.796 / 26.238 |
| 1024 | 4 | M67 push | 3 | 54 | 147 | 1097.514 | 9.830 | 0.110 / 16.057 | 44.468 / 123.830 | 44.365 / 108.536 |
| 1024 | 4 | M68 manual | 3 | 54 | 147 | 311.290 | 9.743 | 0.100 / 16.134 | 7.786 / 39.082 | 7.699 / 23.345 |
| 1024 | 4 | M68 push | 3 | 54 | 147 | 356.334 | 8.444 | 0.101 / 15.932 | 11.587 / 44.826 | 11.496 / 28.971 |

| Posts | Readers | Engine / mode | Phase | Write median (ms) | Complete step median (ms) | Last answer median (ms) |
| --- | --- | --- | --- | ---: | ---: | ---: |
| 1024 | 4 | M67 manual | barrier | 13.831 | 36.362 | 36.361 |
| 1024 | 4 | M67 manual | dense | 13.534 | 35.521 | 35.520 |
| 1024 | 4 | M67 manual | grant-change | 0.094 | 9.611 | 9.537 |
| 1024 | 4 | M67 manual | restore-scope | 0.079 | 9.700 | 5.538 |
| 1024 | 4 | M67 manual | row-transfer | 0.086 | 6.030 | 6.029 |
| 1024 | 4 | M67 manual | value | 0.100 | 6.237 | 4.225 |
| 1024 | 4 | M67 push | barrier | 14.650 | 117.723 | 117.723 |
| 1024 | 4 | M67 push | dense | 14.251 | 108.678 | 108.678 |
| 1024 | 4 | M67 push | grant-change | 0.110 | 44.031 | 44.031 |
| 1024 | 4 | M67 push | restore-scope | 0.092 | 45.064 | 45.064 |
| 1024 | 4 | M67 push | row-transfer | 0.104 | 24.774 | 24.774 |
| 1024 | 4 | M67 push | value | 0.098 | 23.344 | 23.344 |
| 1024 | 4 | M68 manual | barrier | 13.970 | 36.698 | 36.696 |
| 1024 | 4 | M68 manual | dense | 13.905 | 35.751 | 35.750 |
| 1024 | 4 | M68 manual | grant-change | 0.093 | 9.870 | 9.791 |
| 1024 | 4 | M68 manual | restore-scope | 0.079 | 9.838 | 5.595 |
| 1024 | 4 | M68 manual | row-transfer | 0.084 | 4.382 | 4.382 |
| 1024 | 4 | M68 manual | value | 0.102 | 6.110 | 4.239 |
| 1024 | 4 | M68 push | barrier | 13.763 | 41.467 | 41.467 |
| 1024 | 4 | M68 push | dense | 13.892 | 40.708 | 40.708 |
| 1024 | 4 | M68 push | grant-change | 0.100 | 11.690 | 11.690 |
| 1024 | 4 | M68 push | restore-scope | 0.083 | 11.496 | 11.496 |
| 1024 | 4 | M68 push | row-transfer | 0.097 | 5.331 | 5.331 |
| 1024 | 4 | M68 push | value | 0.096 | 7.246 | 7.246 |

| Posts | Readers | Engine / mode | Complete service per process (ms) | Startup per process (ms) |
| --- | --- | --- | --- | --- |
| 1024 | 4 | M67 manual | 310.119, 307.336, 313.360 | 8.746, 9.818, 9.674 |
| 1024 | 4 | M67 push | 1102.056, 1097.514, 1056.287 | 9.830, 8.267, 9.981 |
| 1024 | 4 | M68 manual | 308.763, 311.290, 311.415 | 9.743, 9.784, 8.253 |
| 1024 | 4 | M68 push | 356.334, 348.017, 357.114 | 8.401, 8.444, 9.830 |

Dense-step median drops from 108.678 to 40.708 ms, permission transfer from
44.031 to 11.690 ms and restoration from 45.064 to 11.496 ms. The visible
barrier falls from 117.723 to 41.467 ms. Push writer p99 changes from 16.057
to 15.932 ms. M68 push remains slower than M68 sequential manual, with a
14.5% total premium and a last-answer p99 of 44.826 versus 39.082 ms.
The scopes and visible result contract match in every process. The source
change coordinates automatic policy projection work after per-handle validation
and scope resolution, allowing equivalent automatic workers to converge on
one detached view before subscription endpoint maintenance.

### Actual policy/projection work and immutable view identity

The [unscored scope probe](tools/m68_scope_probe.jank) wraps the actual
policy scope resolution, policy refresh, index projection build/advance,
policy cache operations and authorization-view functions. It records complete
source revision and fixture scope for each successful authorized view. IDs
are assigned through object identity, with all sampled views retained by the
probe for that purpose. Each delivered callback's internal shared status is
recorded after delivery. Both frozen binaries execute the exact eighteen-step
manual and push traces with full independent receipt/report validation.
Four instrumented processes verify 72 writes and 196 deliveries. Their clocks
are diagnostic and separate from scored timing.

| Engine/mode | Resolve | Policy refresh | Selected | Selected advance | Scope/rev groups | Actual view identities | Duplicate groups | Shared deliveries | Max observed flights |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| M67 manual | 76 | 38 | 14 | 24 | 38 | 38 | 0 | 25/49 | 0 |
| M67 push | 76 | 73 | 26 | 47 | 38 | 73 | 23 | 1/49 | 0 |
| M68 manual | 76 | 38 | 14 | 24 | 38 | 38 | 0 | 25/49 | 0 |
| M68 push | 76 | 38 | 14 | 24 | 38 | 38 | 0 | 24/49 | 2 |

| Phase | M67/M68 push policy refresh count | Selected count | Selected advance count | Scope/rev groups | Actual distinct identities |
| --- | ---: | ---: | ---: | ---: | ---: |
| startup | 2 / 2 | 2 / 2 | 0 / 0 | 2 / 2 | 2 / 2 |
| value | 12 / 6 | 0 / 0 | 12 / 6 | 6 / 6 | 12 / 6 |
| dense | 12 / 6 | 0 / 0 | 12 / 6 | 6 / 6 | 12 / 6 |
| grant-change | 12 / 6 | 12 / 6 | 0 / 0 | 6 / 6 | 12 / 6 |
| row-transfer | 11 / 6 | 0 / 0 | 11 / 6 | 6 / 6 | 11 / 6 |
| restore-scope | 12 / 6 | 12 / 6 | 0 / 0 | 6 / 6 | 12 / 6 |
| barrier | 12 / 6 | 0 / 0 | 12 / 6 | 6 / 6 | 12 / 6 |

In the M67 push diagnostic, 73 projected view identities are returned across
38 source-revision/scope groups, 23 of which contain multiple actual objects.
Concurrent projection cache misses redundantly build equivalent selections,
and the losing publication race can still return a distinct object. The M68
push probe returns exactly 38 identities across the same 38 groups. Per-handle
scope resolution stays at 76 calls, the same as manual on both builds. Each
build's manual route uses 38 policy refreshes, 14 fresh projections and 24
advances. M68 push matches that amount of work, while M67 push does 73
refreshes and 73 total projections. Distinct scopes have disjoint view identities
at every sampled revision. The delivery's private version and full replacement
remain exact, and query-result shared-hit status recovers from 1/49 to 24/49
visible push deliveries. The probe observed up to two concurrent projection-cache
flights at cache-operation boundaries. These observations describe the fixture's
actual work and observed in-flight entries. A global capacity characterization
remains outside this diagnostic.

An overlapping-QA unscored candidate pilot also verified the eighteen-step
trace and returned manual/push service totals of 332.291/360.987 ms. These
preflight clocks are preserved separately from the fresh matched pairs.

## No-subscriber writer diagnosis

M67 introduced an idle notification atom and a publication-time notification
check. With no registered listener the atom remains nil and the notification
body performs no signal allocation or callback. The earlier M67 study observed
an 8,192-post writer-only aggregate median increase twice (24.942→54.007 ms in
two pairs, 41.756→72.536 ms in a separate five-pair sensitivity), each process
performing 20 commits with two dense all-owner edits. The category median
was effectively unchanged. The M68 investigation extends the same fixture and
exact transaction-receipt checks, measures collection/allocation by operation,
and tests a diagnostic notification-body override in the same executable.
Production `src/javelin/store.jank` remains the M67 implementation.

### Longer exact-binary comparison

The unchanged M67 study driver performs 100 writer-only commits per process
with one dense edit after every nine category edits. Three fresh alternating
pairs on the byte-identical archived M66 and M67 binaries verify 600 write
receipts. The initial fixture, transaction trace, no-subscriber condition,
receipt checks and native dependencies match. Each arm pools 270 category
and 30 dense write clocks.

| Engine | Process totals (ms, round order) | Median total (ms) | Category median (ms) | Dense median (ms) |
| --- | --- | ---: | ---: | ---: |
| M66 | 184.214, 354.483, 327.581 | 327.581 | 0.034 | 34.131 |
| M67 | 333.067, 131.360, 306.059 | 306.059 | 0.034 | 33.874 |

The longer trace has a 6.6% lower M67 median, with overlapping and broad
process totals. The adverse short-trace median does not recur in this longer trace.
Every writer receipt and revision sequence matches across the arms, and all transaction forms are generated by the unchanged driver.

### Allocation, collection and notification-body control

The separate [writer diagnostic](tools/m68_writer_probe.jank) brackets each
actual `d/transact!` with Boehm cumulative allocated bytes and GC cycle counts
through a native counter read. Receipt checking and independent transaction
preparation occur outside the write allocation/clock interval. The same
M67 diagnostic binary executes plain no-listener writes and a mode that
redefines only the private idle notification function body to return nil.
The prior-revision check and publication path remain in both modes. No
listener is created and the real notification atom is checked nil at entry
and exit. The override is a diagnostic in this separate entrypoint. Two
rotating three-arm rounds (M66 plain, M67 plain, M67 override) each have 100
writes per process, validating 600 receipts. A separate nested component
profile measures a fresh 50-write process per engine (100 more receipts).
The profile wraps the actual transaction change computation, persistence,
receipt construction, current-view lookup, publication and, for M67, idle
notification body. Inclusive clocks and allocation measurements overlap, and
the instrumented timing is separate from the historical native trace.

The direct micro-probe benchmarks the original private notification function
on a real idle store and a no-op function with the identical calling shape,
after warmup. Five alternating pairs each call each function 500,000 times.
This tests the body in isolation, with a common loop/function-dispatch cost.
It leaves the production source and publication code unchanged.

| Engine | Mode | Round | Total (ms) | Allocation (MiB) | GC cycles | Category median (ms) | Dense median (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| M66 | plain | 1 | 255.624 | 355.53 | 6 | 0.034 | 33.657 |
| M67 | plain | 1 | 389.053 | 355.63 | 10 | 0.033 | 37.025 |
| M67 | disabled | 1 | 336.846 | 355.64 | 9 | 0.032 | 34.395 |
| M67 | plain | 2 | 320.662 | 355.64 | 8 | 0.032 | 35.981 |
| M67 | disabled | 2 | 128.828 | 355.57 | 9 | 0.031 | 12.849 |
| M66 | plain | 2 | 323.365 | 355.54 | 8 | 0.032 | 36.859 |

| Engine / mode | Zero-GC dense count | Median (ms) | Dense with GC count | Median (ms) | Dense allocated (KiB) |
| --- | ---: | ---: | ---: | ---: | ---: |
| M66 plain | 6 | 11.510 | 14 | 36.154 | 35755.76 |
| M67 plain | 3 | 11.075 | 17 | 36.421 | 35759.38 |
| M67 disabled | 3 | 11.213 | 17 | 13.187 | 35756.72 |

| Profile engine | Dense step | Write (ms) | GC cycles | Changes (ms) | Persist (ms) | Receipt (ms) | Publish (ms) | Notify (µs) | GC location |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| M66 | 9 | 11.402 | 0 | 6.736 | 4.348 | 0.188 | 0.008 | — | — |
| M66 | 19 | 22.855 | 1 | 17.902 | 4.571 | 0.298 | 0.009 | — | changes |
| M66 | 29 | 11.646 | 0 | 6.699 | 4.571 | 0.245 | 0.010 | — | — |
| M66 | 39 | 22.449 | 1 | 17.948 | 4.192 | 0.216 | 0.011 | — | changes |
| M66 | 49 | 22.928 | 1 | 18.279 | 4.123 | 0.435 | 0.008 | — | changes |
| M67 | 9 | 45.944 | 1 | 7.102 | 38.434 | 0.310 | 0.011 | 0.0 | persist |
| M67 | 19 | 36.518 | 1 | 32.291 | 3.910 | 0.234 | 0.012 | 1.0 | changes |
| M67 | 29 | 36.276 | 1 | 6.364 | 4.169 | 25.643 | 0.017 | 0.0 | receipt |
| M67 | 39 | 21.732 | 1 | 17.210 | 4.246 | 0.188 | 0.012 | 0.0 | changes |
| M67 | 49 | 11.031 | 0 | 6.698 | 4.022 | 0.177 | 0.013 | 1.0 | — |

| Micro round | Idle notify (ns/call) | Same-arity no-op (ns/call) | Increment (ns/call) |
| --- | ---: | ---: | ---: |
| 1 | 21.37 | 4.75 | 16.62 |
| 2 | 21.72 | 4.86 | 16.85 |
| 3 | 21.36 | 4.90 | 16.46 |
| 4 | 21.71 | 4.91 | 16.80 |
| 5 | 21.75 | 5.06 | 16.69 |

The two M67 plain processes allocate 355.63 and 355.64 MiB versus 355.53 and
355.54 MiB in M66. Dense operation allocation is approximately 34.9 MiB per
transaction in every arm. The plain M67 allocation-probe dense operations with
zero collection measured 10.997–11.114 ms, versus 11.141–12.126 ms in M66.
Operations with collections vary materially. In the nested profile, for
example, M67 dense step 9 records a 38.434 ms persistence clock containing
a collection, and step 29 records a 25.643 ms receipt clock containing a
collection. The zero-collection dense step 49 is 11.031 ms, compared with
11.402 and 11.646 ms in the M66 zero-collection steps. Inclusive publication
clocks are 11–17 µs in M67 dense cases, versus 8–11 µs in M66. Across all 50
M67 profile writes, the idle notification function clocks sum to 12 µs,
maximum 2 µs, with zero collections. The direct micro-probe finds medians
of 21.71 ns/call for the original function and 4.90 for the no-op, an
increment of 16.81 ns/call under that loop.

Disabling the notification body has faster observed large write totals
336.846 and 128.828 ms versus 389.053 and 320.662 ms normal, despite very
similar allocations. The disabled and plain GC-conditioned dense distributions
also differ. The same-binary override can alter execution and conservative
collection behavior, and these samples provide GC counts without resolving
the duration or cause of all individual collections. The measured idle body
itself costs orders of magnitude less than the dense writer differences and
contains no collection in the instrumented observations. The longer historical
trace shows no repeated median slowdown. Together these measurements establish
substantial collection/order sensitivity and a small idle notification-body
cost. The precise source of the earlier and same-binary aggregate variations
remains unresolved. There is no evidence-backed change to the store notification
path in this milestone.

### Fresh final no-subscriber control

The final M67/M68 comparison uses three new alternating pairs of the same
8,192-post 100-transaction writer-only trace, with 600 independently verified
receipts. Only the M68 filter-related source changed, with the production store
remaining byte-identical to M67. Write clocks are milliseconds. The two timing
binaries use the same original M67 companion entrypoint.

| Posts | Readers | Engine / mode | Processes | Writes | Callbacks | Service total (ms) | Startup (ms) | Write median / p99 (ms) | Last answer median / p99 (ms) | Postcommit wait median / p99 (ms) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8192 | 0 | M67 writer | 3 | 300 | 0 | 245.543 | 0.000 | 0.035 / 33.114 | — | — |
| 8192 | 0 | M68 writer | 3 | 300 | 0 | 136.606 | 0.000 | 0.035 / 31.348 | — | — |

| Posts | Readers | Engine / mode | Phase | Write median (ms) | Complete step median (ms) | Last answer median (ms) |
| --- | --- | --- | --- | ---: | ---: | ---: |
| 8192 | 0 | M67 writer | category | 0.034 | 0.034 | — |
| 8192 | 0 | M67 writer | dense | 13.498 | 13.498 | — |
| 8192 | 0 | M68 writer | category | 0.033 | 0.033 | — |
| 8192 | 0 | M68 writer | dense | 13.376 | 13.376 | — |

| Posts | Readers | Engine / mode | Complete service per process (ms) | Startup per process (ms) |
| --- | --- | --- | --- | --- |
| 8192 | 0 | M67 writer | 285.660, 245.543, 131.597 | 0.000, 0.000, 0.000 |
| 8192 | 0 | M68 writer | 129.361, 136.606, 279.507 | 0.000, 0.000, 0.000 |

The final writer total median is 245.543 to 136.606 ms. The three M67 process
totals range from 131.597 to 285.660 ms and M68 from 129.361 to 279.507 ms.
Pooled dense medians are 13.499 and 13.375 ms, category write medians 0.035
and 0.035 ms. Two of the three final M68 totals are lower. These results
show large process variability even with identical production store source.
They complement the earlier long-trace and diagnostic controls. They cannot
assign the variation to a specific feature or establish a writer speedup from
filter changes. The production writer path remains unchanged.

## Unfiltered and blocked-listener controls

Fresh unfiltered aligned four-reader controls use two rotating pairs at 1,024
posts (40 commits per run) and one pair at 8,192 (20 commits per run) in both
manual and push modes. All 12 processes verify 400 write receipts and 1,600
visible deliveries. For each aligned step every reader must observe an exact
report before the next transaction. Clocks and checks match the filtered
benchmark, and the M67 companion is the exact earlier archived binary.

| Posts | Readers | Engine / mode | Processes | Writes | Callbacks | Service total (ms) | Startup (ms) | Write median / p99 (ms) | Last answer median / p99 (ms) | Postcommit wait median / p99 (ms) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1024 | 4 | M67 manual | 2 | 80 | 320 | 81.330 | 5.391 | 0.102 / 2.085 | 0.738 / 13.066 | 0.635 / 11.043 |
| 1024 | 4 | M67 push | 2 | 80 | 320 | 87.351 | 4.878 | 0.105 / 2.284 | 0.752 / 15.177 | 0.647 / 13.157 |
| 1024 | 4 | M68 manual | 2 | 80 | 320 | 82.223 | 5.438 | 0.107 / 4.109 | 0.736 / 12.699 | 0.627 / 10.707 |
| 1024 | 4 | M68 push | 2 | 80 | 320 | 88.238 | 5.470 | 0.105 / 4.004 | 0.749 / 14.817 | 0.646 / 12.852 |
| 8192 | 4 | M67 manual | 1 | 20 | 80 | 395.539 | 88.606 | 0.123 / 17.557 | 0.875 / 194.872 | 0.751 / 177.315 |
| 8192 | 4 | M67 push | 1 | 20 | 80 | 298.218 | 51.050 | 0.124 / 23.406 | 0.885 / 147.003 | 0.756 / 123.597 |
| 8192 | 4 | M68 manual | 1 | 20 | 80 | 297.966 | 52.103 | 0.132 / 17.486 | 0.842 / 146.823 | 0.714 / 129.337 |
| 8192 | 4 | M68 push | 1 | 20 | 80 | 305.911 | 57.978 | 0.140 / 23.629 | 0.900 / 146.362 | 0.759 / 129.590 |

| Posts | Readers | Engine / mode | Phase | Write median (ms) | Complete step median (ms) | Last answer median (ms) |
| --- | --- | --- | --- | ---: | ---: | ---: |
| 1024 | 4 | M67 manual | category | 0.101 | 0.728 | 0.728 |
| 1024 | 4 | M67 manual | dense | 2.037 | 12.241 | 12.241 |
| 1024 | 4 | M67 push | category | 0.104 | 0.747 | 0.747 |
| 1024 | 4 | M67 push | dense | 2.073 | 14.409 | 14.409 |
| 1024 | 4 | M68 manual | category | 0.103 | 0.716 | 0.715 |
| 1024 | 4 | M68 manual | dense | 1.994 | 12.492 | 12.492 |
| 1024 | 4 | M68 push | category | 0.104 | 0.741 | 0.741 |
| 1024 | 4 | M68 push | dense | 2.032 | 14.523 | 14.523 |
| 8192 | 4 | M67 manual | category | 0.123 | 0.862 | 0.861 |
| 8192 | 4 | M67 manual | dense | 17.210 | 189.978 | 189.976 |
| 8192 | 4 | M67 push | category | 0.122 | 0.883 | 0.883 |
| 8192 | 4 | M67 push | dense | 19.720 | 138.351 | 138.351 |
| 8192 | 4 | M68 manual | category | 0.128 | 0.840 | 0.839 |
| 8192 | 4 | M68 manual | dense | 16.692 | 141.424 | 141.423 |
| 8192 | 4 | M68 push | category | 0.135 | 0.883 | 0.883 |
| 8192 | 4 | M68 push | dense | 20.201 | 141.791 | 141.791 |

| Posts | Readers | Engine / mode | Complete service per process (ms) | Startup per process (ms) |
| --- | --- | --- | --- | --- |
| 1024 | 4 | M67 manual | 83.906, 78.754 | 5.390, 5.392 |
| 1024 | 4 | M67 push | 86.522, 88.180 | 4.054, 5.703 |
| 1024 | 4 | M68 manual | 84.863, 79.583 | 5.395, 5.481 |
| 1024 | 4 | M68 push | 87.375, 89.101 | 5.346, 5.594 |
| 8192 | 4 | M67 manual | 395.539 | 88.606 |
| 8192 | 4 | M67 push | 298.218 | 51.050 |
| 8192 | 4 | M68 manual | 297.966 | 52.103 |
| 8192 | 4 | M68 push | 305.911 | 57.978 |

The 1,024-post push complete service changes from 87.351 to 88.238 ms (+1.0%).
The last-answer p99 changes from 15.177 to 14.817 ms, while the write p99
increases from 2.284 to 4.004 ms. That tail pools 80 writes per arm. At 8,192
the single paired push service is 298.218 to 305.911 ms (+2.6%) and last-answer
p99 is 147.003 to 146.362 ms. These are adverse total clocks of small
magnitude, with limited process counts at the larger size. All independent
endpoint checks pass, including actual dense membership/category changes.

### Blocked callback and catch-up

The four fresh push processes run 128 writer commits apiece, with the first
callback held by an explicit gate through the remaining writer burst. The
writer must finish while reader 0 remains in delivery. Every actual callback
report, including coalesced source revisions and intermediate answers for peers,
is verified against the independent endpoint model. All 512 writes and
1,196 observed deliveries pass. Each reader reaches the exact final result.
Clocks below are milliseconds. Peer callback counts vary with scheduling,
so the writer and catch-up totals include different amounts of actual
visible concurrent work. The burst window also includes the harness work
between writes.

| Engine / mode | Round | Write median / p99 (ms) | Write total (ms) | Burst window (ms) | First write to last answer (ms) | Release to last answer (ms) | Last write to last answer (ms) | Callback counts by reader | Counts while reader 0 paused |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| M67 push | 1 | 0.147 / 0.493 | 23.734 | 36.114 | 36.762 | 0.481 | 0.648 | 2, 101, 82, 100 | 1, 101, 81, 99 |
| M67 push | 2 | 0.203 / 1.734 | 33.440 | 44.129 | 46.044 | 1.757 | 1.915 | 2, 80, 81, 94 | 1, 79, 80, 92 |
| M68 push | 1 | 0.089 / 1.735 | 19.550 | 26.757 | 27.448 | 0.545 | 0.691 | 2, 113, 114, 107 | 1, 111, 113, 106 |
| M68 push | 2 | 0.117 / 0.527 | 19.600 | 31.794 | 32.595 | 0.670 | 0.801 | 2, 112, 93, 111 | 1, 110, 92, 109 |

Reader 0 delivers exactly two callbacks in every run (126 coalesced commits),
while the other three listeners independently deliver intermediate results.
Revised first-write to last-answer times are 27.448 and 32.595 ms versus
36.762 and 46.044 ms. Revised release-to-last is 0.545 and 0.670 ms, versus
0.481 and 1.757 ms previously. Writer p99 ranges overlap. The observed
callback count and exact reports establish coalescing and progress through
one blocked callback, with queue-memory behavior beyond this bounded burst
unmeasured.

## Filtered memory and idle worker release

One matched pair of 1,024-post four-reader filtered push processes checks
36 writes and 98 visible deliveries under the separate memory protocol.
One fresh matched idle pair creates 32 push subscriptions over 128 posts with
zero writes. The physical-footprint peak is the greater of external 20 ms
samples and internal checkpoints. Explicit Boehm collection measures active,
final, closed and released collected heap. Retained full reports through final
and closed checkpoints include harness-held answers. Released heap is measured
after the reader scope has exited with the connection still open. Every close
releases exact-history bytes. Thread counts are Darwin task thread counts at
loaded/active/closed/released checkpoints, with the bounded close observation
window allowing asynchronous worker exit. Memory values are MiB and times
are milliseconds.

| Posts | Readers | Engine / mode | Peak physical (MiB) | Loaded heap | Active heap | Final heap | Closed heap | Released heap | Released Δ | Startup (ms) | Close (ms) | Native threads loaded/active/closed/released |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 1024 | 4 | M67 push | 86.50 | 30.07 | 32.98 | 58.36 | 56.06 | 34.90 | 4.83 | 12.938 | 0.084 | — |
| 1024 | 4 | M68 push | 69.11 | 29.34 | 32.35 | 47.00 | 45.99 | 33.38 | 4.05 | 13.097 | 0.091 | — |

| Posts | Readers | Engine / mode | Peak physical (MiB) | Loaded heap | Active heap | Final heap | Closed heap | Released heap | Released Δ | Startup (ms) | Close (ms) | Native threads loaded/active/closed/released |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 128 | 32 | M67 push | 40.84 | 26.76 | 27.04 | — | 27.02 | 26.82 | 0.06 | 3.327 | 1.342 | 14 / 46 / 14 / 14 |
| 128 | 32 | M68 push | 40.72 | 26.09 | 26.38 | — | 26.34 | 26.14 | 0.05 | 3.161 | 0.940 | 14 / 46 / 14 / 14 |

The one observed filtered peak is 86.50 to 69.11 MiB (-20.1%), and the final
collected heap falls from 58.36 to 47.00 MiB. Released-minus-loaded heap falls
from 4.83 to 4.05 MiB. The close-call clock rises slightly from 0.084 to
0.091 ms. In the idle cohort both builds observe 14 loaded threads, 46 active
and 14 closed/released. Peak physical footprint is 40.84 to 40.72 MiB and the
close-call clock is 1.342 to 0.940 ms. These are single paired observations.
Long-run retained heap and larger thread populations remain unmeasured.

## Reproduction

Native builds use jank 0.1-alpha and `-O 3`, with the same DLMDB on the
Apple M4 Pro (14 cores, 24 GiB memory). The recorded M66/M67 baseline
companion binaries are the exact M67 study binaries. Build the new diagnostic
entrypoints and final timing companion from separate frozen source trees.

```sh
scratch=target/jank/m68/reproduce
tools=benchmarks/subscriptions/M68/tools
old=target/jank/m67/sol
mkdir -p "$scratch/m66-source" "$scratch/baseline-source" "$scratch/final-source"
git archive 971d67ed254e877233274c65c9e0c50fcedb8759 src | tar -xf - -C "$scratch/m66-source"
git archive 3c6d2484b5ef1d8e2fd161b9673918476b66408f src | tar -xf - -C "$scratch/baseline-source"
cp -R src "$scratch/final-source/src"
python3 -B "$tools/long_writer.py" "$old/baseline-build/m67-bench" "$old/final-build/m67-bench" "$scratch/long-writer" --rounds 3 --steps 100
python3 -B benchmarks/authorization/M51/tools/seed.py \
  "$scratch/m66-source/src" "$scratch/m66-source/src" "$old/baseline-build" "$scratch/m66-probe-build"
python3 -B benchmarks/authorization/M51/tools/seed.py \
  "$scratch/baseline-source/src" "$scratch/baseline-source/src" "$old/final-build" "$scratch/m67-probe-build"
python3 -B benchmarks/authorization/M51/tools/seed.py \
  "$scratch/baseline-source/src" "$scratch/final-source/src" "$old/final-build" "$scratch/final-build"
sh "$tools/build.sh" "$scratch/m66-source/src" "$scratch/m66-probe-build" m66 m68-writer-probe
sh "$tools/build.sh" "$scratch/baseline-source/src" "$scratch/m67-probe-build" m67 m68-writer-probe
sh "$tools/build.sh" "$scratch/baseline-source/src" "$scratch/m67-probe-build" m67 m68-scope-probe
sh "$tools/build.sh" "$scratch/final-source/src" "$scratch/final-build" m67 m67-bench
sh "$tools/build.sh" "$scratch/final-source/src" "$scratch/final-build" m67 m68-scope-probe
python3 -B "$tools/writer_diagnostic.py" "$scratch/m66-probe-build/m68-writer-probe" "$scratch/m67-probe-build/m68-writer-probe" "$scratch/writer-diagnostic"
python3 -B "$tools/scope_diagnostic.py" "$scratch/m67-probe-build/m68-scope-probe" "$scratch/final-build/m68-scope-probe" "$scratch/scope-diagnostic"
```

For a clean clone without the ignored M67 target cache, build DLMDB using
the normal project setup, skip the seed commands, and compile historical
companions directly from the frozen source archives. Append `--m66-source`
with the M66 source path and `--m67-source` with the M67 source path to the
long-writer command for any reconstructed binary. For the final comparison
append `--rebuilt-baseline-source "$scratch/baseline-source/src"` if the M67
executable differs from the archived digest. The scorer checks the source
manifest for those reconstructions. The recorded experiment used the exact
historical binary digests.

```sh
old="$scratch/rebuilt-old"
sh benchmarks/subscriptions/M67/tools/build.sh "$scratch/m66-source/src" "$old/baseline-build" baseline
sh benchmarks/subscriptions/M67/tools/build.sh "$scratch/baseline-source/src" "$old/final-build" production
```

Run final scores from the root with the previously selected `old` and final
build directories. The scope pilot was unscored and overlapped QA. The final
rounds run in a quiet timing window.

```sh
baseline="$old/final-build/m67-bench"
candidate="$scratch/final-build/m67-bench"
python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/filter" --suite filter --rounds 3
python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/writer" --suite writer --rounds 3
python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/unfiltered" --suite unfiltered --rounds 2 --large-rounds 1
python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/burst" --suite burst --rounds 2
python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/filter-memory" --suite filter-memory --rounds 1
python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/idle" --suite idle --rounds 1
python3 -B "$tools/tables.py" "$scratch"
```

The original [M65 file-backed comparison](../M65/README.md#file-backed-comparison-with-original-datalevin)
records verified ordinary Datalevin disk-query controls. This study uses the
in-memory automatic delivery and writer benchmarks from M67.

## Evidence

- [Build and native object identity](evidence/build.json), [M66 source manifest](evidence/source-m66.sha256), [M67 source manifest](evidence/source-m67.sha256), [M68 source manifest](evidence/source-m68.sha256) and [tool hashes](evidence/tools.sha256).
- [Fresh matched filtered delivery](evidence/filter.json.gz), [actual policy/projection work and view identity probe](evidence/scope-diagnostic.json.gz), and [unscored candidate pilot](evidence/filter-pilot.json.gz).
- [Exact historical long writer comparison](evidence/long-writer.json.gz), [writer GC/allocation and notification-body controls](evidence/writer-diagnostic.json.gz), [fresh final writer control](evidence/writer.json.gz).
- [Matched unfiltered controls](evidence/unfiltered.json.gz), [blocked-listener burst](evidence/burst.json.gz), [filtered active memory](evidence/filter-memory.json.gz), and [idle native threads and release](evidence/idle.json.gz).
- [Raw numeric outputs and memory samples](evidence/raw.tar.gz), 67 members. Every raw member matches the scratch recording. The archive excludes local diagnostic stderr/logs and has been checked for local personal paths.

We verified the source manifests and hashes of reused object files against
the frozen source and native builds. The longer writer comparison used
the original archived binaries. The build record identifies the separate
executables used for diagnostics.
