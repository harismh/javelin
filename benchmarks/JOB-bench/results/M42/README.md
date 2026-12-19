# M42 · Scanning more data than fits in memory

On a machine with 24 GiB of RAM, Javelin counted **144,875,020 matches**
across 64 columns in **62.08 seconds**, down from **281.00 seconds** on
M41. Both builds ran once on the same 85.10 GiB database of 10.78 billion
synthetic facts. Each read about 73.1 GiB from disk. The **4.53× speedup**
exceeded the 2× goal. The original M41 run took 418 seconds, so the
comparison here uses the fresh M41 measurement.

[Read-ahead and larger join blocks](../../../../doc/adr/0054-scan-io.md)
also sped up a second join with a rank filter by 4.60×. Standalone
scans of each table were 1.65–1.67× faster. The largest increase among
four primed join counts was 2.55%. The wildcard text query took 6.8%
longer by median across two runs per build. [Both IMDb layouts](#job-regression)
reproduced every expected answer, with median changes of +0.13% and
−1.54%. A [concurrent commit](#sparse-transactional-reads-and-live-writer-overlap)
preserved the count seen by the reader on the older revision.

[DuckDB](#duckdb-stored-table-sql-comparison) counted the same matches
in 51.87 seconds on one thread with default compression and 193.19 seconds
with compression disabled. The 14-thread runs took 23.00 and 44.83 seconds,
respectively. The repeating values in these columns compress well.
The [memory measurements](#combined-query-and-measured-process-footprint)
separate physical footprint from resident memory. For M42 the respective
peaks were 128 MiB and 6.36 GiB.

## Identical physical data and workload

M42 uses the deterministic 152-million-source and 152-million-target-owner fixture from [M41](../M41/README.md). The stored attributes include ranks, unique 16-byte labels, two scalar reference mappings, a source value missing on every seventeenth source ID, and 32 dense numeric payload attributes on each side.

The source IDs are 1 through 152,000,000 and target IDs run from 152,000,001 through 304,000,000. For source offset `i`, the clustered reference points to target offset `4*(i//4) + i%2`. The shuffled reference applies the same fan-out mapping to `(i*104729) % 152000000`. Every payload field `j` contains `(i + 17*j) % 1024` and is stored as a signed 64-bit value. The full source/target payload predicates each require all 32 fields to differ from zero.

| Physical property | Observed |
|---|---:|
| Facts | 10,783,058,824 |
| Source and target owners | 304,000,000 |
| Attributes | 71 |
| Groups and physical segments | 15 / 1,394 |
| Payload value bytes, each side | 38,912,000,000 |
| Payload value bytes, both sides | 77,824,000,000 (72.48 GiB) |
| Full data file and allocated size | 91,372,257,280 (85.10 GiB) |
| Host physical RAM | 24 GiB |
| Persisted physical bounds | 1,394 (189,123 B) |

The physical data was regenerated in 33.96 s. Every input catalog and blob SHA-256 matches the M41 [input manifest](../M41/input-manifest.json), and the [M42 independent audit](storage-audit.json) rechecked all saved bounds and physical lengths. Group admission used ordinary `d/fill-columns-lazy!` with the M41 engine, pausing after group 11 for the flag diagnosis. Final revision 15 reopened with all 10,783,058,824 facts. The sum of preparation admission clocks was 442.394 s, including some overlap with preparatory compilation and QA. These preparation clocks are outside the matched query timing.

The revision 15 DLMDB data file was **byte-identical to M41** before scoring, as verified by the full SHA-256 in [storage.json](storage.json). Representative immutable payload/catalog byte comparisons covered 111 samples across all fifteen groups. Both final engines read the same complete file using ordinary public `d/q`. The full SHA remained the same after every read, diagnostic and private-clone write control.

## M42 mechanism

The production reader retains the existing map-open flags. A scoped best-effort `MADV_WILLNEED` hint now applies to large, active borrowed immutable value intervals. The policy clips each advised interval to its physical mapping and limits its length to 32 MiB. A cheap 64-position active-mask sample requires at least three quarters active. Small intervals and sparse masks retain ordinary reads. Positive numeric ranges additionally require broad overlap with the segment's recorded bounds, and string hints are confined to supported `not=` reads of value offsets. The existing statistics pruning runs before advice.

For wide, sufficiently dense packed-join nodes the operator can increase its owner window to fit both the per-column byte limit and a 1 GiB logical input limit per owner window. The packed-selection, descriptor and scratch estimate remains governed by the existing 256 MiB budget. Plans whose scratch remainder would produce a packed window below 4,096 owners decline to the prior supported fallback. The direct full 64-payload-field join now selects a 4,063,232-owner block instead of the M41 1,048,576-owner block. The active view owns all borrowed ranges. The range hint preserves the map's existing global advice policy across readers and falls back to ordinary execution if the OS rejects it.

The [frozen-source QA](qa/README.md) passed 130 calls over 124 Jank files, the 100-case all-disk compiler sweep across 37 families, and 96 abrupt-exit recovery cases. It includes native dense/sparse scan policy, clipped and legacy pieces, mixed-width physical references, wide IDs, retained views, range eligibility, bounded scratch and near-budget packed fallback. A test-only parenthesis correction was made during QA and the affected shard reran successfully. All primary timings use the frozen source and ran after QA became idle.

## Controlled M41 read-ahead diagnostic

The M41 native column-reader path opened DLMDB with `MDB_NORDAHEAD`. The pinned DLMDB implementation applies `MADV_RANDOM` to the complete mapping when this flag is present (`mdb.c`, around lines 8539–8547). This gives a controlled opportunity to distinguish storage traffic from the time needed to service that traffic.

The regenerated M41 fixture was admitted through group 11 in its original group order. At that point revision 11 held 5,919,058,824 facts, all 32 dense source payload columns, and the original rank, value, reference and label groups. The source-only count touches 38,912,000,000 B of payload values and returns 147,250,014.

Both flag arms use one fresh frozen-M41 native binary with the [diagnostic driver](tools/readahead42.jank), whose wrapper changes only the native read-only open flag before ordinary query execution. It records the flags requested by the engine, passed to DLMDB, and returned by `mdb_env_get_flags`, and asserts the selected native flag state. The ordinary query clock starts after opening the view and checking its compiled plan. Runs are serial, default first and NORDAHEAD second, with the existing cache retained.

| Revision 11 source scan | Native flags | Query seconds | Last disk reads, B | Last page-ins | Peak physical footprint, MiB | Peak resident, GiB |
|---|---:|---:|---:|---:|---:|---:|
| M41 OS-default advice | 2,228,224 | 83.329572 | 38,919,913,472 | 2,375,270 | 138.34 | 3.97 |
| M41 NORDAHEAD | 10,616,832 | 118.525698 | 38,920,294,400 | 2,375,544 | 138.06 | 5.99 |

The two arms read almost identical physical bytes, over the host's 24 GiB RAM, and checked the same exact count. The 1.422× time ratio corresponds to 29.7% shorter elapsed time with default advice on this one observed source-side pair. The comparable physical traffic supports a difference in access efficiency. The revision 11 observations are separate from the final matched revision 15 study.

A provisional M42 binary then ran the same source-only count on revision 11 using its normal scoped hint policy, with packed-join widening inactive for this one-alias query. It counted all 147,250,014 owners in 73.345764 s, with 38,938,873,856 B sampled disk traffic, 2,376,758 page-ins, 138.46 MiB sampled physical footprint and 6.03 GiB sampled residency. This is a 1.616× time ratio against the NORDAHEAD arm in the same sequence. The [provisional pilot](diagnostics/pilot/) includes its exact source patch and manifest. The final policy broadened eligible numeric range scans and added a tiny-window fallback before full QA. The pilot is exploratory evidence for the range-hint mechanism.

## Fresh matched full out-of-core join

The primary pair runs one ordinary public query per engine in fresh processes, M42 first and M41 second. Both read the same quiescent revision 15 data file and use the exact same [checked query driver](../M41/tools/scale41.jank). The clustered reference joins the two 152-million-owner domains and applies all 64 nonzero payload predicates. Each query counted **144,875,020 matching assignments**, as derived by the independent residue/fan-out oracle.

| Direct combined observation | M41 | M42 |
|---|---:|---:|
| Query seconds | 281.002811 | 62.083327 |
| Last sampled physical disk reads, B | 78,477,168,640 | 78,448,316,416 |
| Last sampled disk reads, GiB | 73.09 | 73.06 |
| Last sampled page-ins | 4,789,826 | 4,788,121 |
| Sampled peak physical footprint, MiB | 128.41 | 127.99 |
| Sampled peak resident memory, GiB | 5.71 | 6.36 |
| Native block rows | 1,048,576 | 4,063,232 |
| Estimated intermediate bytes | 21,097,408 | 27,126,720 |
| Packed target-selection bytes | 19,000,000 | 19,000,000 |

The fresh matched time ratio is **4.526×**, a 77.9% reduction in elapsed time. Both processes read more than three times the host RAM from disk, with an observed physical byte difference below 0.04%. The last-sampled physical read rate increased from approximately 0.279 GB/s to 1.264 GB/s. The wider bounded masks add estimated intermediate bytes and sampled resident memory while the charged process physical footprint stays near 128 MiB. These are query measurements with one observation per arm, so the report retains both timings and counts.

The older M41 report observed 418.008 s for this same full query on byte-identical data, illustrating substantial variability in physical I/O throughput across runs. The primary speedup uses the fresh 281.003 s control. The [direct raw observations](combined/) include all result, plan, time, footprint, resident and disk samples. No profiler or diagnostic observer was active during these plain query clocks.

## Matched full single-side scans

Each single table carries 38,912,000,000 B (36.24 GiB) of payload values. The 32-condition ordinary counts use the existing windowed weighted-tree plan and count 147,250,014 qualifying owners. Each side was measured once per engine, using M41→M42 for the source and M42→M41 for the target, with no map-policy overrides.

| Side | M41 seconds | M42 seconds | Time ratio | M41 disk reads, B | M42 disk reads, B |
|---|---:|---:|---:|---:|---:|
| Source | 125.569374 | 75.346137 | 1.667× | 38,967,410,688 | 38,946,164,736 |
| Target | 148.069722 | 89.823582 | 1.648× | 38,947,889,152 | 38,929,625,088 |

Both full scan pairs read almost the entire physical payload bytes for the relevant side. The ordinary one-alias path retains its prior window budget and the physical attribute pieces are around 8 million rows. The M42 scoped-hint path shows roughly 40% lower elapsed times in these two pairs. Charged footprint samples are around 154–155 MiB in all four runs, with peak resident memory 5.76/6.16 GiB on the source and 5.66/5.86 GiB on the target (M41/M42). [All four direct observations](scans/) retain the physical, resident and page-in counters and exact answers.

## Held-out wide range join

A second wide join adds the independent target predicate `rank < 19000000` to the full 64-payload-field shape. The clustered fan-out and payload residues give exactly 18,109,386 matching assignments. This tests the generalized numeric-range design on the same 304-million-owner store.

| Direct observation | M41 | M42 |
|---|---:|---:|
| Query seconds | 58.164333 | 12.656177 |
| Native block rows | 1,048,576 | 4,063,232 |
| Last disk reads, B | 11,199,746,048 | 11,286,560,768 |
| Peak sampled physical footprint, MiB | 77.7 | 80.4 |

The [matched wide-range pair](wide-range/) has a 4.596× time ratio with closely matched physical disk traffic and includes ordinary public query clocks. A separate [independent SQL form](duckdb/auto/threads-1/sql/wide-prefix-join.sql) uses the same target range and payload conditions.

## Narrower calibrated controls

The primary [nine narrower matched shapes](matched/) retain two reversed fresh-process pairs. Several first uses encountered substantial physical traffic, including M41 exact string (0.886 s and 181.94 MB read) followed by a much faster second observation. A separate [primed control](warm/) ran a fresh process per engine first, then two reversed fresh-process pairs on each of eight shapes. The complete primary and primer evidence remains separate.

| Shape | Primed M41 seconds | Primed M42 seconds | Last M41 disk-read bytes | Last M42 disk-read bytes | M42 median change |
|---|---:|---:|---:|---:|---:|
| numeric-selective | 0.028439, 0.027460 | 0.024556, 0.024378 | 0, 212,992 | 65,536, 0 | -12.46% |
| numeric-broad | 0.103086, 0.104524 | 0.101391, 0.102059 | 0, 0 | 0, 0 | -2.00% |
| string-selective | 0.041275, 0.043868 | 0.040724, 0.042514 | 0, 0 | 0, 0 | -2.24% |
| cluster-selective-count | 0.027131, 0.028326 | 0.028193, 0.028316 | 0, 0 | 0, 0 | +1.90% |
| shuffle-selective-count | 0.427177, 0.439903 | 0.371532, 0.503250 | 16,384, 0 | 212,992, 0 | +0.89% |
| cluster-broad-count | 0.234154, 0.235301 | 0.240800, 0.240620 | 212,992, 0 | 0, 0 | +2.55% |
| shuffle-broad-count | 0.562519, 0.704189 | 0.501797, 0.767580 | 81,920, 0 | 16,384, 212,992 | +0.21% |
| shuffle-broad-min | 3.610267, 1.442020 | 1.296101, 1.413332 | 238,911,488, 19,726,336 | 212,992, 1,458,176 | -46.37% |

The calibrated numeric, exact-string and count pairs have negligible measured storage traffic. The clustered broad count median is 2.55% higher in M42, and the other three primed join-count medians are within 1.9%. Numeric selective is approximately 3.5 ms quicker. The shuffled broad minima pair still has unequal physical traffic, particularly for the first M41 pass. Its faster M41 observation is 1.442 s versus 1.296 and 1.413 s on M42. The large median change incorporates first-use I/O. The 100 ms sampler can miss transient footprint peaks, especially sub-30 ms numeric-selective and clustered-selective queries. Those sampled memory peaks are coarse relative to the query clocks.

The primary broad string glob returned the correct minimum rank 0 across all four observations. It was excluded from further priming because every pass incurred sustained physical disk reads, as documented in [the warm policy](warm-policy.json).

| Broad glob pass | M41 seconds / last read B | M42 seconds / last read B |
|---|---:|---:|
| First pair (M42→M41) | 46.938986 / 4,871,835,648 | 64.502224 / 4,509,495,296 |
| Reversed pair | 59.327883 / 4,880,080,896 | 48.955274 / 4,895,825,920 |

The broad wildcard median was 6.8% higher in M42, amid variable storage throughput and similar required physical traffic. The final trace has zero advice calls for this wildcard. All four observations characterize disk-dominated execution.

## Final observed scoped advice

The measured [access traces](diagnostics/final-access/) ran separately from the plain timed queries. The counter measures successful advisory requests and their requested clipped lengths. This is distinct from the sampled physical disk I/O counter.

| M42 trace | Successful advice calls | Requested bytes |
|---|---:|---:|
| Selective numeric interval | 0 | 0 |
| Broad numeric half-range | 1 | 33,554,432 |
| Exact selective string | 0 | 0 |
| Broad wildcard string | 0 | 0 |
| Clustered selective count | 9 | 31,999,988 |
| Clustered broad count | 94 | 383,852,528 |
| Shuffled selective count | 162 | 607,852,324 |
| Shuffled broad count | 171 | 671,852,332 |
| Shuffled broad minima | 171 | 671,852,332 |
| Wide target-prefix join | 491 | 10,561,873,892 |

The selective numeric trace retained the existing 18 impossible/one read decisions. The broad numeric trace had nine fully satisfying and nine impossible decisions, with one read. The exact string retained 36 impossible/two read decisions and the wildcard visited all 38 slices. The numeric and string selective cases therefore retain their conservative pruning and avoid extra advice.

For the held-out wide target-prefix query the measured packed operator selected 18,406,258 target owners, visited 24,379,392 source-domain rows and pruned 127,620,608 source-domain rows, counting exactly 18,109,386 assignments. It used 4,063,232-owner blocks with 19,000,256 fixed bytes and 8,126,464 scratch bytes inside the 256 MiB estimated intermediate-state budget. Its measured trace read 11,203,944,448 physical bytes.

## Isolated window and hint experiments

The following exploratory ablation repeats the held-out wide target-prefix query after the main study. One M41 ordinary process and three M42 diagnostic processes use the same original revision 15 data. The M42 helper dynamically selects the original preferred-window function or a fixed 1M-owner starting size for that query, and optionally replaces the range-hint call with a no-op. This binding is scoped to the independent diagnostic process. Every arm counts the same 18,109,386 assignments through ordinary public `d/q`.

| Wide-prefix diagnostic arm | Block rows | Advice calls | Requested hint bytes | Query seconds | Last physical disk reads, B |
|---|---:|---:|---:|---:|---:|
| M41 ordinary | 1,048,576 | 0 | 0 | 57.846085 | 11,213,987,840 |
| M42 ordinary | 4,063,232 | 491 | 10,561,873,892 | 11.187988 | 11,283,030,016 |
| M42 small blocks with hints | 1,048,576 | 1,505 | 11,165,853,668 | 9.149866 | 11,209,953,280 |
| M42 enlarged blocks without hints | 4,063,232 | 0 | 0 | 51.351737 | 11,290,714,112 |

All four [ablation observations](diagnostics/ablation/) have near-equal physical reads. The hinted variants are much quicker on this held-out selective range. Enlarging the blocks alone yields a modest time reduction in this one experiment. The smaller hinted variant is actually quicker for this shape, so the result supports the scoped advice mechanism and shows that the optimal segmentation of a selective working set is workload-sensitive. These are individual exploratory observations of a different working set from the full combined scan.

### Single-table slice-size diagnostic

The ordinary one-alias path can intersect roughly eight-million-row physical value segments under its 16,777,216-row total budget. A 64 MiB physical value slice can advise at most its first 32 MiB. For the actual layout, the upper bound on advised ordinary 32-field payload slices is 608 × 32 MiB, or 19 GiB of the 36.24 GiB logical value span.

One [separate single-table diagnostic](diagnostics/slice/) keeps the ordinary M42 numeric kernels and the same per-range hint cap. It temporarily limits the existing window iterator to 4,194,304 rows. This produces 39 observed windows over the complete 152-million-owner domain, each of at most 4,194,304 rows. It issues 1,215 successful advice calls for 38,881,398,200 bytes, or 99.92% of the logical source payload values.

The query returns exactly 147,250,014 in **34.917019 s**, compared with the ordinary M42 source scan's 75.346137 s. Its last sampled disk traffic was 37,375,512,576 B (34.81 GiB, approximately 4% below the ordinary scan's traffic), with 138.0 MiB sampled peak physical footprint and 6.28 GiB sampled residence. The 2.158× elapsed-time ratio in these individual observations helps explain the full join's higher I/O throughput. The narrower single-table iterator is a diagnostic override. The production one-alias plan retains its prior behavior in M42.

## Sparse transactional reads and live writer overlap

The matched point control runs ordinary bound-ID scalar `d/q` and complete public `d/entity` fetches against the same pinned transactional view. Each process reads 256 deterministic dispersed source IDs, verifies all values including missing cells and references, and collects point clocks. Across the four fresh-process passes all 2,048 reads matched the fixture oracle. The order was M41→M42 then M42→M41.

| Process order | Scalar median / p95, µs | Full-entity median / p95, µs | Last physical disk reads, B |
|---|---:|---:|---:|
| M41 first | 294 / 627 | 8,634.5 / 120,997 | 297,242,624 |
| M42 first | 47 / 60 | 213 / 306 | 286,720 |
| M42 reverse | 50 / 71 | 193 / 297 | 0 |
| M41 reverse | 48 / 61 | 191 / 265 | 0 |

The first M41 process encountered cold scattered pages. The two zero-disk-read reverse passes give nearly equal scalar and full-entity medians, preserving the sparse point access performance. The [raw point results](points/) preserve all IDs, durations, independently checked scalar and projected entity results, and per-process memory samples.

The original revision 15 data file remained byte-identical after every primary read and trace. Each engine then used a private APFS copy-on-write clone of that same original file for the transactional controls. The first write replaced a reference and label on owner 50,666,793. Both engines reported one changed owner, the pinned old selective count of 941,178 with the new label absent, and the fresh revision 16 count of 941,177 with the new label's exact rank 50,666,792. The M41 and M42 native mixed writes took 113.177 and 114.595 ms respectively.

A distinct writer then updated owner 5 during a broad clustered count on the pinned revision 16 view. In both engines the actual commit timestamp falls inside the reader interval.

| Native event relative to read start | M41, ms | M42, ms |
|---|---:|---:|
| Reader starts | 0 | 0 |
| Writer starts | 63.628 | 55.012 |
| Writer commits revision 17 | 168.507 | 167.259 |
| Reader completes | 1,053.373 | 805.202 |

The pinned reader in both arms returned exactly 71,529,411 and the fresh revision 17 view returned 71,529,410. Each privately cloned data file grew by 49,152 logical file bytes. The [transactional records](mixed/) contain raw native timestamps, write receipts, exact prior/fresh counts and label results, and file sizes. These individual overlapping operations demonstrate the borrowed-read lifetime and writer correctness on the large store.

## JOB regression

The unchanged 113-query JOB benchmark uses the archived revision 21 store with 277,878,454 facts. Both private layouts were regenerated using the M41 preparation and admission drivers and have SHA-256 fingerprints identical to their M41 comparison files. The legacy layout contains the original immutable columns, and the forced-segmented layout uses the existing 1,048,573-row repack boundary, 385 nonempty intervals and M41 persisted statistics. The latter's 21 admission receipts are checked in [the preparation evidence](job/preparation/).

Each layout had one fresh-process prime per engine followed by M41/M42 and M42/M41 timed pairs. The fixed original external archive hash and private data file hash were unchanged across each control. All 1,356 answers across primes and measured runs match the independently published reference.

| Layout | M41 measured suite seconds | M42 measured suite seconds | M42 median change | M41/M42 median peak physical footprint, MiB |
|---|---:|---:|---:|---:|
| Original columns | 4.090284, 4.122827 | 4.105288, 4.118856 | +0.13% | 211.4 / 215.6 |
| Segmented columns with statistics | 4.057289, 4.033886 | 3.939450, 4.027417 | −1.54% | 232.9 / 233.4 |

The whole-suite clock is the sum of each process's 113 query clocks. The largest individual median increases were 3.997 ms for original 29a and 3.195 ms for segmented 12a. The largest individual improvements were 5.896 ms for original 12a and 4.418 ms for segmented 7c. Each has two timed observations. The [original](job/job-private/) and [segmented](job/job-segmented/) raw archives preserve every per-query answer and clock, sampled memory, and process/physical-store fingerprints.

## DuckDB stored-table SQL comparison

The SQL comparison uses DuckDB **v2.0.1** native macOS ARM64 CLI, verified against its [official release artifact](https://github.com/duckdb/duckdb/releases/tag/v2.0.1). The [build fingerprint](duckdb-build.json) records the downloaded archive and executable hashes. The native default thread count is 14 on this host. Both SQL query configurations explicitly use a 16 GiB DuckDB memory-manager limit, 32 GiB maximum temporary-directory size, disabled known-extension auto-install/load and disabled external access. Materialization uses 14 configured threads and preserves insertion order. The primary one-thread SQL runs provide a single-worker comparison and the 14-thread observations show the engine's parallel execution on the same host. The memory setting bounds DuckDB's buffer manager, while the tables below record the sampled full-process memory metrics. [DuckDB settings reference](https://duckdb.org/docs/stable/configuration/overview).

The SQL tables are real stored source and target tables populated by the same independent rank, reference, label and payload arithmetic. Source values absent in Javelin are SQL NULLs. IDs and references use UINTEGER, ranks and numeric payload fields use BIGINT, and labels are VARCHAR. SQL also stores the owner ID explicitly, whereas the Javelin column layout represents physical owner ID through its domain. The query statements scan the stored tables and use ordinary joins and predicates. The [SQL tool](tools/duck42.py) publishes the actual table creation, verification and query scripts with every control.

The two SQL encodings have the same row data. DuckDB's automatic compression persisted the payload values using bit-packing. The forced-uncompressed control persisted every one of the 64 BIGINT payload columns as Uncompressed segments. Both checks counted 152,000,000 rows per table and verified each sampled field against its generating formula. The number of non-null source values also matched the expected count. The archived [auto](duckdb/auto/load/) and [uncompressed](duckdb/uncompressed/load/) storage metadata show actual per-column encodings and row counts.

| SQL preparation and storage | Auto compression | Forced uncompressed |
|---|---:|---:|
| Source CTAS + checkpoint clocks, s | 100.547 | 81.204 |
| Target CTAS + checkpoint clocks, s | 93.431 | 83.012 |
| Total native materialization clocks, s | 193.978 | 164.216 |
| Highest sampled load physical footprint, GiB | 11.71 | 16.85 |
| Highest sampled load resident memory, GiB | 2.87 | 4.92 |
| Database file bytes | 23,271,059,456 | 95,690,436,608 |
| Database file GiB | 21.67 | 89.12 |
| Allocated filesystem bytes | 23,287,050,240 | 95,698,825,216 |

These SQL setup clocks include the engine-side data generation, insertion and checkpoint, with no query result timing mixed into them. Javelin separately generated physical input blobs and admitted them into DLMDB, so these preparation clocks describe their respective workflows. The uncompressed SQL file is comparable in physical scale to Javelin's 85.10 GiB database. Auto compression makes the deterministic values much smaller, an important advantage of the compressed physical format on this fixture. Each SQL query runs in a fresh read-only CLI process. The native `.timer` clock covers the statement and result. The external process sampler also records disk reads, physical footprint, resident memory, page-ins and sampled temporary file lengths.

### Combined query and measured process footprint

Every combined arm counted 144,875,020 matching assignments from its stored data. DuckDB SQL uses one ordinary `COUNT(*)` reference join and the identical 64 conditions, archived as [SQL](duckdb/uncompressed/threads-1/sql/out-of-core-join.sql). The Javelin arms are the fresh matched native pair from this report. Each SQL arm is one physical observation.

| Engine and storage | Threads | Query seconds | Last disk read, GiB | Last page-ins | Peak physical footprint, GiB | Peak resident, GiB |
|---|---:|---:|---:|---:|---:|---:|
| M41 | 1 | 281.003 | 73.09 | 4,789,826 | 0.125 | 5.71 |
| M42 | 1 | 62.083 | 73.06 | 4,788,121 | 0.125 | 6.36 |
| DuckDB auto | 1 | 51.871 | 19.67 | 44 | 16.234 | 4.91 |
| DuckDB auto | 14 | 22.995 | 19.72 | 346 | 16.228 | 4.82 |
| DuckDB uncompressed | 1 | 193.191 | 79.27 | 1 | 17.912 | 5.40 |
| DuckDB uncompressed | 14 | 44.830 | 78.69 | 883 | 18.505 | 5.24 |

The auto-compressed one-thread DuckDB run finishes in 51.871 s against Javelin M42's 62.083 s, reading 19.67 GiB of compressed physical traffic compared with Javelin's 73.06 GiB. Its parallel 14-thread arm finishes in 22.995 s. DuckDB's compressed encoding benefits from the fixture's repeating small values.

The uncompressed one-thread control reads 79.27 GiB, takes 193.191 s and has a sampled charged footprint of 17.91 GiB. M42 achieves a 3.112× elapsed-time speedup against this one-thread raw SQL observation. The 14-thread uncompressed SQL arm completes in 44.830 s, with 78.69 GiB sampled disk reads and 18.50 GiB sampled charged footprint. Both Javelin runs and both uncompressed SQL runs read well beyond host RAM. Javelin M42's charged footprint is only about 0.125 GiB, while its peak resident memory is 6.36 GiB. DuckDB's uncompressed query has a smaller sampled resident peak than M42 and a much larger charged physical footprint. This distinction matters when comparing the engines' resource usage. The process page-in counters differ substantially with the two access mechanisms. None of the recorded SQL process samples showed temporary spill-file bytes.

### Full scans and held-out range

The full side scans each have the same exact 147,250,014 answer. The held-out target-prefix join uses the same additional rank condition on both engines and returns exactly 18,109,386. Timings and last sampled disk traffic are given for both stored formats and thread counts.

| Engine and encoding | Threads | Source seconds / reads GiB | Target seconds / reads GiB | Wide prefix seconds / reads GiB |
|---|---:|---:|---:|---:|
| M41 | 1 | 125.569 / 36.29 | 148.070 / 36.27 | 58.164 / 10.43 |
| M42 | 1 | 75.346 / 36.27 | 89.824 / 36.26 | 12.656 / 10.51 |
| DuckDB auto | 1 | 15.257 / 9.69 | 17.088 / 9.68 | 4.193 / 2.46 |
| DuckDB auto | 14 | 2.195 / 9.70 | 2.308 / 9.68 | 0.616 / 2.49 |
| DuckDB uncompressed | 1 | 72.799 / 38.69 | 83.504 / 38.68 | 35.385 / 10.03 |
| DuckDB uncompressed | 14 | 10.367 / 38.70 | 10.334 / 38.68 | 2.870 / 10.03 |

The uncompressed one-thread SQL single-table scans are close to the M42 production single-table scan times, while the held-out raw one-thread SQL join is 2.80× slower than M42 on this observation. The 14-thread SQL controls show the available parallel throughput on the same host. The compressed scans again benefit from smaller value traffic. The complete [auto 1-thread](duckdb/auto/threads-1/), [auto 14-thread](duckdb/auto/threads-14/), [raw 1-thread](duckdb/uncompressed/threads-1/) and [raw 14-thread](duckdb/uncompressed/threads-14/) archives record 31 exact query observations across the same oracle-controlled forms. The two databases retained their original size and modification time throughout the read-only suites.

## Reproduce and verify

To check the published results offline, run the verifier from the repository root.
It uses the archived samples and test results and needs no database files.

```sh
python3 -B benchmarks/JOB-bench/results/M42/tools/verify.py
```

### Repeat the measurements

For the IMDb step, set `JOB_STORE` to the directory containing the
[original revision 21 snapshot](../../README.md#imdb-snapshot). The driver
checks the hash of `data.mdb`. The synthetic tests generate their own data.

Run from the repository root using native Jank and the pinned DLMDB library. The observed host is an Apple M4 Pro with 14 logical CPUs and 24 GiB RAM. The campaign retained the 85 GiB physical source blobs, 85.10 GiB Javelin data file, the two SQL databases and small private JOB files. Allow roughly 350 GiB of available scratch space including room for temporary SQL spill. The mixed control uses APFS copy-on-write clones to retain the original immutable read file.

The [binary/compiler fingerprints](build.json), [M41 source manifest](m41-source.sha256), [M42 frozen source manifest](m42-source.sha256), [ordered execution logs](execution/) and [QA summary](qa/README.md) identify the actual measured builds. Console logs are abbreviated. Complete EDNL and sampled memory files contain the checked native results.

```sh
script/build-jank-dlmdb
report=benchmarks/JOB-bench/results/M42
m41_report=benchmarks/JOB-bench/results/M41
m39_report=benchmarks/JOB-bench/results/M39
scratch=$(mktemp -d)
mkdir "$scratch/m41-src"
git archive e89791cc src | tar -x -C "$scratch/m41-src"
sh "$report/tools/build.sh" "$scratch/m41-src/src" "$scratch/m41"
sh "$report/tools/build.sh" src "$scratch/m42"

c++ -std=c++20 -O3 "$m41_report/tools/generate.cpp" -o "$scratch/generate"
"$scratch/generate" "$scratch/input" 152000000 8000003
python3 -B "$report/tools/admit42.py" "$scratch/results/admission" \
  --build "$scratch/m41" --database "$scratch/db" --input "$scratch/input" --begin 1 --end 11

python3 -B "$report/tools/query42.py" readahead "$scratch/results/diagnostics/readahead" \
  --m41 "$scratch/m41" --database "$scratch/db" --input "$scratch/input" --reverse --shapes payload-source-broad

mkdir "$scratch/pilot-src"
cp -R "$scratch/m41-src/src" "$scratch/pilot-src/src"
patch -d "$scratch/pilot-src" -p1 < "$report/diagnostics/pilot/source.patch"
sh "$report/tools/build.sh" "$scratch/pilot-src/src" "$scratch/pilot"
python3 -B "$report/tools/query42.py" query-one "$scratch/results/diagnostics/pilot" \
  --m42 "$scratch/pilot" --database "$scratch/db" --input "$scratch/input" \
  --pilot --store-revision 11 --shapes payload-source-broad

python3 -B "$report/tools/admit42.py" "$scratch/results/admission" \
  --build "$scratch/m41" --database "$scratch/db" --input "$scratch/input" --begin 12 --end 15
sh "$report/tools/check-fixture42.sh" "$scratch/results" "$scratch/db" "$scratch/input" "$scratch/m41"

sh "$report/tools/study42.sh" "$scratch/results" "$scratch/db" "$scratch/input" \
  "$scratch/m41" "$scratch/m42" "$scratch"
sh "$report/tools/warm42.sh" "$scratch/results/warm" "$scratch/db" "$scratch/input" \
  "$scratch/m41" "$scratch/m42" skip-glob
python3 -B "$report/tools/ablation42.py" "$scratch/results/diagnostics/ablation" \
  --m41 "$scratch/m41" --m42 "$scratch/m42" --database "$scratch/db" --input "$scratch/input"
python3 -B "$report/tools/slice42.py" "$scratch/results/diagnostics/slice" \
  --build "$scratch/m42" --database "$scratch/db"

c++ -std=c++20 -O3 "$m39_report/tools/repack_job.cpp" -o "$scratch/repack-job"
sh "$report/tools/job-study42.sh" "$scratch/results/job" "$scratch/job" "$JOB_STORE" \
  "$scratch/m41" "$scratch/m42" "$scratch/m41/dump-job" "$scratch/repack-job"
```

The warm control uses `skip-glob` in the recorded schedule because all four primary wildcard observations read multiple gigabytes. The other eight shapes retain both primes and reversed pairs.

For the official DuckDB ARM64 CLI, download the pinned archive and verify its release SHA-256 before extraction. Keep the executable and all generated SQL tables in the private scratch area. The recorded SQL configurations exclude automatic extension installation/loading and external access during benchmarks.

```sh
mkdir "$scratch/duckdb"
curl --fail --location \
  https://github.com/duckdb/duckdb/releases/download/v2.0.1/duckdb-cli-osx-arm64.tar.gz \
  -o "$scratch/duckdb/duckdb-cli-osx-arm64.tar.gz"
printf '%s  %s\n' '7809dc1ea9215db53f76bdd539e38186c2310b6a3b5800581bf65876048556aa' \
  "$scratch/duckdb/duckdb-cli-osx-arm64.tar.gz" | shasum -a 256 -c -
tar -xzf "$scratch/duckdb/duckdb-cli-osx-arm64.tar.gz" -C "$scratch/duckdb"
sh "$report/tools/duck-study42.sh" "$scratch/results/duckdb" "$scratch/duckdb-data" \
  "$scratch/duckdb/duckdb"
```

The native process sampler uses the Darwin `rusage_info_v2` counters at 100 ms intervals. The SQL runner checks more frequently only until the initial positive process sample. The physical footprint and resident peaks measure sampled full-process memory. Very short statements may finish between samples. Disk-read counters are cumulative full-process observations at their last sample, including engine setup. The query clocks themselves exclude independent input generation, open and static plan checks in Javelin, and SQL setup and connection settings in DuckDB. Ordinary process order retains the OS cache.
