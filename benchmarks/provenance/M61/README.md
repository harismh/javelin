# M61 · Memory use when comparing packed proofs

A customer changed regions, moving eight of 4,096 invoices between
groups. Comparing two independently prepared snapshots without an
index took **478 ms** on M61, down from 930 ms on M60. Both processes
started the comparison at 128 MiB with reference answers deferred.
At comparison return M61 used **146 MiB** and M60 used **232 MiB**.
The timing and memory figures come from separate runs.

An existing indexed reader still handled the same edit in 1.43 ms,
up from 1.26 ms. Its footprint barely changed during the update.
Preparing the reader and verifying its answer accounted for much
of the memory observed in [M60](../M60/README.md).

[ADR-0074](../../../doc/adr/0074-packed-proof-memory.md) explains
how the reader limits the number of decoded proofs it keeps alive.
See the [timings](#primary-comparison-clocks), [memory measurements](#memory-by-stage)
and [heap while holding the result](#held-heap-and-validation-effects).

## How we measured memory

The [phase driver](tools/m61_bench.jank) reuses the checked M59 invoice
fixture and M60 independent reader oracle. It measures its own physical
footprint and resident bytes through Darwin `proc_pid_rusage`, using
the current process's `rusage_info_v2`, and records a monotonic clock
at each stage. It reads Boehm's synchronized `GC_get_prof_stats`
for heap capacity, free and unmapped bytes, cumulative allocation
and collection count. The reported in-use estimate is heap capacity
less free bytes. This quantity estimates live heap after a full
collection. Before collection it includes allocations awaiting
reclamation. It is separate from physical footprint. The external
Darwin sampler independently records process peaks at roughly 20 ms
intervals, with no inference of intermediate stages from sampled
plateaus.

Checkpoints include the process before fixture creation, model
construction, database load, endpoint publication, pre-work,
retained old state creation, optional reader creation, target
preparation or refresh, comparison return **before validation**,
oracle materialization when deferred, verification, retained outcome,
and the return of the measured outcome's scope. The last stage
performs an additional diagnostic collection with the original
database values and fixture model still pinned. This observes whether
the allocator returns physical pages after the result is released.

The initial diagnostic matrix holds 4,096 packed invoice roots,
with an eight-root customer-region edit. It rotates three process
configurations (M59 default, M60 default, M60 indexed) over three
fresh rounds, for both independent retained endpoint pairs and
covered advances. It uses three separate protocols.

- **Matched GC, early model** reproduces M60's pre-work,
  post-setup, and post-validation forced collections and 200 ms pauses.
  Direct samples are taken before and after those collections.
- **Natural, early model** keeps the same independent oracle trees
  and expected reader indexes in memory but applies no explicit
  collection through the retained outcome checkpoint.
- **Natural, late model** pins both DB values and fixture models
  before comparison, deferring independent proof trees and expected
  reader indexes until after the immediate comparison sample.
  The same full oracle verification follows.

The release collection is a later diagnostic in all three protocols,
after the retained checkpoint. The timing suite uses the shared
driver with phase instrumentation, explicit collections and pauses
disabled. It retains the early oracle during matching timing
trials, as in M60. All reference construction, validation and
publication are outside the timed work. Phase diagnostics are
reported separately from those timing results. The initial M59/M60
diagnostics ran during candidate development and are used for
physical and allocation diagnosis. The final series follows source
freeze and host clearance.

## Original M59/M60 diagnostic controls

All 54 initial processes verified the exact output and reader
indexes, including old snapshots. The following medians (MiB)
come from direct process samples. For matched-GC, pre-work, setup
and plateau use the post-collection checkpoint. Other protocols use
unforced samples. Comparison is always immediately after the eager
result returns and before any validation. The allocation volume
column is the median delta of cumulative GC allocated bytes during
the comparison itself (after refresh if applicable). Physical deltas
and absolute medians are independently aggregated across three fresh
processes.

| Arm | Protocol / oracle | Engine / reader | Pre-work | Setup | Compare | Validation | Plateau | Compare allocated MiB | Compare physical Δ MiB |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| advance | matched-gc, early | m59, baseline | 145.5 | 177.7 | 215.4 | 226.4 | 226.4 | 936.0 | 37.7 |
| advance | matched-gc, early | m60, default | 145.2 | 162.8 | 207.8 | 214.3 | 214.3 | 936.0 | 45.1 |
| advance | matched-gc, early | m60, indexed | 127.2 | 162.3 | 162.3 | 210.6 | 210.6 | 2.1 | 0.0 |
| advance | natural, early | m59, baseline | 145.5 | 180.3 | 215.4 | 226.5 | 226.5 | 936.0 | 34.8 |
| advance | natural, early | m60, default | 127.2 | 145.0 | 197.1 | 196.9 | 196.9 | 936.0 | 52.2 |
| advance | natural, early | m60, indexed | 145.1 | 180.6 | 180.6 | 228.8 | 228.8 | 2.1 | 0.0 |
| advance | natural, late | m59, baseline | 75.2 | 110.6 | 145.5 | 188.3 | 188.3 | 936.0 | 52.1 |
| advance | natural, late | m60, default | 92.8 | 110.8 | 163.0 | 206.9 | 206.9 | 936.0 | 52.2 |
| advance | natural, late | m60, indexed | 75.0 | 110.1 | 110.1 | 203.8 | 203.8 | 2.1 | 0.0 |
| retained | matched-gc, early | m59, baseline | 127.1 | 162.1 | 214.3 | 213.8 | 213.8 | 1791.0 | 52.2 |
| retained | matched-gc, early | m60, default | 145.2 | 180.3 | 284.5 | 284.5 | 284.5 | 1791.9 | 104.2 |
| retained | matched-gc, early | m60, indexed | 145.4 | 215.3 | 302.1 | 365.0 | 365.0 | 2322.7 | 86.9 |
| retained | natural, early | m59, baseline | 145.4 | 180.5 | 232.7 | 232.4 | 232.4 | 1791.0 | 52.2 |
| retained | natural, early | m60, default | 145.4 | 180.6 | 284.8 | 284.9 | 284.9 | 1791.9 | 104.3 |
| retained | natural, early | m60, indexed | 145.3 | 215.1 | 302.2 | 365.2 | 365.2 | 2322.7 | 86.8 |
| retained | natural, late | m59, baseline | 92.5 | 128.2 | 180.3 | 221.0 | 221.0 | 1791.0 | 69.5 |
| retained | natural, late | m60, default | 75.3 | 113.2 | 215.0 | 232.0 | 232.0 | 1791.9 | 101.8 |
| retained | natural, late | m60, indexed | 75.0 | 127.5 | 231.6 | 295.4 | 295.4 | 2322.7 | 104.1 |

The initial independent packed pair reproduces the comparison-time
physical increase across protocols. In the natural-early case the
M59 and M60 default setup medians are nearly identical
(180.5/180.6 MiB), but their immediate comparison medians are
232.7/284.8 MiB. The comparison allocation volumes in both are
about 1,791 MiB. Under natural-late the pre-work allocated
model is smaller and the final plateau difference narrows.
The matched-GC retained comparison accumulates a median physical
increase of 52.2 MiB on M59 and 104.2 MiB on M60, with 17 GC
collections during both comparison intervals. The amount of
allocated GC memory is nearly identical, with different heap
growth and collection history. The default packed comparison's physical
increase occurs during its work even when the reference is deferred.

In the independent retained-pair matched-GC case, the baseline and
default post-comparison heap estimates are 129.5/136.0 MiB, and
post-release GC estimates are 76.9/89.3 MiB, while physical
footprint remains 213.8/284.5 MiB. Those heap figures include
different pre-work heaps. These data support comparison-time
allocator high-water and collection history as a contributor to
the measured regression. They provide no direct evidence of a
large new retained live structure in M60. Every diagnostic
process reports identical physical footprint at the retained
plateau and after the explicit release collection.

The indexed covered advance comparison allocates a median
2.1 MiB and has zero median physical growth in all three
protocols. Its later validation raises physical footprint by
48.2 MiB matched-GC early, 48.3 MiB natural early, and 93.4 MiB
natural late. The earlier M60 post-work plateau therefore included
a substantial amount of reference/validation allocation, even
when the explanation itself had almost no incremental physical
cost. Phase-local pre-validation samples distinguish these effects.

Natural late-oracle samples distinguish allocation of the oracle
from the rest of validation. The M60 indexed advance physical
median is 110.1 MiB at comparison return, 162.4 MiB after the
oracle trees and synthetic reader indexes are constructed, and
203.8 MiB after the remaining verification. The corresponding
M59/M60 default advances return at 145.5/163.0 MiB. Their
post-oracle medians are 163.0/163.0 MiB and their post-validation
medians are 188.3/206.9 MiB. The late model sometimes fits in
allocator capacity already obtained by the comparison. These
phases explain why the former whole-process plateau is sensitive
to the independent oracle and its allocation order.

## How much work each comparison does

The final implementation bounds canonical and fact caches to a root and
reuses decoded expression graphs for contributor collection when roots
differ. A shared packed root needs one validated fact-only read for both
endpoints. The scanner validates the encoded dictionary and topological
records, decompressing payload bytes as necessary, without constructing
an expression graph. The optional reader uses compact per-root fact
vectors and global contributor counts. Its full fallback uses endpoint
reader fact counts in the comparator, and its clock includes constructing
the next reader. Exact reader indexes and proof multiplicities are checked
against the independent M59 model.

### Rejected first draft and targeted follow-up

A first candidate reduced allocation but increased the in-use heap while
holding both endpoints and the explanation. On 4,096 packed roots in
matched-GC early-oracle controls, post-validation-GC minus setup-GC
in-use heap changed by 29.46–38.05 MiB for sparse advance and 52.11–54.66
MiB for independent pairs. The increase disappeared after the outcome
scope returned. The indexed sparse route had no analogous increase.
The first version built two persistent sets of contributing facts
and returned their differences. The replacement marks each fact
in a temporary map according to which snapshots use it. It then
copies only the differences into fresh sets. These measurements
cannot identify which objects the collector kept.

Six trial runs verified the same answers with the revised code.
The extra heap use fell to 0.31–0.40 MiB for a refresh and
0.37–0.47 MiB for independent pairs. The two series are recorded
separately. We repeated all timing and memory runs on the final
version after checking correctness.

### Primary comparison clocks

All 244 timing processes pass, with 976 timed arms and 732 complete
explanations. We compare 15 cases across M60 default/indexed and M61
default/indexed, in four rotated process and arm orders without phase
sampling or forced collection. The 4,096 packed case additionally
reruns the M59 default anchor (four processes). Every indexed arm
verifies the complete old and next reader's normalized per-root facts,
global root-reference counts and group proof totals. The ordinary
answer-only control returns two endpoint query answers.

Median comparison clocks exclude setup. Advance includes retained refresh
and explanation, including reader update when requested. Indexed
independent pairs use the full comparator and next reader construction.
All values are milliseconds.

| Case | Invoices / history / repr | Default fresh M60 / M61 | Default pair M60 / M61 | Default advance M60 / M61 | Indexed pair M60 / M61 | Indexed advance M60 / M61 | Indexed old reader build (advance) M60 / M61 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| dense | 1024 / tracked / dag | 79.136 / 74.091 | 46.651 / 42.846 | 71.016 / 62.017 | 65.216 / 46.868 | 86.404 / 68.753 | 9.264 / 8.743 |
| gap | 1024 / tracked / dag | 66.834 / 63.691 | 36.562 / 30.645 | 55.291 / 54.388 | 51.989 / 32.808 | 71.695 / 54.803 | 10.320 / 9.675 |
| membership | 1024 / tracked / dag | 30.582 / 30.680 | 13.354 / 12.993 | 11.482 / 10.569 | 18.273 / 13.543 | 1.062 / 0.978 | 3.376 / 2.522 |
| proof | 1024 / tracked / dag | 58.998 / 58.374 | 31.757 / 28.939 | 23.317 / 19.475 | 43.459 / 32.762 | 0.145 / 0.149 | 5.441 / 5.223 |
| roundtrip | 1024 / tracked / dag | 67.198 / 64.414 | 35.251 / 28.544 | 20.810 / 15.290 | 48.894 / 33.549 | 0.233 / 0.264 | 10.648 / 9.129 |
| same-revision | 1024 / tracked / dag | 67.344 / 61.635 | 34.688 / 30.236 | 22.662 / 14.599 | 51.979 / 33.181 | 0.076 / 0.072 | 10.982 / 7.897 |
| support | 1024 / tracked / dag | 164.195 / 155.948 | 94.671 / 82.371 | 63.448 / 46.761 | 123.601 / 88.802 | 0.189 / 0.186 | 16.610 / 20.062 |
| ties | 1024 / tracked / dag | 29.177 / 27.775 | 16.723 / 15.613 | 11.754 / 10.585 | 22.532 / 16.778 | 0.157 / 0.158 | 2.596 / 2.570 |
| upstream | 1024 / none / dag | 68.623 / 62.038 | 34.175 / 30.846 | 55.194 / 53.638 | 52.332 / 32.672 | 75.341 / 52.676 | 10.961 / 11.530 |
| upstream | 1024 / tracked / dag | 68.832 / 61.469 | 35.336 / 28.896 | 23.488 / 14.857 | 49.177 / 32.053 | 0.537 / 0.529 | 10.166 / 8.523 |
| upstream | 1024 / tracked / packed | 64.999 / 63.084 | 208.213 / 104.846 | 100.859 / 51.801 | 262.801 / 153.407 | 1.165 / 1.256 | 48.940 / 44.690 |
| upstream | 4096 / tracked / dag | 314.841 / 290.428 | 168.458 / 145.637 | 104.471 / 69.264 | 242.494 / 162.603 | 0.561 / 0.542 | 44.666 / 43.026 |
| upstream | 4096 / tracked / packed | 333.748 / 287.236 | 929.679 / 477.587 | 423.680 / 221.361 | 1145.774 / 677.519 | 1.258 / 1.426 | 215.335 / 201.143 |
| wide | 1024 / tracked / dag | 117.311 / 104.644 | 66.118 / 58.596 | 58.745 / 52.795 | 90.290 / 65.266 | 29.666 / 32.073 | 14.204 / 15.085 |
| wide | 1024 / tracked / packed | 112.447 / 103.725 | 262.251 / 152.955 | 170.425 / 103.333 | 327.599 / 198.531 | 48.283 / 53.605 | 58.224 / 49.636 |

At 4,096 packed invoices the default independent comparison falls from
929.679 to 477.587 ms (-48.6%), and advance plus compare from
423.680 to 221.361 ms (-47.8%). The matched M59 anchors are 907.768
and 456.813 ms. At 1,024 packed, default costs drop from 208.213 to
104.846 ms and 100.859 to 51.801 ms. Indexed independent fallback on
4,096 packed drops from 1,145.774 to 677.519 ms, including the next
reader construction. Dense, expired and untracked indexed fallbacks
also improve. All 15 default fresh, pair and advance medians stay
within +5% of M60 or improve. Their median case ratios are 0.936,
0.870 and 0.737 respectively. Answer-only median ratio is 1.005,
with four cases above +5%. All default comparisons include the same
oracle checks and full endpoint contributor semantics.

The 4,096 sparse indexed packed path still returns the exact explanation
in 1.426 ms after refresh and reader update, against 1.258 ms M60.
The four observed M61 values span 1.358–1.908 ms, compared with
1.196–1.341 ms M60. Neither rerun reproduces the historical 13 ms tail.
At 1,024 packed the medians are 1.165 and 1.256 ms, with overlapping
ranges (1.122–1.363 and 1.203–1.349). The 4,096 DAG M60/M61 ranges
are 0.506–0.662 and 0.522–2.824 ms, and membership M61 spans
0.955–3.853 ms. Median indexed wide packed advance rises
48.283 to 53.605 ms (+11.0%), wide DAG 29.666 to 32.073 ms (+8.1%),
and roundtrip 0.233 to 0.264 ms (+13.3%). These five indexed advance
misses are preserved in the primary result. The indexed pair median
case ratio is 0.671 and advance comparison 0.986. The corresponding
indexed answer-only ratio is 1.016. Four samples per cell and clock
variation across otherwise equivalent paths limit precise attribution.

### Complete packed workflow and setup tradeoffs

The 4,096 packed upstream complete clocks include planning, original
retained-state creation, any new state or reader creation and the
produced explanation. Totals are medians of per-process sums. Independent
component medians need not sum precisely to the complete median.

| Engine / reader | Arm | Old retained build | New retained build | Old reader build | Refresh | Explanation (incl. next reader) | Complete |
| --- | --- | --- | --- | --- | --- | --- | --- |
| m59, baseline | advance | 130.147 | — | — | 0.666 | 456.114 | 587.072 |
| m59, baseline | retained | 131.861 | 145.119 | — | — | 907.768 | 1190.405 |
| m60, default | advance | 119.348 | — | — | 0.329 | 423.359 | 541.105 |
| m60, default | retained | 135.468 | 143.188 | — | — | 929.679 | 1208.514 |
| m61, default | advance | 159.108 | — | — | 0.570 | 220.792 | 380.567 |
| m61, default | retained | 135.614 | 147.433 | — | — | 477.587 | 760.708 |
| m60, indexed | advance | 141.508 | — | 215.335 | 0.421 | 0.837 | 351.676 |
| m60, indexed | retained | 135.790 | 147.200 | 199.849 | — | 1145.774 | 1636.435 |
| m61, indexed | advance | 156.599 | — | 201.143 | 0.435 | 1.008 | 361.402 |
| m61, indexed | retained | 140.295 | 155.782 | 186.948 | — | 677.519 | 1168.247 |

Default packed 4,096 complete advance decreases from 541.105 to
380.567 ms and complete independent pair from 1,208.514 to 760.708 ms.
The indexed independent fallback complete decreases from 1,636.435
to 1,168.247 ms. Indexed sparse complete increases from 351.676 to
361.402 ms. Old retained build rises from 141.508 to 156.599 ms, while
initial reader setup falls from 215.335 to 201.143 ms. Fresh two-snapshot
explanation on the M61 default configuration costs 287.236 ms plus
compilation. Preparation is material when starting from no reader.

The independent default pair's old/new retained builds have median case
ratios 1.023/1.019, with 5/15 and 2/15 above +5%. Its complete-clock
median case ratio is 0.949 with no case above +5%. For covered/default
advance, the median case ratios are 0.983 for old-state setup, 1.061 for
refresh and 0.882 for complete work. The 4,096 packed old-state build's
median rises 119.348 to 159.108 ms. The source's packed root construction
remains unchanged. Allocation histories inherited from preceding rotated
arms and general runtime variation can affect those setup clocks.
Indexed pair complete median ratio is 0.823 with no +5% miss, and indexed
advance complete is 1.002 with three misses (membership, support and
4,096 DAG). Old-reader prep on indexed advance has median ratio 0.938
with three cases above +5%. These measurements include the actual cost
of starting a reader and preserve adverse setup results.

### Packed reader work

M60's full uninstrumented paths read each nonshared endpoint
graph during expression comparison, then read both endpoints'
graphs again to collect contributors. In M61 the full comparator
reads a nonshared graph once, collecting its contributing facts
from that graph, and reads a shared packed package once through
the fact-only scanner. For the uninstrumented full paths, the
counts below are derived from the exact comparator source and
verified endpoint root/shared counts. Indexed-reader calls have
actual instrumented counters. Fact-only reads still validate and
read compressed/dictionary bytes. They do not construct
expression DAGs.

| Case | Engine / reader | Initial reader full unpacks / fact scans | Compare full unpacks / fact scans | Next reader full unpacks / fact scans |
|---|---|---:|---:|---:|
| upstream 1024, advance | m60, default | — | 2064 / 0 | — |
| upstream 1024, advance | m61, default | — | 16 / 1016 | — |
| upstream 1024, advance | m60, indexed | 1024 / 0 | 16 / 0 | — |
| upstream 1024, advance | m61, indexed | 0 / 1024 | 16 / 0 | — |
| upstream 4096, advance | m60, default | — | 8208 / 0 | — |
| upstream 4096, advance | m61, default | — | 16 / 4088 | — |
| upstream 4096, advance | m60, indexed | 4096 / 0 | 16 / 0 | — |
| upstream 4096, advance | m61, indexed | 0 / 4096 | 16 / 0 | — |
| upstream 4096, retained | m60, default | — | 16384 / 0 | — |
| upstream 4096, retained | m61, default | — | 8192 / 0 | — |
| upstream 4096, retained | m60, indexed | 4096 / 0 | 16384 / 0 | 4096 / 0 |
| upstream 4096, retained | m61, indexed | 0 / 4096 | 8192 / 0 | 0 / 4096 |
| wide 1024, advance | m60, default | — | 2050 / 0 | — |
| wide 1024, advance | m61, default | — | 2 / 1023 | — |
| wide 1024, advance | m60, indexed | 1024 / 0 | 2 / 0 | — |
| wide 1024, advance | m61, indexed | 0 / 1024 | 2 / 0 | — |

The packed 4,096 default sparse comparison shares 4,088 root
packages. It drops from 8,208 full expression unpacks to 16 full
unpacks plus 4,088 fact-only reads. The independent pair drops
from 16,384 to 8,192 full unpacks. On indexed fallback M61 also
uses the already built reference counts to identify contributor
changes. Constructing its old and next indexes involves a fact-only
scan for each root, with zero full expression unpacks for either
reader build. Covered indexed advance retains the 16 full unpacks
required for the eight old/new changed root expressions, and returns
the new reader without any additional full-index scan. The new
reader's fact vectors retain fewer collection nodes than the
previous per-root hash sets.

## Memory by stage

All 96 isolated final phase processes pass the same output and reader
oracle checks. The primary memory cells compare M59 default, M60/M61
default, and M60/M61 indexed, with both 4,096 packed independent pairs
and covered advances. They use matched-GC early-oracle and natural-late-oracle
protocols separately. The extra controls compare M60 and M61 at 4,096 DAG
and 1,024 packed. Three fresh process rounds per cell rotate order.

The primary table reports direct physical footprint in MiB. Pre-work
and setup are post-collection for matched-GC. The comparison checkpoint
is before validation and the late oracle. Held-result follows validation,
and the collection and pause under matched-GC. Natural-mode samples are
unforced. Observed peak is the median per-process maximum of all direct
and external samples. Allocation volume and physical growth are median
per-run deltas from the start of the comparison interval (post-refresh
for advance).

| Arm | Protocol / oracle | Version / reader | Pre-work | Setup | Compare | Held result | Peak observed | Compare allocated MiB | Compare physical Δ MiB |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| advance | matched-gc, early | m59, baseline | 127.1 | 144.8 | 197.0 | 196.7 | 197.0 | 936.0 | 52.2 |
| advance | matched-gc, early | m60, default | 127.2 | 144.9 | 214.3 | 214.4 | 214.4 | 936.0 | 52.1 |
| advance | matched-gc, early | m61, default | 127.1 | 144.8 | 162.3 | 193.9 | 193.9 | 466.2 | 17.5 |
| advance | matched-gc, early | m60, indexed | 145.5 | 180.6 | 180.6 | 228.8 | 228.8 | 2.1 | 0.0 |
| advance | matched-gc, early | m61, indexed | 145.2 | 165.2 | 165.2 | 211.5 | 211.5 | 2.2 | 0.0 |
| advance | natural, late | m59, baseline | 92.8 | 110.8 | 163.0 | 188.4 | 188.6 | 936.0 | 52.2 |
| advance | natural, late | m60, default | 75.0 | 92.8 | 145.0 | 191.0 | 191.0 | 936.0 | 52.2 |
| advance | natural, late | m61, default | 92.8 | 110.8 | 128.3 | 187.5 | 187.5 | 466.2 | 17.5 |
| advance | natural, late | m60, indexed | 75.0 | 110.2 | 110.2 | 189.2 | 189.4 | 2.1 | 0.0 |
| advance | natural, late | m61, indexed | 75.5 | 128.2 | 128.2 | 205.4 | 205.5 | 2.2 | 0.0 |
| retained | matched-gc, early | m59, baseline | 127.2 | 162.3 | 214.4 | 214.0 | 214.4 | 1791.0 | 52.1 |
| retained | matched-gc, early | m60, default | 145.2 | 180.3 | 283.7 | 284.5 | 284.5 | 1791.9 | 104.2 |
| retained | matched-gc, early | m61, default | 145.2 | 180.3 | 197.7 | 227.7 | 227.7 | 1022.8 | 0.1 |
| retained | matched-gc, early | m60, indexed | 145.2 | 215.1 | 301.9 | 361.6 | 361.6 | 2322.7 | 86.9 |
| retained | matched-gc, early | m61, indexed | 145.2 | 215.1 | 232.5 | 280.0 | 280.0 | 1380.8 | 17.4 |
| retained | natural, late | m59, baseline | 92.8 | 128.1 | 180.3 | 221.6 | 221.6 | 1791.0 | 52.2 |
| retained | natural, late | m60, default | 92.8 | 128.2 | 232.4 | 229.9 | 232.4 | 1791.9 | 104.2 |
| retained | natural, late | m61, default | 92.8 | 128.2 | 145.6 | 206.1 | 206.2 | 1022.8 | 17.5 |
| retained | natural, late | m60, indexed | 92.5 | 145.6 | 249.8 | 313.2 | 313.2 | 2322.7 | 104.2 |
| retained | natural, late | m61, indexed | 92.6 | 163.0 | 180.4 | 271.3 | 271.4 | 1380.8 | 17.4 |

At 4,096 packed independent pairs, default comparison allocation falls
from 1,791.9 to 1,022.8 MiB (-42.9%). Matched-GC setup medians are
both 180.3 MiB, then immediate footprint falls from 283.7 to 197.7
MiB and the held-result checkpoint from 284.5 to 227.7 MiB.
Natural-late setup is 128.2 MiB in both versions, and immediately
returned explanations have footprint 232.4/145.6 MiB M60/M61.
The held-result checkpoint decreases from 229.9 to 206.1 MiB.
The M59 matched-GC anchor's held pair footprint is 214.0 MiB at a
lower setup footprint of 162.3 MiB.

The sparse default advance reduces comparison allocation from 936.0
to 466.2 MiB (-50.2%). Matched-GC setup medians are 144.9/144.8
MiB, and immediate footprint falls from 214.3 to 162.3 MiB. The
median held physical footprint decreases from 214.4 to 193.9 MiB.
With natural collection and the late oracle it decreases from 191.0
to 187.5 MiB. The M61 pre-validation comparison has lower measured
physical growth and allocation volume in both protocols.

Indexed full fallback comparison allocation falls from 2,322.7 to
1,380.8 MiB (-40.6%), with matched-GC held footprint 361.6 to 280.0
MiB and natural-late 313.2 to 271.3 MiB. The matched old-state and
reader setup GC allocation decreases from 731.7 to 679.3 MiB on
advance and from 1,010.6 to 958.2 MiB on independent pairs. Default
setup allocation is essentially unchanged (279.1 and 557.9 MiB).
Covered indexed advance itself accumulates only 2.1/2.2 MiB GC
allocation and zero median physical growth at comparison return.
The natural-late indexed advance's immediate footprint does rise,
from 110.2 to 128.2 MiB, but both are already present at setup.
This adverse observation includes run-to-run variation and the
reader setup cost.

### Held heap and validation effects

Setup-GC retains the old state and new state in the independent-pair
arm, plus the requested old reader. Post-validation GC retains the
explanation, both endpoint states, and any returned reader. Release GC
occurs after the outcome scope exits. The fixture, two DB values and
early oracle remain available. In-use Boehm heap estimates live or
conservatively held memory at matched full collections. The difference
column is the median of the three per-run heap increments. Values
round to two decimal MiB.

| Arm | Engine / reader | Setup-GC live MiB | Post-validation-GC live MiB | Per-run live Δ median MiB | Release-GC live MiB | Per-run live Δ MiB |
| --- | --- | --- | --- | --- | --- | --- |
| advance | m59, baseline | 103.38 | 103.55 | 0.18 | 76.95 | 0.19, 0.17, 0.18 |
| advance | m60, default | 105.84 | 106.07 | 0.20 | 77.14 | 0.23, 0.16, 0.20 |
| advance | m61, default | 103.62 | 103.95 | 0.36 | 77.64 | 0.36, 0.33, 0.42 |
| advance | m60, indexed | 147.10 | 147.09 | 0.00 | 89.25 | 0.01, -0.00, 0.00 |
| advance | m61, indexed | 133.09 | 133.12 | 0.04 | 85.95 | 0.04, 0.04, 0.04 |
| retained | m59, baseline | 115.86 | 116.63 | 0.62 | 77.05 | 0.77, 0.52, 0.62 |
| retained | m60, default | 123.99 | 124.85 | 0.86 | 86.96 | 0.67, 0.86, 0.88 |
| retained | m61, default | 131.73 | 132.08 | 0.39 | 86.34 | 0.54, 0.35, 0.39 |
| retained | m60, indexed | 156.41 | 218.05 | 60.30 | 89.23 | 64.40, 60.30, 55.80 |
| retained | m61, indexed | 155.12 | 176.45 | 21.37 | 86.61 | 21.32, 21.37, 25.85 |

The final M61 default advance and independent pair have held-heap
increments of 0.36 and 0.39 MiB median, respectively, with no run
above 0.54 MiB. This resolves the first draft's 29–38 and 52–55 MiB
increments. Indexed sparse advance continues to have little additional
held heap. Indexed independent fallback retains the next reader, and
its setup-to-output live heap increment falls from 60.30 to 21.37 MiB.
Following outcome release, physical footprint remains at the prior
allocator high-water checkpoint in 94 of 96 final processes and all
54 initial diagnostic processes. The other two increase by one 16 KiB
page. This directly distinguishes retained in-use heap and physical
allocator capacity.

Late-oracle validation can still dominate the final footprint. For the
4,096 default natural-late independent pair, M60/M61 immediate physical
medians are 232.4/145.6 MiB. Oracle construction takes them to 232.4/163.0
MiB, then validation yields 229.9/206.1 MiB. Oracle and validation
allocation volume is 1,074.2 MiB in both versions. For sparse indexed
advance, M60/M61 immediate medians are 110.2/128.2 MiB, then after oracle
162.4/180.3 MiB and after validation 189.2/205.4 MiB. M61's compact reader
vectors require normalization to sets during independent reader
verification, after the pre-validation sample. These final footprint
observations include substantial model and validation work, and show
how the allocation order can affect physical high water even when the
comparison needs little memory.

### Additional DAG and smaller packed controls

Natural collection with the late oracle isolates the other size and
representation controls. The following medians in MiB use three fresh
processes per configuration, with setup and comparison sampled before
validation and the held result after it.

| Size / repr | Arm | Engine / reader | Pre-work | Setup | Compare | Held result | Compare allocated MiB |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 4096 dag | advance | m60, default | 92.8 | 110.4 | 127.8 | 222.6 | 175.9 |
| 4096 dag | advance | m61, default | 75.1 | 92.5 | 92.5 | 188.1 | 125.8 |
| 4096 dag | advance | m60, indexed | 75.0 | 92.5 | 92.5 | 187.6 | 0.6 |
| 4096 dag | advance | m61, indexed | 75.3 | 110.4 | 110.4 | 207.0 | 0.7 |
| 4096 dag | retained | m60, default | 75.0 | 114.5 | 144.6 | 220.0 | 274.6 |
| 4096 dag | retained | m61, default | 92.8 | 127.8 | 145.1 | 237.3 | 256.8 |
| 4096 dag | retained | m60, indexed | 75.4 | 127.8 | 162.5 | 254.9 | 410.3 |
| 4096 dag | retained | m61, indexed | 92.8 | 132.5 | 162.5 | 239.1 | 281.1 |
| 1024 packed | advance | m60, default | 53.7 | 54.0 | 70.1 | 86.5 | 233.3 |
| 1024 packed | advance | m61, default | 53.7 | 54.0 | 54.1 | 86.4 | 117.3 |
| 1024 packed | advance | m60, indexed | 53.7 | 54.1 | 54.1 | 86.7 | 2.1 |
| 1024 packed | advance | m61, indexed | 53.7 | 54.2 | 54.2 | 86.7 | 2.2 |

The 4,096 DAG default advance reduces comparison allocation from
175.9 to 125.8 MiB and held footprint from 222.6 to 188.1 MiB.
Independent default DAG comparison allocation also falls, but its
held footprint increases from 220.0 to 237.3 MiB amid a higher
pre-work and setup footprint. Indexed DAG advance has zero growth
after setup in both versions, while the setup medians rise from
92.5 to 110.4 MiB and held footprint from 187.6 to 207.0 MiB.
The 1,024 packed default comparison allocates 117.3 MiB versus
233.3 MiB previously, with immediate physical 54.1 versus 70.1 MiB.
The held medians are nearly equal at 86.4/86.5 MiB M61/M60. The
indexed smaller packed advance has similar physical footprint in
both versions. Across the sampled cells we observe clear reductions
in packed full comparison allocation and resolved held heap, alongside
variation in the setup and validation-dependent physical plateau.

## Reproduction and evidence

Use an empty scratch destination and the repository's built DLMDB
native library (see [M59 reproduction](../M59/README.md#reproduction-and-evidence)).
The generated fixture needs no external data. These process-memory
checkpoints and the external sampler are Darwin-specific. Extract the
historical commits to preserve their exact reader layouts. The M61
source should match `source-m61.sha256`.

```sh
scratch=target/jank/m61/reproduce
tools=benchmarks/provenance/M61/tools
mkdir -p "$scratch/m59-source" "$scratch/m60-source" "$scratch/source"
git archive 563c8630 src | tar -x -C "$scratch/m59-source"
git archive a86bb681 src | tar -x -C "$scratch/m60-source"
cp -R src "$scratch/source/"
sh "$tools/build.sh" "$scratch/m59-source/src" "$scratch/m59-build" m59
sh "$tools/build.sh" "$scratch/m60-source/src" "$scratch/m60-build" m60
sh "$tools/build.sh" "$scratch/source/src" "$scratch/build" m61
python3 -B "$tools/score.py" diagnostic "$scratch/m59-build/m61-bench" "$scratch/m60-build/m61-bench" "$scratch/diagnostic" --rounds 3
python3 -B "$tools/score.py" timing "$scratch/m59-build/m61-bench" "$scratch/m60-build/m61-bench" "$scratch/timings" --m61 "$scratch/build/m61-bench" --rounds 4
python3 -B "$tools/score.py" final "$scratch/m59-build/m61-bench" "$scratch/m60-build/m61-bench" "$scratch/final" --m61 "$scratch/build/m61-bench" --rounds 3
```

The clean build commands require no object seed. The original measured
builds reused byte-identical, unaffected Jank native objects with the
[M51 seed tool](../../authorization/M51/tools/seed.py). The exact
build fingerprints, object hashes and original seed records are below.
[The archival tool](tools/pack.py) checks these measured source and
binary fingerprints before packing the three independent data sets.
Its optional `--retention-experiment` packs the separate draft/preflight
controls from the original local scratch layout. This supplemental
record contains the rejected comparator's digest and reverse patch from
the final source. The reverse patch was verified against the original
draft file hash. It is deliberately separate from the primary series.

- [Original baseline diagnostic phases](evidence/diagnostic.json.gz) and [medians](evidence/diagnostic-medians.json.gz)
- [Primary timing samples and work counters](evidence/timings.json.gz) and [medians](evidence/timings-medians.json.gz)
- [Final isolated phase/footprint samples](evidence/final.json.gz) and [medians](evidence/final-medians.json.gz)
- [All primary raw process logs and external samples](evidence/raw.tar.gz)
- [Separate rejected-draft and promoted scratch preflight controls](evidence/retention-experiment.json.gz), [raw captures](evidence/retention-experiment-raw.tar.gz), [reverse patch](evidence/restore-rejected-draft.patch.gz)
- [Build fingerprints](evidence/build.json), [M59 source](evidence/source-m59.sha256), [M60 source](evidence/source-m60.sha256), [M61 source](evidence/source-m61.sha256), [tool hashes](evidence/tools.sha256)

All published observations are from the same Apple M4 Pro host (24 GB,
macOS 27.0.1, Jank AOT `-O 3`). This experiment is specific to the
verified invoice fixture and observed native allocator and collection
behavior on that machine. It does not estimate persistent state size
from process footprint or promise an equivalent peak on other hosts.
