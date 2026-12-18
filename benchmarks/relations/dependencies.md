# M25 functional dependencies across disjunctions

The reduced rollup took **3.85 ms warm** on M25, down from
**134.65 ms** on M24 at 32,768 readings. Original Datalevin took
**50.19 ms**. At one million readings the M25 query took **76.59 ms**,
close to the **77.05 ms** measured with the original `:with` clause.
The reduced form exceeded the 10× speedup target at all three sizes.

A new held-out query chained two disjunctions. M25 completed both
and the fused aggregate on its [first trial](results/2026-12-18/m25/heldout-first.log).
Its direct warm median was **3.20 ms** against M24's **43.12 ms** at
32,768 readings. The counterexample still needs exact duplicate
removal. At one million readings that query took **12.64 seconds**
on M25 and **373.45 ms** on Datalevin.

## Why the same query can take two different paths

The [M24 report](composition.md#corrected-build) ended with a
diagnostic. Removing `:with ?owner ?group ?rank` forced a full
duplicate check on the aggregate input. In this query, each reading
already fixes its rank and owner. The owner determines the group.
The only branch value that can vary for one reading is the metric.
The grouped query keeps both the reading ID and the metric as
aggregate arguments.

The [M25 planner](../../src/javelin/query/row_extension.jank)
checks how the arms bind each output. If they agree on a chain of
single-valued attributes, the output stays available for subsequent
joins but can leave the physical key used to identify a row. The
branch still deduplicates its own output tuples. Only a second,
global check on the aggregate input can be skipped.

## Three test queries

The [workload](dependencies-workload.edn) and [independent Python
oracle](dependencies_oracle.py) use the same columns and facts as
[M24](composition-workload.edn). The oracle derives each answer from
the fixture formulas. All three aggregate bases include the reading
ID, so the model can decide which contributions are distinct within
each reading and then add them to the group totals.

- **Reduced rollup** is the previous grouped query with just the
  `:with` clause removed. For ranks 7 through 38 it takes units
  when present and adds rank as another possible metric for
  `tag-5` readings. It follows the owner to the group and excludes
  eastern owners. It returns the label, metric
  sum and count. At one million readings, 186 equal pairs count once
  and 11,134 unequal pairs count twice. The reduced and full forms
  have byte-identical expected tuples at all three scales.
- **Held-out chain** makes two dependent choices. Above rank 81,
  either `tag-2` or an owner outside the west allows the owner
  reference through. The second branch takes that owner's group if
  the reading has `tag-13`, or if it has units and the group is
  outside the south. A final join recovers the name. The answer
  gives each name, reading count and rank sum. At one million
  readings, both arms matched 8,048 times in the first stage and
  4,955 times in the second.
- **Hidden alternatives** takes ranks below 19, emits each
  reading's distinct rank and units values, then drops that value
  before summing rank and counting readings by tag. Each attribute
  is single-valued, yet they can disagree. The exact fold must
  discard 5,480 extra contributions at 32,768 readings and 167,480
  at one million. Inferring uniqueness merely from the cardinality
  of the two attributes would inflate the counts.

The forms, oracle, [overlap counts](results/2026-12-18/m25/overlap.csv)
and all nine expected answers were [frozen](results/2026-12-18/m25/dependencies.SHA256SUMS)
at 15:26:10 JST on December 18, 2026, before the M24 pilot.
The compiler implementer did not see the held-out query before the
production source was frozen. The first M25 execution of that query
was part of the scored trial at 15:37 JST. The M25 pilot used only
the previously published reduced form.

## Measurement

Tests ran on a Mac16,8 with an Apple M4 Pro, 24 GiB RAM and macOS
27.0.1 (26A434). The [build manifest](results/2026-12-18/m25/builds.csv)
identifies the original Datalevin archive at `fc56446e`, the
corrected M24 executable at `39e2a95e` and the new
[M25 source tree](results/2026-12-18/m25/m25-src.SHA256SUMS). Both
native executables used jank 0.1-alpha at `-O 3`. M25 reused unchanged
objects in an isolated build directory and rebuilt both changed
modules and the driver. Datalevin used GraalVM Community Edition
25.0.2 with query caches and background sampling disabled.

The [facts](results/2026-12-18/m20/corpus.SHA256SUMS),
[stores](results/2026-12-18/m21/stores.SHA256SUMS) and
[control answers](results/2026-12-18/m24/corpus.SHA256SUMS)
matched their published hashes. Datalevin opened its disk indexes
and Javelin opened immutable typed columns. The comparisons share
queries and input facts. Each engine used its own storage format.

Each process runs one query and mode over an open store. Run zero
is the first call. Warm medians pool subsequent calls at each
scale, mode and engine. The timer covers public query evaluation
including result construction. It excludes process startup, loading
the expected result, opening the store, explicit preparation,
verification and replay. Direct calls plan on each invocation. The
OS file cache was left in place. The process limit was 600 seconds.

The [runner](run.py) samples physical process footprint at the
beginning and end of each call and every 10 ms in between. A short
call may have just two samples. The peak includes the runtime, store,
result and retained allocations. It can miss short-lived spikes.
Separate native [allocation diagnostics](results/2026-12-18/m25/allocation.csv)
read the collector's byte and collection counters outside the timer.

For each new query there are two fresh trials per engine and mode at
32,768 readings and two direct trials at 100,000. Each has one first
and two warm calls. One million has a single direct trial with one
first and one warm call. The engine windows ran separately in order
of [M24](results/2026-12-18/m25/schedule-m24.log),
[Datalevin](results/2026-12-18/m25/schedule-datalevin.log) and
[M25](results/2026-12-18/m25/schedule-m25.log).
Small differences between windows can reflect host conditions.

The baseline runs used a draft of the Python runner before the
M25 trace fields were added. All timing and memory sampling used
the same [process harness](../bounded/run.py). We re-parsed every
trace and checked every route with the final runner. Blank dependency
and distinct fields indicate that the archived driver did not
report them.

The [M24 reduced](results/2026-12-18/m25/pilot-m24-reduced.log),
[chain](results/2026-12-18/m25/pilot-m24-chain.log) and
[hidden alternatives](results/2026-12-18/m25/pilot-m24-distinct.log)
pilots and [M25 reduced pilot](results/2026-12-18/m25/pilot-m25-reduced.log)
are excluded from all comparisons. An initial sandboxed Datalevin
launch failed to open LMDB before timing began. The full JVM matrix
then ran with local LMDB access. The JVM issued a deprecation warning
about `sun.misc.Unsafe.objectFieldOffset` in each process.

## New queries

Each triple gives **M24 / M25 / original Datalevin**. The first and
warm columns show median latency. Warm peak is the median of the
sampled per-call peaks. The final column divides M24 warm latency by
M25 warm latency before rounding. Each million-reading cell has a
single observation per engine.

| Readings | Query | Groups | First (ms) | Warm (ms) | Warm peak (MiB) | M24 / M25 warm |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 32,768 | Reduced rollup | 3 | 123.42 / 3.60 / 152.96 | 134.65 / 3.85 / 50.19 | 102.5 / 48.5 / 767.4 | 34.96× |
| 32,768 | Held-out chain | 4 | 40.77 / 2.63 / 108.97 | 43.12 / 3.20 / 33.78 | 78.3 / 49.0 / 777.4 | 13.49× |
| 32,768 | Hidden alternatives | 19 | 105.94 / 107.82 / 100.18 | 112.63 / 111.12 / 38.63 | 95.7 / 95.3 / 776.9 | 1.01× |
| 32,768 | Reduced rollup prepared | 3 | 124.22 / 3.12 / 143.02 | 136.26 / 3.79 / 52.74 | 97.0 / 48.5 / 765.6 | 35.99× |
| 32,768 | Held-out chain prepared | 4 | 41.67 / 2.40 / 105.61 | 43.52 / 2.98 / 33.84 | 79.2 / 49.0 / 770.4 | 14.59× |
| 32,768 | Hidden alternatives prepared | 19 | 101.78 / 104.55 / 97.95 | 109.53 / 111.37 / 31.57 | 102.0 / 95.3 / 746.4 | 0.98× |
| 100,000 | Reduced rollup | 3 | 725.77 / 8.49 / 276.75 | 760.55 / 8.85 / 95.18 | 189.0 / 48.9 / 814.6 | 85.92× |
| 100,000 | Held-out chain | 4 | 182.05 / 6.18 / 189.16 | 199.11 / 6.66 / 66.71 | 120.8 / 49.6 / 783.7 | 29.90× |
| 100,000 | Hidden alternatives | 19 | 526.44 / 521.27 / 185.42 | 577.03 / 569.69 / 75.90 | 171.1 / 171.4 / 773.2 | 1.01× |
| 1,000,000 | Reduced rollup | 3 | 16,073.31 / 75.97 / 1,570.32 | 16,454.04 / 76.59 / 918.86 | 241.5 / 48.5 / 1,063.8 | 214.85× |
| 1,000,000 | Held-out chain | 4 | 6,473.51 / 52.72 / 973.81 | 6,755.04 / 52.94 / 536.77 | 232.1 / 49.0 / 922.0 | 127.59× |
| 1,000,000 | Hidden alternatives | 19 | 12,473.58 / 12,221.76 / 746.38 | 12,803.39 / 12,642.36 / 373.45 | 257.9 / 256.9 / 843.5 | 1.01× |

At 32,768 readings, median M25 preparation costs were 0.162 ms for
the reduced query, 0.195 ms for the chain and 0.102 ms for hidden
alternatives. At one million, the M24 reduced query spilled temporary
runs during evaluation. M25 stayed at roughly 49 MiB of warm process
footprint on both positive cases. The negative case still paid for
the large sort, with a warm peak of 257 MiB.

All **636 measured calls** in the [main matrix and controls](results/2026-12-18/m25/latency.csv)
produced their complete expected answers. The drivers compare
ordered tuples exactly after timing. For control sets they check
cardinality and membership of every expected tuple. The native driver
also checks an untimed replay while tracing completed operators, then
records the plan from `d/explain` independently.

- All 21 M24 replays on the three new queries completed the row
  extension and ordinary compiled aggregation. The archived M24
  driver does not report the inner distinct fold.
- The 14 M25 positive replays completed the extension and fused
  aggregate. Explain reported one dependency for the reduced rollup
  and two for the chain. The other seven M25 replays completed
  [the exact distinct fold](results/2026-12-18/m25/distinct.log)
  and ordinary compiled aggregate. Explain reported zero dependencies.
- No native trial skipped replay. All 21 Datalevin processes checked
  their answers. Their execution routes are unclassified.

## Unchanged queries

The paired [control runs](results/2026-12-18/m25/schedule-controls.log)
used the [M24 branch queries](composition-workload.edn) and
[older projection and negation controls](disjunction-workload.edn).
Each pair gives **M24 / M25**. Two trials of the branch queries had
five warm calls per process. The three older queries ran four direct
trials with ten warm calls each. The engine order reversed each trial.

| Readings | Query | First (ms) | Warm (ms) | Change | Warm peak (MiB) |
| ---: | --- | ---: | ---: | ---: | ---: |
| 32,768 | Full rollup | 4.544 / 3.373 | 3.223 / 3.200 | −0.7% | 48.5 / 48.5 |
| 32,768 | Full rollup prepared | 3.668 / 3.273 | 3.773 / 3.114 | −17.5% | 48.5 / 48.5 |
| 32,768 | Reading values | 5.283 / 4.013 | 3.715 / 3.775 | +1.6% | 88.0 / 83.4 |
| 32,768 | Reading values prepared | 3.985 / 3.863 | 3.664 / 3.706 | +1.1% | 87.0 / 83.6 |
| 32,768 | Owner region | 5.967 / 6.681 | 3.686 / 4.461 | +21.0% | 67.3 / 68.9 |
| 32,768 | Owner region prepared | 5.019 / 4.776 | 3.574 / 3.516 | −1.6% | 69.0 / 69.1 |
| 32,768 | Negated or | 6.496 / 8.228 | 4.701 / 4.707 | +0.1% | 111.4 / 111.1 |
| 32,768 | Missing units | 1.739 / 1.767 | 1.571 / 1.608 | +2.4% | 40.9 / 41.1 |
| 32,768 | Projection | 3.695 / 3.677 | 3.345 / 3.267 | −2.3% | 99.6 / 98.7 |
| 100,000 | Full rollup | 8.527 / 8.696 | 9.921 / 8.525 | −14.1% | 48.5 / 48.5 |
| 1,000,000 | Full rollup | 77.370 / 77.185 | 74.959 / 77.052 | +2.8% | 48.5 / 48.5 |

The older projection and negation controls stayed within 2.4% in
this run. Direct full-rollup latency was within 3% at the smallest and largest
scales. At 100,000 the reduced form took 8.85 ms and the full form
8.53 ms on M25. At 32,768 the short trials left a larger difference
between the two forms, 3.85 versus 3.20 ms.

### Direct owner-region repeat

The 21% rise in direct owner-region latency appeared in both trial
orders. Prepared latency was slightly lower on M25. Both engines used
the same bulk projection path. We ran four longer direct trials at
32,768 readings before the regression suite, retaining every
measurement. The [first repeat](results/2026-12-18/m25/repeat.csv)
used 25 warm calls per process. It paired the two engines on owner
region and the full rollup, then ran the reduced form on M25.

The [second repeat](results/2026-12-18/m25/post-qa.csv) followed the
full suite. It reversed the initial engine order and interleaved
owner region, the reduced rollup and the full rollup within each
trial. The table lists warm direct medians in
[initial](results/2026-12-18/m25/schedule-controls.log),
[repeat](results/2026-12-18/m25/schedule-repeat.log) and
[post-suite](results/2026-12-18/m25/schedule-post-qa.log) trial order.
The owner pair is always M24 / M25. The last two columns compare
M25 forms. In the initial comparison only, those columns come from
separate runs with different warm call counts.

| Window | First engine | Owner region (ms) | Owner change | Full M25 (ms) | Reduced M25 (ms) |
| --- | --- | ---: | ---: | ---: | ---: |
| Initial | M24 | 3.693 / 4.541 | +23.0% | 3.169 | 3.823 |
| Initial | M25 | 3.641 / 4.448 | +22.2% | 3.231 | 3.852 |
| Initial | Pooled | 3.686 / 4.461 | +21.0% | 3.200 | 3.852 |
| Repeat | M24 | 3.573 / 3.700 | +3.6% | 3.286 | 3.187 |
| Repeat | M25 | 3.619 / 3.658 | +1.1% | 3.190 | 3.122 |
| Repeat | M24 | 3.486 / 3.673 | +5.4% | 3.362 | 3.242 |
| Repeat | M25 | 3.574 / 3.839 | +7.4% | 3.151 | 3.168 |
| Repeat | Pooled | 3.566 / 3.698 | +3.7% | 3.254 | 3.184 |
| After suite | M25 | 4.372 / 3.656 | −16.4% | 3.128 | 3.135 |
| After suite | M24 | 4.449 / 3.551 | −20.2% | 3.075 | 3.150 |
| After suite | M25 | 4.466 / 3.632 | −18.7% | 3.164 | 3.145 |
| After suite | M24 | 4.433 / 3.631 | −18.1% | 3.133 | 3.188 |
| After suite | Pooled | 4.429 / 3.620 | −18.3% | 3.129 | 3.144 |

The owner-region change fell to +3.7% in the first repeat, then
reversed to −18.3% after the suite. Both engine orders showed the
same direction within each window, but the direction changed
between windows. These trials do not establish a consistent speedup
or slowdown for that projection.

The full and reduced rollups were much closer in the longer runs.
In the interleaved repeat, the reduced form took 3.144 ms against
3.129 ms with `:with`, a difference of 0.5%. Both forms used the
fused aggregate in every M25 replay.

## Allocation diagnostics

A separate [two-trial diagnostic](results/2026-12-18/m25/schedule-diagnostic.log)
at 32,768 readings used both engine orders. Each pair gives **M24 / M25**.
Warm latency and allocated bytes are medians per call. The last column
counts collections across all warm calls, ten per engine for each
rollup and the counterexample, fifty for each of the last three rows.
The BDWGC counter measures cumulative bytes allocated through that
collector. It excludes native allocations outside the collector.

| Query | Warm (ms) | Allocated (KiB) | Collections |
| --- | ---: | ---: | ---: |
| Reduced rollup | 140.099 / 3.134 | 658,784.7 / 2,131.7 | 297 / 2 |
| Held-out chain | 44.958 / 2.473 | 171,885.4 / 2,257.7 | 100 / 2 |
| Hidden alternatives | 113.509 / 113.562 | 504,194.5 / 504,202.4 | 230 / 230 |
| Full rollup | 3.181 / 3.280 | 2,136.3 / 2,155.2 | 2 / 1 |
| Negated or | 4.641 / 4.814 | 5,754.2 / 5,753.3 | 10 / 7 |
| Missing units | 1.554 / 1.558 | 1,169.3 / 1,168.8 | 0 / 2 |
| Projection | 3.216 / 3.318 | 4,361.0 / 4,360.0 | 7 / 8 |

The reduced rollup allocated about 309 times as many bytes on M24
as on M25, and the chain about 76 times as many. Hidden alternatives
allocated nearly the same amount on both builds and triggered the
same number of collections. That query still spends substantial time
constructing and sorting aggregate keys.

## Verification

The [reviewed physical plans](../../test/reference/compiler-plans/plans.edn)
record the source and consumer keys and the lookup paths that justify
dropping fields. Separate [execution checks](../../test/jank/compiler_plans.jank)
require the exact fold when two arms choose different people. A second
case keeps duplicate removal even though each post determines a
recipient. The query omits the post ID and two posts have the same
recipient.
An ordered page projects the post and rank, hides a label obtained
through two local aliases, and orders by the post ID alone. Replacing
`:post/owner` with `:post/shared` in a scratch copy of this golden
correctly failed at `[:branch-page :source :dependencies ?label 1]`.

The [generated tests](../../test/jank/compiler_properties.jank)
compare complete answers with an independent model over maps and
sets. The [100-case disk sweep](results/2026-12-18/m25/properties.log)
covered seeds 5000–5099 and 32 query families. Four new families
cover a mixed output pair, a paginated projection, unequal scalar
lookup paths and one shared lookup whose cardinality changes across
schemas. Across the sweep, all five cases including both cardinalities
had to show the expected number of dependencies and completed consumer
in both modes on the initial, edited and compacted stores. All 30
combinations were observed along with the prior 48 branch checks.

The [focused test](../../test/jank/branch_dependencies.jank) and the
entire [registered suite](../../script/test-jank) passed. Six shards
used private caches and scratch directories. Their logs matched all
110 expected calls, covering 104 Jank test files, ahead-of-time signed
bounds, remote queries, 96 abrupt exits, damaged segments, repeated
restores and all 113 JOB queries including overlay checks. The saved
regression from seed 5008 passed a separate replay.

## Reproduce

From the repository root, follow the prerequisites and first fixture
loop in the [M20 setup](result-materialization.md#reproduce) to make
fresh stores and the original Datalevin archive. Build M24 with its
archived driver to match the recorded trace fields. The current
driver also works with M24 and additionally traces its distinct fold.

```sh
root="$PWD"
fixtures="$root/target/jank/relations-m20"
work="$root/target/jank/relations-m25"
bench="$root/benchmarks/relations"
reports="$bench/results/2026-12-18"
mkdir -p "$work/m24" "$work/m24-bin"
git archive 39e2a95e src benchmarks/relations/query_bench.jank | tar -xf - -C "$work/m24"
(cd "$work/m24/src" && shasum -a 256 -c "$reports/m24/m24-recheck-src.SHA256SUMS")
(cd src && shasum -a 256 -c "$reports/m25/m25-src.SHA256SUMS")
jank -O 3 --module-path "$work/m24/src:$work/m24/benchmarks/relations" \
  --target-dir "$work/m24-bin" --build-dir "$work/m24-bin/objects" \
  -I "$root/target/jank/dlmdb/libraries/liblmdb" -L "$root/target/jank" -l dlmdb -l z \
  --name query-bench compile query-bench
script/build-jank-benchmark relations "$root/src" "$work/m25-bin"

python3 -B "$bench/negation_oracle.py" "$fixtures/data-32768"
echo 'readings,equal_metrics,two_metrics,owner_overlap,group_overlap,removed_alternatives' > "$fixtures/overlap.csv"
for scale in 32768 100000 1000000; do
  data="$fixtures/data-$scale"
  python3 -B "$bench/composition_oracle.py" "$data"
  python3 -B "$bench/dependencies_oracle.py" "$data" >> "$fixtures/overlap.csv"
  cmp "$data/heldout-rollup.edn" "$data/reduced-rollup.edn"
done
cp "$bench/prepare.py" "$bench/negation_oracle.py" "$bench/composition_oracle.py" \
  "$bench/dependencies_oracle.py" "$bench/disjunction-workload.edn" \
  "$bench/composition-workload.edn" "$bench/dependencies-workload.edn" "$fixtures"
(cd "$fixtures" && shasum -a 256 -c "$reports/m24/corpus.SHA256SUMS" &&
  shasum -a 256 -c "$reports/m25/dependencies.SHA256SUMS")

run_dependency_comparison() {
  size=$1 label=$2 workload=$3
  shift 3
  python3 -B "$bench/run.py" --baseline "$work/m24-bin/query-bench" \
    --candidate "$work/m25-bin/query-bench" --baseline-label m24 --candidate-label m25 \
    --datalevin "$fixtures/datalevin" --scale "$size" --data "$fixtures/data-$size" \
    --workload "$workload" --output "$work/$label-$size" "$@"
}

measure_aggregates() {
  engine=$1 scale=$2
  shift 2
  run_dependency_comparison "$scale" "$engine" "$bench/dependencies-workload.edn" \
    --arms "$engine" --cases reduced-rollup heldout-chain-rollup hidden-alternatives "$@"
}
for engine in m24 datalevin m25; do
  measure_aggregates "$engine" 32768 --trials 2 --iterations 2 --all-prepared
  measure_aggregates "$engine" 100000 --trials 2 --iterations 2 --modes direct
  measure_aggregates "$engine" 1000000 --trials 1 --iterations 1 --modes direct
done
```

Run native controls, diagnostics and the first repeat in that order.

```sh
branches="$bench/composition-workload.edn"
controls="$bench/disjunction-workload.edn"
queries="$bench/dependencies-workload.edn"
run_dependency_comparison 32768 branches "$branches" --arms m24 m25 \
  --trials 2 --iterations 5 --all-prepared --cases reading-values owner-region heldout-rollup
for scale in 100000 1000000; do
  run_dependency_comparison "$scale" branches "$branches" --arms m24 m25 \
    --trials 2 --iterations 5 --modes direct --cases heldout-rollup
done
run_dependency_comparison 32768 controls "$controls" --arms m24 m25 \
  --trials 4 --iterations 10 --modes direct --cases unsupported-negation negation-control projection
run_dependency_comparison 32768 allocation "$queries" --arms m24 m25 --allocation \
  --trials 2 --iterations 5 --modes direct --cases reduced-rollup heldout-chain-rollup hidden-alternatives
run_dependency_comparison 32768 allocation-full "$branches" --arms m24 m25 --allocation \
  --trials 2 --iterations 5 --modes direct --cases heldout-rollup
run_dependency_comparison 32768 allocation-controls "$controls" --arms m24 m25 --allocation \
  --trials 2 --iterations 25 --modes direct --cases unsupported-negation negation-control projection
run_dependency_comparison 32768 repeat "$branches" --arms m24 m25 \
  --trials 4 --iterations 25 --modes direct --cases owner-region heldout-rollup
run_dependency_comparison 32768 repeat-reduced "$queries" --arms m25 \
  --trials 4 --iterations 25 --modes direct --cases reduced-rollup
```

Run the registered suite, extended differential sweep and final repeat.
The final repeat combines the unchanged forms in a single workload
and starts with M25.

```sh
script/build-jank-benchmark recovery "$root/src" "$work/recovery"
script/test-jank --recovery-binary "$work/recovery/recovery-driver"
mkdir -p "$work/generated"
script/jank -O 3 run test/jank/compiler_properties.jank -- \
  "$work/generated" all-disk 5000 100 "$work/generated/failure.edn"

python3 - "$work/combined.edn" "$branches" "$queries" <<'PY'
from pathlib import Path
import sys
forms = [Path(path).read_text().strip()[1:-1] for path in sys.argv[2:]]
Path(sys.argv[1]).write_text("[" + "\n".join(forms) + "]\n")
PY
run_dependency_comparison 32768 post-qa "$work/combined.edn" --arms m25 m24 \
  --trials 4 --iterations 25 --modes direct --cases owner-region reduced-rollup heldout-rollup
```
