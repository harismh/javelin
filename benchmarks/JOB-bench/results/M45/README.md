# M45 · Bounded intra-query parallel reduction

The initial frozen M45 measurements below establish scaling and expose a
large-read-set regression. The production follow-up adds a physical read-set
guard and revised native integer decoder. Its source and repeated checks are
recorded separately in the final validation section.

The [corrected production revision](#corrected-production-revision) obtains
the full encoded source count in **1.757 seconds** during the reversed
near-resident default pair. Its raw out-of-core guard selects the previous
adaptive plan, completing the same raw count in **27.670 seconds** versus
27.264 seconds for the matched M44 rerun.

Subsequent broad regression testing led to a further localized fused-row
descriptor repair. The [post-qualification gather addendum](gather-repair.md)
records its separate source manifest and focused encoded query checks. The
measurements on this page identify the earlier exact scored revisions.

The full encoded source count returns exactly 147,250,014 matches from 152
million owners with 32 predicates. In the reversed near-resident pair,
M45 finishes in **1.874 seconds with eight workers**, versus 13.845 seconds
with a one-worker budget on the same native executable and 15.142 seconds
with the preceding M44 engine. These are 7.39× and 8.08× elapsed-time ratios.

## Initial M45 pilot · Same encoded store, same candidate executable

All three arms read the 21.76 GiB immutable M44 revision 15 representation.
The ordinary public `d/q` clock starts after opening the pinned snapshot
and checking the selected plan. A separate trace prime dispatched actual
eight workers, reserving seven additional worker slots and completing 814
tasks. The trace prime took 10.377 seconds and read 6.111 GB of physical
data, before the subsequent fresh-process scored passes.

| Engine and worker budget | Pair | Wall s | Process CPU s | Sampled disk reads | Peak footprint MiB | Peak resident GiB |
|---|---:|---:|---:|---:|---:|---:|
| M44 serial predecessor | 1 | 16.040 | 16.052 | 17.43 MB | 110.2 | 5.15 |
| M45 one worker | 1 | 33.453 | 14.321 | 2,209.02 MB | 82.9 | 5.69 |
| M45 default eight | 1 | 1.894 | 14.097 | 21.95 MB | 83.3 | 5.52 |
| M45 default eight | 2 | 1.874 | 14.096 | 0 B | 82.8 | 5.62 |
| M45 one worker | 2 | 13.845 | 13.845 | 0.26 MB | 83.3 | 5.72 |
| M44 serial predecessor | 2 | 15.142 | 15.104 | 23.38 MB | 110.3 | 5.23 |

Pair order reverses across the three arms. All six answers match the
independent oracle. The first one-worker observation encounters additional
physical I/O, while its process CPU clock remains close to the second
one-worker observation. The reported primary ratios use the second paired
observation with near-resident physical traffic. The default eight-worker
process consumes about 14.1 CPU seconds in 1.87 wall seconds, giving an
observed CPU-to-wall ratio of about 7.52. The two default wall clocks differ
by approximately 1%. All native process memory samples distinguish charged
physical footprint and resident mappings.

The historical [M42 DuckDB auto-compressed](../M42/README.md#duckdb-stored-table-sql-comparison)
14-thread source count took 2.195 seconds with 9.70 GiB of measured
physical reads. The M45 near-resident primary above has materially warmer
conditions. Its separate eight-worker trace prime reads 6.111 GB.

[Primary paired observations](evidence/encoded-source.json) and the
[eight-worker trace](evidence/encoded-source-trace.json) include the
selected method, result, process CPU time and sampled memory.

## Worker sweep on a held-out column set

The `source-dense13` count reads thirteen alternating payload columns from
the same encoded source table and returns exactly 150,070,318. The trace
pass verifies that the actual worker count follows each private budget.
Two subsequent oppositely ordered plain passes per budget encounter very
little physical I/O (at most 0.30 MB in any pass).

| Budget / actual workers | Reserved slots | Tasks | Median wall s | Median CPU s | Wall speedup over one |
|---:|---:|---:|---:|---:|---:|
| 1 / 1 | 0 | 814 | 5.550 | 5.564 | 1.00× |
| 2 / 2 | 1 | 814 | 2.883 | 5.578 | 1.93× |
| 4 / 4 | 3 | 814 | 1.488 | 5.673 | 3.73× |
| 8 / 8 | 7 | 814 | 0.767 | 5.690 | 7.24× |

The constant task count and nearby CPU clocks provide a check that each
budget executes essentially the same native work. The initial one-worker
trace reads 2.503 GB and takes 25.749 seconds. It is excluded from the
plain-pass medians. See [worker traces](evidence/medium-trace.json) and
[plain sweep](evidence/medium-sweep.json).

## Encoded prefix count and minimum reductions

Two reversed triples compare the earlier serial M44 production engine, M45
with a one-worker budget, and the M45 default on the encoded store.

| Shape | Checked answer | M44 wall s | M45 one wall s | M45 eight wall s |
|---|---:|---:|---:|---:|
| Target prefix, 32 predicates plus rank | 18,406,378 | 2.003 | 1.892 | 0.266 |
| Fused filtered descending minimum | −152,000,000 | 0.842 | 0.835 | 0.833 |
| Fused filtered ascending minimum | 128 | 0.0520 | 0.0536 | 0.0536 |
| Dense five-predicate minimum | 1 | 4.047 | 0.161 | 0.0220 |

In the target prefix trace, eight workers process 130 tasks and reject
207 filter-empty intervals. The dense five-predicate minimum obtains the
correct answer with actual eight workers, 35 tasks and 89 intervals
skipped using the minimum-output bound. The M44 previous plan uses a
windowed semijoin minimum. M44 has somewhat higher physical reads on
this shape, but the CPU clocks show that M45 also performs substantially
less native work (3.073 CPU seconds for M44, 0.156 for M45 one worker,
0.159 for M45 eight). The separate one-worker and eight-worker medians
give a 7.30× elapsed ratio for that minimum.

The two-column fused minima retain their existing typed fused
route. The ascending minimum diagnostic reports 36 minimum-output-bound
intervals on this serial route. M45 leaves these already specialized
plans available and the worker setting has little effect on their clocks.
See [encoded measurements](evidence/encoded-local.json) and
[traces](evidence/encoded-local-trace.json), with complete native kernel
representations preserved in [compressed measurements](evidence/encoded-local-full.json.gz)
and [compressed traces](evidence/encoded-local-trace-full.json.gz).

## Same resident-prefix controls on the raw layout

The original 85.10 GiB M42 synthetic file remains valid for M45. The same
target-prefix and fused-minimum forms were replayed on that unchanged raw
store. The first predecessor pass on each form re-reads substantial data,
even after a separate default trace. The cleanest comparison uses the
reversed second triple, each with below 1.2 MB of sampled disk reads.

| Shape and arm, second pair | Wall s | CPU s | Disk MB |
|---|---:|---:|---:|
| Target prefix · M44 predecessor | 0.8376 | 0.8367 | 0.213 |
| Target prefix · M45 one | 1.1065 | 1.1051 | 0 |
| Target prefix · M45 default | 0.1975 | 1.3683 | 0 |
| Fused descending minimum · M44 predecessor | 0.2591 | 0.2570 | 1.163 |
| Fused descending minimum · M45 one | 0.2502 | 0.2462 | 0.492 |
| Fused descending minimum · M45 default | 0.2438 | 0.2425 | 0 |

The matching raw target prefix is 4.24× faster at the default worker
budget relative to its M44 predecessor. The new worker-one row-major kernel
consumes additional CPU versus the prior raw kernel (approximately 32% in
the second pair). Both minima retain the typed fused minimum plan, with
the raw output passing all checks in all three engines. The initial raw
prefix trace uses eight workers, 130 tasks and 207 filter-empty intervals;
it reads 5.021 GB. See [paired observations](evidence/raw-local.json) and
[raw traces](evidence/raw-local-trace.json), including the full raw plan
representations in [observations gzip](evidence/raw-local-full.json.gz)
and [trace gzip](evidence/raw-local-trace-full.json.gz).

## Full-width out-of-core raw scan

The 32-predicate source count requires approximately 38.9 GB of raw
physical traffic. On the frozen M45 scanner without the follow-up policy,
the private one-worker control is strongly limited by I/O. M44 takes
26.820 seconds with 8.237 CPU seconds and 38.723 GB of sampled reads. M45
one takes 348.451 seconds with 29.820 CPU seconds and 38.960 GB of sampled
reads. The M45 default eight takes 49.690 wall seconds, 32.508 CPU seconds
and 38.938 GB of reads, **1.85× slower than M44** and 7.01× faster than
its own worker-one route. All three arms return exactly 147,250,014.
The 13.0× elapsed regression at worker-one
occurs despite reading approximately the same physical bytes; the original
bounded M45 scanner advises only its leading predicate column. The
near-resident raw prefix results above show the distinct effect of the
worker budget when the input is already in the system cache. The
[raw full-width observations](evidence/raw-source.json) preserve the three
original measurements, each from a newly opened process on the same raw
file.

## Serial and packed-join query controls

The following shapes retain their earlier M44 plans on the same encoded
store. A single predecessor/default comparison per shape encounters
different physical cache conditions, so process CPU seconds help compare
the native work. Each answer matches the same independent oracle.

| Shape | Selected route | M44 / M45 wall s | M44 / M45 CPU s | M44 / M45 disk MB |
|---|---|---:|---:|---:|
| Numeric selective | Windowed weighted tree | 0.119 / 0.057 | 0.062 / 0.072 | 23.27 / 0.90 |
| Shuffled selective reference | Packed reference join | 0.901 / 0.463 | 0.529 / 0.479 | 614.78 / 0.13 |
| Sparse equality, seven columns | Windowed weighted tree | 2.447 / 0.632 | 0.815 / 0.588 | 582.42 / 7.55 |
| Mixed string/integer, nine columns | Windowed weighted tree | 4.433 / 4.167 | 4.041 / 4.092 | 192.32 / 28.85 |
| 64-predicate wide prefix join | Packed reference join | 5.312 / 4.358 | 4.402 / 4.355 | 982.24 / 0.28 |

The measured [`encoded-controls.json`](evidence/encoded-controls.json)
records the exact answers, plans and memory for these matched forms. The
wall improvements in this single-pass control coincide with lower sampled
physical I/O in the second arm. Their CPU clocks and access routes indicate
serial execution with cache-order effects.

## Relational benchmark regression controls

M45 reads the same compressed JOB store admitted by M44 and the unchanged
STATS-CEB store. Each workload receives a prime per engine, followed by
two oppositely ordered measured passes. All 113 JOB and 146 STATS-CEB
answers match their archived references in every pass.

| Workload | M44 median wall s | M45 median wall s | Change |
|---|---:|---:|---:|
| JOB, M44-encoded | 4.344226 | 4.372525 | +0.65% |
| STATS-CEB, legacy raw | 0.509847 | 0.502747 | −1.39% |

The four scored JOB passes each read at most 0.30 MB from disk. Peak
footprint is approximately 226–232 MiB, with about 2.04–2.07 GiB resident.
These multi-alias workloads show little effect from the new single-alias
worker policy, and the compressed-store JOB slowdown from M44 remains.
Relative to M44 on that same encoded file, the largest per-query increase
is JOB 19c at 3.06 ms absolute (81.82 to 84.88 ms). The largest STATS-CEB
increase is query 99 at 1.15 ms (2.95 to 4.10 ms). Of the 113 JOB and 146
STATS-CEB query medians, 71 and 58 respectively increase.
See [per-pass measurements](evidence/relational.json) and
[per-query clocks](evidence/relational-per-query.csv).

## Parallel read lifetime during a real publication

The [overlap driver](tools/parallel_overlap45.jank) opens a writable clone
of the full M44 encoded store and holds revision 15 while executing the
32-predicate source count with the production worker budget. A concurrent
writer changes entity 6's source payload from 5 to 0. The writer starts
15.012 ms after the measured read begins and commits in 100.343 ms, wholly
inside the 7.916-second parallel read. The trace records actual eight
workers, 814 tasks and seven reserved slots. This is a checked real overlap,
including cold physical traffic of approximately 6.134 GB across the
driver's complete process.

The initial pinned count remains 147,250,014 and its point remains 5.
Revision 16 returns 147,250,013 and point 0. The original benchmark file's
SHA-256 remains identical before and after the clone trial. See
[publication evidence](evidence/overlap.json) and
[raw memory samples](evidence/overlap-memory.csv.gz).

## Frozen source and measurement

The [M44 predecessor](../M44/m44-source.sha256) and [M45
source](m45-source.sha256) use the corrected typed-minimum path from the M44
planner repair. The [M45 production patch](source.patch) transforms the
exact M44 scored source into this M45 source. The new scanner is selected
only for supported bounded single-alias numeric reductions. The private
worker budget is bound explicitly for the one-worker and worker-sweep
controls. The default leaves the production worker policy active. The
[build record](build.json) records the identical native Jank AOT toolchain,
source snapshots and measured executables. The
[cache refresh proof](evidence/cache-refresh.json) records the earlier
query-only correction and actual native object reuse. Every query arm
executes the same checked form on the same immutable physical file.

All scored processes run serially with the broad QA shards paused at test
boundaries. The 100 ms Darwin sampler records process footprint, resident
bytes and cumulative physical disk traffic. Process CPU nanoseconds use
`CLOCK_PROCESS_CPUTIME_ID` over the query interval, including all native
worker threads. Execution traces are separate diagnostic processes from
the plain measured calls.

## Corrected production revision

The follow-up addresses the full-width raw pilot result with a conservative
parallel read-set guard. Its normal budget is half of physical host memory
(12 GiB on this machine). The metadata-only bound includes potential value
and bitmap input and page-alignment overhead. If the inexpensive upper
bound exceeds the budget, the planner walks actual intersecting physical
pieces and excludes intervals ruled out by existing integer statistics.
Large remaining sets retain the previous adaptive serial route. This
preserves parallel eligibility for compressed or pruned resident-sized
work even when the mapped store itself is much larger than the budget.

The same revision promotes M44's second bounded-load decoder candidate.
Its independent [resident decoder comparison](../M44/README.md#private-decoder-diagnostic)
and protected-tail oracle are preserved in the M44 evidence. The writer and
on-disk integer format remain identical to the scored M44 admission.

The [final patch](final-source.patch) transforms the exact initial M45 pilot
source into the [final production source](m45-final-source.sha256). It
changes `parallel_scan.jank` and `integer_codec.jank`; the patch has been
independently applied to the frozen predecessor and its entire source
manifest verified.

The [final build record](final-build.json) records all measured executable
hashes and the same AOT toolchain. Its [native cache-refresh proof](evidence/final-cache-refresh.json)
shows that all 65 invalidated objects recompiled and all 45 retained
objects are byte-identical. The isolated build uses the complete frozen
corrected source. The [primary raw observations archive](evidence/primary-observations.tar.gz)
contains original native output, sampled memory series and query metadata
for the initial and final primary, raw and worker-sweep checks.

### Out-of-core raw follow-up

The new default planner selects `:windowed-weighted-tree` with 4,194,304
rows per window for the full 32-predicate raw source count. Both arms
execute the exact original 147,250,014-answer query on the immutable 85.10
GiB raw file.

| Engine | Wall s | CPU s | Sampled reads GB | Peak footprint MiB | Peak resident GiB |
|---|---:|---:|---:|---:|---:|
| M44 predecessor, rerun | 27.264 | 8.298 | 38.891 | 122.1 | 8.78 |
| Final M45 default | 27.670 | 8.615 | 38.894 | 122.0 | 6.96 |

The two arms read nearly identical physical bytes, and the corrected
default wall clock is 1.49% above the M44 rerun. This recovers the prior
adaptive scan performance from the pilot's 49.690-second default and
348.451-second worker-one result. The [follow-up observations](evidence/final-raw-source.json)
preserve the selected route and exact result. The [store integrity check](evidence/final-source-integrity.json)
verifies the full original raw file SHA-256 after the final M45 runs and
records the matching encoded file hash from the final overlap trial.

### Raw resident prefix follow-up

The raw 32-column target prefix remains eligible for parallel execution
after the guard accounts for the rank predicate. The trace reads 5.024 GB,
dispatches eight workers and 130 tasks, and excludes 207 empty intervals.
Subsequent reversed four-arm passes reproduce the exact 18,406,378 count.
The second pass has at most 0.23 MB physical I/O per arm.

| Arm, second pass | Wall s | Process CPU s |
|---|---:|---:|
| M44 predecessor | 0.87765 | 0.87699 |
| Initial M45 default | 0.20006 | 1.38540 |
| Final M45 one | 1.18997 | 1.18791 |
| Final M45 default | 0.19742 | 1.34331 |

The corrected production worker policy delivers the same resident-prefix
behavior, 4.45× faster than M44 in this pair. See [paired observations](evidence/final-raw-prefix.json)
and [trace](evidence/final-raw-prefix-trace.json).

### Encoded full source follow-up

The same final planner retains the parallel route across the 32-predicate
encoded source. The trace reads 6.099 GB, takes 9.307 seconds and observes
all eight workers with 814 tasks and seven reserved slots. Independent
plain passes compare both one-worker and default budgets on the initial
and final M45 binaries.

| Engine and budget | Pair | Wall s | CPU s | Sampled reads MB | Peak footprint MiB |
|---|---:|---:|---:|---:|---:|
| Initial M45 one | 1 | 65.230 | 16.145 | 6,020.805 | 88.2 |
| Final M45 one | 1 | 70.923 | 15.236 | 6,022.083 | 91.6 |
| Initial M45 default | 1 | 4.182 | 15.164 | 1,658.384 | 83.4 |
| Final M45 default | 1 | 1.783 | 13.224 | 5.734 | 91.7 |
| Final M45 default | 2 | 1.757 | 13.196 | 0.197 | 91.6 |
| Initial M45 default | 2 | 1.852 | 14.000 | 0.229 | 89.2 |
| Final M45 one | 2 | 14.330 | 12.980 | 160.072 | 91.6 |
| Initial M45 one | 2 | 13.776 | 13.727 | 14.930 | 88.9 |

The two default passes in the reversed second pair read almost no disk
data. The corrected default improves the wall clock by 5.15% and CPU clock
by 5.75% against the initial default. The revised decoder also reduces the
second one-worker CPU clock by 5.45%, with different physical read
traffic. The final default consumes 13.196 CPU seconds in 1.757 wall
seconds, giving a CPU-to-wall ratio of 7.51. Every native count is exactly
147,250,014. See [full paired observations](evidence/final-encoded-primary.json)
and [final trace](evidence/final-encoded-primary-trace.json).

### Repeated encoded controls

The final revision and initial M45 default execute two reversed passes
on additional shapes. The native answer and selected plan are checked
throughout.

| Shape | Initial / final median wall s | Initial / final median CPU s | Selected route |
|---|---:|---:|---|
| Dense 13 predicates | 0.809 / 0.687 | 5.717 / 5.058 | Parallel column scan |
| Target prefix | 0.268 / 0.256 | 1.941 / 1.818 | Parallel column scan |
| Dense five-predicate minimum | 0.0238 / 0.0188 | 0.1713 / 0.1325 | Parallel column scan |
| Fused descending minimum | 2.2856 / 0.6319 | 0.9372 / 0.6310 | Semijoin minimum |
| Fused ascending minimum | 0.0508 / 0.0376 | 0.0508 / 0.0375 | Semijoin minimum |
| Numeric selective | 0.1018 / 0.0476 | 0.0669 / 0.0566 | Windowed weighted tree |
| Sparse equality | 0.9989 / 0.5447 | 0.6719 / 0.5411 | Windowed weighted tree |
| Mixed nine columns | 4.266 / 3.609 | 4.072 / 3.576 | Windowed weighted tree |
| Wide prefix join | 4.715 / 4.023 | 4.450 / 3.958 | Packed reference join |

Physical traffic differs among some passes. For the fused descending
minimum, the reversed second pair has at most 0.28 MB sampled reads and
changes from 0.819 to 0.629 seconds. The final dense minimum trace still
uses eight workers, 35 tasks and 89 minimum-output-bound skips; the fused
ascending serial trace retains 36 skips. The dense13 and prefix traces
still observe eight workers. See [paired observations](evidence/final-encoded-controls.json)
and [trace results](evidence/final-encoded-controls-trace.json), with full
kernel forms in [observations gzip](evidence/final-encoded-controls-full.json.gz)
and [trace gzip](evidence/final-encoded-controls-trace-full.json.gz).

### Final relational regression check

The same JOB encoded store and legacy STATS-CEB store are rechecked with
one prime per engine and two reversed timed passes. Every query answer
again matches its archived reference.

| Workload | Initial M45 median s | Final M45 median s | Change |
|---|---:|---:|---:|
| JOB encoded, 113 queries | 4.377734 | 4.262048 | −2.64% |
| STATS-CEB legacy raw, 146 queries | 0.508366 | 0.505749 | −0.51% |

All four timed JOB passes read less than 0.28 MB from disk. Query 1b
changes from 10.51 to 9.20 ms, and 22c from 44.30 to 42.44 ms. The broader
warm compression cost persists against the independently measured M43
newly admitted raw JOB store (3.854 seconds versus the final 4.262 seconds
on encoded JOB, approximately +10.6% across the separate measurement
windows). See [final suite measurements](evidence/final-relational.json)
and [per-query clocks](evidence/final-relational-per-query.csv).

### Held-out encoded integer controls

Both M45 revisions read the exact same 8-million-owner encoded fixture
from M44, with independent raw-input oracle answers. Each shape runs two
reversed passes after priming. The file SHA-256 is
`431d44cbeeea9075ee36d2217d9042979be20b5fa6c0acff4094b2503c08fa99`
both before and after these checks. Sampled reads are zero for the scored
passes apart from up to 0.082 MB on the mixed-five form.

| Shape | Initial M45 median ms | Final M45 median ms | Change |
|---|---:|---:|---:|
| Constant frame | 2.263 | 2.573 | +13.72% |
| Narrow signed frame | 4.845 | 4.312 | −11.00% |
| Large signed offset frame | 4.877 | 3.902 | −19.99% |
| Dictionary | 6.414 | 5.267 | −17.88% |
| Ascending frame | 26.658 | 21.553 | −19.15% |
| High-entropy raw | 7.426 | 7.519 | +1.26% |
| True sparse frame | 6.281 | 6.106 | −2.79% |
| Local drift frame | 4.246 | 3.297 | −22.34% |
| Dictionary minimum | 2.592 | 2.128 | −17.90% |
| Mixed five columns | 15.712 | 15.729 | +0.11% |

The constant query changes by 0.31 ms absolute, despite the isolated
decoder-loop constant shortcut recovering its original per-value cost.
These clocks include the complete query path and its planning. On each
engine, all 534 point entities and every aggregate answer match the same
raw-input oracle. The median point clock is 21 microseconds on both.
See [final held-out measurements](evidence/final-heldout.json).

### Final native read/publication overlap

The final executable repeats the real overlap test on a fresh clone of the
same 21.76 GiB encoded file. Actual eight workers process 814 tasks, while
the writer begins 15.021 ms after read start and publishes revision 16 in
106.912 ms within the 8.654-second read. The old snapshot returns count
147,250,014 and point 5, and the new view returns 147,250,013 and point 0.
The immutable source hash remains identical before and after the test.
See [final overlap evidence](evidence/final-overlap.json) and
[sampled memory](evidence/final-overlap-memory.csv.gz).

### Final four-budget worker sweep

The corrected engine repeats the 13-alternating-column count with exact
answer 150,070,318. Four separately labeled trace primes run in order
8/1/2/4, then two oppositely ordered unmetered score passes run 1/2/4/8
and 8/4/2/1. Each trace confirms the actual requested worker count and
the same 814 tasks. The initial eight-worker prime encounters 2.506 GB
of disk reads and takes 4.552 seconds; the remaining primes read at most
294,912 bytes each and all primes are excluded from the scored medians.

| Budget / actual | Median wall s | Median CPU s | Wall ratio over one | Score 0 / 1 disk bytes |
|---:|---:|---:|---:|---:|
| 1 / 1 | 4.9483 | 4.9626 | 1.00× | 0 / 262,144 |
| 2 / 2 | 2.5728 | 4.9565 | 1.92× | 278,528 / 0 |
| 4 / 4 | 1.3305 | 5.0305 | 3.72× | 0 / 0 |
| 8 / 8 | 0.6850 | 5.0612 | 7.22× | 0 / 278,528 |

The final native worker sweep preserves scaling with lower median CPU
clocks at every budget than the initial medium sweep. The
[trace primes](evidence/final-medium-trace.json) and
[unmetered scored passes](evidence/final-medium-sweep.json) preserve
their separate labels and sampled memory, disk traffic and query clocks.

## Reproduction

Recreate the exact source and fixture files described by [M43](../M43/README.md)
and [M44](../M44/README.md). Apply the M45 source patch to the frozen
M44 source and verify the new manifest. The build helper accepts a fresh
native object directory for each engine. `m44build` and `m45build` below
name the separate native builds, `encoded` and `raw` the two full synthetic
stores, and `scratch` a new output location.

```sh
bench=benchmarks/JOB-bench/results
m43="$bench/M43"
m45="$bench/M45"
(cd "$m45source" && git apply "$repo/$m45/source.patch")
(cd "$m45source" && shasum -a 256 -c "$repo/$m45/m45-source.sha256")
sh "$m43/tools/build.sh" "$m44source/src" "$m44build" parallel45 job-bench stats-bench
sh "$m43/tools/build.sh" "$m45source/src" "$m45build" parallel45 parallel-overlap45 job-bench stats-bench sustained46 common46

python3 -B "$m45/tools/parallel45.py" "$scratch/source-trace" --database "$encoded" \
  --arm default "$m45build" default --mode trace --shapes payload-source-broad
python3 -B "$m45/tools/parallel45.py" "$scratch/source" --database "$encoded" \
  --arm m44 "$m44build" predecessor --arm one "$m45build" 1 \
  --arm default "$m45build" default --rounds 2 --shapes payload-source-broad
python3 -B "$m45/tools/parallel45.py" "$scratch/sweep-trace" --database "$encoded" \
  --arm one "$m45build" 1 --arm two "$m45build" 2 \
  --arm four "$m45build" 4 --arm eight "$m45build" 8 \
  --mode trace --shapes source-dense13
python3 -B "$m45/tools/parallel45.py" "$scratch/sweep" --database "$encoded" \
  --arm one "$m45build" 1 --arm two "$m45build" 2 \
  --arm four "$m45build" 4 --arm eight "$m45build" 8 \
  --rounds 2 --shapes source-dense13
python3 -B "$m45/tools/parallel45.py" "$scratch/local" --database "$encoded" \
  --arm m44 "$m44build" predecessor --arm one "$m45build" 1 \
  --arm default "$m45build" default --rounds 2 \
  --shapes target-prefix32 source-fused-min source-fused-min-pruned source-dense-min5
python3 -B "$m43/tools/regression43.py" "$scratch/relational" \
  --archive target/jank/job-rev-21 --job "$encodedjob" --stats target/jank/stats-ceb \
  --build m44 "$m44build" --build m45 "$m45build"
python3 -B "$m45/tools/parallel45.py" "$scratch/raw-local" --database "$raw" \
  --arm m44 "$m44build" predecessor --arm one "$m45build" 1 \
  --arm default "$m45build" default --rounds 2 --shapes target-prefix32 source-fused-min
python3 -B "$m45/tools/parallel45.py" "$scratch/raw-source" --database "$raw" \
  --arm m44 "$m44build" predecessor --arm one "$m45build" 1 \
  --arm default "$m45build" default --shapes payload-source-broad
python3 -B "$m45/tools/overlap45.py" "$scratch/overlap" \
  --database "$encoded" --clone "$scratch/overlap-clone" --build "$m45build"
```

For the corrected production revision, apply `final-source.patch` on a
separate copy of the initial M45 source and validate
`m45-final-source.sha256`. Use a fresh build directory as above with
`parallel45 parallel-overlap45 job-bench stats-bench sustained46 common46
compression44 adaptive43`. This final source changes two production files.
The initial pilot executable and its measurements remain preserved as an
independent comparison.

```sh
mkdir "$scratch/m45-final-src"
cp -R "$m45source/src" "$scratch/m45-final-src/src"
(cd "$scratch/m45-final-src" && git apply "$repo/$m45/final-source.patch")
(cd "$scratch/m45-final-src" && shasum -a 256 -c "$repo/$m45/m45-final-source.sha256")
final="$scratch/m45-final-build"
sh "$m43/tools/build.sh" "$scratch/m45-final-src/src" "$final" \
  parallel45 parallel-overlap45 job-bench stats-bench sustained46 common46 compression44 adaptive43
sh "$m43/tools/build.sh" "$m45source/src" "$m45build" compression44 adaptive43

python3 -B "$m45/tools/parallel45.py" "$scratch/final-raw-source" --database "$raw" \
  --arm m44 "$m44build" predecessor --arm final "$final" default --shapes payload-source-broad
python3 -B "$m45/tools/parallel45.py" "$scratch/final-raw-prefix-trace" --database "$raw" \
  --arm final "$final" default --mode trace --shapes target-prefix32
python3 -B "$m45/tools/parallel45.py" "$scratch/final-raw-prefix" --database "$raw" \
  --arm m44 "$m44build" predecessor --arm frozen "$m45build" default \
  --arm one "$final" 1 --arm final "$final" default --rounds 2 --shapes target-prefix32
python3 -B "$m45/tools/parallel45.py" "$scratch/final-encoded-primary-trace" --database "$encoded" \
  --arm final "$final" default --mode trace --shapes payload-source-broad
python3 -B "$m45/tools/parallel45.py" "$scratch/final-encoded-primary" --database "$encoded" \
  --arm frozen-one "$m45build" 1 --arm final-one "$final" 1 \
  --arm frozen "$m45build" default --arm final "$final" default --rounds 2 --shapes payload-source-broad
python3 -B "$m45/tools/parallel45.py" "$scratch/final-encoded-controls-trace" --database "$encoded" \
  --arm final "$final" default --mode trace \
  --shapes source-dense13 target-prefix32 source-dense-min5 source-fused-min-pruned
python3 -B "$m45/tools/parallel45.py" "$scratch/final-encoded-controls" --database "$encoded" \
  --arm frozen "$m45build" default --arm final "$final" default --rounds 2 \
  --shapes source-dense13 target-prefix32 source-dense-min5 source-fused-min source-fused-min-pruned \
           numeric-selective source-sparse7 source-mixed9 wide-prefix-join
python3 -B "$m43/tools/regression43.py" "$scratch/final-relational" \
  --archive target/jank/job-rev-21 --job "$encodedjob" --stats target/jank/stats-ceb \
  --build frozen "$m45build" --build final "$final"
python3 -B "$bench/M44/tools/compression44.py" "$scratch/final-heldout" \
  --input "$heldout_input" --n 8000000 --fixture heldout --skip-admission \
  --arm frozen "$m45build" "$heldout_encoded" --arm final "$final" "$heldout_encoded"
python3 -B "$m45/tools/overlap45.py" "$scratch/final-overlap" \
  --database "$encoded" --clone "$scratch/final-overlap-clone" --build "$final"
python3 -B "$m45/tools/parallel45.py" "$scratch/final-medium-trace" --database "$encoded" \
  --arm eight "$final" 8 --arm one "$final" 1 --arm two "$final" 2 --arm four "$final" 4 \
  --shapes source-dense13 --mode trace --label prime
python3 -B "$m45/tools/parallel45.py" "$scratch/final-medium-sweep" --database "$encoded" \
  --arm one "$final" 1 --arm two "$final" 2 --arm four "$final" 4 --arm eight "$final" 8 \
  --shapes source-dense13 --rounds 2
```
