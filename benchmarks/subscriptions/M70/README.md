# M70 · Updating a nested pull under live authorization

Can a subscription reuse the rest of a screen after one visible field
changes? This study compares M69 with [M70's updates to authorized views](../../../doc/adr/0083-detached-view-transitions.md).
Both versions descend from M68 at `2f72a7171a61a67827fa6b1a6f19927697f926d2`.

## Final results

With 10,000 visible children, manually refreshing one changed authorized leaf
took **0.312 ms**, down from 804.855 ms. Allocated bytes fell from 1,094,623
KiB (about 1.04 GiB) to 479 KiB. M70 preserved the identity of all 9,999
unchanged child maps and 9,089 unchanged detail maps. A hidden leaf edit
took 0.162 ms to refresh, down from 720.543 ms, with an identical answer
and unchanged private version on both engines.

The full sequence of writes and manual refreshes took 19.9%, 39.0% and 41.2% less time
at 100, 1,000 and 10,000 visible children respectively. At 10,000 children,
the transfer and membership changes still took around 382–397 ms each,
with around 792 MiB of cumulative allocation each. Restoring access
took 1,004 ms, up from 862 ms. Allocation during bulk refreshes remained
above 1.57 GiB. Startup also rose from 1,640 to 1,879 ms.

With automatic delivery at 1,000 children, the time from starting a
visible edit to entering the callback fell from 14.344 to 0.432 ms.
The full sequence took 287.292 ms, down from 374.791 ms. Restoring
access and updating all children took longer.

Retaining eight old answers at 10,000 children added about 0.50 MiB to M70's
active heap, down from 24.88 MiB. The loaded and active heaps grew markedly,
and sampled physical peak increased from 282.66 to 386.06 MiB. After release
the collected heap was 0.63 MiB above its own initial checkpoint. These
memory comparisons have one process per arm and substantial absolute
differences in starting heaps.

## Matched workload

The [driver](tools/m70_bench.jank) uses M69's scalar nested pull over reverse
child references, missing detail references and missing attributes. The live
policy grants two groups access to the watched root, restricts child/detail
facts by group, and includes approximately 10% additional hidden children.
Each cycle performs a visible leaf edit, a hidden leaf edit, a child/detail
permission transfer away and back, a membership move away and back, root
scope revocation, scope restoration and a dense edit. An independent
plain-map model checks the full authorized value. The full receipt and subscription value are checked after every edit.
Every manual refresh and each visible automatic callback must return the
exact private version and report.
Manual cases also check a fresh authorized query at every step, alongside
the unchanged previous answer. A hidden write leaves the private version
and result object identical.

The manual timings use three fresh alternating process pairs at 100 and
1,000 children, each with one warmup and three measured cycles. At
10,000 children two pairs each perform one warmup and two measured cycles,
to bound the long large-case execution. Automatic delivery at 1,000 uses
two pairs, one warmup and two scored cycles per process. Memory is measured
separately with one pair at 1,000 and 10,000 children, retaining eight older
answers and releasing the subscription/handle.

Manual refresh clocks include report construction. Automatic clocks measure
from write start to callback entry for visible changes, with the next
visible report checking that the hidden write was correctly coalesced
without notification. Hidden automatic steps carry the writer clock only.
Fresh query validation is deferred to the next visible barrier on these
steps, so it cannot race the hidden worker. Reference and callback
checks occur outside service clocks. Manual service adds write and refresh
times, while automatic service uses the maximum of write and delivery
clocks. Allocation measures Boehm cumulative allocated bytes across
refresh or the full automatic interaction, and fresh-query allocation
is recorded separately. P99 uses nearest rank, and complete service totals
are medians over fresh processes. Large cells and phase tails have few
observations, so individual clocks and memory differences need care.

### Manual timing

Paired values in the tables below show M69 followed by M70.

| Children | Processes/arm | Scored polls/arm | M69/M70 complete service (ms) | Startup (ms) | Startup allocated (MiB) | Write median/p99 (ms), M69 then M70 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 3 | 81 | 47.941 / 38.390 | 3.613 / 3.636 | 8.92 / 9.02 | 0.087 / 2.815, 0.082 / 2.851 |
| 1000 | 3 | 81 | 584.687 / 356.869 | 39.732 / 37.454 | 91.58 / 92.21 | 0.147 / 24.948, 0.147 / 23.271 |
| 10000 | 2 | 36 | 13839.067 / 8140.310 | 1640.472 / 1879.496 | 1600.89 / 1609.73 | 0.226 / 437.254, 0.235 / 357.097 |

| Children | Phase | Refresh/delivery median (ms) | P99 (ms) | Fresh q median (ms) | Refresh/interaction allocated median (KiB) | Fresh q allocated (KiB) | Equal children | Shared children M69/M70 | Equal details | Shared details M69/M70 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | visible-leaf | 0.931 / 0.170 | 1.252 / 0.218 | 0.859 / 0.966 | 3815.83 / 473.09 | 3437.62 / 3437.67 | 99 | 0 / 99 | 89 | 0 / 89 |
| 100 | hidden-leaf | 0.933 / 0.108 | 2.675 / 0.128 | 0.815 / 0.830 | 3762.84 / 336.94 | 3438.89 / 3438.19 | 100 | 100 / 100 | 90 | 90 / 90 |
| 100 | transfer-away | 0.923 / 0.243 | 2.558 / 0.290 | 0.807 / 0.803 | 3760.92 / 810.72 | 3351.98 / 3349.89 | 99 | 0 / 99 | 89 | 0 / 89 |
| 100 | transfer-back | 0.917 / 0.295 | 1.098 / 2.150 | 0.893 / 0.871 | 3889.98 / 973.59 | 3437.14 / 3441.50 | 99 | 0 / 99 | 89 | 0 / 89 |
| 100 | move-away | 0.932 / 0.202 | 2.604 / 0.300 | 0.795 / 0.803 | 3759.00 / 774.33 | 3357.42 / 3351.31 | 99 | 0 / 99 | 89 | 0 / 89 |
| 100 | move-back | 0.983 / 0.232 | 2.462 / 1.842 | 0.805 / 0.880 | 3843.67 / 857.67 | 3441.59 / 3437.31 | 99 | 0 / 99 | 89 | 0 / 89 |
| 100 | revoke | 0.160 / 0.206 | 0.198 / 0.253 | 0.048 / 0.056 | 501.50 / 577.45 | 146.34 / 149.19 | 0 | 0 / 0 | 0 | 0 / 0 |
| 100 | restore | 3.472 / 3.850 | 3.645 / 4.402 | 0.826 / 0.841 | 9079.08 / 9173.56 | 3437.67 / 3433.56 | 0 | 0 / 0 | 0 | 0 / 0 |
| 100 | dense | 2.939 / 4.561 | 4.463 / 4.876 | 0.796 / 0.895 | 12028.84 / 12282.50 | 3438.17 / 3438.39 | 10 | 0 / 10 | 0 | 0 / 0 |
| 1000 | visible-leaf | 14.486 / 0.229 | 15.192 / 0.288 | 14.001 / 13.306 | 39658.89 / 472.62 | 39276.95 / 39282.58 | 999 | 0 / 999 | 908 | 0 / 908 |
| 1000 | hidden-leaf | 13.854 / 0.138 | 15.545 / 0.157 | 13.442 / 13.072 | 39602.84 / 339.25 | 39282.36 / 39279.00 | 1000 | 1000 / 1000 | 909 | 909 / 909 |
| 1000 | transfer-away | 13.700 / 1.672 | 14.788 / 4.622 | 13.641 / 15.354 | 39636.34 / 10871.97 | 39225.31 / 39226.30 | 999 | 0 / 999 | 908 | 0 / 908 |
| 1000 | transfer-back | 14.024 / 1.588 | 19.468 / 4.989 | 14.328 / 14.018 | 39732.41 / 11009.14 | 39278.91 / 39280.55 | 999 | 0 / 999 | 908 | 0 / 908 |
| 1000 | move-away | 14.171 / 1.656 | 18.999 / 4.682 | 13.944 / 13.400 | 39630.06 / 10835.08 | 39222.75 / 39226.88 | 999 | 0 / 999 | 908 | 0 / 908 |
| 1000 | move-back | 14.132 / 1.606 | 15.037 / 4.479 | 13.957 / 13.868 | 39685.95 / 10891.28 | 39281.86 / 39282.59 | 999 | 0 / 999 | 908 | 0 / 908 |
| 1000 | revoke | 0.234 / 0.264 | 0.275 / 0.295 | 0.065 / 0.093 | 505.88 / 579.73 | 142.47 / 146.73 | 0 | 0 / 0 | 0 | 0 / 0 |
| 1000 | restore | 36.568 / 38.161 | 41.374 / 39.766 | 13.666 / 13.826 | 94258.86 / 94890.47 | 39269.89 / 39274.69 | 0 | 0 / 0 | 0 | 0 / 0 |
| 1000 | dense | 48.139 / 53.884 | 50.335 / 55.160 | 14.410 / 14.140 | 124080.67 / 128044.23 | 39282.70 / 39280.55 | 91 | 0 / 91 | 0 | 0 / 0 |
| 10000 | visible-leaf | 804.855 / 0.312 | 1228.653 / 0.325 | 755.350 / 678.827 | 1094622.70 / 479.24 | 1094244.01 / 1094247.89 | 9999 | 0 / 9999 | 9089 | 0 / 9089 |
| 10000 | hidden-leaf | 720.543 / 0.162 | 1005.189 / 0.170 | 740.775 / 633.630 | 1094568.22 / 336.56 | 1094240.19 / 1094241.77 | 10000 | 10000 / 10000 | 9090 | 9090 / 9090 |
| 10000 | transfer-away | 743.766 / 397.179 | 819.202 / 527.409 | 763.382 / 491.059 | 1094389.08 / 810630.15 | 1093976.07 / 1093977.52 | 9999 | 0 / 9999 | 9089 | 0 / 9089 |
| 10000 | transfer-back | 693.371 / 396.484 | 836.180 / 465.857 | 757.051 / 438.947 | 1094694.17 / 810990.32 | 1094244.46 / 1094244.45 | 9999 | 0 / 9999 | 9089 | 0 / 9089 |
| 10000 | move-away | 736.297 / 381.890 | 840.454 / 422.482 | 750.189 / 523.427 | 1094390.07 / 810602.82 | 1093982.02 / 1093979.05 | 9999 | 0 / 9999 | 9089 | 0 / 9089 |
| 10000 | move-back | 743.412 / 387.830 | 927.200 / 435.726 | 748.455 / 484.774 | 1094647.38 / 810866.66 | 1094242.36 / 1094246.02 | 9999 | 0 / 9999 | 9089 | 0 / 9089 |
| 10000 | revoke | 0.293 / 0.293 | 0.308 / 0.344 | 0.145 / 0.164 | 501.35 / 573.66 | 147.23 / 148.88 | 0 | 0 / 0 | 0 | 0 / 0 |
| 10000 | restore | 861.648 / 1004.006 | 1343.327 / 1166.404 | 549.043 / 558.048 | 1645355.95 / 1654395.84 | 1094234.90 / 1094234.49 | 0 | 0 / 0 | 0 | 0 / 0 |
| 10000 | dense | 1148.318 / 1119.682 | 1274.439 / 1230.737 | 699.737 / 500.623 | 1645348.99 / 1654399.55 | 1094232.12 / 1094234.02 | 910 | 0 / 0 | 0 | 0 / 0 |

| Children | M69 process service (ms) | M70 process service (ms) |
| --- | --- | --- |
| 100 | 51.007, 47.941, 46.586 | 38.390, 38.492, 32.191 |
| 1000 | 584.687, 522.239, 605.985 | 376.880, 353.002, 356.869 |
| 10000 | 15334.173, 12343.961 | 8110.557, 8170.064 |

### Automatic delivery

| Children | Processes/arm | Scored polls/arm | M69/M70 complete service (ms) | Startup (ms) | Startup allocated (MiB) | Write median/p99 (ms), M69 then M70 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1000 | 2 | 36 | 374.791 / 287.292 | 43.600 / 53.194 | 91.56 / 92.19 | 0.156 / 22.771, 0.155 / 22.565 |

| Children | Phase | Refresh/delivery median (ms) | P99 (ms) | Fresh q median (ms) | Refresh/interaction allocated median (KiB) | Fresh q allocated (KiB) | Equal children | Shared children M69/M70 | Equal details | Shared details M69/M70 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1000 | visible-leaf | 14.344 / 0.432 | 15.113 / 0.451 | 12.983 / 17.178 | 39773.95 / 586.93 | 39279.57 / 39278.41 | 999 | 0 / 999 | 908 | 0 / 908 |
| 1000 | transfer-away | 25.332 / 3.795 | 25.878 / 5.731 | 13.680 / 15.415 | 69655.15 / 11056.55 | 39227.80 / 39225.92 | 999 | 0 / 999 | 908 | 0 / 908 |
| 1000 | transfer-back | 13.777 / 2.260 | 14.446 / 6.313 | 13.117 / 16.540 | 39920.95 / 11194.69 | 39275.01 / 39275.41 | 999 | 0 / 999 | 908 | 0 / 908 |
| 1000 | move-away | 13.957 / 4.158 | 14.834 / 7.213 | 13.771 / 16.712 | 39790.20 / 10985.85 | 39225.55 / 39221.66 | 999 | 0 / 999 | 908 | 0 / 908 |
| 1000 | move-back | 13.246 / 1.925 | 13.934 / 5.099 | 13.291 / 15.852 | 39844.54 / 11039.07 | 39280.52 / 39282.16 | 999 | 0 / 999 | 908 | 0 / 908 |
| 1000 | revoke | 0.428 / 0.464 | 0.446 / 0.478 | 0.093 / 0.114 | 611.81 / 689.73 | 147.34 / 143.57 | 0 | 0 / 0 | 0 | 0 / 0 |
| 1000 | restore | 38.065 / 46.517 | 39.288 / 56.329 | 14.009 / 15.412 | 94389.01 / 95014.10 | 39275.70 / 39271.66 | 0 | 0 / 0 | 0 | 0 / 0 |
| 1000 | dense | 67.882 / 78.590 | 71.111 / 91.495 | 15.163 / 16.285 | 164842.93 / 168809.95 | 39279.02 / 39282.54 | 91 | 0 / 91 | 0 | 0 / 0 |

| Children | M69 process service (ms) | M70 process service (ms) |
| --- | --- | --- |
| 1000 | 373.505, 376.076 | 297.343, 277.241 |

### Retained memory

| Children | Peak physical | Loaded heap | Active heap | Eight old answers retained | Active-only heap | Closed heap | Released heap | Released delta |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1000 | 71.83 / 89.14 | 39.00 / 44.54 | 44.89 / 56.01 | 46.42 / 56.29 | 45.99 / 56.24 | 39.25 / 44.86 | 39.25 / 44.86 | 0.25 / 0.32 |
| 10000 | 282.66 / 386.06 | 83.90 / 151.91 | 122.18 / 224.88 | 147.06 / 225.38 | 135.62 / 225.38 | 120.52 / 152.54 | 120.52 / 152.54 | 36.62 / 0.63 |

All memory columns use MiB, with heap checkpoints after explicit collection.
The memory driver retains both old answer objects and plain reference
model versions until the old-answer check, so the retained increment includes
the validation harness as well as the answers. The baseline also exhibits
a larger difference between its loaded and released checkpoints at 10,000
children. A single collection and one process cannot establish whether that
difference persists across repeated runs.

## Reproduction

These runs use jank 0.1-alpha with `-O 3` on an Apple M4 Pro (14 cores,
24 GiB memory). The builds use the same companion entrypoint. Reconstruct
both frozen source trees from their cumulative M68 patches. Optional
incremental seeding uses the existing M69 final native build and validates
reused object bytes. A clean clone can omit both seed commands after
building the normal DLMDB dependency.

```sh
scratch=target/jank/m70/reproduce
tools=benchmarks/subscriptions/M70/tools
old=target/jank/m69/sol/final-build
mkdir -p "$scratch/baseline-source" "$scratch/final-source"
git archive 2f72a7171a61a67827fa6b1a6f19927697f926d2 src | tar -xf - -C "$scratch/baseline-source"
git archive 2f72a7171a61a67827fa6b1a6f19927697f926d2 src | tar -xf - -C "$scratch/final-source"
gzip -dc benchmarks/subscriptions/M69/evidence/m69-source.patch.gz > "$scratch/m69.patch"
gzip -dc benchmarks/subscriptions/M70/evidence/m70-source.patch.gz > "$scratch/m70.patch"
git apply --directory="$scratch/baseline-source" "$scratch/m69.patch"
git apply --directory="$scratch/final-source" "$scratch/m70.patch"
python3 -B benchmarks/authorization/M51/tools/seed.py "$scratch/baseline-source/src" "$scratch/baseline-source/src" "$old" "$scratch/baseline-build"
python3 -B benchmarks/authorization/M51/tools/seed.py "$scratch/baseline-source/src" "$scratch/final-source/src" "$old" "$scratch/final-build"
sh benchmarks/subscriptions/M69/tools/build.sh "$scratch/baseline-source/src" "$scratch/baseline-build" m70-bench "$PWD/$tools"
sh benchmarks/subscriptions/M69/tools/build.sh "$scratch/final-source/src" "$scratch/final-build" m70-bench "$PWD/$tools"
baseline="$scratch/baseline-build/m70-bench"
candidate="$scratch/final-build/m70-bench"
python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/timing" --suite timing --rounds 3 --large-rounds 2 --baseline-source "$scratch/baseline-source/src"
python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/push" --suite push --rounds 2 --baseline-source "$scratch/baseline-source/src"
python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/memory" --suite memory --rounds 1 --baseline-source "$scratch/baseline-source/src"
python3 -B "$tools/tables.py" "$scratch"
```

## Evidence

- [Native build identities](evidence/build.json), [M69 source manifest](evidence/source-m69.sha256), [M70 source manifest](evidence/source-m70.sha256), [tool hashes](evidence/tools.sha256), [cumulative M70 patch](evidence/m70-source.patch.gz).
- [Manual timing](evidence/timing.json.gz), [automatic delivery](evidence/push.json.gz), and [retained memory and release](evidence/memory.json.gz).
- [Raw numeric recordings and memory samples](evidence/raw.tar.gz).

All 24 measured native processes verify 680 receipts and authorized answer
transitions, including warmups, and 608 visible changes. Hidden automatic
steps verify the unchanged cached result and callback silence through the
next visible barrier. The source patch reconstructed all 117
frozen M70 modules. All 32 raw archive members matched the scratch recordings
byte-for-byte. The archived build records verify unchanged seed object bytes.
