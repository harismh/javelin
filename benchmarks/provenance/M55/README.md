# M55 demand-driven provenance planning

Preparing 146 STATS-CEB counts took **71% less time** in M55. In a
paired comparison with M54, the time fell from 84.375 to 24.164 ms.
Including the first execution of each query, the total fell from
566.362 to 501.167 ms. Ordinary prepared queries took 491.627 ms.

[M55](../../../doc/adr/0067-deferred-provenance-planning.md) checks
the joins and which bindings contribute to a distinct result up front.
It builds the instructions for explaining and refreshing an answer
only when needed. Both builds accepted 150 of 266 original queries.
All 150 ran through typed operators, and 149 met the 5% warm target.
Preparation alone still costs about 4.9 times as much as `d/prepare-q`
on STATS. The experimental plan also binds scalar inputs during
compilation. An ordinary prepared query can accept new scalar inputs.

## Method

The M54 baseline matched all 108 entries in its [original source
manifest](../M54/evidence/source.sha256). The
[reverse source patch](tools/restore-m54.patch) reconstructs that baseline
from final M55, and [restore_m54.py](tools/restore_m54.py) checks all hashes.

A separate instrumented M54 binary measures the old compiler's phases.
Its clock wrappers and phase accounting add overhead. The two scored
binaries use their verified uninstrumented source snapshots.

The [common corpus driver](tools/m55_corpus.jank) inventories all 266
original forms in separate processes, then scores accepted inputs in
six fresh M54/M55 process pairs per suite. It alternates version order and
reverses case order each round. Each case rotates direct `d/q`,
prepared execution and the provenance compiler, with each arm occurring
twice at each position. First-answer totals include fresh preparation or
compilation and immediately following first execution on that plan.
There is no native answer preflight. Pages and native engine caches can
warm during suite opening and earlier calls. These times measure first
use of a plan with a shared page cache.

Three interleaved repetitions in each process yield 18 warm samples per
arm and case. Both the prepared and provenance paths reuse their plans.
Three further alternating preparation/compilation repetitions measure fresh
plan construction without executing those plans. Every first and warm
answer is checked against the original pinned corpus oracle. First-call
diagnostics check which delayed logical and physical plan parts are realized.

Matched suite totals are medians of sums of case clocks grouped by round,
and by repetition for warm or construction-only totals. Process wall
times include suite opening, checking, execution, output and orchestration
parsing. Warm case gates use pooled medians for each case.

Bounded 128-post in-memory controls use independent positive-support models
to check logical fallback, explicit upgrade, retained DAG and packed builds
and an incoming-owner edit. These measure deferred work after a fresh compile.

## M54 phase diagnostic

In the independent instrumented build, ten reconstructed STATS compilation
passes (146 forms each) had median totals of 80.004 ms for the full compiler
and 3.468 ms for ordinary preparation.

| M54 phase | Suite ms |
|---|---:|
| Ordinary query validation on dummy source | 39.127 |
| Tree, including its nested phases | 14.738 |
| Functional-dependency proof | 8.390 |
| Expansion | 2.981 |
| Native pipeline template | 2.605 |
| Input substitution | 1.523 |
| Projection basis | 0.573 |
| Group template | 0.070 |
| Section parsing | 0.013 |

The inclusive tree time contains reference-graph analysis (3.742 ms),
factor materialization (3.203 ms), predicate checks (2.086 ms) and reverse
routes (0.602 ms). These are nested clocks. The individual medians need
not sum to the total, which also includes the remaining guards and accounting.
Validation alone consumes about 49% of the diagnostic compiler total.
This motivated the direct conjunction guard, deferred fact-walker and
template construction, and faster common-basis proof.

## Exact original corpus

| Suite | Forms | Accepted M54 / M55 | Successful route |
|---|---:|---:|---|
| JOB | 113 | 0 / 0 | — |
| STATS-CEB | 146 | 146 / 146 | Weighted tree |
| M24 | 3 | 1 / 1 | Fused projection |
| M27 | 4 | 3 / 3 | Fused batch |
| Total | 266 | 150 / 150 | 150 native |

The accepted IDs match M54's original evidence exactly. JOB declines all
113 minima forms. M24 declines its two forms involving negation and M27
declines skewed-regions with arithmetic and disjunction. Each build
verified 10,800 answers, 21,600 in total. Both started 900 fresh provenance
plans. In M55 none of the typed first answers realized the logical walker
delay. All 876 STATS first answers left both native and group templates
unrealized. The six M24 plans realized the fused template, and the 18
M27 plans realized their group and fused templates. All warm calls
retained the respective native route.

### Preparation, first answer and warm throughput

All times are in milliseconds. Preparation pairs give prepared / provenance.
First and warm triples give direct / prepared / provenance.
Each column is independently reconstructed at suite level.

| Build, suite | First preparation | Repeated preparation | Provenance first execution | First total incl. setup | Warm total |
|---|---:|---:|---:|---:|---:|
| M54 STATS | 4.301 / 84.375 | 4.539 / 81.413 | 486.999 | 480.876 / 486.399 / 566.362 | 467.165 / 465.972 / 462.200 |
| M55 STATS | 4.978 / 24.164 | 4.004 / 19.503 | 476.945 | 490.696 / 491.627 / 501.167 | 469.984 / 465.270 / 465.398 |
| M54 M24 | 0.082 / 0.229 | 0.034 / 0.154 | 3.792 | 3.899 / 4.125 / 4.024 | 3.767 / 3.721 / 3.968 |
| M55 M24 | 0.084 / 0.187 | 0.039 / 0.124 | 3.705 | 3.880 / 4.100 / 3.893 | 3.725 / 3.628 / 4.096 |
| M54 M27 | 0.195 / 0.568 | 0.155 / 1.135 | 12.566 | 12.858 / 13.195 / 13.183 | 11.469 / 11.268 / 11.290 |
| M55 M27 | 0.216 / 0.183 | 0.157 / 0.135 | 12.907 | 13.674 / 13.341 / 13.082 | 11.440 / 11.194 / 11.151 |

STATS first setup falls by 71%, and repeated setup falls by 76%.
The repeated planning ratio against the ordinary prepared contract
moves from 17.94× to 4.87×. The new compiler still checks the query shape,
predicates, shared-reference graph and distinct-basis proof. Native
answer execution does its physical checks on the supplied snapshot.
The 146 first answers including setup took 11.5% less time than M54,
2.13% more than direct execution and 1.94% more than prepared execution
on M55. Across all six pairs, initial setup took 20.944–27.791 ms versus
71.285–115.762 ms for M54. Process wall medians are 6.151 s (M54) and
5.934 s (M55), including warm repetitions, extra setup clocks, verification,
opening and orchestration.

First execution is sensitive to call position. Each cell below sums the
146 case medians for that position, including setup.

| Build / arm | First | Second | Third |
|---|---:|---:|---:|
| M54 ordinary | 537.31 | 482.93 | 479.08 |
| M54 prepared | 570.29 | 480.71 | 476.52 |
| M54 provenance | 606.91 | 569.09 | 567.10 |
| M55 ordinary | 507.68 | 488.32 | 480.69 |
| M55 prepared | 506.59 | 485.16 | 480.34 |
| M55 provenance | 522.02 | 501.82 | 496.77 |

The M55 first-total result improves over M54 at all three positions.
The earlier calls are exposed to more cache/data-access costs, and
alternation reduces systematic order effects. Warm STATS provenance
throughput is about 316 queries/s in M54 and 314 queries/s in M55,
with prepared execution on M55 also about 314 queries/s.

Both builds have 149/150 accepted cases within 5% of direct and
prepared warm medians. All 146 STATS and all three M27 forms
satisfy both gates. M55 STATS per-case ratios range from 0.927 to 1.009
against ordinary and 0.945 to 1.032 against prepared. M24 is the remaining
primary warm miss for both versions.

### Separate M24 confirmation

A separate six-pair confirmation on the same binaries increased the warm
samples to 21 per arm per process. Each triple below is ordinary,
prepared and provenance in ms. The process order alternates.

| Pair | M54 medians | M54 ratio vs ordinary / prepared | M55 medians | M55 ratio vs ordinary / prepared |
|---|---|---|---|---|
| 0 | 3.422 / 3.514 / 3.806 | 1.112 / 1.083 | 3.475 / 3.491 / 3.838 | 1.104 / 1.099 |
| 1 | 3.452 / 3.411 / 3.824 | 1.108 / 1.121 | 3.407 / 3.373 / 3.744 | 1.099 / 1.110 |
| 2 | 3.623 / 3.557 / 3.921 | 1.082 / 1.102 | 3.518 / 3.469 / 3.479 | 0.989 / 1.003 |
| 3 | 3.593 / 3.496 / 3.966 | 1.104 / 1.134 | 3.431 / 3.389 / 3.803 | 1.108 / 1.122 |
| 4 | 3.460 / 3.480 / 3.805 | 1.100 / 1.093 | 3.535 / 3.507 / 3.566 | 1.009 / 1.017 |
| 5 | 3.571 / 3.464 / 3.844 | 1.076 / 1.110 | 3.425 / 3.383 / 3.398 | 0.992 / 1.004 |
| Pooled | 3.539 / 3.503 / 3.884 | 1.097 / 1.109 | 3.463 / 3.455 / 3.687 | 1.065 / 1.067 |

All 792 confirmation answers are exact. M54 has zero and M55 three of six
processes meeting both gates. Both pooled medians miss 5%. M54's earlier five-process confirmation was at parity. These measurements
show process variability and repeated observed M24 overhead in this run.
M55's pooled unified median is lower than the matched M54 baseline, while
the 149/150 primary result remains the score for both builds.

## Deferred logical demand and retention

The six 128-post shapes use three M54/M55 process pairs, with three warm
samples per arm per process after first execution. The [driver](tools/m55_logical.jank)
verifies each answer, support map, symbolic support and retained witness.
All 36 processes pass. Its 3,168 equality checks include the initial and
warm values plus the advanced, rebuilt and historical retained states.
It also checks graph equality, sharing and plan realization conditions.
For M55, 126 first logical operations observe an unrealized plan delay
before their call and a realized delay after it. Explicit upgrade leaves
the original branch vector unchanged, shares the upgraded branch
descriptors, and returns the same already-upgraded plan when repeated.
Retained state owns the upgraded plan across advances.

Fresh compile plus first logical operation, in ms (M54 → M55). Each entry
is a median of three attempts, so timing variation is appreciable.

| Shape | Answer fallback | Support | Symbolic | DAG build | Packed build |
|---|---:|---:|---:|---:|---:|
| Union | 3.494 → 2.862 | 2.362 → 3.421 | 3.595 → 3.545 | 4.092 → 3.995 | 7.113 → 7.115 |
| Join | 1.019 → 1.009 | 1.020 → 1.016 | 2.099 → 2.114 | 1.101 → 1.100 | 3.543 → 3.503 |
| Count | 0.883 → 0.868 | 0.860 → 0.814 | 1.946 → 1.917 | 0.941 → 1.028 | 3.331 → 3.253 |
| Count with | 1.066 → 0.880 | 1.058 → 0.870 | 1.914 → 0.897 | 1.044 → 1.022 | 3.458 → 3.317 |
| Factor | 5.056 → 4.808 | 4.722 → 3.073 | 3.647 → 4.938 | 6.140 → 6.255 | 13.013 → 14.366 |
| Shared key | 7.964 → 8.023 | 7.908 → 7.898 | 9.040 → 7.763 | 11.303 → 10.060 | 22.473 → 22.401 |

The explicit support-upgrade and symbolic-upgrade arms measure the lazy
materialization itself before executing with the upgraded plan.

| Shape | M54 → M55 compile, explicit support ms | M55 explicit upgrade for support / symbolic ms |
|---|---:|---:|
| Union | 0.201 → 0.158 | 0.016 / 0.014 |
| Join | 0.119 → 0.051 | 0.012 / 0.008 |
| Count | 0.115 → 0.054 | 0.014 / 0.011 |
| Count with | 0.124 → 0.053 | 0.012 / 0.008 |
| Factor | 0.142 → 0.070 | 0.015 / 0.012 |
| Shared key | 0.184 → 0.070 | 0.018 / 0.018 |

The full first logical totals include the corresponding demand cost.
The materialization medians are small relative to fact traversal and
retained graph construction on these inputs. Variation is larger than
these microsecond-scale clocks. The fresh union support and factor
symbolic/packed controls regress while other totals improve or remain
near parity. This limits claims to preparation savings and comparable
end-to-end logical behavior on these bounded workloads.

The following warm medians reuse the same plan for each logical answer.

| Shape | M54 answer ms | M55 answer ms | M55 ordinary ms | M55 prepared ms |
|---|---:|---:|---:|---:|
| Union | 2.284 | 2.201 | 4.905 | 4.622 |
| Join | 0.946 | 0.986 | 0.672 | 0.642 |
| Count | 0.811 | 0.818 | 0.507 | 0.491 |
| Count with | 0.940 | 0.837 | 0.610 | 0.614 |
| Factor | 5.589 | 5.730 | 105.620 | 102.643 |
| Shared key | 8.277 | 8.258 | 23.128 | 22.712 |

Simple in-memory join/count controls still miss the 5% gate relative to
ordinary and prepared. Warm M55 factor support/symbolic medians are
3.137/3.932 ms (M54 3.291/4.553), and DAG/packed builds are 6.696/13.727
ms (M54 6.341/13.410). For shared key, the respective M55
support/symbolic and DAG/packed clocks are 8.230/9.112 and 11.421/22.930
ms (M54 8.332/9.241 and 11.580/23.154). The full per-shape warm and
first phase results are available in the [logical medians](evidence/logical-medians.json).

The incoming-owner move preserves 127 of 128 root packages in both DAG
and packed forms for the five ordinary shapes, and shares 112 of 128 for
the shared-key self-join, where both owner groups change. Shared-key
DAG/packed advance clocks are 1.290/2.839 ms (M54) and 1.222/2.780 ms
(M55), versus fresh builds of 13.257/23.037 ms and 10.580/22.491 ms.
The result, exact positive support and full graph agree with the fresh
build in each trace, and the earlier state's result and support, including decoded root
support, remain exact. M55 retains the logical instructions in the state for this
work, independently of subsequent reuse of the lean plan.

## Reproduction and evidence

All 151 archived corpus file hashes
and the four repository input hashes were verified before and after
timings. The [build manifest](evidence/build.json) records the same
jank version, `-O 3`, Apple M4 Pro (24 GB), executable identities and
source/object manifests for each build. The actual runs seeded unaffected
M54 engine objects using the M51 helper. All 105 M54, 102 M55 and 103
profile seeded objects remained byte-identical. Clean builds require
no seed.

Build DLMDB with [`script/build-jank-dlmdb`](../../../script/build-jank-dlmdb)
and prepare the [STATS data](../../stats-ceb/README.md#run-javelin)
under `target/jank/stats-ceb`. The drivers expect the two 32,768-reading
fixtures in the directories below. Run these commands from the repository
root to create any missing fixtures and build in a fresh directory.

```sh
set -eu
scratch=$(mktemp -d)
tools=benchmarks/provenance/M55/tools
relations=benchmarks/relations
for data in target/jank/m24/sol/data-32768 target/jank/m27/sol/data-32768; do
  if [ ! -e "$data" ]; then
    python3 -B "$relations/prepare.py" "$data" --rows 32768
    script/jank-import "$data/facts.bin" "$data/schema.tsv" "$data/columns"
    script/jank-prepare-ref-index "$data/columns"
    python3 -B "$relations/composition_oracle.py" "$data"
    python3 -B "$relations/distinct_aggregation_oracle.py" "$data"
  fi
done
python3 -B "$tools/pack.py" "$scratch" "$scratch/evidence" --inputs-only
mkdir -p "$scratch/m55-source" "$scratch/m54-source" "$scratch/profile-source"
cp -R src "$scratch/m55-source/"
python3 -B "$tools/restore_m54.py" "$scratch/m55-source/src" "$scratch/m54-source/src"
cp -R "$scratch/m54-source/src" "$scratch/profile-source/"
python3 -B "$tools/instrument_m54.py" "$scratch/profile-source/src"
sh "$tools/build.sh" "$scratch/profile-source/src" "$scratch/profile-build" m54-profile
for version in m54 m55; do
  for module in m55-corpus m55-logical; do
    sh "$tools/build.sh" "$scratch/$version-source/src" "$scratch/$version-build" "$module"
  done
done
python3 -B "$tools/profile_score.py" "$scratch/profile-build/m54-profile" "$scratch/profile"
python3 -B "$tools/score.py" "$scratch/m54-build/m55-corpus" "$scratch/m55-build/m55-corpus" "$scratch/corpus" --rounds 6 --repeats 3 --setups 3
python3 -B "$tools/logical_score.py" "$scratch/m54-build/m55-logical" "$scratch/m55-build/m55-logical" "$scratch/logical" --rounds 3 --repeats 3 --size 128
python3 -B "$tools/confirm_m24.py" "$scratch/m54-build/m55-corpus" "$scratch/m55-build/m55-corpus" "$scratch/m24-confirmation"
```

These comparisons measure Javelin's own compiler contracts on equal pinned
inputs. The results establish cheaper reusable planning with unchanged
coverage, matched native throughput and verified deferred logical behavior.
The remaining planning gap, M24 warm miss and small logical variances are
visible in the same evidence. Physical memory and packed representation
sizes were evaluated in M53.

- [Separate phase diagnostic](evidence/profile.json.gz)
- [Primary coverage, first calls and all repeated samples](evidence/corpus.json.gz), [suite totals](evidence/corpus-totals.json), [per-case medians](evidence/corpus-medians.json)
- [Bounded logical controls](evidence/logical.json.gz), [logical medians](evidence/logical-medians.json)
- [M24 confirmation](evidence/m24-confirmation.json.gz)
- [Raw native logs](evidence/raw.tar.gz)
- [Frozen M54 source](evidence/source-m54.sha256), [M55 source](evidence/source-m55.sha256), [instrumented source](evidence/source-profile.sha256), [tools](evidence/tools.sha256), [build identities](evidence/build.json), [pinned corpus file hashes](evidence/corpus-fingerprints.json)

For the recorded archive, [pack.py](tools/pack.py) verifies the local
source, corpus and binary hashes and captures machine-specific build
metadata. The source and object manifests allow the instrumentation
and scoring builds to be distinguished.
