# M41 segment statistics and large-join locality

M41 adds conservative persisted physical segment summaries and a packed, bounded reference-join operator. On two large domains of 152 million owners each, broad clustered and shuffled counts show 28.75× and 14.54× median speedups compared with M40. Primed selective numeric and exact-string predicates show 5.43× and 15.78× median speedups, with negligible sampled disk reads in those pairs.

A deterministic physical fixture containing **10,783,058,824 facts in an 85.10 GiB DLMDB store** reopens through the production column API. A single ordinary M41 64-field join reads **73.08 GiB of measured physical disk traffic**, more than three times the 24 GiB host RAM, and counts the independently derived 144,875,020 matching assignments in 418.008 s. Peak sampled physical process footprint is 128.09 MiB and peak sampled residency is 5.46 GiB. A writer also commits during a pinned analytical query on this same database, with independently verified old and new results.

Dense scans remain constrained by I/O. Two full single-side scan pairs show 1.3% and 3.0% higher M41 times, with approximately equal transferred bytes. An additional broad-string cache-priming attempt yielded variable full disk reads and a higher M41 median. The small matched admission control shows about 72–75% extra admission time for statistics. Both private JOB layouts retain the correct 113 answers, with suite median changes within 0.5% in this two-round regression.

## Dataset and admission

The scale fixture is a new deterministic dense data set, statistically structured for selective and broad scans, with 152,000,000 source owners (IDs 1 through 152,000,000) and 152,000,000 target owners (IDs 152,000,001 through 304,000,000). It is separate from JOB. All facts and byte ranges are materialized in a production DLMDB store. The generated input contains 71 attributes in 15 independent groups, with deliberately nonaligned segment boundaries around 8,000,003 rows.

Both rank columns contain zero-based owner offsets, labels are unique 16-byte UTF-8 strings, and the source value column contains negative source IDs with every seventeenth owner absent. Both reference columns have two-to-one fan-out. For zero-based source offset `i`, the clustered target offset is `4*(i//4) + i%2`. The shuffled reference applies the same mapping to the modular permutation `i*104729 % 152000000`. Each side has 32 additional dense numeric fields containing `(i + 17*j) % 1024` for field index `j`. Each of the 64 payload columns has 1,216,000,000 bytes of values. The broad payload predicate requires all 32 field values on each participating side to differ from zero.

| Physical property | Observed |
|---|---:|
| Source and target owners | 304,000,000 |
| Facts at revision 15 | 10,783,058,824 |
| Column groups | 15 |
| Attributes | 71 |
| Physical segments | 1,394 |
| Payload values alone | 77,824,000,000 B (72.48 GiB) |
| All column values | 83,904,000,000 B |
| All presence bitmaps | 1,349,000,631 B |
| String pools | 6,080,000,000 B |
| Input catalogs and blobs | 91,333,059,672 B |
| Persisted statistics | 189,123 B |
| DLMDB file and allocated size | 91,372,257,280 B (85.10 GiB) |
| Machine RAM | 24 GiB |
| Store size / RAM | 3.55× |
| Largest single DLMDB value | 159,999,860 B |

There are 10,783,058,824 individual stored facts. The complete physical input was generated in 39.93 s by the independent [fixture generator](tools/generate.cpp), with one segment's mutable buffers at a time. The 15 groups were admitted using ordinary `d/fill-columns-lazy!` in fresh processes. The native admission clocks sum to 409.422 s, with a highest sampled charged physical footprint of 9,948,030,576 B (9.27 GiB) during a 1.216-billion-fact payload group. No user archive was modified. Admission uses default production map sizing. The 4 GiB−1 DLMDB limit continues to apply per value. The [input manifest](input-manifest.json) records each physical blob's length, allocated bytes and SHA-256. [Admission records](admission/) include exact per-group receipts and the reopened revision 15 attributes. A byte comparison sampled 111 catalogs and nonempty value, bitmap and pool blobs totaling 3,371,060,152 B, spanning every group. A separate [independent storage audit](storage-audit.json) verified all 4,197 admitted input catalog and blob lengths, every catalog's bytes and all 1,394 saved numeric or UTF-8 prefix bounds. That audit is reproducible offline with the [stored metadata](storage-metadata.json.gz) and [validator](tools/verify_bounds.py).

## Execution and correctness

M41 introduces persisted physical segment bounds for integer and reference values and conservative UTF-8 prefix bounds for strings. Supported predicates can skip a segment or, where the proof allows it, retain the active rows without reading its value array. Missing metadata, uncertain comparisons and modified overlay pages use the ordinary path. Immutable base intervals retain their conservative bounds, including when clipped by an overlay. The bounds add 189,123 B to this store, approximately 0.00021% of the file.

For eligible two-real-alias tree reductions with a single cardinality-one reference, the new compiled route packs the matching target population into query-local bitsets, then streams bounded source blocks over that target selection. Physical reference bounds optionally prune source blocks that cannot reach a selected target. Minima materialize one further packed bitset of reached targets when required for projection. The route uses ordinary `d/q` and exposes its planned allocation and measured work through `d/explain`. It activates when both anchored physical domains exceed the previous per-alias window size and the estimated intermediate bytes fit the 256 MiB admission budget. Other supported tree joins retain the existing windowed execution and correctness fallbacks. This is a budget for selection masks, descriptors and scratch, with process footprint measured separately.

The [frozen-source QA](qa/README.md) passed 129 calls over 123 Jank files, the six-case and 100-case all-disk compiler sweeps across 37 families, and 96 abrupt-exit recovery cases. Dedicated tests exercise conservative numeric/string pruning, absent and malformed metadata, persisted summaries, snapshot edits, clipped intervals, disjoint regions with non-byte-aligned target boundaries, dangling references, mixed 32/64-bit widths, optional minima, empty domains and direct budget decline. A separate medium physical fixture verified all 12 independent query answers on both native engines, sample bytes, and old/new transactional results. That smoke test ran during development QA and preprocessing and is excluded from the scored performance comparisons. A stale native lock prevented the first medium reopen, so its update/byte checks used a fresh private copy of the same medium file. No scored large-store run was changed.

## Matched scale queries

Both revisions use native AOT O3 and identical physical bytes at revision 15. M40 ignores the additional statistics metadata. The plain driver checks the static compiled plan, runs ordinary public `d/q`, realizes the result and checks it against independent arithmetic. The [oracle](tools/oracle.py) counts preimages of the two-to-one fan-out mapping and subtracts absent owners, inverting the shuffle for the minimum. Payload checks count allowed residues in complete 1,024-row periods and the remainder. These expectations depend solely on the generator geometry and arithmetic.

The first nine shapes ran in two fresh-process paired rounds per shape, M40→M41 then M41→M40. All observations are retained, including first-read cache effects. Query times below are seconds. The warm control later in this report adds a separate explicitly primed study for the four short scan shapes.

| Shape | Independent answer | M40 observations, s | M41 observations, s |
|---|---:|---:|---:|
| numeric-selective | `1001` | 3.365, 0.165 | 0.039, 0.029 |
| numeric-broad | `76000000` | 0.232, 0.227 | 0.106, 0.104 |
| string-selective | `[[76000123]]` | 12.417, 1.210 | 0.047, 0.044 |
| string-broad | `[[0]]` | 4.678, 1.104 | 1.210, 1.098 |
| cluster-selective-count | `941178` | 7.677, 6.460 | 0.029, 0.029 |
| shuffle-selective-count | `941180` | 9.111, 6.990 | 0.486, 0.575 |
| cluster-broad-count | `71529412` | 6.877, 6.841 | 0.238, 0.239 |
| shuffle-broad-count | `71529413` | 7.876, 8.007 | 0.553, 0.539 |
| shuffle-broad-min | `[[-151999275 0]]` | 7.281, 3.516 | 1.317, 1.308 |

The similarly timed broad-count pairs show a 28.75× median time ratio on clustered references and a 14.54× ratio with shuffled references. The selective clustered join took 6.460 s on the quicker M40 pass and 28.759–29.398 ms on M41. The shuffled selective medians are 8.050 and 0.531 s (15.17×). Shuffled broad minima use a second target bitset and show 3.516–7.281 s versus 1.308–1.317 s. The M40 minima observations differ in sampled read traffic, so their median ratio is sensitive to cache state.

The M40 broad counts sampled roughly 206 MiB peak charged physical footprint. The M41 clustered and shuffled broad counts sampled approximately 79 and 88 MiB. The projected-minimum M41 route uses more state and sampled 98–107 MiB versus 85 MiB for M40. The source and target domains each contain 152 million owners. For these joins M40 selects its windowed count/minimum methods with total row budgets of 16,777,216 and 134,217,728. M41 selects `:packed-reference-join` with 1,048,576-row source blocks, one merged target interval, 19,000,000 packed target bytes and an estimated 21,097,408 intermediate bytes for count and 40,097,408 for target-projected minimum.

## Separate primed scan control

Each scan shape first ran once in each fresh native process, then two fresh-process timed pairs in reversed order on the same file. The [prime observations](warm/prime/) and [timed pairs](warm/pairs/) are separate from the primary comparison. Times and last sampled per-process read bytes are given for both observations.

| Shape | M40 seconds | M41 seconds | M40 disk read bytes | M41 disk read bytes |
|---|---:|---:|---:|---:|
| numeric-selective | 0.160196, 0.159365 | 0.027897, 0.030993 | 212,992, 0 | 0, 0 |
| numeric-broad | 0.231619, 0.231043 | 0.110175, 0.105880 | 212,992, 65,536 | 32,768, 0 |
| string-selective | 0.667215, 0.659423 | 0.042654, 0.041410 | 606,208, 0 | 0, 0 |
| string-broad | 35.938625, 22.477695 | 38.820905, 36.009402 | 4,882,452,480, 4,868,427,776 | 4,896,399,360, 4,884,172,800 |

The primed numeric-selective and exact-string pairs have median ratios of 5.43× and 15.78×, with very little last-sampled disk traffic. The broad numeric pair has a 2.14× ratio. These observations avoid the much larger first-pass cache effects in the primary selective timings. For sub-100 ms queries the 100 ms memory sampling interval makes the sampled peaks particularly coarse.

The broad string glob priming failed to establish a cache-resident working set. Its additional primes were 11.978 s (M40) and 24.538 s (M41). All four timed fresh processes read 4.87–4.90 GB from disk, with substantial elapsed-time variability and a 28.1% higher M41 median in those two pairs. The faster second observation in the primary study was around 1.1 s on both revisions with little disk traffic. The broad glob predicate has no useful prefix proof and the measured M41 trace visits all 38 physical slices. The observed additional slowdown coincides with variable storage performance. A steady compute comparison would require cache-resident observations.

## Observed physical work

The [separate measured explain traces](diagnostics/) collect operator and pruning counters. M40 executed 380 disjoint old window combinations for each of the two selective joins. Summing the alias domain sizes passed to the old window executor gives 5,928,000,000 domain rows per query. This measures offered window scope, including combinations where execution may stop early.

In M41 the measured route was the packed reference join for all five traced join forms, with zero old window combinations. The counters distinguish the actual target selection from source-domain rows admitted to bounded block processing and rows skipped by conservative reference-segment proofs.

| M41 traced shape | Target selected | Source domain visited | Source domain pruned | Matching assignments |
|---|---:|---:|---:|---:|
| Clustered selective count | 1,000,003 | 9,437,184 | 142,562,816 | 941,178 |
| Shuffled selective count | 1,000,003 | 152,000,000 | 0 | 941,180 |
| Clustered broad count | 76,000,000 | 80,740,352 | 71,259,648 | 71,529,412 |
| Shuffled broad count | 76,000,000 | 152,000,000 | 0 | 71,529,413 |
| Shuffled broad minima | 76,000,000 | 152,000,000 | 0 | 71,529,413 |

The clustered selective query pruned 93.79% of the source domain and retained the exact assignment count in the presence of missing source cells. The shuffled reference spans defy this range proof, so the operator streams its full source domain exactly once against the packed target population. The count of source-domain rows is a block traversal scope. Presence and predicates can suppress individual cells within that scope.

For the non-join scan traces, the recorded pruning counts are as follows. Each number is a decision over a physical slice intersecting the current window. Nonaligned attribute boundaries can produce multiple slices of a single physical segment.

| M41 predicate | Impossible | Entire slice satisfies | Reads |
|---|---:|---:|---:|
| Selective numeric interval | 18 | 0 | 1 |
| Broad numeric half-range | 9 | 9 | 1 |
| Selective exact string | 36 | 0 | 2 |
| Broad string glob | 0 | 0 | 38 |

These counters explain why selective and clustered forms benefit disproportionately from the conservative statistics. The broad glob still visits all its string slices. Instrumentation and differing warm states make the trace clocks diagnostic only.

## Data-touching scans beyond RAM

Each side has 38,912,000,000 bytes (36.24 GiB) of payload values, already larger than physical RAM. On the same store, each engine ran one full 32-attribute scan per side, with order reversed for the target pair. These expensive observations are reported individually. All four returned the exact 147,250,014 matching owners.

| Side | M40 time, s | M41 time, s | M40 last disk read, GiB | M41 last disk read, GiB | M40 peak physical footprint, MiB | M41 peak physical footprint, MiB |
|---|---:|---:|---:|---:|---:|---:|
| source | 119.070 | 120.603 | 36.25 | 36.27 | 151.2 | 154.3 |
| target | 130.791 | 134.758 | 36.27 | 36.26 | 151.3 | 154.3 |

The observed M41 times are 1.3% and 3.0% higher for these two full value scans. The repeated payload residues make the physical range summaries inconclusive for the nonzero predicates. Both versions read approximately the same volume of actual disk data. These individual pairs show I/O-dominated execution. A steady regression rate would require repeated large observations.

### Combined out-of-core join

One uninstrumented M41 public count joins the two 152-million-owner domains using the clustered reference and all 64 nonzero payload predicates. The complete predicate value working set is 77,824,000,000 B (72.48 GiB), in addition to the reference column and associated metadata. The query's exact answer was **144,875,020 matching source-target assignments**.

| Combined M41 observation | Measured |
|---|---:|
| Query elapsed | 418.007785 s |
| Physical store size | 85.10 GiB |
| Last sampled physical disk read | 78,464,466,944 B (73.08 GiB) |
| Disk read / machine RAM | 3.045× |
| Last sampled page-ins | 4,789,391 |
| Sampled peak charged physical footprint | 134,307,544 B (128.09 MiB) |
| Sampled peak resident memory | 5,859,983,360 B (5.46 GiB) |
| 100 ms process samples | 4,027 |
| Planned packed target selection | 19,000,000 B |
| Planned intermediate bytes | 21,097,408 B |

The [direct combined observation](out-of-core/) demonstrates a real analytical join that reads more than three times the host's physical RAM from disk, with bounded query-owned state. The normal query clock includes execution and result collection. Static explain selects the same packed-reference operator as the measured routes above. This is a single M41 capacity run. The matched timings cover both revisions on the separate full single-side scans and the smaller-work clustered and shuffled joins. The previous M40 Cartesian window assignment would entail many repeated traversals of the 64 payload fields in the combined shape. The long direct time also exposes the remaining physical I/O cost for dense unselective workloads.

## Transaction and retained-read checks

After the primary read suite the full file SHA-256 remained identical to its pre-read hash. The [storage fingerprint](storage.json) identifies the exact revision 15 data file read by both engines. All subsequent updates below used the same large database after read timing.

A targeted edit changed a reference and string label on source entity 50,666,793. The revision 16 write receipt reported one changed owner and elapsed 104.159 ms. The pinned revision 15 view continued to return 941,178 selective clustered assignments and no result for the new label. The fresh revision 16 view returned 941,177 assignments and the exact new label's rank, 50,666,792. Its selective count took 23.111 ms on the packed method. The retained and fresh checks include the newly modified page where immutable base statistics cannot be reused.

A distinct writer then committed an ordinary reference edit to source entity 5 during a broad clustered count over the pinned revision 16 view. The reader and writer ran on distinct threads. The native monotonic timestamps establish the overlap.

| Concurrent action | Time from broad-read start |
|---|---:|
| Reader starts | 0 ms |
| Writer starts | 75.025 ms |
| Revision 17 commit | 364.465 ms |
| Reader finishes | 1,595.471 ms |

The broad reader returned its exact revision 16 count of 71,529,411. A new view at revision 17 returned 71,529,410. The overlapping writer elapsed 289.440 ms. The [raw mixed records](mixed/) capture the two receipts, revision/count pairs and absolute monotonic timestamps. The DLMDB data file grew by 49,152 B through the two updates, with 16,777,216 B of additional allocated filesystem blocks. This is one successful pinned update and one genuine overlapping read/commit on the large store, with two independently checked decrements and direct projection of the new label.

## Admission cost of statistics

A separate 4,000,004-owner generated input compared ordinary admission of an eight-attribute numeric group (32,000,032 facts, 256,000,256 value bytes) and a string group (4,000,004 facts, 96,000,096 value and pool bytes). Each group ran twice on each revision in a new empty database, with reversed order. Both engines saw the same source file bytes, checked admission receipts and identical fact counts. Generation, file hashing and unrelated groups are outside these timings.

| Group | M40 admission, s | M41 admission, s | Median M41/M40 |
|---|---:|---:|---:|
| Numeric payload | 0.096418, 0.102540 | 0.178285, 0.169906 | 1.750× |
| String labels | 0.027233, 0.034232 | 0.055104, 0.050409 | 1.717× |

This small [matched ingestion control](overhead/) makes the extra native statistics pass visible. Its median admission overhead is approximately 75.0% for the numeric group and 71.7% for the label group, or about 74.6 and 22.0 ms respectively. The intervals are short relative to the 100 ms sampler, so their sampled memory peaks are coarse. The full-scale 15-group M41 admission includes this additional work and took 409.422 s across its native clocks. The smaller matched ratios characterize the respective admitted groups.

## JOB regression

The unchanged [113-query JOB driver](../../jank/job_bench.jank) was run on two private layouts of the fixed revision 21 archive. The private original holds all 277,878,454 facts and 81 attributes. The forced-segmented layout uses the existing 1,048,573-row repack boundary, 385 nonempty intervals and newly admitted M41 statistics. Its group admission passed all 21 receipts and took 15.922 s end to end. The two engine revisions then read exactly the same file for each layout. The [preparation records](job/preparation/) hold receipts, segment counts and physical sizes.

Each layout used a separate initial fresh process per revision followed by M40/M41 and M41/M40 measured passes. All 1,356 answers across primes and timed runs matched the fixed reference. The median below is the median of the two whole-suite sums of per-query clocks. Original file and per-layout hashes were identical before and after all reads.

| JOB layout | M40 timed passes, s | M41 timed passes, s | M41 median change | M40/M41 median sampled footprint, MiB |
|---|---:|---:|---:|---:|
| Private original | 4.100874, 4.091739 | 4.127606, 4.077950 | +0.16% | 215.1 / 214.5 |
| Forced-segmented with statistics | 3.989527, 3.951735 | 3.993863, 3.908019 | −0.50% | 230.7 / 233.4 |

The full suite medians are close. The largest individual median query increases were 2.059 ms for legacy 30c and 3.411 ms for segmented 31b. The largest individual improvements were 3.285 ms for legacy 19b and 2.921 ms for segmented 16a. These are two measured observations per arm and the full [original](job/job-private/) and [segmented](job/job-segmented/) results retain each query's timings as well as suite summaries.

The recorded private original and segmented data files are 3,530,440,704 and 3,519,561,728 B respectively. The original external archive was verified using its pinned SHA-256 before and after the regression.

## Reproduce

Run from the repository root on the native Jank/DLMDB toolchain. The scale study held an 85 GiB generated input and an 85.10 GiB store concurrently, plus modest diagnostic data. Use a scratch volume with enough capacity for these files and normal filesystem headroom. The inputs and the database are separate from the original JOB archive.

```sh
script/build-jank-dlmdb
report=benchmarks/JOB-bench/results/M41
old_report=benchmarks/JOB-bench/results/M39
scratch=$(mktemp -d)
mkdir "$scratch/m40-source"
git archive 4f32d079 src | tar -x -C "$scratch/m40-source"
sh "$report/tools/build.sh" "$scratch/m40-source/src" "$scratch/m40" m40 ""
sh "$report/tools/build.sh" src "$scratch/m41" m41 ""
c++ -std=c++20 -O3 "$report/tools/generate.cpp" -o "$scratch/generate"
"$scratch/generate" "$scratch/input" 152000000 8000003

python3 -B "$report/tools/scale.py" admit "$scratch/results/admission" \
  --m41 "$scratch/m41" --database "$scratch/database" --input "$scratch/input"
sh "$report/tools/study.sh" "$scratch/results" "$scratch/database" "$scratch/input" \
  "$scratch/m40" "$scratch/m41"
python3 -B "$report/tools/verify_bounds.py" "$scratch/results" --extract "$scratch/database"
sh "$report/tools/warm.sh" "$scratch/results/warm" "$scratch/database" "$scratch/input" \
  "$scratch/m40" "$scratch/m41"
python3 -B "$report/tools/scale.py" mixed "$scratch/results/mixed" \
  --m41 "$scratch/m41" --database "$scratch/database" --input "$scratch/input"
sh "$report/tools/ingest-control.sh" "$scratch/results/overhead" "$scratch/overhead" \
  "$scratch/generate" "$scratch/m40" "$scratch/m41"
```

The measured broad-read overlap succeeded on the first attempt. For future reproductions where the commit finishes after the read, the optional longer overlap control uses `scale.py concurrent-long` with the same output, database and input arguments as the mixed control. The source owner 6 is unmodified by the mixed control. Run this only after the original two edit observations, on the mutable scratch scale store. The independent oracle for this control requires the initial rank-scoped payload count, exactly one fewer owner after the update and the old/new field values 5 and 0.

The JOB regression uses the original fixed archive specified by `JOB_STORE`, the M39 dump/repack drivers and a private newly admitted segmented store with statistics.

```sh
c++ -std=c++20 -O3 "$old_report/tools/repack_job.cpp" -o "$scratch/repack-job"
sh "$report/tools/job-study.sh" "$scratch/results/job" "$scratch/job" "$JOB_STORE" \
  "$scratch/m40" "$scratch/m41" "$scratch/m41/dump-job" "$scratch/repack-job"
```

The [binary and compiler fingerprints](build.json), [M40 source manifest](m40-source.sha256), [M41 frozen source manifest](m41-source.sha256) and [ordered execution logs](execution/) identify these builds and runs. The host was an Apple M4 Pro with 24 GiB RAM, running native Jank AOT O3 with the pinned DLMDB library. The ordered console logs are abbreviated. The complete EDNL records retain the checked native output, with 100 ms process samples and separate QA. The primary query clocks exclude physical preparation, file hashing, process startup, initial open and static explain. The result conversion is included. The sampling window covers process setup as well as execution, and the last counter sample may precede process exit. The macOS sampler reads `rusage_info_v2` for physical footprint, resident bytes, page-ins and cumulative physical disk-read bytes. These counters describe the full sampled process. Separate measured explain invocations capture route and execution work. The operating system page cache persists between runs.

All published evidence, offline calculations, exact answer checks, memory peaks, the independent storage bounds audit and QA may be reverified without the large database.

```sh
python3 -B "$report/tools/verify.py" "$report"
```
