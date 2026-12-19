# M40 segmented traversal

M40 targets the sustained overhead measured for segmented physical columns in [M39](../M39/README.md). The two JOB layouts in this comparison retain their original catalog, values, bitmaps, per-segment string pools and entity ranges. Both revisions use the same public query forms.

The optimized reference traversal walks immutable physical interval vectors by index. Gather and scatter hold the source mask address and target bounds across all intersecting pieces, and enter the existing native scalar or SIMD loops directly using each clipped interval. Weighted count messages use the indexed walk as well. A cardinality-one logical column whose occupancy equals its full domain uses the dense presence path. A physical reference retains its actual origin and width, including when its visible interval begins inside a page or segment. The range cursor is borrowed for the duration of the existing read lease.

## Results

The fixed-layout warm control removed the measured segmented penalty. M40 completed the segmented JOB suite **6.32% faster** than M39 on the identical file, with a 0.61% increase in the legacy suite median. Within this workload, segmented execution went from 5.73% slower than legacy in M39 to 1.56% faster in M40. The balanced primary study also improved segmented execution, while its M40 legacy median was higher.

### Balanced primary study

| Metric | M39 legacy | M40 legacy | M39 segmented | M40 segmented |
|---|---:|---:|---:|---:|
| Median whole suite, s | 3.895 | 4.263 | 4.095 | 3.854 |
| Sum of 113 per-query medians, s | 3.904 | 4.074 | 4.088 | 3.836 |
| Median sampled peak physical footprint, MiB | 214.3 | 215.2 | 232.0 | 232.0 |
| Median sampled peak resident memory, MiB | 2,533.6 | 2,533.3 | 2,160.9 | 2,167.7 |

M40's median primary suite time increased 9.43% on the legacy layout and decreased 5.88% on the segmented layout. On the sum of individual-query medians those changes were +4.35% and −6.15%. Segmented query medians improved on 106 of the 113 forms.

| Arm | Four observed suite times, s |
|---|---|
| M39 legacy | 13.484, 3.890, 3.878, 3.900 |
| M40 legacy | 3.826, 4.602, 5.055, 3.923 |
| M39 segmented | 4.082, 4.099, 4.091, 4.105 |
| M40 segmented | 6.430, 3.870, 3.839, 3.823 |

All 2,260 answers, including primes, matched. The 13.484 s M39 legacy pass recorded 141,953 sampled cumulative page-ins and 2,325,217,280 sampled disk-read bytes. The two slower M40 legacy passes recorded 245,596,160 and 454,180,864 read bytes respectively, and query 10a took approximately 446 and 590 ms in those passes versus 62 and 64 ms in its faster passes. The M40 segmented 6.430 s pass recorded 812,122,112 read bytes. These observations show coincident I/O variation across the raw timings. The [primary records](balanced/), [per-query medians](balanced/per-query.csv) and [summary](balanced/summary.json) preserve each pass and its sampled counters.

### Fixed-layout warm control

| Metric | M39 legacy | M40 legacy | M39 segmented | M40 segmented |
|---|---:|---:|---:|---:|
| Median whole suite, s | 3.899 | 3.923 | 4.123 | 3.862 |
| Sum of 113 per-query medians, s | 3.890 | 3.912 | 4.117 | 3.863 |
| Median sampled peak physical footprint, MiB | 215.1 | 214.3 | 232.5 | 232.7 |

| Arm | Four observed suite times, s |
|---|---|
| M39 legacy | 3.884, 3.910, 3.896, 3.903 |
| M40 legacy | 3.920, 3.926, 3.930, 3.913 |
| M39 segmented | 4.111, 4.116, 4.129, 4.136 |
| M40 segmented | 3.861, 3.857, 3.863, 3.910 |

The fixed-layout control added 2,260 verified answers. Last-sampled page-ins across these scored passes ranged from 17 to 52, and sampled read totals ranged from zero to 278,528 bytes. The M40 segmented sum of per-query medians decreased 6.17%, and 107 of 113 individual query medians improved. The largest gains were 7.35 ms on 8c and 7.32 ms on 29a. The largest regressions were 2.155 ms on 15c and 1.78 ms on 23a. M40 legacy's sum of query medians increased 0.56%, with no individual regression above 2.87 ms. The [separate warm records](fixed-layout/) retain the balanced pairs and their complete observations.

### Focused execution and phase evidence

The separate six-query warm control checked 144 timed answers per revision. The M39 segmented sum of six query medians was 292.583 ms versus 271.679 ms on legacy, a 7.69% difference. M40 recorded 268.320 ms versus 267.090 ms, a 0.46% difference.

| Query | M39 legacy, ms | M39 segmented, ms | M40 legacy, ms | M40 segmented, ms | Segmented requests / slices in each revision |
|---|---:|---:|---:|---:|---:|
| 25a | 61.370 | 67.301 | 60.832 | 61.839 | 24 / 370 |
| 31c | 45.465 | 51.819 | 45.444 | 46.239 | 29 / 410 |
| 10a | 52.019 | 55.410 | 50.540 | 51.291 | 21 / 244 |
| 10c | 62.978 | 64.413 | 61.389 | 61.253 | 15 / 160 |
| 12a | 17.454 | 18.276 | 16.764 | 16.527 | 24 / 103 |
| 16a | 32.394 | 35.365 | 32.123 | 31.173 | 23 / 253 |

The effective plan, alias domains, physical interval counts, total returned slices and mask allocations were identical across both revisions for these six forms. The M40 diagnostic counts the original slice API and the new indexed range API. A duplicate module name initially resolved the old observer, and the uniquely named M40 traversal observer was rebuilt and rerun. See [M39 final control](diagnostics/m39-focus/) and [M40 final control](diagnostics/m40-focus/) for the corrected raw traces and independently checked rows.

The final separate phase traces corroborate the reduced reference traversal cost. Query 25a's segmented gather and scatter medians fell from 39.602 and 10.479 ms to 35.820 and 8.187 ms, while query 31c fell from 31.868 and 6.719 ms to 28.552 and 4.741 ms. The corresponding legacy measurements were 36.970 and 8.333 ms in M39 versus 36.505 and 8.116 ms in M40 for 25a, and 29.390 and 4.816 ms versus 28.734 and 4.659 ms for 31c. See [M39 phase data](diagnostics/m39-final-phases/) and [M40 phase data](diagnostics/m40-final-phases/). These observations support cheaper execution of the same segmented traversal work.

## Development measurements

A separate six-query phase trace isolated the M39 cost before the primary comparison. Each trace wraps the existing logical operators and records their cumulative elapsed time across three warmed invocations. This intrusive diagnostic includes wrapper overhead and is used to rank phases. Gather and scatter accounted for much of the segmented overhead. For the two highest absolute steady query losses in M39, the median phase times were as follows.

| Query | Phase | M39 legacy, ms | M39 segmented, ms | Prototype A legacy, ms | Prototype A segmented, ms |
|---|---|---:|---:|---:|---:|
| 25a | Gather | 37.95 | 40.61 | 38.71 | 38.52 |
| 25a | Scatter | 8.35 | 11.48 | 8.53 | 8.50 |
| 31c | Gather | 30.02 | 32.53 | 30.14 | 29.77 |
| 31c | Scatter | 4.99 | 6.87 | 4.91 | 4.96 |

The [M39 phase trace](diagnostics/m39-phases/) and [reference traversal prototype trace](diagnostics/pilot-a-phases/) contain the six-query observations and phase totals. Text predicates and string minima were also traced. Their segmented medians were similar to or lower than legacy in most of these cases.

A second prototype used the indexed outer walk for the minima and text-predicate consumers. The six warmed per-query medians summed to 278.615 ms on legacy and 280.214 ms on segmented for prototype A. Prototype B recorded 279.003 and 280.841 ms respectively. The additional text/minimum traversal change was dropped. Its control is in [pilot A](diagnostics/pilot-focus-a/) and [pilot B](diagnostics/pilot-focus-b/). These controls verify all timed answers. Pilot A used a range-only work observer which misses calls through the existing slice API. The final diagnostic counts both APIs. The [pilot source patches](diagnostics/pilot-a.patch) and [B alternative](diagnostics/pilot-b.patch) identify the development source variants.

The exploratory two-round full-suite pilot also showed 16–20 s passes after physical layout changes alongside roughly 4 s passes on repeats of the same file. All 1,356 answers matched. The [pilot records](diagnostics/pilot-rounds/) retain those observations. The primary four-arm schedule balances scored positions and within-round predecessors. A second, separate control holds each layout fixed across four paired rounds per revision. This provides a warmed comparison on the same physical file in addition to the alternating layout study.

## Method

The original revision 21 JOB archive contains 277,878,454 facts. Both test stores were reproduced byte-for-byte using M39's retained utilities. The private legacy file SHA-256 was `3d85e3988d2446a6b582ea3617e662958c69ce805595467230f6755a53c88a48`. The forced-segmented file SHA-256 was `5bda7220e43566f4831d7660d92ff393d041b299703b4fb6ac34dbdb0e5c6533`. Its 385 nonempty intervals use the same 1,048,573-row repack boundary as M39. Both revisions use the unchanged [113-query driver](../../jank/job_bench.jank), archived forms and oracle.

Each schedule has four fresh-process primes and four measured passes per arm. The balanced schedule uses ABCD arm labels for M39 legacy, M40 legacy, M39 segmented and M40 segmented. Four rotated orders are ABDC, BCAD, CDBA and DACB. The fixed-layout schedule performs two primes on each layout before four AB, BA, BA, AB pairs. Each pass checks the revision, fact count, complete query order and exact answers. The recorded median whole-suite time measures the median of four sums of query clocks. The sum of per-query medians is also reported, since occasional large query outliers affect whole-suite timing.

The [build fingerprints](build.json) identify the frozen native executables and Jank compiler, the pinned DLMDB library and the unchanged driver. [M39](m39-source.sha256) and [M40](m40-source.sha256) identify the complete source trees. Processes run natively at AOT O3 on the same Apple M4 Pro with 24 GiB RAM. The 100 ms Darwin sampler records resident memory, charged physical footprint, and the last sampled cumulative page-ins and disk-read bytes using `rusage_info_v2`. The cumulative counters are sampled process observations up to the final poll. The archived sampler defers loading the same native library until before the process clock for portable offline review. The OS page cache carries between processes. Profiles and the separate six-query controls run outside timed full-suite processes, with no work observers in the primary driver.

## Correctness and scope

The [normalized regression suite](qa/README.md) passed 127 calls over 121 Jank files, the six- and 100-case all-disk compiler sweeps and 96 abrupt-exit recovery cases. New checks cover disjoint clipped intervals with mixed 32- and 64-bit reference widths, wide target bounds, dense and sparse masks, missing cells, gap clearing and combined scatter blocks. The existing sparse high-ID windowed query regression exercises retained views, edits and offsets beyond the signed 32-bit byte boundary.

The frozen M40 build also repeated the [medium admission and query fixture](diagnostics/medium/) from M39. It reopened 20,006 and 41,472 real facts, verified all eight compiled query results and compared all admitted byte blobs. The billion-fact scale results remain documented in [M39](../M39/README.md). M40 preserves the supported windowed reductions and their row budgets. Runtime for several broad alias domains can still depend on repeated scans across window combinations.

## Reproduce

Run from the repository root with the fixed JOB archive and pinned DLMDB library. The [M39 reproduction](../M39/README.md#reproduce) describes the original preparation. Build both revisions from explicit source trees, then admit the same legacy and segmented fixtures in a fresh scratch directory.

```sh
script/build-jank-dlmdb
report=benchmarks/JOB-bench/results/M40
old_report=benchmarks/JOB-bench/results/M39
scratch=$(mktemp -d)
mkdir "$scratch/m39-source" "$scratch/job-private" "$scratch/job-dump"
git archive d421de3c src | tar -x -C "$scratch/m39-source"
sh "$report/tools/build.sh" "$scratch/m39-source/src" "$scratch/m39" m39
sh "$report/tools/build.sh" src "$scratch/m40" m40

"$scratch/m39/job-bench" --prepare "$JOB_STORE" "$scratch/job-private"
"$scratch/m39/dump-job" "$scratch/job-private" "$scratch/job-dump"
c++ -O3 -std=c++20 "$old_report/tools/repack_job.cpp" -o "$scratch/repack"
"$scratch/repack" "$scratch/job-dump" "$scratch/job-segmented-input" 1048573
"$scratch/m39/admit-job" "$scratch/job-segmented-input" "$scratch/job-segmented"

python3 -B "$report/tools/matched.py" "$scratch/balanced" \
  --archive "$JOB_STORE" --legacy "$scratch/job-private" --segmented "$scratch/job-segmented" \
  --m39 "$scratch/m39/job-bench" --m40 "$scratch/m40/job-bench" --scratch "$scratch/balanced-input"
python3 -B "$report/tools/matched.py" "$scratch/fixed" --fixed-layout \
  --archive "$JOB_STORE" --legacy "$scratch/job-private" --segmented "$scratch/job-segmented" \
  --m39 "$scratch/m39/job-bench" --m40 "$scratch/m40/job-bench" --scratch "$scratch/fixed-input"
for revision in m39 m40; do
  mkdir "$scratch/$revision-focus"
  python3 -B "$report/tools/sample.py" "$scratch/$revision-focus/focus" \
    "$scratch/$revision/job-focus" "$scratch/job-private" "$scratch/job-segmented" \
    "$scratch/balanced-input/queries.edn" "$scratch/balanced-input/answers.ednl"
  python3 -B "$old_report/tools/focus.py" "$scratch/$revision-focus/focus.ednl" "$scratch/$revision-focus/per-query.csv"
  "$scratch/$revision/phase-profile" "$scratch/job-private" "$scratch/job-segmented" \
    "$scratch/balanced-input/queries.edn" "$scratch/balanced-input/answers.ednl" > "$scratch/$revision-phases.ednl"
done

c++ -O3 -std=c++20 "$old_report/tools/generate.cpp" -o "$scratch/generate"
"$scratch/generate" "$scratch/medium-input" 10003 127
python3 -B "$old_report/tools/scale.py" "$scratch/medium" --roots 10003 \
  --binary "$scratch/m40/scale-check" --database "$scratch/medium-db" --input "$scratch/medium-input"
```

For exploratory reconstruction, copy the final `src` tree into a fresh directory and apply one of the two `diagnostics/pilot-*.patch` files with `patch -p1` from that directory. Each patch is relative to M40 final source, and its corresponding `pilot-*-source.sha256` verifies the variant. The pilot work observer is preserved as `diagnostics/pilot-focus-driver.jank` and can be copied to a module path as `job_focus.jank`.

For offline artifact and answer verification, run from the repository root.

```sh
python3 -B "$report/tools/verify.py" "$report"
```

The verifier checks every artifact hash before regenerating and comparing the summaries in a temporary copy. The [QA README](qa/README.md) describes the separate log verification.
