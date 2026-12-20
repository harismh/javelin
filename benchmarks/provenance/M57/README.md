# M57 incremental aggregate indexes and adaptive refresh

When several facts prove the same minimum, removing one proof can leave
the answer unchanged. M57 updates the explanation and reuses the result.
It also maintains indexes for counts and integer sums. On 1,024 posts,
refreshing the proof graph across the full minimum workload took
**23.940 ms**, down from **43.485 ms** in M56. The steps that could use
the change history fell from 25.110 ms to 5.043 ms.

Updating many scores or moving one entity with many values took longer
than in M56. All 263 previously accepted queries still ran natively and
returned the expected answers. One STATS query missed the 5% warm time
target in the main run and met it in all six follow-up runs.

[ADR-0069](../../../doc/adr/0069-incremental-aggregates.md) describes the
aggregate state and its conditional refresh. The root strategy bounds
discovery work by max(256, 8 × previous roots) probes and visits. After
complete discovery, it chooses a rebuild if affected roots exceed
max(32, floor(3/4 × previous roots)). Discovery that exhausts its budget
always rebuilds, so partially collected roots never drive an incremental
update. The aggregate strategy immediately reuses the immutable result
and winners at zero distinct membership crossings. Otherwise it patches
the index or chooses a fresh index when crossings exceed
max(32, floor(2/3 × new support keys)). Covered history, lineage and schema
checks govern the forced experimental controls as well. A root rebuild
reconstructs the aggregate index. Both thresholds were fixed before
scoring and remain unchanged.

## Matched retained-state benchmark

The [driver](tools/m57_bench.jank) and [independent fixture](tools/m57_fixture.jank)
use the exact M56 source snapshot verified against the archived manifest
and a frozen M57 build. In the primary comparison each process holds one
maintained state and rotates that advance against ordinary and prepared
answers on the same publication. Three matched pairs per shape and size
alternate version order by case and round. A separate series holds five
M57 states for forced strategy comparisons, to keep the primary state
count matched. All arms time entry to the returned state or answer.
Transactions, independent oracle computation, symbolic decoding and graph
verification are outside the clocks. The primary stored-state contract
includes the result, complete positive support and explanations, whereas
ordinary and prepared return answers.

We tested five workloads at 128 and 1,024 posts. All five used an
in-memory directed acyclic graph (DAG) of proofs. We also tested the
packed representation for minima.

- **Minima** tracks three nullable minima through ties, retractions and
  a second read at the same revision.
- **Density** changes a varying fraction of the posts in a grouped
  count and sum. Each post contributes separately.
- **Stable count** changes every owner while keeping the same set of kinds.
- **Wide count and sum** moves a single root with many distinct values
  to another group.
- **Filtered fanout** follows shared references with eight matching
  roots at the start.

For the forced comparisons we ran selected workloads three times at
128 and 1,024 posts. We also ran each workload except minima once at
640 posts, a size held out when choosing the thresholds.

Every state is checked against its independent support, result and
winner oracle, decoded support and a fresh symbolic graph. Historical
states remain usable. The primary comprises 72 processes with 612
transitions, and the forced controls comprise 25 processes with 197
transitions. There are 2,821 timed transition-arm samples and 20,409
value equality checks, in addition to sharing and route assertions.
All pass. No queries silently lose roots when discovery stops.

### Matched preparation and total trace costs

Each entry is a median of three processes, in ms. Build is complete
maintained-state construction after plan compilation, including first
logical demand and M57's new index. The trace includes same-revision,
unrelated and history-expired transitions, and excludes startup.

| Shape | Posts | Representation | Build M56 / M57 | Trace M56 / M57 | M57 change |
|---|---:|---|---:|---:|---:|
| Minima | 128 | DAG | 1.834 / 1.968 | 5.694 / 4.454 | -21.8% |
| Minima | 128 | Packed | 3.512 / 5.043 | 8.169 / 7.204 | -11.8% |
| Minima | 1024 | DAG | 18.710 / 20.225 | 43.485 / 23.940 | -44.9% |
| Minima | 1024 | Packed | 35.418 / 35.895 | 49.853 / 39.369 | -21.0% |
| Density count/sum | 128 | DAG | 1.317 / 1.759 | 7.615 / 10.492 | +37.8% |
| Density count/sum | 1024 | DAG | 16.150 / 17.561 | 74.058 / 80.230 | +8.3% |
| Stable count | 128 | DAG | 2.078 / 1.043 | 4.604 / 5.250 | +14.0% |
| Stable count | 1024 | DAG | 9.917 / 9.219 | 37.350 / 36.188 | -3.1% |
| Wide count/sum | 128 | DAG | 2.262 / 4.059 | 5.439 / 6.178 | +13.6% |
| Wide count/sum | 1024 | DAG | 26.768 / 28.587 | 43.631 / 52.201 | +19.6% |
| Filtered fanout | 128 | DAG | 2.283 / 1.228 | 3.809 / 3.733 | -2.0% |
| Filtered fanout | 1024 | DAG | 10.347 / 11.871 | 23.319 / 23.767 | +1.9% |

The following 1,024-post breakdown groups identical matched phases by
the root route chosen in M57, with medians of each subset's sums. Counts
give the number of transitions in the subset. Independent subset medians
can differ slightly from the median complete trace when summed.

| Shape | Covered incremental M56 / M57 (steps) | Covered rebuild M56 / M57 (steps) | Gap 33 M56 / M57 |
|---|---:|---:|---:|
| Minima DAG | 25.110 / 5.043 (10) | — | 18.375 / 18.798 |
| Minima packed | 20.497 / 7.379 (10) | — | 29.607 / 32.258 |
| Density | 39.349 / 43.671 (8) | 17.418 / 20.476 (1) | 15.889 / 16.723 |
| Stable count | 0.173 / 0.192 (3) | 25.536 / 25.876 (2) | 11.270 / 10.386 |
| Wide count/sum | 19.894 / 25.261 (5) | — | 23.737 / 27.428 |
| Filtered fanout | 0.275 / 0.324 (5) | 12.729 / 11.855 (1) | 10.026 / 11.546 |

The minima DAG incremental phases improve by about 80%, while the gap
rebuild remains comparable. The dense count/sum and wide grouped paths
show increased construction and update costs. The regression is visible
both on covered incremental edits requiring index work and on gap/full
rebuild, which now also constructs the index.

On these same M57 1,024-post traces, the ordinary/prepared answer-only
totals are 203.318 / 203.213 ms for minima, 140.091 / 141.060 for
density, 27.802 / 27.366 for stable count, 166.344 / 168.539 for wide,
and 95.147 / 94.238 for fanout. The maintained total is lower in four
of these five fixtures and includes complete explanations and positive
support. Stable count has expensive full proof changes despite the
small answer.

### Sparse wins and dense misses

Representative transition medians at 1,024 posts (DAG, three paired
processes) show the change in work and latency. Crossings count distinct
basis membership changes, including both additions and removals.

| Phase | Crossings | Revisited roots | M57 root / aggregate route | M56 / M57 ms |
|---|---:|---:|---|---:|
| Minima, remove one tied proof | 0 | 1 | Incremental / reuse | 3.372 / 0.050 |
| Minima, remove last score | 1 | 2 | Incremental / incremental | 3.427 / 0.084 |
| Minima, unrelated | 0 | 0 | Incremental / reuse | 1.549 / 0.035 |
| Minima, all-null edit | 249 | 200 | Incremental / incremental | 4.839 / 3.919 |
| Density, one root | 2 | 1 | Incremental / incremental | 0.776 / 0.102 |
| Density, half the roots | 1024 | 512 | Incremental / build | 9.528 / 10.745 |
| Wide, unrelated | 0 | 0 | Incremental / reuse | 3.945 / 0.042 |
| Wide, move one root's values | 2048 | 1 | Incremental / build | 9.648 / 12.459 |
| Fanout, owner edit | 18 | 9 | Build / build | 12.729 / 11.855 |
| Stable count, all roots | 0 | 1024 | Build / build | 12.477 / 11.900 |

Removing one tied proof preserves positive membership, so both the
aggregate index and the set of winning combinations can be shared by identity.
Unrelated revisions share these objects too. Same-revision minima cost
0.009 / 0.021 ms, an absolute increase of 12 microseconds. Dense proof
updates still need root work even when the count and all distinct
memberships stay unchanged. One affected root can also introduce many
new keys, which is why the aggregate decision uses crossings separately
from affected-root discovery.

### Forced alternatives and crossover

These diagnostics compare strategies in one process with five independent
maintained states and rotated arm order. The previously unseen size
640 is a single additional process for each of four shapes, with the
policy fixed. The other shown sizes use three processes. Costs include
root discovery, proof updates and aggregate work within the timed
advance. Root maintenance is forced incremental in both columns below,
isolating the choice to maintain or rebuild the aggregate on the same
updated proof support.

| Fraction of roots edited | 128 incremental / build ms | 640 incremental / build ms | 1024 incremental / build ms |
|---|---:|---:|---:|
| One | 0.059 / 0.258 | 0.082 / 1.186 | 0.089 / 2.148 |
| 1/8 | 0.224 / 0.477 | 1.572 / 2.152 | 2.350 / 3.638 |
| 1/4 | 0.506 / 0.767 | 5.534 / 3.189 | 4.735 / 6.062 |
| 1/3 | 0.688 / 0.761 | 3.688 / 7.191 | 6.591 / 10.804 |
| 1/2 | 1.197 / 1.013 | 8.446 / 6.340 | 12.979 / 14.446 |
| 3/4 | 1.457 / 1.630 | 11.695 / 12.490 | 18.439 / 17.939 |
| All | 2.114 / 3.478 | 15.903 / 15.429 | 24.719 / 24.944 |

Each root edit in this density trace crosses two basis memberships.
Incremental is consistently faster for sparse updates. The crossover
moves with size and measured variation. Auto begins choosing aggregate
rebuild above one third of the roots at these sizes. At 1,024 the half-root
advance would benefit from continued incremental aggregation. The smaller
held-out 640 result favors rebuilding at that fraction, though at 1/4
the same run already favors rebuilding. This is a rough estimate from a
single process and the series does not show a monotonic crossover.

| Wide count/sum edit | 128 incremental / build ms | 640 incremental / build ms | 1024 incremental / build ms |
|---|---:|---:|---:|
| Move one root's values | 2.664 / 1.160 | 9.625 / 6.303 | 9.249 / 14.970 |
| Restore | 1.064 / 1.218 | 5.391 / 6.006 | 9.505 / 10.862 |

Auto's aggregate rebuild earns a win on the move at 128 and 640 and
misses both phases at 1,024 despite the same ratio (2,048 crossings
over 2,047 new basis keys). This is the main aggregate selection miss.
Minima all-null at 1,024 favors incremental aggregation
(4.415 / 8.648 ms forced incremental/build, 3.782 ms auto).

For root selection, the 1,024 density trace's forced root incremental
(with auto aggregate) and forced root build cost 0.042 / 16.764 ms at
one root, 4.618 / 22.598 ms at one quarter, 19.226 / 20.639 ms at
three quarters, and 23.486 / 21.757 ms at all roots. Auto rebuild on the
last edit costs 22.379 ms. At 640 the all-root auto/forced incremental/
forced rebuild cost is 10.458 / 19.241 / 9.576 ms. At 128 the all-root
forced incremental/rebuild costs 1.952 / 3.282 ms, while auto chooses
rebuild and takes 1.900 ms. Smaller measurements have meaningful
variation.

Stable count at 1,024 has zero membership crossings for the all-root
proof update. Auto rebuild costs 18.098 ms, forced root incremental
with aggregate reuse costs 15.421 ms, and forced build costs 12.973 ms.
Auto incurs 2,304 units of discovery before its decision. At 640
those three times are 9.244 / 9.182 / 8.344 ms. Discovery itself has a
cost even when the proof update is correctly classified as dense.

In filtered fanout at 1,024, auto stops discovery at 256 units
(one probe and 255 visits) and rebuilds the nine actual matching roots.
Forced incremental discovers all 1,024 candidates in 2,050 units.
Auto, forced incremental and forced rebuild cost 12.913 / 14.868 /
13.097 ms. At 640 they cost 7.501 / 8.218 / 7.108 ms, the cap is still
256, and unbounded discovery costs 1,282 units. The budget preserves
correctness while bounding wasted traversal before a full rebuild.

## Retained space and construction

The separate memory driver takes two fresh processes per version and
case, rotating the order. It samples Darwin process physical footprint
about every 20 ms, reports both the peak and the median of five samples
of its retained plateau, and records allocator heap delta after GC before
and after creating one state. The observed peak and plateau values round
to the same figures here. Physical footprint includes the database, fixture, immutable proof
state, indexes and allocator overhead.
The two-run measurements provide rough midpoint estimates.

| Shape | Posts | Representation | Build median M56 / M57 ms | M56 footprint MiB (2 runs) | M57 footprint MiB (2 runs) |
|---|---:|---|---:|---|---|
| Density | 4096 | DAG | 71.526 / 90.701 | 89.78, 89.75 | 89.81, 107.59 |
| Density | 16384 | DAG | 495.893 / 568.954 | 259.31, 259.28 | 276.59, 276.11 |
| Minima | 4096 | DAG | 105.159 / 98.651 | 107.53, 107.61 | 107.56, 89.83 |
| Minima | 4096 | Packed | 157.791 / 168.080 | 117.72, 122.47 | 129.03, 125.05 |
| Minima | 16384 | DAG | 515.810 / 518.470 | 224.69, 259.30 | 240.45, 258.80 |

The two large density processes with 16,384 distinct keys show a
consistent roughly 17 MiB increase in total footprint. Their estimated
heap deltas alone are 78.05–78.84 MiB for M56 and 72.70–76.54 MiB for
M57. The 4,096-post packed minima midpoint increases by 6.9 MiB in
physical footprint, with allocator heap delta estimates of 41.85–41.87
and 41.95–43.54 MiB. The minimum DAG traces' physical ranges overlap,
and the large minimum M56 repeat varies by nearly 35 MiB. Physical
measurements include allocator and fixture costs, so precise isolated
index bytes cannot be inferred from these differences.

## Native answer continuity

The existing M56 full-data runner verifies 263 accepted original forms,
including all 113 JOB queries against the independent archived full JOB
oracle. Exact original coverage stays 263/266. The two M24 negation
forms and one M27 arithmetic/disjunction form still decline. Three fresh
process rounds with two warm repetitions per arm provide 7,101 exact
first/warm comparisons, all passing. The checked native lowering labels
and unforced logical plan sentinel also pass. No full-data witness
enumeration takes place.

The table gives the median sum of matched queries per pass (ms).
Setup sums include preparation for the second arm and provenance
compilation for the third arm. First calls are charged separately.
Ordinary/prepared/unified warm times share the same M57 frozen build.

| Suite (accepted) | Setup prepared / unified | First ordinary / prepared / unified | Warm ordinary / prepared / unified | Unified within +5% vs ordinary / prepared |
|---|---:|---:|---:|---:|
| JOB (113) | 6.223 / 69.747 | 3957.129 / 3949.568 / 4053.911 | 3905.225 / 3899.687 / 3902.728 | 113 / 113 |
| STATS (146) | 4.926 / 22.460 | 503.767 / 495.594 / 517.095 | 492.988 / 485.238 / 478.369 | 145 / 145 |
| M24 (1) | 0.087 / 0.198 | 3.943 / 3.946 / 4.167 | 3.978 / 3.919 / 3.920 | 1 / 1 |
| M27 (3) | 0.197 / 0.208 | 14.778 / 13.644 / 13.240 | 11.840 / 11.841 / 11.508 | 3 / 3 |

The primary warm gate is 262/263 against each baseline, versus M56's
historical 263/263. JOB's M56 warm sums were 3762.382 / 3759.508 /
3758.261 ms. All JOB arms are about 4% slower in this separate process
series, with native answer warm parity within M57. Two warm repetitions
per process are sensitive to process and scheduling effects. First
execution is within a warm fixture process, with existing corpus
preparation and OS page caches.

STATS query 23, weighted-tree lowering, is the primary miss. Its pooled
ordinary / prepared / unified medians are 1.3055 / 1.2765 / 1.3840 ms,
or +6.01% / +8.42%. A separate confirmation on the same unchanged
binary isolates that form in six fresh processes with nine rotated warm
repetitions per arm (54/arm total). Its 180 first/warm checks also pass.

| Confirmation process | Ordinary ms | Prepared ms | Unified ms |
|---|---:|---:|---:|
| 0 | 1.146 | 1.131 | 1.118 |
| 1 | 1.247 | 1.222 | 1.207 |
| 2 | 1.172 | 1.148 | 1.140 |
| 3 | 1.183 | 1.171 | 1.153 |
| 4 | 1.163 | 1.137 | 1.143 |
| 5 | 1.174 | 1.146 | 1.137 |
| Pooled | 1.1835 | 1.1630 | 1.1515 |

All six confirmations meet both gates, with pooled differences of
-2.70% vs ordinary and -0.99% vs prepared. The isolated measurements
suggest the primary miss is sensitive to workload context and sampling,
and the primary 262/263 result remains recorded.

## Reproduction and evidence

We built both versions with jank at `-O 3` on an Apple M4 Pro running
macOS with 24 GB RAM.
The baseline source exactly matches M56's published manifest, and the
candidate source exactly matches M57. Both binaries reused only
unchanged M56 objects (105 and 103 respectively). The scored native
corpus reused the same verified read-only data as M56, including the
original JOB archive, private native-compatible JOB view, JVM reference
and corpus fingerprints. Both full JOB data files remain byte-identical.

For a clean build, use final M57 source and the pinned M56 commit.
Prepare the JOB input and private metadata-compatible copy according to
[M56](../M56/README.md#reproduction-and-evidence), with the STATS and
relational fixtures as described there. The following uses that prepared
copy and inputs at the measured M56 scratch location. Use a fresh
destination for M57, and substitute your local prepared paths if needed.

```sh
scratch=target/jank/m57/reproduce
tools=benchmarks/provenance/M57/tools
previous=target/jank/m56/sol
mkdir -p "$scratch/m56-source" "$scratch/source"
git archive a5759132 src | tar -x -C "$scratch/m56-source"
cp -R src "$scratch/source/"
sh "$tools/build.sh" "$scratch/m56-source/src" "$scratch/m56-build"
for module in m57-bench m56-job m56-continuity; do
  sh "$tools/build.sh" "$scratch/source/src" "$scratch/build" "$module"
done
python3 -B "$tools/score.py" "$scratch/m56-build/m57-bench" "$scratch/build/m57-bench" "$scratch/traces"
python3 -B "$tools/memory_score.py" "$scratch/m56-build/m57-bench" "$scratch/build/m57-bench" "$scratch/memory"
python3 -B benchmarks/provenance/M56/tools/score.py "$scratch/build/m56-job" "$scratch/build/m56-continuity" "$previous/job-view-native" "$previous/job-input" "$scratch/continuity" --rounds 3 --repeats 2
python3 -B "$tools/confirm_stats.py" "$scratch/build/m56-continuity" "$scratch/confirmation"
```

The Darwin memory sampler requires process sampling support. The full
JOB reader may require access to DLMDB's local locking mechanism.
[pack.py](tools/pack.py) archives the measured machine's runs, including
the original object cache seed records and verified input paths. The
clean build and scoring commands above require no seed.

- [Paired and forced trace samples](evidence/traces.json.gz), [trace medians](evidence/traces-medians.json.gz)
- [Sampled process footprint and heap estimates](evidence/memory.json.gz)
- [Full native continuity](evidence/continuity.json.gz), [suite totals](evidence/continuity-totals.json), [case medians](evidence/continuity-medians.json), [STATS23 isolated confirmation](evidence/confirmation.json.gz)
- [Raw logs and footprint samples](evidence/raw.tar.gz)
- [Build and binaries](evidence/build.json), [M56 source](evidence/source-m56.sha256), [M57 source](evidence/source-m57.sha256), [tool hashes](evidence/tools.sha256), [JOB hashes](evidence/job-inputs.json), [corpus fingerprints](evidence/corpus-fingerprints.json)

These comparisons are within Javelin. They establish a substantial
sparse minimum maintenance improvement and expose the dense-rebuild
cost and shape-dependent crossover of the opt-in indexes. Full-data
native answers keep their previous compiler coverage. Retained costs
on larger or differently distributed proofs remain a separate workload
question.
