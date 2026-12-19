# M39 segmented column capacity and JOB

M39 extends the immutable column store so a logical attribute can contain multiple independently addressed value, bitmap and pool blobs. The count and minimum reducers can now window large segmented alias domains and combine their exact partial results. The ordinary query API is unchanged.

## Physical scale results

The final default writer admitted **1,100,000,000 facts** in the first stage and **2,167,649,107 facts** in the completed store. Both revisions were reopened and queried successfully. The final revision exceeds the signed 32-bit fact-count boundary. Actual stored rank and value columns each use 4,400,000,000 value bytes, and the name attribute uses 8,800,000,000 pool bytes. Each logical total exceeds the 4 GiB−1 limit that still applies to an individual DLMDB value. The largest individual blob in this fixture is 67,108,784 bytes.

| Reopened revision | Revision 2 | Revision 5 |
|---|---:|---:|
| Facts | 1,100,000,000 | 2,167,649,107 |
| Nonempty physical segments | 264 | 530 |
| Database file, bytes | 15,542,026,240 | 22,284,075,008 |
| Allocated file bytes | 15,544,647,680 | 22,296,346,624 |
| Address-space mapping, bytes | 16,692,101,120 | 22,774,120,448 |
| Incremental admission process, s | 40.565 | 17.688 |
| Sampled peak admission physical footprint, GiB | 10.37 | 4.21 |
| Query process, s | 108.641 | 19.642 |
| Sampled peak query physical footprint, MiB | 84.68 | 93.77 |
| Sampled peak query resident memory, GiB | 7.65 | 5.14 |

Full byte verification compared 1,595 persisted blobs with the 22,275,051,412 bytes of prepared input, including every catalog, value cell, bitmap and string record. At revision 2 this separate verification took 80.77 s, and at revision 5 the three newly added groups took 38.49 s. The physical footprint peaks during byte verification were 46.87 and 42.86 MiB respectively. Input file hashes and the two database SHA-256 values are recorded in [the scale metadata](scale/metadata.json) and [input manifest](scale/input.tsv).

The [independent DLMDB metadata audit](preparation/storage-audit.tsv) confirms both exact positive header totals, the summed catalog counts, the segment count and the physical file sizes. The map sizes describe address space, while the file sizes describe the actual stores. The admission receipts and sampled footprints appear in [scale/](scale/).

| Stage | Plain query operation | Compiled plan | Result | Time, s |
|---|---|---|---|---:|
| 1 | Count root rank presence | Windowed weighted tree | 550,000,000 | 0.594 |
| 1 | Minimum rank in final 101 IDs | Segmented generated minimum | 549,999,900 | 11.130 |
| 1 | Minimum of all names | Windowed semijoin minima | `rd0000000001` | 41.909 |
| 1 | Minimum name in final 101 ranks | Windowed semijoin minima | `rd0549999900` | 12.393 |
| 1 | Rank for exact final name | Windowed semijoin minima | 550,000,000 | 42.226 |
| 2 | Count present signed values | Windowed weighted tree | 517,647,059 | 0.649 |
| 2 | Count joined roots in buckets 0–255 with present values | Windowed weighted tree | 129,411,915 | 5.649 |
| 2 | Joined rank, name, dimension label and value minima | Windowed semijoin minima | [549990401, `rd0549990401`, `gd0550000001`, −549999872] | 13.055 |

A presence count reads occupancy and join weights, while the numeric and pooled string predicates scan physical values. Each listed query was executed once on the reopened store. The results establish real admitted capacity and bounded query-local state for these supported reductions. The OS page cache carried between processes, and the resident memory series includes mapped file pages.

## Matched IMDb JOB results

The native M39 build completed all 113 queries on both layouts. Every one of the 1,695 observations, including the three priming passes, matched the archived answers. The scored results comprise four passes per arm on an Apple M4 Pro with 24 GiB of RAM and macOS 27.0.1.

| Metric | M38 legacy | M39 legacy | M39 segmented |
|---|---:|---:|---:|
| Median whole suite, s | 4.006 | 4.355 | 4.259 |
| Sum of 113 per-query medians, s | 3.955 | 3.954 | 4.235 |
| Median sampled peak physical footprint, MiB | 215.2 | 214.7 | 232.7 |
| Median sampled peak resident memory, MiB | 2,532.5 | 2,522.8 | 2,151.5 |
| Database file, bytes | 3,530,440,704 | 3,530,440,704 | 3,519,414,272 |

The primary median whole-suite time was 8.7% higher for M39 legacy and 6.3% higher for M39 segmented relative to M38. Whole-suite times varied across the matched runs. The four M38 observations were 4.004, 5.054, 3.888 and 4.007 s. M39 on the same legacy database took 4.806, 3.883, 3.904 and 5.237 s. The segmented arm took 4.273, 4.213, 7.248 and 4.244 s. Individual spikes in queries such as 10a, 10c, 12a and 16a reached hundreds of milliseconds in all three arms. On individual-query medians, M39 legacy matches M38 within 0.001 s summed across the suite. Segmentation adds 7.1% to this aggregate, with 17 of 113 queries faster than M39 legacy. The largest extra median times were 10.1 ms for 25a and 9.3 ms for 31c. The segmented layout has lower sampled resident memory and a slightly higher charged footprint. All passes remain in the primary [raw records](matched/), and the [per-query medians](matched/per-query.csv) preserve the individual results.

The segmented store was admitted using default production map sizing in 11.02 s with a peak sampled physical footprint of 1,477,609,608 bytes. Its 385 nonempty physical segments cover the original fact count and revision. The repack and admission are separate from query timing. See [group counts](preparation/job-groups.csv) and [admission evidence](preparation/job-admission/).

### Confirmation and focused execution

A separate confirmation after the scale study used fresh primes and two balanced rounds, with the segmented arm in the middle position for both scored rounds. This fills the missing positions in the original four-pass schedule. M38 recorded 11.538 and 3.964 s, M39 legacy 3.961 and 4.000 s, and M39 segmented 5.806 and 4.218 s. All 1,017 answers, including primes, matched. Across six observations per arm each arm occupied each scored position twice. The pooled suite medians were 4.006, 3.980 and 4.259 s, and the respective sums of the 113 pooled query medians were 3.968, 3.960 and 4.210 s. These secondary numbers preserve the 4-round primary result above. The [confirmation data](diagnostics/confirmation/) retain every observation.

The [focused control](diagnostics/focus/) alternated legacy and segmented M39 for 12 warmed passes per query on six selected forms. All 144 timed answers matched. The plan method was semijoin minima for both layouts. An untimed trace recorded actual physical interval requests and mask allocations in the same snapshot.

| Query | Legacy median, ms | Segmented median, ms | Segmented work (interval requests / returned slices) |
|---|---:|---:|---:|
| 25a | 62.252 | 68.379 | 24 / 370 |
| 31c | 46.394 | 52.195 | 29 / 410 |
| 10a | 52.372 | 55.326 | 21 / 244 |
| 10c | 63.176 | 64.704 | 15 / 160 |
| 12a | 17.765 | 18.631 | 24 / 103 |
| 16a | 33.096 | 35.802 | 23 / 253 |

The trace recorded equal alias domains and equal mask allocation counts and rows across layouts. Query 31c used 11 masks covering 66,658,304 rows in each layout. The legacy path operated on its original direct blobs. The segmented path had 18 logical attributes comprising 182 physical intervals for 31c, and its execution requested physical slices 29 times. Added interval traversal and per-pool handling are consistent with the persistent 2.4–12.5% overhead on these warmed forms. The timing of the individual physical operations and the cause of sporadic whole-pass spikes remain open. See [all trace counters and medians](diagnostics/focus/per-query.csv).

## Method

The M38 baseline was built from all 94 source files at commit `96d7cc57`. The final M39 source is recorded in [m39-source.sha256](m39-source.sha256), and both build fingerprints, the pinned DLMDB revision and the Jank binary version appear in [build.json](build.json). Native benchmark builds use AOT `-O 3`.

The matched JOB run uses the original 113 IMDb Datalog forms, answers and fixed revision 21 archive containing 277,878,454 facts. The [existing benchmark driver](../../jank/job_bench.jank) copies the archive into a private directory and adapts its old metadata identifiers. Both the M38 and M39 binaries query that same private legacy snapshot (`JAVELIN-COLUMNS-LE-V1`). The segmented layout uses the `JAVELIN-COLUMNS-SEGMENTS-V1` catalog identifier. A third arm queries a fresh segmented snapshot produced from the same 21 physical groups.

The repack diagnostic copies scalar values and occupancy bits into intervals of at most 1,048,573 rows, rewrites occupied string offsets relative to their physical pool and verifies every catalog's fact count. The ordinary lazy column writer admits each of the 21 new groups. The same M39 executable runs all 113 unchanged forms on this separate database, with revision and exact answer verification in the driver.

Each arm receives one fresh-process prime followed by four fresh measured processes. The scored order rotates the segmented arm and alternates M38 and M39. All query times include result realization. The 100 ms Darwin sampler records resident memory and charged physical footprint separately. File-backed pages can contribute to resident memory without the same charged footprint. The matched comparison uses the median of four suite totals and the per-query median of the four observations. Both original and private store file hashes are checked before and after the timed work.

The capacity study uses a deterministic synthetic fixture to scale physical columns and a small dimension join. It uses 550,000,000 root IDs, a signed long rank and a unique 12-byte name. The second stage adds a compact reference to a dimension of 1,024 entities and a signed long value absent on every seventeenth root. The dimension has two typed attributes. The root inputs use nonaligned segment boundaries, bitmap tails and segment-local string offsets.

| Attribute | Value formula |
|---|---|
| `:root/rank` | Root ID |
| `:root/name` | `rd` followed by the ten-digit zero-padded ID |
| `:root/ref` | 550,000,001 + ((root ID − 1) mod 1,024) |
| `:root/value` | Negative root ID, absent when ID mod 17 = 0 |
| `:dim/bucket` | Dimension ID − 550,000,001 |
| `:dim/label` | `gd` followed by the ten-digit zero-padded dimension ID |

The final capacity run started with 337.86 GiB of free disk space and finished with 317.21 GiB available before scratch cleanup. The [physical generator](tools/generate.cpp) writes every cell and string record to the supported segmented catalog format. The [scale driver](tools/scale_check.jank) performs five standard `d/fill-columns-lazy!` admissions in two stages with default local DLMDB durability and map sizing. Each query stage runs in a separate process reopening the published revision through `d/with-transactional-columns`. Every measured query uses plain `d/q`. Both the expected values and selected compiled method are checked before accepting a timing. The independent Python verifier computes the root and join results from the formulas, including the joint period of the 17-row presence pattern and 1,024-way reference pattern. Separate read-only verification compares every persisted catalog, value, bitmap and pool blob with its prepared source file and checks the byte totals.

Physical preparation time, admission time, compiled query time and byte verification time have separate boundaries. This fixture measures production admission and persistence of valid physical segments, plus compiled query execution over the resulting DLMDB file. Canonical raw fact-stream import is exercised by the regression suite. The count and minima methods have row budgets of 16,777,216 and 134,217,728 respectively for windowed execution, with additional existing temporary state. Unsupported queries and unanchored broad synthetic key domains retain the existing fallback rules.

## Regression and scope

The [normalized QA archive](qa/README.md) covers 127 calls across 121 Jank files, the six-case and 100-case all-disk compiler sweeps and 96 abrupt-exit recovery checks. The columns-late shard reran successfully following a test-only journal restore setup correction to open the restored writer before borrowing a view. Focused regressions exercise imported sparse IDs beyond 2³², mixed reference widths, pooled edits, retained readers, recovery, and native cell offsets above 2³¹ bytes.

Development exposed a failed map-growth attempt and signed 32-bit wrapping of large metadata sums. Checked wide arithmetic, idle map-capacity preflight and exact positive count/byte verification corrected these issues before the frozen run. The [development observations](diagnostics/development.json) are recorded separately.

The capacity fixture has a single large forward source and a small dimension, and includes full numeric and pooled string scans. Several large alias domains can require repeated physical interval scans across window combinations. Their join runtime depends on cardinality and access shape, while the configured row budgets bound the live mask and weight domains. The recorded 550-million-root query timings are single observations, and the matched IMDb runs characterize the earlier-scale workload.

## Reproduce

Run from the repository root on macOS with the pinned DLMDB library and Jank compiler installed. The [JOB instructions](../../README.md) give the archive and dependency requirements. Allow disk space for the prepared blobs, separate JOB variants and the scale store. Use a new scratch directory and keep the archived data untouched.

```sh
script/build-jank-dlmdb
report=benchmarks/JOB-bench/results/M39
scratch=$(mktemp -d)
mkdir "$scratch/m38-source"
git archive 96d7cc57 src | tar -x -C "$scratch/m38-source"
sh "$report/tools/build.sh" "$scratch/m38-source/src" "$scratch/m38" m38
sh "$report/tools/build.sh" src "$scratch/m39" m39

mkdir "$scratch/job-private" "$scratch/job-dump"
"$scratch/m38/job-bench" --prepare "$JOB_STORE" "$scratch/job-private"
"$scratch/m38/dump-job" "$scratch/job-private" "$scratch/job-dump"
c++ -O3 -std=c++20 "$report/tools/repack_job.cpp" -o "$scratch/repack-job"
"$scratch/repack-job" "$scratch/job-dump" "$scratch/job-segmented-input" 1048573
"$scratch/m39/admit-job" "$scratch/job-segmented-input" "$scratch/job-segmented"
python3 -B "$report/tools/matched.py" "$scratch/matched" \
  --archive "$JOB_STORE" --prepared "$scratch/job-private" \
  --segmented "$scratch/job-segmented" --m38 "$scratch/m38/job-bench" \
  --m39 "$scratch/m39/job-bench" --scratch "$scratch/job-run"

c++ -O3 -std=c++20 "$report/tools/generate.cpp" -o "$scratch/generate"
"$scratch/generate" "$scratch/scale-input" 550000000 4194301
python3 -B "$report/tools/scale.py" "$scratch/scale" --roots 550000000 \
  --binary "$scratch/m39/scale-check" --database "$scratch/scale-db" \
  --input "$scratch/scale-input"
```

For the separate diagnostics, repeat the matched collector in confirmation mode after the scale study, then run the focused control.

```sh
python3 -B "$report/tools/matched.py" "$scratch/confirmation" --confirmation \
  --archive "$JOB_STORE" --prepared "$scratch/job-private" \
  --segmented "$scratch/job-segmented" --m38 "$scratch/m38/job-bench" \
  --m39 "$scratch/m39/job-bench" --scratch "$scratch/job-confirmation-input"
mkdir "$scratch/focus"
python3 -B "$report/tools/sample.py" "$scratch/focus/focus" \
  "$scratch/m39/job-focus" "$scratch/job-private" "$scratch/job-segmented" \
  "$scratch/job-run/queries.edn" "$scratch/job-run/answers.ednl"
python3 -B "$report/tools/focus.py" "$scratch/focus/focus.ednl" "$scratch/focus/per-query.csv"
```

For offline verification of the archived results, run the collectors in verification mode.

```sh
python3 -B "$report/tools/matched.py" "$report/matched" --summarize
python3 -B "$report/tools/scale.py" "$report/scale" --roots 550000000 --verify
python3 -B "$report/tools/matched.py" "$report/diagnostics/confirmation" --summarize
python3 -B "$report/tools/focus.py" "$report/diagnostics/focus/focus.ednl" "$report/diagnostics/focus/per-query.csv"
python3 -B "$report/tools/scale.py" "$report/diagnostics/medium" --roots 10003 --verify
(cd "$report" && shasum -a 256 -c SHA256SUMS)
```
