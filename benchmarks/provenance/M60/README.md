# M60 indexed differential provenance

One customer changed regions, moving eight of 4,096 invoices between
groups. With exact changes available, refreshing an existing proof
graph and explaining the difference took **0.52 ms** with the M60
index, down from 99.76 ms on M59. For packed proofs the time fell
from 462.34 to **1.33 ms**. The reader decoded eight old proofs and
eight new ones.

Building the packed index cost 203 ms. With all preparation included,
that first comparison took **338 ms**, slightly longer than a fresh
explanation on the default M60 build (307 ms). Keeping the index is
most useful for repeated small edits. Large changes and gaps in change
tracking required a rebuild, which cost more with the index. We also
observed a higher process footprint for packed proofs with indexing off.
[M61](../M61/README.md) measures memory before and after comparison
and separates the cost of checking the answers.

[ADR-0073](../../../doc/adr/0073-reuse-unchanged-proofs.md) describes
the optional reader. For each root entity it records which facts
contribute to the query. It counts how many roots use each fact and
how many proofs support each group. A refresh from the indexed state
can then update those counts by inspecting only the affected roots.

## Matched fixture and clocks

The [shared driver](tools/m60_bench.jank) is built against exact M59
source (`563c8630`) and frozen M60. It uses the unchanged
[M59 fixture](../M59/tools/m59_fixture.jank) and
[oracle](../M59/tools/m59_bench.jank) for 12 scenarios. Both database
values are pinned, and both are independently read back after
comparisons. The model checks endpoint answers, rows, positive support
multiplicity differences, proof multisets, contributing facts, actual
endpoint fact changes and group summaries with minimum ties.
In addition, every indexed arm checks the before and after reader's
per-root fact sets, contributor reference counts, and group proof totals
against independent indexes constructed directly from the model.
This oracle data is prepared outside timing and allocated for all three
configurations, including baseline and default.

The scenarios include group region edits, dense edits, proof swaps,
membership, duplicate support, a tied winner and its final removal,
updates to one wide root, an actual A→B→A roundtrip, same-revision and a
33-publication expired interval. The untracked upstream control never
enables the exact tracker. The tracked controls acquire it explicitly
before fixture edits. Packed and DAG forms are both represented, and
a 4,096-invoice upstream case scales the small eight-root change
beyond the 1,024-invoice matrix.

We run matched process triplets in four rotated orders. Each case
has M59 baseline, M60 default (no indexed reader), and M60 opt-in
indexed configurations, with identical four arm orders. Every arm
appears at each position once per case. Config order and case order
also rotate. The timed steps end with the eager answer/explanation
and any next-reader state returned. All independent comparisons,
fixture generation, transaction publications and proof verification
run outside the clocks.

| Arm | Comparison clock | Separate setup clock(s) |
|---|---|---|
| Fresh | Complete endpoint explanation from two database values | Plan compilation |
| Pre-retained | Compare two independent retained states, or advance the indexed reader across that pair | Plan, old/new retained builds, old reader index if requested |
| Advance + compare | Refresh from a retained old state, then compare or advance the indexed reader | Plan, old retained build, old reader index if requested |
| Answer-only | Two ordinary query answers | None |

The indexed reader comparison clock includes the updated reader
state, including its construction on a full fallback. The default
and baseline paths prepare no extra reader. The result of a
comparison benefits from prior state only when that state is already
available. Complete measured totals include all setup clocks.
The ordinary answer pair returns results without explanatory proofs,
support, or contributor differences. It serves as the answer-only control.

### Work accounting

The opt-in indexed reader instruments distinct root IDs visited,
actual packed-root decode calls, proof-node traversal/canonical
cache misses and endpoint group-summary calls. Its initial index
construction also reports visited roots and basis keys indexed.
A direct indexed refresh reports its same update work in the returned
reader, so these counters are counted once. On a full fallback, the
comparator's measured work and the separate new-reader construction
work are both recorded and included in the comparison clock.

The normal M59 and M60 comparison entry points leave the instrumentation
off. Their derived root-visit count is the union of endpoint root IDs
because the contributor passes walk every endpoint. The comparator
decodes each unshared packed root when comparing expressions. It then
decodes every root at both endpoints to collect contributors. The derived count is
twice the sum of both endpoint root counts minus twice the shared-root
count, for packed states only. Group-summary calls are twice the number
of distinct group keys present across the two endpoints. The raw data
labels these derived counts `full-source`. Proof-node counts are absent
for those uninstrumented calls. Fact probes come from the actual
differential work reports in every configuration.

## Verified comparison results

All 204 timing processes pass the independent endpoint oracle, with
816 timed arms, 612 produced explanations and 136 opt-in reader
comparisons. Four process observations per configuration and case
provide the reported medians. The reader state and its original
retained snapshot remain intact when the next index is produced.
There are 68 indexed independently prepared comparisons, 56 indexed
direct refresh comparisons, and 12 indexed refresh fallbacks.

For the covered refreshes, the following table shows median combined
refresh and explanation clocks (ms), excluding setup. The reader
comparison itself includes updating its index. For the untracked,
dense and gap cases, the old state is followed by a full rebuild
and the indexed reader takes a full fallback route.

| Scenario | Invoices | History / representation | M59 advance + compare | M60 default | M60 indexed | Indexed route |
|---|---:|---|---:|---:|---:|---|
| upstream | 1024 | tracked, dag | 19.805 | 18.869 | 0.493 | indexed |
| upstream | 1024 | tracked, packed | 100.635 | 94.805 | 1.149 | indexed |
| upstream | 1024 | none, dag | 50.117 | 50.475 | 64.160 | full |
| upstream | 4096 | tracked, dag | 99.758 | 106.636 | 0.524 | indexed |
| upstream | 4096 | tracked, packed | 462.342 | 432.038 | 1.327 | indexed |
| support | 1024 | tracked, dag | 56.961 | 57.237 | 0.172 | indexed |
| proof | 1024 | tracked, dag | 20.147 | 20.853 | 0.126 | indexed |
| swap | 1024 | tracked, dag | 19.611 | 19.927 | 0.209 | indexed |
| membership | 1024 | tracked, dag | 10.261 | 10.744 | 0.944 | indexed |
| ties | 1024 | tracked, dag | 11.032 | 10.395 | 0.133 | indexed |
| last-winner | 1024 | tracked, dag | 10.732 | 10.854 | 0.210 | indexed |
| roundtrip | 1024 | tracked, dag | 18.479 | 19.742 | 0.222 | indexed |
| same-revision | 1024 | tracked, dag | 17.849 | 19.673 | 0.055 | indexed |
| wide | 1024 | tracked, dag | 52.127 | 52.031 | 29.820 | indexed |
| wide | 1024 | tracked, packed | 166.605 | 155.100 | 44.508 | indexed |
| dense | 1024 | tracked, dag | 59.846 | 61.032 | 75.277 | full |
| gap | 1024 | tracked, dag | 50.215 | 50.465 | 62.816 | full |

The sparse 1,024-invoice upstream DAG case falls from 19.805 ms
(M59) to 0.493 ms with an indexed reader (40× faster for the combined
refresh and explanation). At 4,096 invoices it falls from 99.758
to 0.524 ms. The packed 4,096-invoice case falls from 462.343
to 1.327 ms. Those comparisons assume the old retained state and
the indexed reader have already been built.

In the unchanged cases the reader avoids group summaries and
expression comparisons. The actual A→B→A roundtrip visits eight
affected roots whose packages remain identical. The same-revision
case visits zero. Both produce empty endpoint differences even
with a tracker present. One wide invoice still has 2,048 changed
root/basis entries, despite being one affected root. The combined
DAG clock falls from 52.127 to 29.820 ms, and the packed clock from
166.605 to 44.509 ms. The algorithm still has to describe all these
changed contributions.

For covered dense, expired-gap and untracked cases, the full fallback
correctly reconstructs the target reader. This increases the
comparison cost relative to an ordinary full comparison. At 1,024
invoices the indexed dense, gap and untracked advance clocks are
75.277, 62.817 and 64.160 ms against the M60 default 61.032,
50.465 and 50.475 ms respectively.

### What work was avoided

The following counts are for the same advance+compare samples.
Default full-path counts are source-derived and reader counts are
instrumented. The root/basis expression comparison counts and actual
fact probes are engine-reported on both paths. Group-summary work
counts endpoint summary calls. The two group summaries per touched
group in the indexed route use the retained group state and proof
counts.

| Case | Default / indexed visited roots | Default / indexed packed decodes | Default / indexed basis compares | Default / indexed group summaries | Indexed proof nodes | Actual fact probes |
|---|---:|---:|---:|---:|---:|---:|
| upstream 1024 dag | 1024 / 8 | 0 / 0 | 16 / 16 | 4 / 4 | 90 | 2 |
| upstream 1024 packed | 1024 / 8 | 2064 / 16 | 16 / 16 | 4 / 4 | 90 | 2 |
| upstream 4096 dag | 4096 / 8 | 0 / 0 | 16 / 16 | 4 / 4 | 90 | 2 |
| upstream 4096 packed | 4096 / 8 | 8208 / 16 | 16 / 16 | 4 / 4 | 90 | 2 |
| proof 1024 dag | 1024 / 1 | 0 / 0 | 1 / 1 | 2048 / 0 | 9 | 2 |
| support 1024 dag | 1024 / 1 | 0 / 0 | 2 / 2 | 4096 / 2 | 17 | 1 |
| membership 1024 dag | 528 / 16 | 0 / 0 | 16 / 16 | 1056 / 32 | 58 | 18 |
| roundtrip 1024 dag | 1024 / 8 | 0 / 0 | 0 / 0 | 4 / 0 | 0 | 0 |
| same-revision 1024 dag | 1024 / 0 | 0 / 0 | 0 / 0 | 4 / 0 | 0 | 0 |
| wide 1024 packed | 1024 / 1 | 2050 / 2 | 2048 / 2048 | 4 / 4 | 5129 | 2 |
| dense 1024 dag | 1024 / 1024 | 0 / 0 | 2048 / 2048 | 4 / 4 | 14848 | 256 |

For the 4,096 packed upstream case, the reader's 16 actual decode
calls represent eight old and eight new graphs. The default comparator
decodes 8,208 existing packages across its comparison and contributor
passes. The one-time reader build decodes all 4,096 old packages
and visits 20,480 proof nodes. The subsequent indexed comparison
visits 90 raw/canonical proof nodes at both 1,024 and 4,096 invoices.
The root expression comparison counts stay at 16 on both implementations.
The main gain is eliminating global contributor passes, basis and
group input rescans and unchanged packed decodes. Ordered result equality can still require
a full comparison of the sorted output (and comparing states retains
both endpoint answers).

For a fallback, the table's comparator work excludes constructing
the next reader, while the clock includes it. For example, dense
DAG fallback visits 1,024 comparator roots and then builds indexes
over the 1,024-root new state. Independent 4,096 packed endpoints
require 16,384 comparator decodes and 4,096 next-reader build decodes
inside the full comparison, with another 4,096 decodes in the
separate old-reader setup.

## Preparation cost and complete comparison workflows

The following clocks include the old/new retained builds when they
are needed. They use the M60 default and indexed configurations on
identical endpoint data. Reader index preparation is measured
separately, and the indexed comparison includes the next reader.
The complete column is a median of the full sum per observation,
so separate component medians can differ slightly when added.

| Scenario | Invoices / representation | Default old build / refresh / compare / complete ms | Indexed old build / reader build / refresh / compare / complete ms |
|---|---|---:|---:|
| upstream (tracked) | 1024 / dag | 16.379 / 0.559 / 17.968 / 35.506 | 14.829 / 8.790 / 0.248 / 0.240 / 23.747 |
| upstream (tracked) | 4096 / dag | 73.775 / 0.225 / 106.412 / 181.523 | 76.608 / 40.383 / 0.265 / 0.260 / 117.595 |
| upstream (tracked) | 1024 / packed | 28.242 / 0.336 / 94.469 / 123.150 | 31.421 / 47.264 / 0.375 / 0.773 / 79.016 |
| upstream (tracked) | 4096 / packed | 118.156 / 0.322 / 431.716 / 548.447 | 128.233 / 202.897 / 0.413 / 0.844 / 337.866 |
| wide (tracked) | 1024 / dag | 23.616 / 9.847 / 43.408 / 77.130 | 23.023 / 10.315 / 10.309 / 19.782 / 63.352 |
| wide (tracked) | 1024 / packed | 39.633 / 12.076 / 143.978 / 194.485 | 45.380 / 56.690 / 15.282 / 28.845 / 145.630 |
| support (tracked) | 1024 / dag | 35.019 / 0.090 / 57.148 / 93.088 | 34.117 / 18.395 / 0.105 / 0.069 / 52.077 |
| dense (tracked) | 1024 / dag | 15.977 / 18.819 / 41.943 / 77.975 | 15.758 / 6.521 / 20.406 / 55.422 / 98.287 |
| gap (tracked) | 1024 / dag | 15.039 / 17.009 / 33.554 / 65.010 | 15.423 / 9.462 / 15.831 / 47.105 / 86.897 |
| upstream (none) | 1024 / dag | 14.408 / 17.540 / 33.066 / 65.242 | 15.015 / 8.676 / 16.362 / 46.814 / 87.562 |

With the old state already available, the 4,096 packed reader's
additional setup is 202.897 ms, and the combined refresh and
comparison is 1.327 ms (individual process range 1.21–13.37 ms).
Including old retained construction, the complete indexed workflow
is 337.866 ms versus 548.45 ms complete for the same M60 default
retained workflow. A fresh two-snapshot explanation costs 315.28 ms
in the indexed process configuration. This one-off packed case
illustrates the index preparation tax, while repeated covered
comparisons can reuse the reader. At 1,024 and 4,096 invoices in DAG
representation, the complete indexed advance workflows also improve
materially (23.747 and 117.595 ms versus 35.51 and 181.52 ms default).

Comparing two independently prepared states is a distinct case.
They lack the direct-transition identity, so an indexed comparison
uses the full comparator and rebuilds a reader for the new state.

| Scenario | Invoices / representation | Default old build / new build / compare / complete ms | Indexed old build / new build / reader build / compare / complete ms |
|---|---|---:|---:|
| upstream | 1024 / dag | 13.610 / 15.579 / 30.961 / 59.787 | 13.673 / 15.132 / 7.224 / 45.927 / 83.959 |
| upstream | 4096 / dag | 63.585 / 79.643 / 164.066 / 302.452 | 74.959 / 72.399 / 39.453 / 248.173 / 430.666 |
| upstream | 1024 / packed | 28.832 / 29.944 / 191.312 / 249.624 | 28.884 / 30.027 / 45.423 / 248.228 / 352.673 |
| upstream | 4096 / packed | 139.219 / 145.575 / 929.683 / 1237.492 | 130.876 / 142.113 / 199.284 / 1157.509 / 1646.660 |

Every independent indexed pair is a full fallback. Its comparison
is slower than the default comparator in these workloads because it
also measures full work and builds the next reader. For packed
4,096 the complete indexed fallback costs 1,646.660 ms versus
1,237.49 ms default. This is a real cost of using an indexed reader
with a pair lacking incremental lineage.

## Default controls on M59 and M60

The table reports all 17 matched case medians for the ordinary and
unindexed explanation pathways. Separate retained-pair construction
is the median per-process sum of compile and both retained build
clocks. Advance comparison was reported above, and its complete
clock here includes the old-state preparation.

| Scenario | Invoices / history / repr | Fresh M59 / M60 ms | Pair setup M59 / M60 ms | Pair compare M59 / M60 ms | Pair complete M59 / M60 ms | Advance complete M59 / M60 ms | Answer pair M59 / M60 ms |
|---|---|---:|---:|---:|---:|---:|---:|
| dense | 1024 / tracked / dag | 67.502 / 70.758 | 33.268 / 33.266 | 41.868 / 41.112 | 75.174 / 74.578 | 76.401 / 77.975 | 25.677 / 26.590 |
| gap | 1024 / tracked / dag | 60.585 / 59.532 | 30.790 / 29.356 | 30.559 / 31.566 | 60.983 / 61.365 | 65.217 / 65.010 | 26.515 / 24.676 |
| last-winner | 1024 / tracked / dag | 24.843 / 25.873 | 17.107 / 15.666 | 13.541 / 15.259 | 30.648 / 30.182 | 19.220 / 18.348 | 8.220 / 6.549 |
| membership | 1024 / tracked / dag | 25.922 / 26.467 | 14.855 / 16.627 | 11.832 / 12.545 | 26.506 / 29.172 | 17.958 / 19.671 | 6.187 / 6.629 |
| proof | 1024 / tracked / dag | 52.362 / 51.513 | 24.731 / 24.639 | 26.616 / 27.064 | 51.724 / 52.172 | 32.141 / 31.779 | 12.306 / 11.761 |
| roundtrip | 1024 / tracked / dag | 60.178 / 59.075 | 29.163 / 28.338 | 31.327 / 31.155 | 60.489 / 59.511 | 34.017 / 34.804 | 27.102 / 26.776 |
| same-revision | 1024 / tracked / dag | 59.818 / 60.272 | 28.391 / 28.345 | 30.404 / 31.425 | 59.480 / 59.798 | 32.374 / 34.265 | 26.404 / 26.169 |
| support | 1024 / tracked / dag | 151.725 / 150.760 | 64.913 / 62.998 | 87.085 / 88.630 | 154.185 / 150.944 | 92.022 / 93.088 | 66.278 / 66.739 |
| swap | 1024 / tracked / dag | 60.901 / 60.557 | 27.994 / 29.564 | 31.907 / 31.650 | 59.720 / 61.508 | 34.104 / 36.026 | 26.880 / 26.837 |
| ties | 1024 / tracked / dag | 25.772 / 25.631 | 15.920 / 14.774 | 13.710 / 14.464 | 29.636 / 29.608 | 19.189 / 18.939 | 7.965 / 7.887 |
| upstream | 1024 / none / dag | 58.807 / 59.342 | 28.526 / 28.740 | 31.193 / 31.271 | 60.300 / 60.391 | 65.264 / 65.242 | 25.303 / 25.316 |
| upstream | 1024 / tracked / dag | 61.550 / 61.775 | 28.330 / 29.279 | 30.634 / 30.961 | 58.885 / 59.787 | 35.029 / 35.506 | 26.423 / 27.296 |
| upstream | 1024 / tracked / packed | 60.696 / 59.096 | 59.124 / 59.611 | 186.316 / 191.312 | 245.440 / 249.624 | 129.239 / 123.150 | 26.263 / 25.541 |
| upstream | 4096 / tracked / dag | 333.779 / 342.938 | 162.915 / 143.316 | 167.931 / 164.066 | 334.878 / 302.452 | 192.426 / 181.523 | 121.701 / 125.150 |
| upstream | 4096 / tracked / packed | 322.488 / 307.381 | 290.224 / 284.872 | 916.899 / 929.683 | 1209.294 / 1237.492 | 603.348 / 548.447 | 128.991 / 124.585 |
| wide | 1024 / tracked / dag | 101.794 / 106.550 | 48.605 / 48.795 | 58.592 / 59.728 | 107.198 / 109.337 | 79.539 / 77.130 | 36.132 / 35.254 |
| wide | 1024 / tracked / packed | 103.231 / 103.681 | 87.002 / 87.192 | 246.794 / 241.990 | 335.601 / 329.375 | 207.299 / 194.485 | 35.796 / 35.111 |

Across those cases, the median M60/M59 case ratio is 1.004 for
fresh comparison, 1.017 for pre-retained comparison, 1.007 for
advance plus comparison, and 0.990 for the answer pair. Three
pre-retained and three advance comparison case medians exceed the
M59 median by more than 5%. For complete pre-retained and complete
advance workflows the median case ratios are 1.005 and 0.997
respectively, with one and three individual cases above +5%.
The median case ratios for old and new prep within the default
retained pair are 0.987 and 1.002. Membership's full pair median
increases from 26.507 to 29.172 ms (+10.1%). The largest comparison
increase is last-winner's pre-retained 13.542 to 15.259 ms.

Refresh-only timings have smaller absolute intervals and more
relative variation. For upstream DAG at 1,024, baseline refresh-only
median is 0.1845 ms versus 0.5595 ms M60 default. Individual M59
clocks range from 0.166 to 0.207 ms, and M60 clocks are
0.907, 0.186, 2.351 and 0.212 ms in rotation order. These two
longer M60 observations influence its median, while the complete
refresh and comparison improves from 19.805 to 18.869 ms.
The same-revision default refresh and comparison rises from
17.849 to 19.673 ms (+10.2%), with overlapping four-process ranges.
The small refresh-only clock there increases from roughly 12 to
17 microseconds. The observations include runtime and scheduling
variation. The reported per-case differences remain visible.

## Isolated physical footprint and reader index tax

Fifty-four isolated processes pass identical output and index checks.
Three fresh process rounds compare baseline, default and indexed for
each of six fixture/arm combinations. The fixture keeps two endpoint
database values, independent oracle and both old/current retained states
alive. Indexed runs also retain both old/current readers. GC heap
checkpoints are taken before work, after setup and after the verified
outcome. Physical footprint is sampled via Darwin `proc_pid_rusage`,
with the final five samples' median at a 200 ms post-work plateau.
GC and sampling pauses occur outside the clocks.

The table reports medians in MiB in M59 baseline / M60 default /
M60 indexed order. Setup and final heap deltas are relative to the
same process's pre-work heap checkpoint. The setup checkpoint includes
the reader build for indexed arms and the two retained states in the
independent-pair arm. Advance setup holds only the old state and
optional old reader.

| Invoices / repr | Arm | Physical plateau | Sampled peak | Setup heap delta | Final heap delta |
|---|---|---:|---:|---:|---:|
| 1024 / dag | advance | 86.14 / 86.20 / 86.36 | 86.14 / 86.20 / 86.36 | 8.20 / 7.77 / 9.53 | 8.70 / 8.32 / 10.41 |
| 1024 / dag | retained | 87.03 / 87.11 / 103.36 | 87.03 / 87.11 / 103.36 | 11.21 / 11.38 / 13.54 | 12.85 / 12.66 / 16.01 |
| 4096 / dag | advance | 211.25 / 226.45 / 210.66 | 211.25 / 226.45 / 210.66 | 26.08 / 25.44 / 29.98 | 31.39 / 31.99 / 35.92 |
| 4096 / dag | retained | 244.75 / 244.70 / 275.84 | 244.83 / 244.77 / 275.84 | 38.71 / 43.46 / 44.23 | 44.19 / 48.32 / 62.30 |
| 4096 / packed | advance | 196.99 / 229.06 / 245.02 | 197.17 / 229.19 / 245.02 | 29.11 / 29.90 / 51.15 | 29.37 / 30.10 / 51.16 |
| 4096 / packed | retained | 232.70 / 266.49 / 361.88 | 232.78 / 266.49 / 361.88 | 46.71 / 42.89 / 63.96 | 47.20 / 43.91 / 123.62 |

At 1,024 DAG, advance setup heap delta grows from 7.77 MiB default
to 9.53 MiB indexed. Physical plateau changes from 86.20 to
86.36 MiB. The 4,096 DAG advance case has setup heap delta
25.44 to 29.98 MiB and final heap delta 31.99 to 35.92 MiB.
Its physical ranges overlap (default 191.77–226.70 MiB,
indexed 192.41–243.36 MiB). The reader can avoid large temporary proof
traversals after setup, while also retaining its fact and group indexes.

For the 4,096 packed advance, the index setup increases median
GC heap delta from 29.90 to 51.15 MiB. Its median final physical
footprint rises from 229.06 to 245.02 MiB, with ranges
197.08–229.34 and 209.55–245.05 MiB. The independently prepared
packed fallback must also construct the new reader. It has final
heap delta 123.62 MiB versus default 43.91 MiB and physical
footprint 361.88 MiB versus 266.49 MiB. This is a significant
memory cost of the fallback. Setup includes the old reader's
4,096 root-fact sets, 8,704 distinct contributor keys and two group
keys, before building the next reader. The indexed advance can
structurally share the unchanged index entries.

There is also an observed default packed process-footprint increase
relative to M59 at 4,096. Median physical plateau is 196.99 to
229.06 MiB (advance), where observed ranges overlap, and 232.70
to 266.49 MiB (independent pair), where ranges of 213.91–246.11
and 266.44–284.86 MiB are separated in these three observations.
GC heap deltas on the default independent-pair path decrease
slightly. Its absolute GC heap medians for M59/M60 are 87.38/72.20
MiB before work, 134.75/115.29 after setup, and 135.20/116.27
after work. For default advance those checkpoint pairs are
76.82/87.29, 103.30/120.00 and 103.45/120.25 MiB. The checkpoint
heap ranges overlap in each case. Physical sampler times are
process-relative, and the intermediate heap markers lack aligned
timestamps, so the physical difference cannot be assigned to a
particular phase. These whole-process observations include
allocator, pinned database, reference model and validation costs.

The larger index tax in packed form includes storing decoded fact
sets and counts even while retained proof expressions stay
compressed. The memory measures capture live GC heap estimates
and whole-process physical footprint, with only three fresh
processes per cell. They provide evidence of the index's additional
retention cost in this particular workload.

## Reproduction and archived evidence

Measurements use Jank `-O 3` on macOS, Apple M4 Pro with 24 GB RAM.
The baseline source exactly matches the committed M59 manifest and
the candidate matches final M60. The respective builds reuse 108
and 105 byte-identical, unaffected engine objects from M59. Both
executables use the same benchmark driver and independent oracle.
The small version-specific [adapters](tools) merely expose the
reader functions on M60, so the M59 build never references an index
API it lacks.

Use an empty scratch destination. Extract both versions from their
commits to preserve the reader layout used in this study. The fixture
is generated locally by the driver. It needs the repository's
DLMDB native library, as described in the prior
[M59 reproduction](../M59/README.md#reproduction-and-evidence).
The memory sampler is Darwin-specific.

```sh
scratch=target/jank/m60/reproduce
tools=benchmarks/provenance/M60/tools
mkdir -p "$scratch/m59-source" "$scratch/source"
git archive 563c8630 src | tar -x -C "$scratch/m59-source"
git archive a86bb681 src | tar -x -C "$scratch/source"
sh "$tools/build.sh" "$scratch/m59-source/src" "$scratch/m59-build" m59
sh "$tools/build.sh" "$scratch/source/src" "$scratch/build" m60
python3 -B "$tools/score.py" "$scratch/m59-build/m60-bench" "$scratch/build/m60-bench" "$scratch/timings"
python3 -B "$tools/memory_score.py" "$scratch/m59-build/m60-bench" "$scratch/build/m60-bench" "$scratch/memory"
```

The clean build commands require no object seed. The
[archival tool](tools/pack.py) verifies the measured source manifests,
original object-seed records and executable hashes before packaging.
All timings include the original per-process order, configuration,
setup components, actual and documented source-derived work counters,
and completion markers.

- [Primary samples, clocks and diagnostic counters](evidence/timings.json.gz), [per-case medians](evidence/timings-medians.json.gz)
- [Isolated process footprint and heap observations](evidence/memory.json.gz)
- [Raw logs and native footprint samples](evidence/raw.tar.gz)
- [Build](evidence/build.json), [M59 source](evidence/source-m59.sha256), [M60 source](evidence/source-m60.sha256), [tool fingerprints](evidence/tools.sha256), [M59 objects](evidence/objects-m59.json), [M60 objects](evidence/objects-m60.json)

This study quantifies the cost and benefit of an optional
query-difference reader for small changes on retained states. The
covered sparse path avoids most proof traversal, decoding and group
work, while large basis changes and full rebuilds remain expensive.
The initial reader index and the packed fallback have measurable
space and preparation costs. Ordinary/default-path timing and
memory variation are retained as matched controls.
