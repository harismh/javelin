# M54 shared-reference provenance and typed execution

The experimental compiler now accepts **150 of 266 original queries**, up
from nine in [M53](../M53/README.md). It runs all 146 STATS-CEB counts
through the native weighted tree and the four slow M24 and M27 queries
through fused projection and aggregation. Every answer matched its reference.

**149 of 150** accepted queries took at most 5% longer than either ordinary
`d/q` or prepared execution. M24's `reading-values` missed the target in
the main run and met it in all five follow-up runs. These are warm
measurements. Compiling the 146 STATS plans took **96–100 ms**, compared
with **5.7–6.1 ms** for ordinary preparation.

[M54's design](../../../doc/adr/0066-shared-join-graph.md) lets the
compiler follow references in either direction. A shared ID can connect
two entities even when the query requests no attributes of that ID.
Before using the weighted tree, the compiler checks that each complete
assignment produces a distinct basis tuple. For fused projection and
aggregation, the physical operator rechecks eligibility against the
current column view. Only successful native execution earns a native
label. The logical evaluator can still answer a query when a kernel
declines.

## Coverage and exact corpus answers

| Exact original forms | M53 | M54 | Execution of accepted forms | Declines |
|---|---:|---:|---|---|
| JOB (113) | 0 | 0 | — | 113 minima |
| STATS-CEB (146) | 5 | 146 | 146 weighted-tree | 0 |
| M24 (3) | 1 | 1 | 1 fused-projection | 2 queries with negation |
| M27 (4) | 3 | 3 | 3 fused-batch | 1 arithmetic binding |
| Total (266) | 9 | 150 | 150 native | 116 |

The M53 inputs are unchanged, including exact STATS SQL-derived counts
and M24/M27 relation files for 32,768 readings. M54 recognizes the 141
STATS graph forms previously declined. M24 still declines owner-region and
heldout-rollup with negation. M27 still declines skewed-regions with
arithmetic and a disjunction. JOB's original minima forms remain outside
this compiler.

The [corpus driver](tools/m54_corpus.jank) opens each suite in a new AOT
process, compiles each form once, builds an ordinary prepared query and
checks ordinary, prepared and unified results against the independent oracle.
It rotates the three arms for nine warm repetitions. A second process
reverses case order and rotates the initial arm. Each accepted form has
18 measured calls per arm. All 9,000 answers and 292 additional STATS
native eligibility checks passed.

The STATS eligibility check executes the native path before the first
ordinary call. It determines whether a case requires a separately bounded
logical execution. Every STATS case completed its native check, so none
was deferred. That check can warm the data before the first timed call.
The warm clocks exclude preparation, compilation and oracle comparison.
All three arms use the same inputs, process and engine build. M54 binds
scalar inputs at compilation. An ordinary prepared query can accept new
input values on each execution.

### Matched warm timings

The totals are medians of the case-time sums grouped by process round and
repetition. Cases run in sequence with rotating interleaved arms, so these
are reconstructed matched totals. The individual gate uses each case's
pooled 18-sample medians.

| Accepted forms | Ordinary ms | Prepared ms | Unified ms | Unified / ordinary | Unified / prepared | Cases within 5% of ordinary / prepared |
|---|---:|---:|---:|---:|---:|---:|
| STATS, 146 | 488.598 | 483.893 | 479.523 | 0.981 | 0.991 | 146, 146 |
| M24, 1 | 3.690 | 3.764 | 3.972 | 1.076 | 1.055 | 0, 0 |
| M27, 3 | 11.877 | 11.787 | 11.702 | 0.985 | 0.993 | 3, 3 |

STATS per-case ratios range from 0.917 to 1.029 against ordinary and
0.950 to 1.020 against prepared. Query 63 has the largest ratios. All five
M53-supported STATS cases meet both gates again. Their unified medians
(M53 → M54, ms) are 0.471 → 0.445 (1), 1.881 → 1.746 (19),
1.511 → 1.401 (20), 2.225 → 2.164 (21), and 1.800 → 1.756 (92).
The fresh same-build comparators establish the 5% result.

M53's four M24/M27 accepted forms took 72–115× the ordinary engine times.
All 18 warm calls per case in M54 used the listed native kernel.

| Case | M53 unified ms | M54 ordinary ms | M54 prepared ms | M54 unified ms | Unified / prepared |
|---|---:|---:|---:|---:|---:|
| M24 reading-values | 435.264 | 3.690 | 3.764 | 3.972 | 1.055 |
| M27 region-ranks | 498.998 | 3.811 | 3.764 | 3.707 | 0.985 |
| M27 owner-witnesses | 598.711 | 4.445 | 4.314 | 4.344 | 1.007 |
| M27 north-ranks | 270.172 | 3.677 | 3.605 | 3.591 | 0.996 |

### M24 confirmation and plan construction

M24 reading-values missed the 5% gate in the primary result. Its first
process had ordinary/prepared/unified medians of 3.703/3.886/3.756 ms.
The second measured 3.676/3.693/4.316 ms, with three unified samples above
7 ms. A separate confirmation used the same frozen binary in five fresh
processes with 21 balanced warm samples per arm.

| Confirmation process | Ordinary ms | Prepared ms | Unified ms | Unified / ordinary | Unified / prepared |
|---|---:|---:|---:|---:|---:|
| 0 | 3.769 | 3.687 | 3.709 | 0.984 | 1.006 |
| 1 | 3.970 | 4.338 | 3.886 | 0.979 | 0.896 |
| 2 | 3.872 | 4.039 | 3.901 | 1.007 | 0.966 |
| 3 | 3.803 | 3.998 | 3.845 | 1.011 | 0.962 |
| 4 | 4.001 | 3.871 | 3.788 | 0.947 | 0.979 |

All five confirmation processes meet both limits. The pooled medians are
3.870, 3.996 and 3.805 ms. The miss does not persist across processes,
although these measurements cannot identify the exact source of variation.
The [confirmation](evidence/m24-confirmation.json.gz) is separate from the
primary 149/150 result.

The summed one-time plan construction costs across the accepted forms in
each process are shown below. Ordinary preparation constructs its existing
binder/template. The unified compiler also validates and annotates the
reference graph, expands logical alternatives, determines the projection
basis and compiles the physical templates.

| Suite | Ordinary prepare, pass 0 / 1 ms | Unified compile, pass 0 / 1 ms |
|---|---:|---:|
| STATS, 146 | 6.071 / 5.723 | 99.802 / 96.197 |
| M24, 1 | 0.076 / 0.054 | 0.348 / 0.202 |
| M27, 3 | 0.216 / 0.205 | 0.678 / 0.690 |

STATS compilation is substantial compared with the ordinary prepared
template. The 5% warm-time result applies to reusable compiled plans.
Plan creation and first execution require their own budget.

## Synthetic controls and retained edits

The unchanged [M53 synthetic driver](../M53/tools/provenance_bench.jank)
runs on the new engine with its independent model and M52 maintenance
baseline. We used two processes with five warm samples per arm for all
five 128-post shapes and the 1,024-post factor and union shapes. Each
process checked 228 results, support counts and retained-state conditions
over ten refreshes, including one after a gap of 33 commits. All 3,192
checks passed. These queries run on in-memory snapshots.

| Query | Posts | M53 unified ms | M54 ordinary ms | M54 prepared ms | M54 unified ms | M54 support ms | M54 symbolic ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| Union | 128 | 2.357 | 4.704 | 3.471 | 3.737 | 2.376 | 2.438 |
| Union | 1,024 | 26.125 | 35.056 | 34.889 | 23.628 | 25.342 | 28.384 |
| Join | 128 | 1.567 | 0.643 | 0.609 | 0.893 | 1.004 | 0.968 |
| Count | 128 | 0.758 | 0.512 | 0.468 | 1.399 | 1.401 | 0.823 |
| Count with `:with` | 128 | 0.907 | 0.669 | 0.603 | 0.897 | 0.887 | 0.952 |
| Factor | 128 | 2.956 | 113.656 | 111.836 | 3.381 | 4.525 | 3.917 |
| Factor | 1,024 | 28.633 | 839.418 | 840.258 | 32.285 | 32.508 | 38.977 |

The 1,024-post factor shape with 131,072 derivations remains about 26×
faster than ordinary, although its unified median increased 13% from M53.
The 1,024-post union improves against M53 and both current ordinary arms.
The smaller union, count and factor controls show slower unified clocks
than in M53. The simple join improves but still misses the 5% gate. The
small sample sets and cross-run variation limit causal attribution.
In-memory logical evaluation retains overhead on simple queries.

The following timings (ms) are for three transitions of the 1,024-post
factor shape. An owner edit affects eight roots, and moving one post while
editing its new owner touches nine. Gap 33 expires history and rebuilds
all 1,024 roots. M52 retains answer/support, while DAG and packed also
maintain explanations.

| Edit | Roots shared | M52 advance | DAG advance | Packed advance | DAG build | Packed build |
|---|---:|---:|---:|---:|---:|---:|
| Owner | 1,016 | 6.903 | 1.810 | 2.284 | 56.501 | 115.204 |
| Simultaneous move + owner | 1,015 | 11.105 | 1.717 | 2.224 | 54.246 | 119.355 |
| Gap 33 | 0 | 1,920.199 | 60.040 | 131.471 | 69.219 | 138.815 |

For the 1,024-post union, the owner edit shares 1,016 roots and takes
2.464/3.315/3.600 ms for M52/DAG/packed advances versus 31.522/60.221
ms for full DAG/packed builds. The trace archives contain all samples,
including unrelated and dense edits and the gap rebuild. Physical memory
and compressed sizes were scored in M53.

### Shared-key control with a partial distinct basis

The [shared-key fixture](tools/shared_bench.jank) uses 128 posts, eight per
owner and two tags per post. A separate form joins two post aliases through
the shared owner reference, with the peer absent from the distinct basis.

```clojure
[:find (count ?post) . :with ?tag
 :where [?post :post/owner ?owner]
        [?peer :post/owner ?owner]
        [?peer :post/tag ?tag]]
```

The independent reference groups posts by owner and enumerates each peer's
tags to construct exact post/tag support. Across two processes and 16 warm
samples per arm, the ordinary/prepared/unified answer/support medians were
23.924/23.499/7.833/7.888 ms. Both retained forms agreed with the independent
answers and positive support counts after each edit. Each symbolic graph
matched its fresh build.

| Transition | Distinct post/tag keys | Total proofs | Roots revisited | Roots shared |
|---|---:|---:|---:|---:|
| Initial | 256 | 2,048 | — | — |
| Move post into next owner group | 265 | 2,052 | 16 | 112 |
| Retract moved post's old label | 256 | 2,043 | 9 | 119 |
| Unrelated post attribute | 256 | 2,043 | 0 | 128 |

The move updates both owner groups. Median DAG/packed advance for it was
2.142/3.276 ms versus 13.104/22.905 ms to build. After the tag retraction,
advance cost 0.829/2.660 ms versus 10.024/23.184 ms to build. The original
256-key, 2,048-proof state remained available and exact.

## Reproduction and evidence

Follow the [M53 corpus preparation](../M53/README.md) for the same source
data and oracle files. All 151 archived corpus file SHA-256 values and
four repository input hashes were verified before and after scoring.
The [build manifest](evidence/build.json) records jank at `-O 3`, the
Apple M4 Pro (24 GB), final executable hashes and source/object fingerprints.
Scoring ran in an isolated timing window following focused engine, graph
and native checks. The observed build reused 76 M53 native objects that
remained byte-identical.

For a clean run, build DLMDB with [`script/build-jank-dlmdb`](../../../script/build-jank-dlmdb)
and prepare the [STATS data](../../stats-ceb/README.md#run-javelin)
under `target/jank/stats-ceb`. Run the following from the repository
root. It generates one 32,768-reading fixture with both sets of reference
answers and uses a fresh directory for the build and results.

```sh
scratch=$(mktemp -d)
tools=benchmarks/provenance/M54/tools
relations=benchmarks/relations
data="$scratch/readings"
python3 -B "$relations/prepare.py" "$data" --rows 32768
script/jank-import "$data/facts.bin" "$data/schema.tsv" "$data/columns"
script/jank-prepare-ref-index "$data/columns"
python3 -B "$relations/composition_oracle.py" "$data"
python3 -B "$relations/distinct_aggregation_oracle.py" "$data"

mkdir -p "$scratch/source"
cp -R src "$scratch/source/"
for module in m54-corpus provenance-bench shared-bench; do
  sh "$tools/build.sh" "$scratch/source/src" "$scratch/build" "$module"
done
python3 -B "$tools/score.py" "$scratch/build/m54-corpus" "$scratch/corpus-score" \
  --rounds 2 --repeats 9 --m24 "$data" --m27 "$data"
python3 -B benchmarks/provenance/M53/tools/score.py synthetic "$scratch/build/provenance-bench" "$scratch/synthetic-128" --sizes 128 --rounds 2 --repeats 5
python3 -B benchmarks/provenance/M53/tools/score.py synthetic "$scratch/build/provenance-bench" "$scratch/synthetic-1024" --sizes 1024 --queries union factor --rounds 2 --repeats 5
mkdir -p "$scratch/shared"
for round in 0 1; do
  "$scratch/build/shared-bench" 128 8 > "$scratch/shared/shared-128-$round.ednl" 2> "$scratch/shared/shared-128-$round.stderr"
done
python3 -B "$tools/confirmation.py" "$scratch/build/m54-corpus" "$scratch/m24-confirmation" --m24 "$data"
```

The recorded run used an optional
[M51 seed helper](../../authorization/M51/tools/seed.py) on the existing
M53 build to avoid recompiling unaffected native objects. It regenerated
all invalidated objects. The clean instructions above work without that
seed. [pack.py](tools/pack.py) archives this machine's scored scratch paths
and recorded hardware, verifies the M53 fixture hashes and links binary
hashes to each sample set. Its local archival assumptions are specific to
the scored run.

- [Primary coverage and samples](evidence/corpus-score.json.gz), [per-case medians](evidence/medians.json)
- [128-post synthetic](evidence/synthetic-128.json.gz), [1,024-post synthetic](evidence/synthetic-1024.json.gz)
- [M24 confirmation](evidence/m24-confirmation.json.gz)
- [Raw native logs, including both shared-key runs](evidence/raw.tar.gz)
- [Source manifest](evidence/source.sha256), [tools manifest](evidence/tools.sha256), [object manifest](evidence/objects.json), [cache seed](evidence/cache-seed.json), [corpus file fingerprints](evidence/corpus-fingerprints.json) and [repository input hashes](evidence/corpus-repo-inputs.sha256)

These Javelin-specific comparisons measure the compiler's answer and
provenance contracts. They establish expanded native coverage and matched
warm timings on the accepted original corpus, with remaining declines and
logical evaluation costs visible in the same evidence.
