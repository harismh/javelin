# M58 dense aggregate construction and write performance

On 1,024 posts, refreshing grouped counts and sums took **22.3% less
time** when edits came in varying batch sizes and **32.4% less time**
when one post held many values. At 16,384 posts the grouped report
took 17.7% less time to build, with a 34.2 MiB drop in median process
footprint. Removing every remaining note so that the minimum note
became null took 35.3% longer using packed proofs.

Median write latency changed little between M57 and M58. In the
[separate disk comparison](#longer-back-to-back-disk-follow-up), Javelin
handled more single updates per second and Datalevin handled more
updates in batches of 32. All 263 queries accepted by the experimental
compiler returned the expected results. Five exceeded the time target
against prepared execution in the first run. All five met it when we
pooled the samples from six follow-up runs.

The [builder](../../../doc/adr/0070-aggregate-builders.md) reads each
distinct input directly from its proof count. It uses private accumulators
for counts and integer sums, and keeps an ordered tree of candidates
for each minimum. The engine freezes the result before sharing it with
readers. It can replace a proof without updating the aggregate when
the same inputs still have support. M57 and M58 use the same rules
for choosing between an update and a rebuild.

## Measurement methods

The baseline is committed M57 (`1c3decd2`). The same native M57 trace
driver runs both engine versions, preserving its proof, sharing, route
and independent oracle checks. The prior measured M57 trace executable
is reused byte-for-byte. AOT builds use `-O 3`. The new candidate and
both standalone write executables are compiled with the same engine
source corresponding to their version. All jank source, object and
binary hashes are recorded.

The primary retained trace holds one immutable retained state and
ordinary/prepared answer-only controls, with transactions, independent
oracle checks and historical proof decoding outside the clocked
advance. Three matched process pairs alternate version order by case
and round. Density count/sum, wide one-root count/sum, and distributed
minima/ties run at 128, 1,024 and held-out 640 posts. Stable count,
filtered fanout and the packed minimum trace run at 1,024. Two
additional 1,024-post forced strategy traces compare root and aggregate
route choices while retaining five independent states. Both versions
run the same policy and fixtures. Each history-expired transition
safely rebuilds.

The memory study reuses the verified M57 memory driver in 30 fresh
processes, three matched pairs for each of five cases. A Darwin
process footprint sampler records peak and retained plateau,
while GC heap deltas estimate allocated live memory before and after
one retained state. Physical footprint includes the database,
allocator and proof graph. It is a process-level cost measure.

The write study separately times the full receipt-bearing
`d/transact!` call, optional retained refresh from the published
`:db-after` view, and their combined interval. Each process uses the
same 1,024-post grouped count/sum model and replaces one score per edited post.
The sparse profile repeatedly edits 128 hot posts, one per commit, while
the batch profile rotates 32 posts per commit across the full fixture.
Every replacement has one actual retraction and one addition. The
no-exact-tracking arm still keeps ordinary row summaries. The exact
tracker arm holds revision changes for covered history. The reader arm
also maintains a DAG proof/support/index state immediately after each
commit. An original Javelin database view remains pinned and is checked
at the end of all three modes.

Both memory (`d/create-conn nil`, which explicitly selects in-memory
storage) and default file-backed, synchronous non-WAL DLMDB run the
same workload, receipt shape and check suite. Three process pairs per
case alternate engine order, with 64 warmup writes per process and
512 or 128 timed writes for single and batch profiles respectively.
Receipts and exact changes are compared to independently expected
retractions and additions every write. Retained support and answer are
checked on every reader refresh and decoded at the end. Ordinary
answers and the independent model are checked periodically and at the
end. Validation, fixture construction and sample emission are outside
clock intervals. The effective service rate is N divided by summed
call intervals, excluding those steps and inter-call time. It estimates serialized service capacity under this workload.

The matched Datalevin side control uses its local JVM receipt path,
same logical fixture and operations, default synchronous storage with
WAL disabled. It has no retained provenance arm. Six additional fresh
JVM processes use 512 sacrificial writes on a separate private store
before the identical 64 warmup writes on the scored store. JVM startup,
priming, validation and logging are outside the timed write calls.
The original Javelin view retention check is specific to Javelin.

## Retained construction and refresh

All 84 checked trace processes pass, including 630 matched single-state
transitions and 96 forced-state transitions. Across 2,370 timed
transition-arm samples there are 15,210 value equality checks as well
as route and identity assertions. These checks cover current and old
support, exact winners, fresh symbolic graphs, and historical readers.
The table shows the median process build and sum of the advance timings
in ms. Build includes first logical demand, package/support creation and
aggregate index construction. Trace includes same-revision and
history-gap controls.

| Shape | Posts | Representation | Build M57 / M58 | Trace M57 / M58 | Trace change |
|---|---:|---|---:|---:|---:|
| Minima | 128 | DAG | 1.954 / 1.896 | 4.312 / 4.391 | +1.8% |
| Minima | 640 | DAG | 13.869 / 11.204 | 19.435 / 16.691 | -14.1% |
| Minima | 1024 | DAG | 21.320 / 19.341 | 28.756 / 24.476 | -14.9% |
| Minima | 1024 | Packed | 37.720 / 36.518 | 42.977 / 39.515 | -8.1% |
| Density count/sum | 128 | DAG | 1.708 / 1.405 | 10.935 / 6.895 | -36.9% |
| Density count/sum | 640 | DAG | 9.862 / 8.478 | 47.802 / 45.220 | -5.4% |
| Density count/sum | 1024 | DAG | 18.510 / 15.206 | 87.515 / 67.969 | -22.3% |
| Wide count/sum | 128 | DAG | 4.873 / 3.935 | 6.693 / 5.533 | -17.3% |
| Wide count/sum | 640 | DAG | 18.171 / 15.130 | 32.712 / 25.004 | -23.6% |
| Wide count/sum | 1024 | DAG | 31.030 / 25.910 | 56.531 / 38.218 | -32.4% |
| Stable count | 1024 | DAG | 9.844 / 9.607 | 39.306 / 37.448 | -4.7% |
| Filtered fanout | 1024 | DAG | 12.202 / 12.657 | 25.434 / 23.868 | -6.2% |

M58 reduces all primary 1,024-post retained trace sums, including the
large single-root change that regressed in M57. The 128 minima trace
and filtered-fanout build show small regressions. At 1,024 the same
M58 ordinary/prepared answer-only trace sums are 145.722 / 147.996 ms
for density, 183.061 / 176.272 for wide, 209.699 / 213.089 for minima
DAG, 30.753 / 27.983 for stable, and 98.882 / 100.657 for fanout.
The maintained trace includes complete proof and support materialization.

The 1,024-post phase medians show most savings in denser edits and
rebuilds. The common small-edit latency remains comparable, with
occasional small regressions.

| Shape and phase | M57 / M58 ms |
|---|---:|
| Density, one root | 0.101 / 0.111 |
| Density, 1/4 roots | 5.056 / 3.638 |
| Density, 1/2 roots | 11.664 / 10.212 |
| Density, all roots | 23.313 / 17.206 |
| Density, gap 33 | 17.665 / 15.193 |
| Wide, one root's many values | 13.310 / 7.499 |
| Wide, narrow root | 0.105 / 0.108 |
| Wide, restore wide root | 13.773 / 6.713 |
| Wide, gap 33 | 28.770 / 23.152 |
| Minima, remove last score | 0.103 / 0.091 |
| Minima, all-null edit | 5.726 / 5.616 |
| Minima DAG, gap 33 | 21.985 / 18.017 |
| Minima packed, all-null edit | 6.173 / 8.353 |
| Minima packed, gap 33 | 33.428 / 30.196 |

The packed all-null phase is a material local miss (+35.3%). The
overall packed trace still improves because its expensive gap rebuild
falls. The measured changes combine support, root and aggregate builder
optimizations, so the total savings cannot be assigned to one component.

### Route selection

Forced strategy series reuse the M57 control routes in the same build.
The five simultaneously retained states make these totals diagnostic
comparisons separate from the primary single-state trace.

| Forced route | Density M57 / M58 ms | Wide M57 / M58 ms |
|---|---:|---:|
| Auto | 98.032 / 84.831 | 58.338 / 45.555 |
| Root incremental | 92.987 / 83.718 | 58.639 / 45.271 |
| Root rebuild | 186.307 / 164.759 | 167.752 / 142.380 |
| Aggregate incremental | 105.806 / 77.978 | 52.009 / 46.969 |
| Aggregate rebuild | 105.236 / 92.034 | 68.510 / 45.907 |

At 1,024 posts, with root incremental forced in both aggregate arms,
the density half-root edit favors aggregate rebuild under M57
(14.409 / 9.738 ms incremental/rebuild). It favors incremental under
M58 (8.479 / 12.782 ms). Density three-quarter-root edits still favor
rebuild (17.902 / 13.145 ms in M58). The wide move that M57 rebuilt
at 14.536 ms now rebuilds at 7.017 ms, close to M58's 7.396 ms
incremental alternative. Wide restoration favors incremental slightly
(7.579 / 8.063 ms). Rebuilding the index is cheaper, and so is
patching it. The fixed M57 threshold is a usable conservative policy
with a half-density miss on this measured trace. No thresholds were
tuned from the scoring data.

## Process footprint and larger construction

Each entry is the median of three fresh process observations, and the
footprint ranges give all observed extremes in MiB. Sampled peaks and
plateaus round to the same figures here.

| Shape | Posts | Build M57 / M58 ms | Physical M57 / M58 MiB (range) | GC heap delta M57 / M58 MiB |
|---|---:|---:|---|---:|
| Density DAG | 4096 | 81.506 / 74.645 | 89.86 / 90.16 (89.80–107.66 / 89.73–90.30) | 21.79 / 16.55 |
| Density DAG | 16384 | 550.515 / 453.282 | 276.13 / 241.95 (240.53–276.19 / 223.00–242.19) | 72.02 / 78.74 |
| Minima DAG | 4096 | 113.827 / 88.563 | 107.53 / 89.88 (89.78–107.56 / 89.84–107.75) | 20.12 / 23.79 |
| Minima DAG | 16384 | 657.760 / 585.847 | 276.16 / 258.74 (259.36–276.17 / 258.72–259.27) | 84.00 / 83.14 |
| Minima packed | 4096 | 189.329 / 185.421 | 129.22 / 125.41 (125.02–129.25 / 115.03–125.50) | 41.04 / 43.59 |

The 16,384-post density construction is 17.7% faster, with median
physical footprint 34.2 MiB lower. All three matched physical pairs
improve by approximately 17.5, 34.2 and 33.9 MiB. Minima DAG at that size
builds 10.9% faster with a roughly 17.4 MiB median footprint drop.
Smaller footprint differences overlap allocator variation. The estimated
GC heap delta for density at 16,384 rises, even as process footprint
falls. The physical sampler captures process allocator and working
memory effects, while heap deltas estimate live GC allocation at
checkpoints. Neither isolates exact bytes per persistent index.

## Write study results

All 72 Javelin and six Datalevin processes pass. The primary series
contains 23,040 measured Javelin writes, including 7,680 reader
refreshes, and 1,920 Datalevin writes. Each Javelin build/mode/storage
case pools three processes with 1,536 single-edit or 384 batch
samples. The following tables use those pooled medians and nearest-rank
p99s. Effective rates are transactions per summed timed second, retaining
tail effects. Multiply the batch-32 rate by 32 for edited rows/s or 64
for actual changed facts/s. The first completed write log was resumed
after correcting the parser's handling of flattened nested history
flags. All of its original clocks were preserved. The optional process
wall metadata for that one run is absent.

| Storage | Edits/tx | Mode | Write median M57 / M58 µs | Write p99 M57 / M58 µs | Effective tx/s M57 / M58 |
|---|---:|---|---:|---:|---:|
| memory | 1 | plain | 33 / 34 | 115 / 122 | 23899 / 20840 |
| memory | 1 | tracked | 38 / 38 | 133 / 135 | 20233 / 20425 |
| memory | 1 | reader | 42 / 42 | 136 / 129 | 17808 / 19532 |
| memory | 32 | plain | 423 / 422 | 2318 / 2374 | 1956 / 1916 |
| memory | 32 | tracked | 555 / 568 | 3861 / 4197 | 1288 / 1236 |
| memory | 32 | reader | 618 / 617.5 | 3138 / 3253 | 1303 / 1287 |
| disk | 1 | plain | 192 / 195 | 1898 / 449 | 4361 / 4606 |
| disk | 1 | tracked | 212 / 205 | 1205 / 1742 | 4009 / 4018 |
| disk | 1 | reader | 221 / 220 | 1499 / 1539 | 3960 / 3911 |
| disk | 32 | plain | 681 / 677 | 3555 / 3208 | 970 / 1215 |
| disk | 32 | tracked | 857 / 833 | 4648 / 4432 | 789 / 883 |
| disk | 32 | reader | 919 / 928 | 3802 / 4093 | 831 / 804 |

For retained reader mode, refresh begins immediately after the write
returns its receipt. The combined interval covers both operations.

| Storage | Edits/tx | Refresh median M57 / M58 µs | Combined median M57 / M58 µs | Combined p99 M57 / M58 µs | Combined effective tx/s M57 / M58 |
|---|---:|---:|---:|---:|---:|
| memory | 1 | 38 / 37 | 80 / 79 | 236 / 232 | 9447 / 9688 |
| memory | 32 | 580 / 525 | 1212.5 / 1153.5 | 3837 / 3951 | 663 / 685 |
| disk | 1 | 49 / 49 | 271 / 270 | 1977 / 1680 | 3175 / 3208 |
| disk | 32 | 637.5 / 580 | 1570.5 / 1524 | 4560 / 4765 | 501 / 506 |

The actual write paths have unchanged store code. Their median
latencies are similar across versions, while tail variation affects
the effective rates. For example, an M57 disk batch-32 plain process
contains a 78.4 ms call that lowers its rate to 700 tx/s. The other
two process rates are 1,181 and 1,223 tx/s. M58 ranges from 1,150 to
1,264 tx/s there. Unchanged-code memory plain singles also have rare
millisecond-scale calls in both versions. These observations limit
attribution of the write-rate differences to M58.

Exact tracking has a visible cost. On M58 with 32 edits, disk median
publication rises from 677 to 833 µs (+23%), while memory publication
rises from 422 to 568 µs (+35%). With the retained reader, the combined
median is 1,524 µs on disk and 1,153.5 µs in memory, both slightly
improved over M57. Small single-edit refresh latencies are similar.

### Datalevin file-backed control

Both engines replace the same scores and verify the resulting
transaction receipts. Both use synchronous, non-WAL DLMDB settings,
with their own storage implementations and native builds. These runs
do not test crash recovery or equivalence of the underlying durability
mechanisms. The JVM uses the existing Datalevin production source
recorded in the evidence and `clojure -J-Xmx5g -M:dev`. It primes its JVM
on a separate store before the timed dataset is opened.

| Edits/tx | Engine | Write median µs | Write p99 µs | Effective tx/s |
|---|---|---:|---:|---:|
| 1 | M57 | 192.0 | 1898.0 | 4361 |
| 1 | M58 | 195.0 | 449.0 | 4606 |
| 1 | Datalevin | 295.0 | 1365.0 | 2820 |
| 32 | M57 | 681.0 | 3555.0 | 970 |
| 32 | M58 | 677.0 | 3208.0 | 1215 |
| 32 | Datalevin | 562.8 | 2166.8 | 1573 |

The Datalevin first-to-last quarter single-edit median decreases from
333.6 to 274.4 µs, and the batch median decreases from 565.0 to
546.8 µs. A longer follow-up therefore samples steady activity without
per-write validation or logging between calls.

### Longer back-to-back disk follow-up

This independent, plain-write-only study uses three alternating
fresh process pairs for both profiles, with 4,096 single or 1,024
batch transactions per process. Its M58 executable uses the same
frozen engine source and objects. The same private fixture, edits,
WAL settings, 64 warmup writes and JVM 512-write sacrificial priming
apply. The driver prebuilds the edits and expected receipts, then
performs every `d/transact!` immediately inside a timed loop, holding
receipt datoms and clocks for later verification. It checks all recorded
receipts, endpoint sums, and Javelin revisions after the wall clock.
No checkpoint query, output or explicit GC runs between timed writes.
Recording overhead is included in the wall rate.

All 30,720 writes and 442,368 changed facts are verified. The full and
last-half windows are separate views of the same sample series.
The last-half wall clock begins just before its first transaction.

| Edits/tx | Window | Engine | Median µs | p99 µs | Wall tx/s |
|---|---|---|---:|---:|---:|
| 1 | Full | Javelin M58 | 177.0 | 1172.0 | 4888 |
| 1 | Full | Datalevin | 224.5 | 1546.9 | 3871 |
| 1 | Second half | Javelin M58 | 179.0 | 1268.0 | 4733 |
| 1 | Second half | Datalevin | 216.4 | 1307.7 | 4106 |
| 32 | Full | Javelin M58 | 629.0 | 4788.0 | 1302 |
| 32 | Full | Datalevin | 414.6 | 1265.0 | 2162 |
| 32 | Second half | Javelin M58 | 623.0 | 4976.0 | 1308 |
| 32 | Second half | Datalevin | 407.0 | 1265.0 | 2096 |

In the second half of each run, Javelin handled 4,733 single edits/s
and Datalevin handled 4,106. Datalevin's median fell from 233 to 216 µs
between halves, so performance was still changing after warm-up.

For batches of 32, Datalevin handled 67,075 edits/s and Javelin handled
41,858. The gap was visible even among faster calls. Javelin's 10th
percentile was 549 µs, compared with Datalevin's median of 407 µs.
Javelin's p99 ranged from 4.91 to 5.06 ms across the three runs.
These [individual timings](evidence/steady.json.gz) justify measuring
the per-edit cost as well as commit waits. They cover one writer
updating existing scores with exact history disabled.

## Native answer continuity

The unchanged M56 native corpus harness checks the exact original
263/266 accepted forms. Full JOB includes all 113 physical plans and
their independent archived JVM answers. All 7,101 first/warm comparisons
pass, with the checked lowering labels and unforced logical plan
sentinels. The three previous declines remain (two M24 negation forms
and one M27 arithmetic/disjunction form). Three fresh process rounds
supply six warm executions per arm and query. Matched pass totals are
in ms. The first-execution column excludes setup, which is recorded
separately.

| Suite (accepted) | Setup prepared / unified | First execution, excluding setup, ordinary / prepared / unified | Warm ordinary / prepared / unified | Unified within +5% ordinary / prepared |
|---|---:|---:|---:|---:|
| JOB (113) | 7.074 / 68.979 | 4228.530 / 4305.769 / 4064.933 | 3997.783 / 4000.738 / 3987.501 | 113 / 111 |
| STATS (146) | 5.803 / 23.474 | 516.761 / 508.662 / 502.777 | 498.230 / 488.813 / 486.591 | 146 / 145 |
| M24 (1) | 0.092 / 0.277 | 4.139 / 4.057 / 4.167 | 4.084 / 4.164 / 4.022 | 1 / 1 |
| M27 (3) | 0.278 / 0.213 | 15.917 / 14.095 / 14.939 | 13.692 / 12.720 / 13.266 | 3 / 1 |

The primary gate is 263/263 against ordinary answers and 258/263
against prepared. M57's primary gate was 262/263 against both arms,
with all six separate STATS23 confirmation processes passing. M58's
JOB first-position ordinary totals vary from 9.425 s in the first
process to 3.973 and 4.026 s in later processes, so cache warming and
six-sample variation matter. M58's warm JOB and STATS suite totals
remain close to their same-build ordinary/prepared controls.

A separate unchanged-binary confirmation of the five prepared misses
uses six fresh processes for each suite, with nine rotated warm
repetitions per arm and case, or 54 warm samples per arm and case.
All 900 additional first/warm answer checks pass. The primary
prepared misses and the pooled follow-up measurements are shown
individually.

| Case | Primary ordinary / prepared / unified ms | Confirmation ordinary / prepared / unified ms | Confirmation prepared gate (processes) |
|---|---:|---:|---:|
| JOB q-1c | 4.5705 / 4.3300 / 4.5485 | 4.4175 / 4.4445 / 4.4055 | 6/6 |
| JOB q-27b | 24.7810 / 23.8875 / 25.6560 | 25.1195 / 24.9730 / 24.9985 | 6/6 |
| STATS24 | 0.8775 / 0.7855 / 0.8630 | 0.8200 / 0.7885 / 0.7600 | 6/6 |
| M27 owner-witnesses | 5.4305 / 4.7380 / 5.0450 | 5.0810 / 4.9920 / 4.9880 | 4/6 |
| M27 region-ranks | 4.3875 / 3.9240 / 4.1680 | 3.9885 / 3.9425 / 3.9275 | 6/6 |

Every confirmation case passes both pooled +5% gates. Owner-witnesses
still exceeds the prepared gate in two of six individual processes.
The original 258/263 primary prepared count remains the main continuity
result alongside these independent isolated confirmations.

## Reproduction and archived evidence

Measured binaries use jank `-O 3` on macOS, Apple M4 Pro with 24 GB
RAM. The M57 trace binary matches the original published hash. The new
builds reuse verified unchanged engine objects and the scored steady
driver uses the same M58 engine objects. The native corpus uses
the pinned [M56 JOB inputs and preparation](../M56/README.md#reproduction-and-evidence).
The original and private JOB data files and the relational input hashes
were verified before and after scoring. The Datalevin controls use
production commit `cf77b26e`, with its JVM version and full source
commit recorded in the summaries.

Use final M58 source and the original committed M57 source. The
following clean build and run require the earlier prepared corpora
linked above, and a fresh empty scratch destination. The write script
supports resuming completed logs when used with the same binaries,
so start with an empty output directory for independent measurements.

```sh
scratch=target/jank/m58/reproduce
tools=benchmarks/provenance/M58/tools
previous=target/jank/m56/sol
mkdir -p "$scratch/m57-source" "$scratch/source"
git archive 1c3decd2 src | tar -x -C "$scratch/m57-source"
cp -R src "$scratch/source/"
for module in m57-bench m58-write; do
  sh "$tools/build.sh" "$scratch/m57-source/src" "$scratch/m57-build" "$module"
done
for module in m57-bench m58-write m56-job m56-continuity m58-write-steady; do
  sh "$tools/build.sh" "$scratch/source/src" "$scratch/build" "$module"
done
python3 -B "$tools/score.py" "$scratch/m57-build/m57-bench" "$scratch/build/m57-bench" "$scratch/traces"
python3 -B "$tools/memory_score.py" "$scratch/m57-build/m57-bench" "$scratch/build/m57-bench" "$scratch/memory"
python3 -B "$tools/write_score.py" "$scratch/m57-build/m58-write" "$scratch/build/m58-write" "$scratch/writes" --datalevin ../datalevin
python3 -B benchmarks/provenance/M56/tools/score.py "$scratch/build/m56-job" "$scratch/build/m56-continuity" "$previous/job-view-native" "$previous/job-input" "$scratch/continuity" --rounds 3 --repeats 2
python3 -B "$tools/steady_score.py" "$scratch/build/m58-write-steady" ../datalevin "$scratch/steady"
python3 -B "$tools/confirm_native.py" "$scratch/build/m56-job" "$scratch/build/m56-continuity" "$previous/job-view-native" "$previous/job-input" "$scratch/confirmation"
```

The Darwin footprint sampler uses native process statistics. Local
file-backed and JOB readers may require access to database locking.
[pack.py](tools/pack.py) verifies the recorded machine's original
binary and cache seed records and input paths when producing evidence.
The clean-build commands above require no object-cache seed.

- [Primary and forced traces](evidence/traces.json.gz), [medians](evidence/traces-medians.json.gz)
- [Process footprint and heap](evidence/memory.json.gz)
- [Primary write clocks](evidence/writes.json.gz), [quantiles and service rates](evidence/writes-medians.json.gz)
- [Back-to-back disk follow-up](evidence/steady.json.gz), [wall rates and quantiles](evidence/steady-medians.json.gz)
- [Native continuity](evidence/continuity.json.gz), [suite totals](evidence/continuity-totals.json), [individual medians](evidence/continuity-medians.json), [isolated native timing confirmation](evidence/confirmation.json.gz)
- [Raw logs and sampled footprints](evidence/raw.tar.gz)
- [Build](evidence/build.json), [M57 source](evidence/source-m57.sha256), [M58 source](evidence/source-m58.sha256), [tool hashes](evidence/tools.sha256), [JOB inputs](evidence/job-inputs.json), [corpus fingerprints](evidence/corpus-fingerprints.json)

M58 improves dense proof/index construction and refresh without losing
native query coverage. The measured opt-in reader path still carries
publication-time exact tracking and refresh costs. The separate durable
writer control shows the importance of batch size and tail variation
when comparing engines.
