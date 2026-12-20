# M69 · Updating one child in a nested pull

How much work does it take to refresh a screen when one child changes?
This benchmark compares M68 at `2f72a7171a61a67827fa6b1a6f19927697f926d2`
with [M69's nested pull tree](../../../doc/adr/0082-nested-pull-sharing.md).
The archived sources exclude the later M70 and M71 changes.

## Final results

At 10,000 children, changing one detail near the end of the list took
**0.092 ms to refresh**, down from 276.347 ms. M69 reused all 9,999
unchanged child maps and 9,089 unchanged detail maps. Allocation during
that refresh fell from 1,094,149 KiB (about 1.04 GiB) to 82.23 KiB.
Editing a detail near the middle gave a similar result.

The mixed workload took 60.2% less time at 100 children and 55.4% less
at 1,000. At 10,000 the median improved by only 5.0% and varied widely
between runs. Moving one child out took 330.123 ms, up from 294.382 ms.
Updating all children took 446.988 ms, up from 268.434 ms. Creating the
subscription went from 239.064 to 904.811 ms and allocated 1,076.21 MiB
in total, up from 960.80 MiB.

In one separate pair at 10,000 children, keeping eight previous answers
added 0.25 MiB to the active heap, down from 23.33 MiB. The subscription
itself retained more data. Active heap grew from 114.58 to 131.96 MiB and
peak physical footprint rose from 245.27 to 260.20 MiB. After release,
the heap returned close to its starting size in both builds.

With automatic delivery at 1,000 children, the median time from starting
a write near the end of the list to entering the callback fell from
12.084 to 0.238 ms. Across all edit types, p99 write time rose from
17.339 to 55.638 ms in this small sample of 30 writes per version.

## Matched edit trace and clock placement

The [driver](tools/m69_bench.jank) subscribes to a scalar pull on one watched
root using the reverse `:child/_parent` relation with ordered child maps. A
second root supports move-away and return. Every child contains `:db/id` and
`:child/name`, with a nested `:child/detail` pull of ID and value. Every
11th child has no detail reference and every 13th detail initially has no
value. The independent plain-map model accounts for those absent fields and
sorts children by entity ID. One cycle performs a late-leaf change, a
middle-leaf change, membership removal from the root, restoration and a dense
edit of all detail values. Both raw write receipts and the complete refresh
report are checked against the reference. Every edit also verifies the full
fresh `d/q`, cached answer and unchanged previous endpoint. Equal and identical
child/detail values are counted outside the measured operations.

Three fresh alternating pairs at each size run one warmup cycle and four
measured cycles at 100 and 1,000 children, or three measured cycles at 10,000.
Warmup receipts and results are verified, with clock rows excluded from scored
summaries. Startup and first fixture load are separate. Manual refresh clocks
and Boehm cumulative allocated-byte counters bracket `d/refresh!`, including
report construction. Fresh query clocks and allocation are measured separately.
Complete service sums the actual write receipt and refresh clocks. Operation
p99 uses nearest rank within each pooled cell and complete service totals use
medians over fresh processes. All clocks and allocation units are shown in
ms/KiB/MiB as labeled.

| Children | Processes/arm | Scored polls/arm | M68/M69 complete service (ms) | Startup (ms) | Startup allocated (MiB) | Write median/p99 (ms), M68 then M69 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 3 | 60 | 34.327 / 13.665 | 0.882 / 1.119 | 2.42 / 3.52 | 0.090 / 2.778, 0.075 / 2.654 |
| 1000 | 3 | 60 | 356.928 / 159.121 | 9.578 / 12.917 | 27.71 / 38.94 | 0.134 / 18.577, 0.136 / 23.167 |
| 10000 | 3 | 45 | 4713.833 / 4478.537 | 239.064 / 904.811 | 960.80 / 1076.21 | 0.205 / 384.956, 0.197 / 315.924 |

| Children | Phase | Refresh/delivery median (ms) | P99 (ms) | Fresh q median (ms) | Refresh/interaction allocated median (KiB) | Fresh q allocated (KiB) | Equal children | Shared children M68/M69 | Equal details | Shared details M68/M69 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | leaf-last | 0.867 / 0.045 | 2.248 / 0.069 | 0.938 / 0.909 | 3347.14 / 89.85 | 3411.26 / 3413.75 | 99 | 0 / 99 | 89 | 0 / 89 |
| 100 | leaf-middle | 0.975 / 0.043 | 2.455 / 0.066 | 0.855 / 0.925 | 3345.09 / 86.74 | 3415.27 / 3412.85 | 99 | 0 / 99 | 89 | 0 / 89 |
| 100 | move-away | 0.797 / 0.115 | 2.496 / 1.288 | 1.518 / 0.872 | 3253.30 / 360.31 | 3327.96 / 3331.44 | 99 | 0 / 99 | 89 | 0 / 89 |
| 100 | move-back | 0.860 / 0.115 | 2.517 / 0.176 | 0.854 / 0.882 | 3341.74 / 445.24 | 3413.45 / 3416.28 | 99 | 0 / 99 | 89 | 0 / 89 |
| 100 | dense | 1.464 / 0.868 | 3.474 / 2.203 | 1.553 / 0.892 | 5536.15 / 2970.11 | 3414.87 / 3412.19 | 10 | 0 / 10 | 0 | 0 / 0 |
| 1000 | leaf-last | 12.358 / 0.071 | 14.213 / 0.083 | 11.690 / 14.344 | 39186.81 / 88.98 | 39252.98 / 39255.89 | 999 | 0 / 999 | 908 | 0 / 908 |
| 1000 | leaf-middle | 12.085 / 0.076 | 13.944 / 0.086 | 11.406 / 14.966 | 39184.22 / 86.75 | 39253.30 / 39256.79 | 999 | 0 / 999 | 908 | 0 / 908 |
| 1000 | move-away | 11.575 / 3.321 | 13.532 / 4.021 | 11.476 / 15.220 | 39119.56 / 10416.60 | 39200.41 / 39198.09 | 999 | 0 / 999 | 908 | 0 / 908 |
| 1000 | move-back | 11.505 / 3.388 | 13.998 / 3.888 | 11.592 / 15.056 | 39179.20 / 10478.39 | 39254.30 / 39252.79 | 999 | 0 / 999 | 908 | 0 / 908 |
| 1000 | dense | 22.116 / 15.661 | 22.968 / 18.774 | 12.729 / 15.342 | 61443.62 / 36074.62 | 39252.30 / 39251.85 | 91 | 0 / 91 | 0 | 0 / 0 |
| 10000 | leaf-last | 276.347 / 0.092 | 600.239 / 0.108 | 269.524 / 501.163 | 1094149.34 / 82.23 | 1094216.30 / 1094214.88 | 9999 | 0 / 9999 | 9089 | 0 / 9089 |
| 10000 | leaf-middle | 299.916 / 0.094 | 648.316 / 0.113 | 246.446 / 485.188 | 1094145.77 / 89.41 | 1094219.97 / 1094215.20 | 9999 | 0 / 9999 | 9089 | 0 / 9089 |
| 10000 | move-away | 294.382 / 330.123 | 745.387 / 463.092 | 303.387 / 496.354 | 1093872.81 / 810183.91 | 1093951.84 / 1093952.31 | 9999 | 0 / 9999 | 9089 | 0 / 9089 |
| 10000 | move-back | 295.051 / 303.512 | 818.416 / 459.746 | 296.958 / 486.091 | 1094138.67 / 810443.70 | 1094219.52 / 1094215.19 | 9999 | 0 / 9999 | 9089 | 0 / 9089 |
| 10000 | dense | 268.434 / 446.988 | 577.824 / 561.839 | 315.517 / 407.343 | 985104.66 / 1103276.88 | 1094217.86 / 1094218.20 | 910 | 0 / 0 | 0 | 0 / 0 |

| Children | M68 process service (ms) | M69 process service (ms) |
| --- | --- | --- |
| 100 | 30.030, 36.743, 34.327 | 14.476, 13.665, 12.690 |
| 1000 | 320.333, 356.928, 364.351 | 153.812, 164.563, 159.121 |
| 10000 | 4394.144, 4713.833, 10416.462 | 4478.537, 4703.167, 2688.019 |

The late and middle leaf refresh allocation stays near 90 KiB at all three
sizes. The retained index patches the targeted child and path without building
new untouched siblings. Large membership maps preserve their 9,999 equal
child identities, while still rebuilding the full sorted membership vector
and ordinal/index structures. Those linear persistent-collection operations
and equality on changed membership are plausible contributors to the observed
~791 MiB move allocation per 10,000-child refresh. Component allocation remains unprofiled. At 10,000 children the dense route rebuilds the tree,
allocating 1,103,277 KiB versus 985,105 KiB. It retains zero of the 910 equal
missing-reference child values in that fallback, while the 1,000-child dense
path retains all 91 eligible equal child objects. These adverse dense and
membership costs remain visible in the full trace, alongside a much larger
startup clock at 10,000. Fresh `d/q` has almost identical allocation across
both sources (the ordinary query path is unchanged), with slower observed
large fresh query medians in the M69 processes. The natural collection and
process variability also appear in the individual totals above.

## Automatic delivery control

Two alternating 1,000-child pairs run the same five-edit trace for one warmup
and three measured cycles. Each writer waits for the exact observable
callback before the next transaction. Delivery time is from transaction start
to callback entry, and service covers the later of write return and callback
entry. Allocation around the interaction includes writer and callback wait
work, so it differs from the isolated manual refresh allocation clock.

| Children | Processes/arm | Scored polls/arm | M68/M69 complete service (ms) | Startup (ms) | Startup allocated (MiB) | Write median/p99 (ms), M68 then M69 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1000 | 2 | 30 | 252.110 / 141.999 | 10.570 / 14.591 | 27.71 / 38.93 | 0.144 / 17.339, 0.137 / 55.638 |

| Children | Phase | Refresh/delivery median (ms) | P99 (ms) | Fresh q median (ms) | Refresh/interaction allocated median (KiB) | Fresh q allocated (KiB) | Equal children | Shared children M68/M69 | Equal details | Shared details M68/M69 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1000 | leaf-last | 12.084 / 0.238 | 14.559 / 0.319 | 12.079 / 14.062 | 39275.27 / 173.64 | 39253.82 / 39254.75 | 999 | 0 / 999 | 908 | 0 / 908 |
| 1000 | leaf-middle | 11.347 / 0.232 | 15.112 / 0.264 | 11.216 / 13.261 | 39270.41 / 162.23 | 39254.62 / 39249.01 | 999 | 0 / 999 | 908 | 0 / 908 |
| 1000 | move-away | 11.273 / 3.514 | 12.893 / 3.845 | 11.527 / 14.234 | 39244.74 / 10536.76 | 39197.66 / 39203.97 | 999 | 0 / 999 | 908 | 0 / 908 |
| 1000 | move-back | 11.875 / 2.717 | 13.065 / 3.987 | 11.360 / 13.444 | 39302.95 / 10593.59 | 39253.45 / 39255.16 | 999 | 0 / 999 | 908 | 0 / 908 |
| 1000 | dense | 36.759 / 32.616 | 37.152 / 86.545 | 13.220 / 15.522 | 97910.27 / 72535.66 | 39258.15 / 39251.75 | 91 | 0 / 91 | 0 | 0 / 0 |

| Children | M68 process service (ms) | M69 process service (ms) |
| --- | --- | --- |
| 1000 | 253.494, 250.726 | 118.413, 165.585 |

The push complete service median falls 252.110→141.999 ms (-43.7%), and sparse
leaf delivery medians improve to 0.238 and 0.232 ms. The push dense tail and
writer p99 worsen in these two pairs (dense delivery p99 37.152→86.545 ms,
write p99 17.339→55.638 ms). The reports, old values, and freshly queried
answers remain exact.

## Retained-answer memory and release

One fresh pair at each of 1,000 and 10,000 children explicitly retains eight
old answer objects and their independent model snapshots across a sequence of
visible single-leaf edits. All eight retained results are checked exactly
after the retained checkpoint. The active-only checkpoint occurs after the
retained scope exits, then the reader closes and final release is measured
with the connection still open. Each old model is a persistent map and shares
its unchanged state across edits. The held objects and independent validation
are harness memory common to both arms. Physical footprint is the greater of
external 20 ms Darwin sampling and internal checkpoints. Collected heap is
heap less free bytes after explicit Boehm collection. Values below are MiB.

| Children | Peak physical | Loaded heap | Active heap | Eight old answers retained | Active-only heap | Closed heap | Released heap | Released delta |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1000 | 70.23 / 70.31 | 39.43 / 38.25 | 41.58 / 43.97 | 44.04 / 44.12 | 43.25 / 44.13 | 41.68 / 38.42 | 41.68 / 38.42 | 2.25 / 0.17 |
| 10000 | 245.27 / 260.20 | 113.77 / 113.91 | 114.58 / 131.96 | 137.91 / 132.21 | 126.00 / 132.17 | 114.07 / 114.23 | 114.06 / 114.23 | 0.29 / 0.32 |

At 1,000 children the retained-above-active heap increases by 2.46 MiB in M68
and 0.15 MiB in M69. At 10,000 those increments are 23.33 and 0.25 MiB. Active
M69 state is larger than baseline because of the retained tree/index, and
peak physical increases by 14.93 MiB at 10,000. Released heap deltas return
near loaded heap in both builds. These are individual paired observations
under a conservative collector and the exact retained-answer checks pass.
Longer-run retained heap distributions remain unmeasured.

## Preliminary pilot

Four unscored one-cycle pilot processes at 1,000 and 10,000 children ran
against an earlier frozen M69 variant overlapping QA/build activity. They
verified 20 exact reports and receipts. The pilot first established full
unchanged-child identity reuse on sparse leaves and moves, alongside adverse
large move and dense clocks. Those unscored observations remain in the pilot
archive, distinct from the final source and paired timing evidence.

## Reproduction

The recorded builds use jank 0.1-alpha with `-O 3`, DLMDB and the same
companion entrypoint on an Apple M4 Pro (14 cores, 24 GiB memory). Reconstruct
the frozen M69 source independently of later uncommitted milestone changes
using the [cumulative M69 patch](evidence/m69-source.patch.gz) from M68.

```sh
scratch=target/jank/m69/reproduce
tools=benchmarks/subscriptions/M69/tools
old=target/jank/m68/sol/final-build
mkdir -p "$scratch/baseline-source" "$scratch/final-source"
git archive 2f72a7171a61a67827fa6b1a6f19927697f926d2 src | tar -xf - -C "$scratch/baseline-source"
git archive 2f72a7171a61a67827fa6b1a6f19927697f926d2 src | tar -xf - -C "$scratch/final-source"
gzip -dc benchmarks/subscriptions/M69/evidence/m69-source.patch.gz > "$scratch/m69.patch"
git apply --directory="$scratch/final-source" "$scratch/m69.patch"
python3 -B benchmarks/authorization/M51/tools/seed.py \
  "$scratch/baseline-source/src" "$scratch/baseline-source/src" "$old" "$scratch/baseline-build"
python3 -B benchmarks/authorization/M51/tools/seed.py \
  "$scratch/baseline-source/src" "$scratch/final-source/src" "$old" "$scratch/final-build"
sh "$tools/build.sh" "$scratch/baseline-source/src" "$scratch/baseline-build"
sh "$tools/build.sh" "$scratch/final-source/src" "$scratch/final-build"
baseline="$scratch/baseline-build/m69-bench"
candidate="$scratch/final-build/m69-bench"
python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/timing" --suite timing --rounds 3 --baseline-source "$scratch/baseline-source/src"
python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/push" --suite push --rounds 2 --baseline-source "$scratch/baseline-source/src"
python3 -B "$tools/score.py" "$baseline" "$candidate" "$scratch/memory" --suite memory --rounds 1 --baseline-source "$scratch/baseline-source/src"
python3 -B "$tools/tables.py" "$scratch"
```

A clean clone can build DLMDB using the normal project setup and skip both
seed commands. The earlier [pilot patch](evidence/m69-pilot-source.patch.gz)
reconstructs the preliminary variant from the same baseline. The final and
pilot source manifests both reproduce all 116 modules exactly. The primary
build records verify reused source-object bytes. The baseline source matches
the M68 archive's 115 modules.

## Evidence

- [Frozen native build identity](evidence/build.json), [M68 manifest](evidence/source-m68.sha256), [final M69 manifest](evidence/source-m69.sha256), [tool hashes](evidence/tools.sha256) and [M69 cumulative patch](evidence/m69-source.patch.gz).
- [Manual timing](evidence/timing.json.gz), [automatic delivery](evidence/push.json.gz), and [retained memory and release](evidence/memory.json.gz).
- [Unscored pilot](evidence/pilot-smoke.json.gz), [pilot manifest](evidence/source-m69-pilot.sha256) and [pilot source patch](evidence/m69-pilot-source.patch.gz).
- [Raw numeric measurements and memory samples](evidence/raw.tar.gz). All raw members match the scratch recordings and local logs/stderr are excluded.

The 26 final measured native processes verify 532 write receipts and full
refresh reports, including warmup. The four separate preliminary pilot
processes verify 20 additional reports and receipts. All source and build
identities were verified against the frozen M69 snapshots.
