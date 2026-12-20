# M62 pull-based subscriptions

[ADR-0075](../../../doc/adr/0075-pull-based-subscriptions.md) introduces
local, explicitly refreshed query subscriptions. This experiment measures
repeated polling on a single writer connection with independent readers,
including receipt-bearing transactions, initial preparation, readable
cached results and the complete refresh report.

## Workload and contracts

The [native driver](tools/m62_bench.jank) uses the independent M52
balanced fixture. Each owner has eight posts, each initially tagged with
its owner's category and a common tag. It covers three parameter-free
query forms.

- **Union** returns an unordered set of post/category-or-tag rows. It has
  overlapping derivations, so changing support can leave a row unchanged.
  The refresh report includes exact `:added`/`:removed` sets.
- **Count** returns a scalar count of distinct posts whose owner belongs
  to category `"x"`, including nil when the relation is empty. It uses
  maintained positive-query support.
- **Pull** returns ordered rows of post IDs with nested owner ID and
  category projections. It exercises the ordinary-query fallback.
  Ordered and scalar answers require `:changed?`, without relation deltas.

There are single-reader union runs at 128 and 1,024 posts, single-reader
count and pull runs at 1,024, and a four-reader mixed run at 1,024 (union,
count, pull, union, always in the same order). A 128-post file-backed
union control uses default Javelin DLMDB durability without WAL. The
memory cases use `d/create-conn nil` in-memory store options. The query
forms and input edits are identical across the compared modes.

Each 15-step cycle includes the eight M52 sparse steps (support-only,
owner category edit, simultaneous incoming move and category edit,
owner removal/restoration, repeated fact, in-transaction net-zero, and
unrelated attribute), a four-commit gap, two idle polls, an A→B→A
roundtrip across two committed transactions, and a dense owner-category
batch. Every third cycle also exercises 32- and 33-revision gaps. Other
cycles use four-commit slow polls and a third idle poll. The first commit
of each gap changes a contributing category and later commits edit
unrelated noise. This distinguishes complete coverage from accidentally
using only the final edit. Dense owner edits touch the full set of owners, and maintained queries
can select a rebuild. Memory runs use 12 cycles (180
polls per reader), and disk runs six cycles (90 polls per reader).

Each mode gets a new process and connection, with three cyclically rotated
orders per cell and reversed case traversal on alternating rounds.
Ordinary `d/q` and following `d/prepare-q` query the latest connection
revision on every poll. A subscription calls `d/subscribe` once, then
`d/refresh!` explicitly at each polling point. It delivers the cached
immutable value via dereference, and returns a report with revision edges,
change flag and, for union, relation differences. Normal query execution
clocks are answer-only controls. A supplemental clock builds the matching
report outside the answer-only clock, from the two consecutive answers.
The corresponding subscription poll clock includes its report by contract.

The driver times each real `d/transact!` with the ordinary transaction
receipt and each reader call separately. It validates every receipt's
fact effects, every result and report, the stale cache before refresh,
the previous answer after refresh, saved original answers and queries of
the original immutable database. Independent model application, report
validation, diagnostic status and logging are outside the timing. Net
facts are recorded independently of sequential receipt effects, since a
net-zero transaction can still report both events. Status verifies actual
maintained incremental, dense, coverage-expired, ordinary fallback and
same-revision routes. It checks that a pull-only subscriber creates zero
exact-history bytes, and that closing the last maintained subscriber
retires exact history. In mixed runs closing the first half of readers
leaves exact history available to the remaining maintained reader.

Cached reads are additionally timed as batches of 256 dereferences after
each refresh because individual atom reads can round to zero at the clock
resolution. Each batch returns and checks the last cached value. This
clock includes the loop and is excluded from write-plus-poll service
clocks. End-to-end service clocks sum the measured writes and polls in each
step, excluding validation and logging. Effective call rates are computed from summed call intervals. Wall-clock
throughput also includes the work between calls.
These are sequential readers on one connection and no concurrent writer,
with slow polling represented by a number of committed revisions between
polls. They characterize local pull latency and retention behavior.

The final subscription implementation computes relation deltas from
initial/final membership of the maintained keys touched by an incremental
advance. This is opt-in to the subscription's plain relation path. Full
rebuilds and ordinary relation fallbacks compare endpoint sets. An
additional three 1,024-post union processes use the previously working
full-set comparison implementation with the same driver, interleaved as
a fourth process mode in the relevant timing cell. They isolate the
change in delta construction and are archived separately. Three rounds
with four process orders leave some scheduling position imbalance.

## Verified timing results

All 54 primary timing processes complete, with 13,770 reader polls,
23,364 receipt-bearing writes, and 8,910 publication/poll steps. The
three separate prior full-diff controls complete 540 additional polls
and 1,416 writes. The primary subscription observations include 2,574
incremental polls, 234 dense rebuilds, 78 expired-coverage rebuilds,
888 ordinary fallbacks, and 816 same-revision returns. Comparison
clocks below pool the three processes per configuration, in milliseconds.
The equivalent-report column charges the ordinary controls for separately
constructing the same delta/report as the subscription result.

| Store | Posts | Query | Polls per mode | Median direct / prepared / sub | p95 direct / prepared / sub | p99 direct / prepared / sub | Equivalent report median direct / prepared / sub |
| --- | --- | --- | --- | --- | --- | --- | --- |
| disk | 128 | union | 270 | 5.833 / 5.858 / 0.227 | 7.317 / 7.364 / 6.447 | 7.759 / 7.767 / 7.642 | 6.046 / 6.056 / 0.227 |
| memory | 128 | union | 540 | 5.753 / 5.700 / 0.202 | 7.286 / 7.228 / 6.651 | 7.574 / 7.508 / 7.954 | 5.972 / 5.914 / 0.202 |
| memory | 1024 | count | 540 | 2.843 / 2.845 / 0.070 | 4.706 / 4.768 / 3.787 | 5.078 / 5.133 / 5.970 | 2.844 / 2.846 / 0.070 |
| memory | 1024 | mixed | 2160 | 35.197 / 38.631 / 0.285 | 53.958 / 53.191 / 22.947 | 56.439 / 56.367 / 65.488 | 36.322 / 41.209 / 0.285 |
| memory | 1024 | pull | 540 | 17.773 / 17.965 / 16.304 | 19.311 / 19.596 / 19.263 | 21.091 / 20.404 / 19.960 | 17.915 / 18.112 / 16.304 |
| memory | 1024 | union | 540 | 44.279 / 43.615 / 0.250 | 50.353 / 48.539 / 47.686 | 54.056 / 50.903 / 54.953 | 46.487 / 45.792 / 0.250 |

The 1,024-post union median falls from 43.615 ms prepared to 0.250 ms
for the complete refresh report (174×). Across the three processes its
subscription medians are 0.259, 0.256 and 0.236 ms, versus prepared
45.181, 42.722 and 42.958 ms. At 128 posts the prepared-to-subscription
median falls 5.700 to 0.202 ms (28×). The scalar count case falls
2.845 to 0.070 ms, and its public answer is scalar while the retained basis tracks matching posts.
The mixed four-reader trace has pooled per-call medians of 38.631 ms
prepared and 0.285 ms subscribed. This distribution combines queries
with very different individual costs, so the complete per-step clocks
below provide the more comparable mixed workload cost.

For the two mixed union readers, direct/prepared/subscription medians
are 47.764/47.864/0.282 ms. The mixed count medians are
3.047/2.997/0.121 ms. The mixed pull medians are
17.038/16.950/17.654 ms. On changed-revision pull calls specifically,
prepared/subscription medians are 16.950/17.885 ms in the mixed case
(+5.5%), and 17.994/16.831 ms in the single-reader control. Each
has 444 changed-revision observations per mode. The fallback executes
an ordinary query and includes comparison of the ordered answers, with
no support-based maintenance. Its idle skip explains much of the overall
trace savings. All six subscription cells record 256-read batch medians
of 3 µs and p99 of 4 µs (approximately 12 and 16 ns/read after dividing
by 256). Those are distributions of batch average costs, including loop
overhead at microsecond clock resolution.

### Density and coverage

The per-phase medians below isolate the positive-query routes at 1,024
posts, along with the ordinary pull fallback. Each sparse
cell includes the eight M52 small edit phases (288 calls per single
reader), with distinct idle, dense, roundtrip and longer-gap windows.
The 32-/33-revision cells each have 12 polls per single reader/mode.

| Query | Phase | Median direct / prepared / sub ms | Subscription p99 ms |
| --- | --- | --- | --- |
| union | sparse | 44.258 / 43.447 / 0.210 | 3.356 |
| union | idle | 43.797 / 43.684 / 0.015 | 2.256 |
| union | roundtrip | 44.096 / 43.440 / 0.613 | 3.848 |
| union | dense | 44.326 / 44.117 / 49.451 | 62.992 |
| union | gap-32 | 44.581 / 43.217 / 0.685 | 0.826 |
| union | gap-33 | 44.666 / 43.758 / 47.264 | 57.114 |
| count | sparse | 2.796 / 2.784 / 0.046 | 0.307 |
| count | idle | 2.933 / 2.932 / 0.006 | 0.026 |
| count | roundtrip | 2.768 / 2.590 / 0.205 | 1.875 |
| count | dense | 2.844 / 3.021 / 4.091 | 6.310 |
| count | gap-32 | 2.929 / 3.043 / 0.282 | 0.343 |
| count | gap-33 | 2.780 / 2.733 / 3.881 | 6.276 |
| pull | sparse | 17.635 / 17.938 / 16.846 | 20.070 |
| pull | idle | 17.900 / 17.923 / 0.016 | 0.027 |
| pull | roundtrip | 17.781 / 18.005 / 17.023 | 19.960 |
| pull | dense | 18.017 / 17.977 / 17.163 | 19.806 |
| pull | gap-32 | 17.699 / 18.137 / 16.402 | 19.824 |
| pull | gap-33 | 17.399 / 18.123 / 16.645 | 19.152 |
| mixed | sparse | 35.318 / 29.326 / 0.264 | 22.130 |
| mixed | idle | 29.216 / 40.207 / 0.011 | 0.036 |
| mixed | roundtrip | 29.703 / 30.166 / 0.669 | 20.742 |
| mixed | dense | 30.364 / 30.241 / 38.668 | 77.772 |
| mixed | gap-32 | 30.559 / 31.414 / 0.743 | 25.555 |
| mixed | gap-33 | 30.555 / 31.641 / 42.014 | 82.182 |

At 1,024 union roots, a covered 32-revision gap refreshes in 0.685 ms
median, whereas the 33-revision gap rebuilds in 47.264 ms. The dense
rebuild median is 49.451 ms against 44.117 ms for the prepared answer.
Count also pays a rebuild penalty (4.091 vs 3.021 ms dense, 3.881 vs
2.733 ms expired). Dense and expired coverage paths produce complete
answers/reports. The overall p99s expose these costs. At 1,024 union
the subscription p99 is 54.953 ms versus the prepared 50.903 ms, and
mixed p99 is 65.488 ms versus 56.367 ms. Same-revision and endpoint
roundtrip checks preserve an unchanged answer with the correct revision
publication. The ordinary fallback has the same query route on both
32- and 33-revision gaps and uses no exact-history lease on its own.

### Comparing only affected rows

The interleaved prior full-set control and final subscription use the
same positive union workload. All values are milliseconds, comparing
refresh reports with the same result and delta contract.

| Phase | Polls per variant | Prior full comparison median | Touched-key median | Prior / final p99 |
| --- | ---: | ---: | ---: | ---: |
| Sparse aggregate of 8 edit phases | 288 | 1.466 | 0.211 | 4.954 / 3.356 |
| Support-only | 36 | 1.536 | 0.265 | 4.553 / 2.870 |
| Owner removal | 36 | 1.563 | 0.203 | 4.121 / 0.278 |
| Owner restoration | 36 | 1.739 | 0.235 | 4.954 / 0.319 |
| Category edit | 36 | 1.961 | 0.647 | 5.270 / 3.367 |
| Simultaneous edits | 36 | 2.143 | 0.665 | 4.756 / 3.513 |
| Unrelated | 36 | 0.029 | 0.027 | 0.046 / 0.054 |
| Idle | 96 | 0.015 | 0.015 | 0.031 / 2.256 |
| Roundtrip | 36 | 1.908 | 0.613 | 4.791 / 3.848 |
| Dense | 36 | 51.999 | 49.451 | 58.986 / 62.992 |
| Gap-32 | 12 | 2.021 | 0.685 | 4.606 / 0.826 |
| Gap-33 | 12 | 50.421 | 47.264 | 53.432 / 57.114 |

The touched-key path reduces median sparse refresh about 7×, and the
entire 180-step write-plus-refresh trace from 1,081.925 to 930.930 ms
(14.0%). Dense and history-expired rebuilds retain their full comparison
work, so their small median differences are subject to scheduling and
allocation variance. One final idle poll took 2.256 ms (round 2, step 164), while
the other 95 were at most 0.030 ms. The nearly identical medians and
three process samples limit attribution of that tail observation.

### Writer and complete service cost

Write clocks below are for the same local receipt path. The all-write
series includes no-op and net-zero operations, dense batches, and slow
polling's intervening noise writes. Effective sparse uses actual endpoint
fact edits in the eight small phases, including the simultaneous two-form
edit, with 216 effective sparse writes per in-memory case and 108 per
file-backed case and mode. Exact tracking is enabled only as needed by
maintained subscribers.
All values are milliseconds, with pooled medians and nearest-rank p99s.

| Store | Posts | Query | Write calls/mode | All median direct / prepared / sub | All p99 direct / prepared / sub | Effective sparse median direct / prepared / sub | Effective sparse p99 direct / prepared / sub |
| --- | --- | --- | --- | --- | --- | --- | --- |
| disk | 128 | union | 708 | 0.218 / 0.210 / 0.187 | 2.347 / 2.056 / 1.531 | 0.325 / 0.316 / 0.252 | 2.069 / 2.548 / 1.228 |
| memory | 128 | union | 1416 | 0.037 / 0.038 / 0.041 | 0.285 / 0.284 / 1.209 | 0.099 / 0.098 / 0.071 | 0.173 / 0.173 / 0.984 |
| memory | 1024 | count | 1416 | 0.037 / 0.037 / 0.042 | 1.472 / 1.506 / 2.023 | 0.086 / 0.084 / 0.065 | 0.163 / 0.167 / 0.166 |
| memory | 1024 | mixed | 1416 | 0.043 / 0.044 / 0.052 | 1.629 / 1.659 / 2.423 | 0.131 / 0.131 / 0.128 | 0.226 / 0.200 / 0.220 |
| memory | 1024 | pull | 1416 | 0.042 / 0.040 / 0.039 | 1.514 / 1.594 / 1.496 | 0.117 / 0.115 / 0.108 | 0.184 / 0.176 / 0.178 |
| memory | 1024 | union | 1416 | 0.041 / 0.041 / 0.045 | 1.541 / 1.582 / 2.123 | 0.122 / 0.121 / 0.107 | 0.195 / 0.185 / 0.193 |

For 1,024 union, overall writer median with a maintained subscriber is
0.045 ms versus 0.041 ms answer-only direct (+9.8%), with p99 2.123 vs
1.541 ms. Mixed four-reader median is 0.052 vs 0.043 ms (+20.9%), and
p99 2.423 vs 1.629 ms. The pull-only path with no tracker has similar
writer costs to the direct and prepared controls. At 128 in-memory
union the subscription's all-write p99 rises 0.285 to 1.209 ms, and
sparse-effective p99 0.173 to 0.984 ms. Several sparse medians and the
file-backed control appear faster with subscriptions. These write
observations occur between the different polling computations, with
allocation/collection histories and file synchronization variation.
They reflect the tested interleaved workload. An isolated writer-only experiment would be needed to identify the marginal
cost of exact tracking independently of those polling histories.

The service table includes individual write and poll intervals, plus
separate initial setup/first-read clocks. Whole-trace medians are
medians of each process's summed intervals. The equivalent-report trace
includes report construction for the ordinary query modes. The original
reader initialization clock includes the first complete answer for all
modes. Subsequent trace clocks exclude setup.

| Store | Posts | Query | Setup+first direct / prepared / sub | Setup only direct / prepared / sub | Median step direct / prepared / sub | p99 step direct / prepared / sub | Whole active trace direct / prepared / sub | Whole report trace direct / prepared / sub |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| disk | 128 | union | 4.856 / 4.996 / 6.102 | 0.000 / 0.086 / 6.101 | 6.348 / 6.287 / 0.516 | 17.603 / 16.499 / 14.099 | 629.295 / 632.508 / 148.721 | 649.181 / 648.097 / 148.721 |
| memory | 128 | union | 5.008 / 4.967 / 5.856 | 0.000 / 0.090 / 5.856 | 5.921 / 5.846 / 0.279 | 8.073 / 8.159 / 9.042 | 1106.269 / 1106.451 / 205.038 | 1144.787 / 1143.639 / 205.038 |
| memory | 1024 | count | 1.221 / 1.260 / 1.812 | 0.000 / 0.040 / 1.812 | 2.958 / 2.983 / 0.129 | 5.958 / 6.213 / 7.963 | 548.483 / 546.537 / 138.206 | 548.642 / 546.687 / 138.206 |
| memory | 1024 | mixed | 98.620 / 98.697 / 128.704 | 0.000 / 0.252 / 128.704 | 114.398 / 115.897 / 18.796 | 138.239 / 144.820 / 171.089 | 21316.624 / 20955.063 / 5044.170 | 22354.551 / 22020.690 / 5044.170 |
| memory | 1024 | pull | 15.453 / 14.956 / 15.677 | 0.000 / 0.044 / 15.677 | 17.967 / 18.224 / 16.611 | 21.250 / 20.872 / 20.625 | 3234.976 / 3318.465 / 2510.223 | 3257.929 / 3343.739 / 2510.223 |
| memory | 1024 | union | 36.615 / 39.574 / 48.482 | 0.000 / 0.083 / 48.482 | 44.449 / 43.831 / 0.365 | 55.106 / 51.397 / 57.034 | 8131.103 / 7825.342 / 930.930 | 8609.190 / 8275.094 / 930.930 |

The 1,024 union service trace decreases from 7,825.342 ms prepared to
930.930 ms (8.4×). Mixed four-reader service decreases from 20,955.063
to 5,044.170 ms (4.2×). It retains the expensive nested pull queries
on published revisions and the rebuild work for each maintained query.
For disk union the measured 90-step service decreases 632.508 to
148.721 ms. The count trace decreases 546.537 to 138.206 ms, with the
larger scalar rebuild costs included. These are representative fixed
traces and clock sums, with different service times for different
polling cadences and update mixes.

Including startup and the first result, the cumulative measured service
cost of subscriptions stays at or below prepared after one poll in all
three runs of 1,024 union, count, mixed and disk union. In-memory 128
union crosses after 0, 1 and 1 polls across the three runs. A crossing
of zero indicates a faster observed startup for that process. Pull-only
crosses sustainably after 10 polls in all three prepared comparisons,
with first crossings at 10, 6 and 3. Against the direct answer-only
trace the sustained pull crossing varies from 5 to 13 polls, versus
a first crossing in 1 to 13. This measured amortization depends on the
trace's early idle polls and includes live write cost. All per-process
crossings and full clocks are available in the evidence.

## Lifecycle memory and exact-history release

Separate 18 process runs use the same 1,024-post union and four-reader
mixed traces, with 8,100 validated polls and 8,496 writes. Phase-local
Darwin `proc_pid_rusage` physical footprint and Boehm
`GC_get_prof_stats` in-use heap are sampled immediately before and
after explicit collection at each checkpoint. The external sampler
also observes physical high water at about 20 ms intervals. These
collections and samples are confined to the lifecycle suite. The
primary timing series uses natural collection. The live-heap estimate
uses heap capacity less free bytes and includes conservatively held
allocations after GC. Physical footprint includes allocator capacity,
other native state and mapped pages.

Before-load holds the initial model. Loaded holds the original database
and that model. Active includes the initialized readers and initial
answers. Midpoint and final retain current and initial answers, the
same reference data and any maintained state. The half-open checkpoint
in the mixed subscription closes two of the four readers. The equivalent
single-reader checkpoint leaves its sole reader open. Closed includes
ordinary query controls holding their previous answers, and subscription
controls after explicit closure. Released occurs after the local reader
scope returns, while the original database and initial model remain pinned.
The following post-collection medians are MiB across three processes.

| Readers | Phase | Physical direct / prepared / sub MiB | Live heap direct / prepared / sub MiB |
| --- | --- | --- | --- |
| union | before-load-gc | 39.78 / 39.78 / 39.77 | 25.88 / 26.07 / 25.75 |
| union | loaded-gc | 53.08 / 53.08 / 53.06 | 30.57 / 29.98 / 30.02 |
| union | active-gc | 53.19 / 53.16 / 53.16 | 31.23 / 30.97 / 32.16 |
| union | midpoint-gc | 87.06 / 69.69 / 69.39 | 36.20 / 36.75 / 40.15 |
| union | final-gc | 87.08 / 69.70 / 86.84 | 39.72 / 39.00 / 43.43 |
| union | half-open-gc | — / — / 86.84 | — / — / 43.43 |
| union | closed-gc | 87.08 / 69.70 / 86.84 | 39.71 / 39.00 / 39.30 |
| union | released-gc | 87.08 / 69.70 / 86.84 | 31.54 / 31.21 / 32.99 |
| mixed | before-load-gc | 39.80 / 39.77 / 39.77 | 25.84 / 25.79 / 25.76 |
| mixed | loaded-gc | 53.09 / 53.06 / 53.05 | 30.41 / 30.15 / 29.87 |
| mixed | active-gc | 68.67 / 68.66 / 62.06 | 37.84 / 37.55 / 35.01 |
| mixed | midpoint-gc | 103.81 / 100.75 / 102.80 | 58.47 / 54.04 / 58.90 |
| mixed | final-gc | 100.61 / 93.69 / 94.81 | 58.87 / 53.64 / 57.98 |
| mixed | half-open-gc | — / — / 94.81 | — / — / 57.57 |
| mixed | closed-gc | 98.77 / 93.69 / 94.81 | 58.87 / 53.64 / 55.26 |
| mixed | released-gc | 98.77 / 93.69 / 94.81 | 35.43 / 32.07 / 34.72 |

At 1,024 union the matched loaded footprint is near 53.1 MiB in all
modes. The subscription active heap is 32.16 MiB, versus prepared
30.97 MiB. Its final heap is 43.43 MiB versus 39.00 MiB prepared.
Closing the reader reduces in-use heap by 3.77 MiB median per process.
The subscription final physical footprint 86.84 MiB is comparable to
ordinary direct (87.08 MiB), and greater than prepared (69.70 MiB).
All three medians remain equal to their respective final values after
the reader scope returns. The subscription released heap 32.99 MiB is
above direct 31.54 and prepared 31.21 MiB, while setup and interleaved
allocation histories can affect conservative GC and retained runtime
state. This is an adverse released-heap and prepared-relative
footprint result in the single union case.

For mixed readers, the final in-use heap is 57.98 MiB subscribed,
versus 58.87 direct and 53.64 prepared. Explicit closing decreases
subscriber heap by 3.09 MiB median per process, and after scope release
it measures 34.72 MiB versus 35.43/32.07 MiB direct/prepared.
The final physical medians are 100.61/93.69/94.81 MiB. The
median process high-water (maximum of direct and external samples in
one process) is 103.86/103.83/103.69 MiB. Single-union high-water
medians are 87.08/69.70/86.84 MiB. Physical high water can persist
when closed states' live heap is released.

Setup-to-active cumulative allocation is 109.72/109.83/137.39 MiB
for union and 286.25/286.54/343.42 MiB for mixed. During the active-to-final
trace, subscription allocation is 5,016.21 MiB versus 25,456.65 MiB
prepared (-80.3%) for union, and 20,005.88 versus 63,694.91 MiB
(-68.6%) for mixed. These cumulative allocation deltas include the
model, receipt and answer verification, logging and repeated cached
reads. They measure churn over the whole instrumented trace. They
are distinct from the instantaneous physical and live-heap quantities.

All maintained-reader lifecycle runs have 102,808 bytes of exact-history
payload accounting at midpoint and 102,856 bytes at the final checkpoint.
Those counts are unchanged by closing the first half of mixed readers,
since the remaining maintained reader still holds the lease. The last
close reduces the accounted bytes to zero and exact coverage becomes
unavailable. The ordinary summary window remains. Direct and prepared controls
and the separate pull-only timing trace have zero exact-history bytes
throughout. These checks
exercise subscription close via the actual live connection and preserve
the old immutable values already returned to callers.

## Original Datalevin ordinary-query control

Three independent JVM processes replay the exact 128-post file-backed
union transaction schedule and validate every ordinary answer and receipt
against the native driver's generated fixture/reference. The checkout is
original Datalevin `cf77b26ea5c80812fe46612b1606043a3749dd71`, using
OpenJDK/GraalVM CE 25.0.2 with `-Xmx5g`. Each process primes compilation
with one full trace on a separate sacrificial store before opening a new
scored database. Both scored disk configurations disable WAL and use
engine-default remaining durability options. JVM and native compilation
and storage implementations differ. Datalevin is measured in a separate
window after the primary native study, with 270 scored ordinary queries
and 708 receipt-bearing writes. The compared Datalevin contract is an
ordinary answer and receipt-bearing transaction.

| Engine / mode | Poll median ms | Poll p95 ms | Poll p99 ms | Write median ms | Write p95 ms | Write p99 ms | Median summed service / 90-step trace ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Datalevin ordinary | 1.175 | 1.693 | 1.918 | 0.281 | 1.603 | 3.990 | 220.064 |
| Javelin ordinary | 5.833 | 7.317 | 7.759 | 0.218 | 1.155 | 2.347 | 629.295 |

Datalevin's ordinary query is faster than Javelin's ordinary query on
this disk fixture, with a greater observed median and tail receipt write
cost. Its per-process query medians are 1.170, 1.172 and 1.192 ms.
Per-process writer medians are 0.285, 0.274 and 0.285 ms. The subscription
benchmark separately measures maintained Javelin results with a complete
refresh report.

## Reproduction and evidence

Use an empty scratch destination and the repository's built DLMDB
native library as described in the [M59 reproduction](../../provenance/M59/README.md#reproduction-and-evidence).
The driver generates its own fixture and expected results. The final
M62 source matches the archived manifest. Restore the prior full-diff
source into a separate scratch tree with the archived reverse patch.
The native builds require Jank AOT and the memory driver/sampler use
Darwin `proc_pid_rusage`. The Datalevin control uses the original
checkout, a local JVM and dependencies. It replays the generated fixture.

```sh
scratch=target/jank/m62/reproduce
tools=benchmarks/subscriptions/M62/tools
evidence=benchmarks/subscriptions/M62/evidence
mkdir -p "$scratch/source" "$scratch/full-diff-source"
cp -R src "$scratch/source/"
cp -R src "$scratch/full-diff-source/"
gzip -dc "$evidence/restore-full-diff.patch.gz" > "$scratch/full-diff.patch"
(cd "$scratch/full-diff-source" && patch -p1 < ../full-diff.patch)
sh "$tools/build.sh" "$scratch/source/src" "$scratch/build"
sh "$tools/build.sh" "$scratch/full-diff-source/src" "$scratch/full-diff-build"
python3 -B "$tools/score.py" "$scratch/build/m62-bench" "$scratch/timing" --suite timing --rounds 3 --legacy-full "$scratch/full-diff-build/m62-bench"
python3 -B "$tools/score.py" "$scratch/build/m62-bench" "$scratch/memory" --suite memory --rounds 3
python3 -B "$tools/score_datalevin.py" "$scratch/build/m62-bench" ../datalevin "$scratch/datalevin" --rounds 3
```

The clean builds require no object seed. The measured builds reused
byte-identical unaffected Jank objects with the [M51 seed tool](../../authorization/M51/tools/seed.py).
The [archive script](tools/pack.py) verifies the original measured
source and binary, original seed records and native/Datalevin trace
alignment. All primary observations use the same Apple M4 Pro host
(24 GB, macOS 27.0.1, Jank AOT `-O 3`). Raw observations retain the
process-level clocks and route/receipt counts. Datalevin JVM stderr is
omitted from the raw archive because a runtime deprecation warning
contains the original host checkout path. Numeric output and replay
fixtures are preserved byte-for-byte.

- [Primary timing samples](evidence/timing.json.gz), [medians and tails](evidence/timing-medians.json.gz), [amortization](evidence/timing-amortization.json.gz)
- [Prior full-diff control](evidence/legacy-full.json.gz), [medians](evidence/legacy-full-medians.json.gz), [raw captures](evidence/legacy-full-raw.tar.gz), [prior source manifest](evidence/source-full-diff.sha256), [reverse patch](evidence/restore-full-diff.patch.gz)
- [Lifecycle phases](evidence/memory.json.gz) and [medians](evidence/memory-medians.json.gz)
- [Datalevin ordinary polling control](evidence/datalevin.json.gz), [all primary raw captures including replay fixture](evidence/raw.tar.gz)
- [Final build](evidence/build.json), [source](evidence/source.sha256), [tools](evidence/tools.sha256), [prior full-diff build](evidence/build-full-diff.json)
