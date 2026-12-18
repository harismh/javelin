# M24 disjunctions that emit new bindings

The held-out query emitted an owner and a metric, followed the owner
through two joins, applied negation and computed a sum and count.
At 32,768 readings it took **4.00 ms warm** on the first frozen M24
build, **5,850.03 ms** on M23 and **51.55 ms** on original Datalevin.
The [first M24 trial](results/2026-12-18/m24/heldout-first.log)
returned all three expected grouped tuples. Its verified replay observed
two logical stages feeding the fused aggregate without a fallback.

A separate query that omitted `:with` exposed a failure in the sorted
aggregate path after scoring. The corrected build passed that query
and [repeated the full M24 matrix](#corrected-build). Its warm held-out
time was **3.89 ms** at 32,768 readings and **73.98 ms** at one million.

## Workload

The [queries](composition-workload.edn) use the same typed columns and
canonical facts as the [M23 filter study](disjunction.md). Every reading
has a rank, owner and tag. Every thirteenth reading lacks units. Owners
have a region and a reference to a group.

- **Reading values** takes readings ranked at most 31 and emits their
  distinct rank and units values as `?value`. A missing units field leaves
  the rank. Equal values give one result. Different values give two.
- **Owner region** takes readings ranked at least 59. The first arm
  returns the owner of a `tag-5` reading. The second binds the owner and
  excludes western owners with a correlated `not`. The next join reads
  the emitted owner's region. The answer contains reading, owner and region.
- **Held-out rollup** takes ranks from 7 through 38 inclusive. One arm
  emits the owner and units. The other emits owner and rank on readings
  tagged `tag-5`. Two joins follow the emitted owner to the group label.
  The query excludes eastern owners, then reports the metric sum and
  reading count for each label in label order.

The rollup counts both contributions when a reading supplies two
different metrics. Equal metrics from the same reading count once.
The query retains the owner, group and rank through `:with`. Together
with the group key and aggregate inputs, these variables let the
compiler prove that each incoming tuple contributes once.

The [oracle](composition_oracle.py) derives values from the fixture
formulas, combines alternatives with a Python set per reading and sums
the surviving contributions by label. It uses no query engine. The
[overlap counts](results/2026-12-18/m24/overlap.csv) include only readings
that pass the filters. At one million readings, the values query has
4,702 equal pairs and 282,076 different pairs. The rollup combines
227,165 contributions, including 11,134 readings with two distinct metrics
and 186 with identical metrics from both arms.

The workload, oracle and answers were [frozen](results/2026-12-18/m24/composition.SHA256SUMS)
at 14:29:25 JST on December 18, 2026. The rollup was withheld from the
compiler implementer. The M23 and Datalevin pilots checked all three
forms. The M24 pilot used only the first two. The compiler source and
executable were frozen before the first M24 rollup invocation in the
scored 32,768-reading direct trial.

## Measurement

The host was a Mac16,8 with Apple M4 Pro, 24 GiB RAM and macOS 27.0.1
(26A434). Both Javelin executables used jank 0.1-alpha at `-O 3`.
The archived M23 binary matches its [published digest](results/2026-12-18/m23/builds.csv).
Its source tree matched `git archive e9693667`. M24 used a frozen source
copy and a private object directory. The build reused unchanged objects
and recompiled the benchmark driver and changed modules. Original
Datalevin at `fc56446e` ran on GraalVM Community Edition 25.0.2 with
query caching and background sampling disabled. Datalevin read its
ordinary disk indexes. Javelin read immutable typed columns. Both
stores were built from the same facts.

Each trial runs one query in a fresh process for one engine and mode.
The first call follows store opening and any explicit preparation.
Timing includes result construction and, for direct `d/q`, per-call
planning. It excludes startup, fixture and oracle loading, preparation
and answer verification. The OS filesystem cache stays in place. Process
footprint is sampled at call boundaries and every 10 ms during execution.
Short calls often have only boundary samples. The measurement includes
the runtime, open store, output and allocations retained from prior calls.

- At 32,768 readings, each query ran two trials per engine and mode
  with one first and two warm calls. Three unchanged direct controls ran
  two trials each with one first and five warm calls.
- At 100,000 readings, each query ran two direct trials with one first
  and one warm call. At both smaller scales trial one used M23, M24,
  then Datalevin. Trial two reversed that order per query and mode.
- At one million readings each engine ran one direct trial per query with
  one first and one warm call. The M23 processes ran in earlier isolated
  windows. M24 and Datalevin then ran in that order. These are single
  observations. The process limit was 600 seconds.

After timing, the driver verifies the full result of a separate Javelin
execution while tracing the actual source and consumer. It records
`d/explain` independently. The three million-reading M23 trials skip
the expensive replay and report `not-replayed`. Datalevin operator
routes are unclassified.

## Initial comparison

At 32,768 readings the three direct warm medians improved **310–1,464×**
over M23 general evaluation, above the 10× target. They were 8.9–12.9×
faster than Datalevin on this fixture. Median M24 preparation took
0.082–0.174 ms across the three queries. Prepared warm medians were
3.71–3.82 ms.

M24 took 9.33–12.05 ms warm at 100,000 readings. At one million it took
74.47–145.16 ms. The large reading-values result used 71 MiB more warm
memory than Datalevin and 5,587 MiB less than M23. M24 used less than
either engine on both of the other million-reading queries. The
[M23 collector warned](results/2026-12-18/m24/gc-warnings.log) about
repeated large allocations of approximately 94,244 KiB on reading values
and 188,484 KiB on owner region. The first M24 processes emitted no
such warnings.

Each triple gives **M23 / M24 / original Datalevin**. First and warm
latencies are medians of the corresponding calls. The last column
gives the median peak physical footprint of a warm call. At one million
readings each cell has one observation per engine.

| Readings | Query | Rows | First (ms) | Warm (ms) | Warm peak (MiB) |
| ---: | --- | ---: | ---: | ---: | ---: |
| 32,768 | Reading values | 19,421 | 1,873.55 / 4.37 / 102.53 | 1,692.88 / 3.70 / 32.77 | 139.2 / 84.9 / 791.5 |
| 32,768 | Reading values prepared | 19,421 | 1,811.20 / 4.07 / 98.60 | 1,701.40 / 3.82 / 38.73 | 138.5 / 85.2 / 783.1 |
| 32,768 | Owner region | 10,682 | 1,227.63 / 4.91 / 127.05 | 1,163.42 / 3.75 / 38.60 | 95.8 / 65.9 / 798.3 |
| 32,768 | Owner region prepared | 10,682 | 1,216.80 / 4.78 / 120.50 | 1,157.74 / 3.71 / 39.20 | 95.2 / 66.0 / 790.7 |
| 32,768 | Held-out rollup | 3 | 6,076.14 / 3.48 / 152.76 | 5,850.03 / 4.00 / 51.55 | 103.3 / 48.9 / 778.3 |
| 32,768 | Held-out rollup prepared | 3 | 6,058.70 / 3.28 / 147.85 | 5,850.48 / 3.81 / 50.43 | 103.2 / 48.5 / 800.5 |
| 32,768 | Negated or | 26,756 | 5.74 / 6.70 / 81.34 | 4.74 / 4.94 / 18.23 | 112.5 / 110.8 / 800.2 |
| 32,768 | Missing units | 2,296 | 1.71 / 1.79 / 113.11 | 1.50 / 1.59 / 28.84 | 40.1 / 40.0 / 794.8 |
| 32,768 | Positive projection | 20,678 | 3.67 / 3.70 / 39.89 | 3.29 / 3.33 / 5.26 | 99.4 / 98.2 / 791.1 |
| 100,000 | Reading values | 59,274 | 7,029.03 / 11.79 / 193.14 | 6,835.46 / 10.72 / 67.58 | 344.2 / 178.6 / 806.5 |
| 100,000 | Owner region | 32,599 | 4,572.17 / 10.78 / 231.90 | 4,537.75 / 12.05 / 97.16 | 214.9 / 112.3 / 796.6 |
| 100,000 | Held-out rollup | 3 | 22,209.39 / 8.55 / 275.00 | 21,334.76 / 9.33 / 112.88 | 209.8 / 48.5 / 800.9 |
| 1,000,000 | Reading values | 592,755 | 185,586.73 / 104.85 / 1,010.92 | 154,064.81 / 145.16 / 661.13 | 6,734.6 / 1,147.1 / 1,076.0 |
| 1,000,000 | Owner region | 326,007 | 162,441.74 / 100.87 / 1,248.78 | 73,162.72 / 95.47 / 969.54 | 3,162.5 / 876.2 / 1,156.4 |
| 1,000,000 | Held-out rollup | 3 | 295,743.18 / 76.80 / 1,539.24 | 256,205.89 / 74.47 / 1,044.62 | 1,603.0 / 48.5 / 1,182.0 |

[Raw measurements and operator traces](results/2026-12-18/m24/latency.csv)
· [Build and driver identities](results/2026-12-18/m24/builds.csv)
· [Corpus](results/2026-12-18/m24/corpus.SHA256SUMS)
· [Reused stores](results/2026-12-18/m21/stores.SHA256SUMS)
· [Early M23 order](results/2026-12-18/m24/schedule-baseline.log)
· [Matrix order](results/2026-12-18/m24/schedule-matrix.log)

The [M23](results/2026-12-18/m24/pilot-m23.csv),
[M24](results/2026-12-18/m24/pilot-candidate.csv) and
[Datalevin](results/2026-12-18/m24/pilot-datalevin.csv)
pilots are excluded from all comparisons.

## Corrected build

After scoring, we removed `:with ?owner ?group ?rank` from the rollup.
The expected result is unchanged here. Each reading has a single owner
and rank, and its owner belongs to a single group. The compiler's
uniqueness proof still needs the emitted owner. Without it the reducer
must deduplicate its projected input.

That execution [failed before returning a result](results/2026-12-18/m24/reduced-basis-first.log).
The first build sorted temporary map entries while allocating encoded
keys inside the comparator. The [fix](../../src/javelin/query/spill.jank)
retains the original entries and their encodings, sorts indices and
visits each key in that order. Only this file differs between the
[first](results/2026-12-18/m24/m24-src.SHA256SUMS) and
[corrected](results/2026-12-18/m24/m24-recheck-src.SHA256SUMS) source
manifests.

The corrected build returned all three expected rows on the reduced
form at 32,768 readings. It took **131.88 ms first and 143.86 ms warm**
in a [single diagnostic trial](results/2026-12-18/m24/reduced-basis.csv).
The [replay](results/2026-12-18/m24/reduced-basis.log) observed a row
extension feeding ordinary compiled aggregation. Retaining the full
basis allowed the fused reducer to process this same fixture in
3.89 ms warm. The diagnostic is separate from both matrices.

The [second M24 run](results/2026-12-18/m24/m24-recheck.csv) repeated
all 90 invocations with the same case, mode and trial counts. All
answers and all 27 replay routes matched the first run. The
[order](results/2026-12-18/m24/schedule-recheck.log) includes only
M24 processes. The previous M23 and Datalevin measurements remain
in the initial comparison. Neither matrix times the corrected sort
on the full-basis rollup. Differences between the runs, including
the slower negated-or control, therefore need care in interpretation.

Both million-reading projection processes on this build emitted the
[same large-block warnings](results/2026-12-18/m24/gc-warnings-recheck.log)
as M23. The grouped case emitted none on any build. This table reports
the corrected build alone. The last column compares each warm latency
with its initial M24 value.

| Readings | Query | First (ms) | Warm (ms) | Warm peak (MiB) | Warm change |
| ---: | --- | ---: | ---: | ---: | ---: |
| 32,768 | Reading values | 4.473 | 4.127 | 84.9 | +11.5% |
| 32,768 | Reading values prepared | 3.811 | 3.668 | 81.0 | -4.1% |
| 32,768 | Owner region | 6.094 | 4.043 | 65.5 | +7.8% |
| 32,768 | Owner region prepared | 4.807 | 3.538 | 66.4 | -4.5% |
| 32,768 | Held-out rollup | 3.491 | 3.887 | 48.5 | -2.7% |
| 32,768 | Held-out rollup prepared | 3.255 | 3.773 | 48.5 | -1.1% |
| 32,768 | Negated or | 10.187 | 6.926 | 110.7 | +40.3% |
| 32,768 | Missing units | 1.728 | 1.585 | 40.1 | -0.2% |
| 32,768 | Positive projection | 3.650 | 3.357 | 91.4 | +0.7% |
| 100,000 | Reading values | 12.928 | 14.904 | 181.0 | +39.0% |
| 100,000 | Owner region | 13.323 | 14.437 | 112.6 | +19.8% |
| 100,000 | Held-out rollup | 8.496 | 9.771 | 49.2 | +4.7% |
| 1,000,000 | Reading values | 116.594 | 161.543 | 1,137.6 | +11.3% |
| 1,000,000 | Owner region | 147.177 | 122.316 | 882.2 | +28.1% |
| 1,000,000 | Held-out rollup | 78.156 | 73.983 | 48.5 | -0.7% |

## Controls

Three unchanged [control queries](disjunction-workload.edn) retained
their routes in both builds. The nested negation used the logical
filter, missing units used the flat anti-join, and the positive
projection retained bulk set construction. In the initial comparison,
their M24 warm medians were 4.0%, 6.1% and 1.3% higher than M23's.

After the corrected build passed the full suite, a
[native diagnostic](results/2026-12-18/m24/controls-diagnostic.csv)
repeated both [engine orders](results/2026-12-18/m24/schedule-controls.log)
at 32,768 readings. It used 25 warm calls and read the allocation
counters outside the timer. All 312 calls matched the oracle.

Each row shows a single trial's warm median and range in milliseconds.
Five-call rows compare the first M24 build with M23. The longer trials
compare the corrected build with M23. Change is relative to M23 within
the same trial. The last column counts garbage collections across the
warm calls for M23 / M24 where recorded.

| Query | Warm calls | First engine | M23 (ms) | M24 (ms) | Change | Collections |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| Negated or | 5 | M23 | 4.805 (4.377–7.900) | 4.936 (4.745–5.078) | +2.7% | — |
| Negated or | 5 | M24 | 4.642 (4.528–7.977) | 4.934 (4.525–5.086) | +6.3% | — |
| Missing units | 5 | M23 | 1.491 (1.429–1.495) | 1.589 (1.581–1.707) | +6.6% | — |
| Missing units | 5 | M24 | 1.549 (1.496–1.687) | 1.568 (1.547–1.686) | +1.2% | — |
| Positive projection | 5 | M23 | 3.316 (3.145–3.524) | 3.277 (3.159–5.946) | -1.2% | — |
| Positive projection | 5 | M24 | 3.264 (3.018–3.663) | 3.388 (3.163–3.651) | +3.8% | — |
| Negated or | 25 | M23 | 4.710 (4.270–8.402) | 4.783 (4.325–8.648) | +1.5% | 3 / 5 |
| Negated or | 25 | M24 | 4.670 (4.233–8.540) | 4.807 (4.297–8.454) | +2.9% | 3 / 2 |
| Missing units | 25 | M23 | 1.507 (1.415–3.249) | 1.547 (1.493–3.308) | +2.7% | 1 / 1 |
| Missing units | 25 | M24 | 1.517 (1.421–3.437) | 1.570 (1.477–3.247) | +3.5% | 2 / 1 |
| Positive projection | 25 | M23 | 3.184 (2.935–6.636) | 3.168 (2.956–6.858) | -0.5% | 4 / 3 |
| Positive projection | 25 | M24 | 3.231 (2.885–6.693) | 3.418 (3.019–6.682) | +5.8% | 4 / 3 |

The longer trials put negated or within 3% of M23 in both orders.
Their M24 medians of 4.78 and 4.81 ms were below the 6.93 ms seen
in the separate M24 repeat. Missing units took 2.7–3.5% longer on
M24. Positive projection ranged from 0.5% faster to 5.8% slower.
With only two fresh processes per engine, these measurements leave
small regressions possible.

## Verification

All **270 calls in the initial comparison** returned the complete
independent answers.
The driver checks the projected sets for size and every expected tuple.
The grouped answer is checked as an ordered sequence of full tuples.
All 18 smaller M23 composition replays used the general evaluator.
All 14 M24 projection replays on the new workload completed the row
extension, bulk set construction and fused projection. Seven M24
rollup replays completed the row extension and fused aggregate.
The corrected build repeated all 21 of these routes.

The [normalized plans](../../test/reference/compiler-plans/plans.edn)
and [operator checks](../../test/jank/compiler_plans.jank) exercise
a reference shared by both arms, distinct outputs, the order of a pair
of emitted variables, branch-local negation and prepared queries over
different revisions. One owner and recipient pair refers to the same
person and the other refers to two people. The sum and count are
`[19 3]` with the person retained and `[11 2]` without it. A forced
decline after a complete pass retries both projection and aggregation
through the ordinary compiled consumers. A separate [budget check](../../test/jank/composable_branches.jank)
forces a retry after a full batch of 4,096 rows.

The [differential tests](../../test/jank/compiler_properties.jank)
generate single and multivalued data, alternate attribute names, shuffled
clauses, renamed variables and transactional edits. The oracle models
the results with maps and sets. The [100-case sweep](results/2026-12-18/m24/properties.log)
covers seeds 5000–5099 across 28 query families. Eight extension cases
must each reach the expected producer and consumer in both modes on the
initial, edited and compacted stores, for 48 required combinations.
Each seed reached at least one complete row extension and consumer.
Swapping the expected output variables produced a field-level error
at `[:branch-pair :source :branch-outputs 0]`. The saved regression
from seed 5008 also passed.

The corrected build passed the full [registered suite](../../script/test-jank)
in six isolated shards. Their logs matched all 109 expected calls,
covering 103 Jank test files, compiled signed bounds, remote queries,
96 abrupt exits, damaged segments, repeated restores and all 113 JOB
queries including the overlay checks.

## Reproduce

Use the first loop in [M20 fixture setup](result-materialization.md#reproduce)
and its prerequisites to generate the three stores and build the original
Datalevin checkout in a fresh directory. Run these commands from the
repository root at the M24 revision. Build M23 with its own archived
driver to match the scored diagnostic fields. The initial M24 build used
the same spill module as M23. Reinstall that file in a scratch copy
to reproduce the first comparison. The corrected build uses the entire
M24 source tree.

```sh
root="$PWD"
fixtures="$root/target/jank/relations-m20"
work="$root/target/jank/relations-m24"
bench="$root/benchmarks/relations"
reports="$bench/results/2026-12-18"
mkdir -p "$work/m23" "$work/m23-bin"
git archive e9693667 src benchmarks/relations/query_bench.jank | tar -xf - -C "$work/m23"
(cd "$work/m23/src" && shasum -a 256 -c "$reports/m23/m23-src.SHA256SUMS")
cp -R src "$work/m24-initial-src"
cp "$work/m23/src/javelin/query/spill.jank" "$work/m24-initial-src/javelin/query/spill.jank"
(cd "$work/m24-initial-src" && shasum -a 256 -c "$reports/m24/m24-src.SHA256SUMS")
(cd src && shasum -a 256 -c "$reports/m24/m24-recheck-src.SHA256SUMS")
jank -O 3 --module-path "$work/m23/src:$work/m23/benchmarks/relations" \
  --target-dir "$work/m23-bin" --build-dir "$work/m23-bin/objects" \
  -I "$root/target/jank/dlmdb/libraries/liblmdb" -L "$root/target/jank" -l dlmdb -l z \
  --name query-bench compile query-bench
script/build-jank-benchmark relations "$work/m24-initial-src" "$work/m24-initial"
script/build-jank-benchmark relations "$root/src" "$work/m24-bin"

python3 -B "$bench/negation_oracle.py" "$fixtures/data-32768"
for scale in 32768 100000 1000000; do
  python3 -B "$bench/composition_oracle.py" "$fixtures/data-$scale"
done
cp "$bench/prepare.py" "$bench/negation_oracle.py" "$bench/composition_oracle.py" \
  "$bench/disjunction-workload.edn" "$bench/composition-workload.edn" "$fixtures"
(cd "$fixtures" && shasum -a 256 -c "$reports/m24/corpus.SHA256SUMS")

run_composition_comparison() {
  size=$1 label=$2 corpus=$3
  shift 3
  python3 -B "$bench/run.py" \
    --baseline "$work/m23-bin/query-bench" --candidate "$candidate" \
    --baseline-label m23 --candidate-label m24 --datalevin "$fixtures/datalevin" \
    --scale "$size" --data "$fixtures/data-$size" --workload "$bench/$corpus-workload.edn" \
    --output "$work/$label-$size" "$@"
}

candidate="$work/m24-initial/query-bench"
for name in heldout-rollup reading-values owner-region; do
  run_composition_comparison 1000000 "baseline-$name" composition --trials 1 --iterations 1 \
    --arms m23 --modes direct --cases "$name" --skip-route-replay
done

run_composition_matrix() {
  run_label=$1
  shift
  run_composition_comparison 32768 "$run_label" composition --trials 2 --iterations 2 \
    --all-prepared --cases reading-values owner-region heldout-rollup "$@"
  run_composition_comparison 32768 "$run_label-controls" disjunction --trials 2 --iterations 5 \
    --modes direct --cases unsupported-negation negation-control projection "$@"
  run_composition_comparison 100000 "$run_label" composition --trials 2 --iterations 1 \
    --modes direct --cases reading-values owner-region heldout-rollup "$@"
}
run_composition_matrix initial
run_composition_comparison 1000000 initial composition --trials 1 --iterations 1 \
  --arms m24 datalevin --modes direct --cases reading-values owner-region heldout-rollup
```

Run the separate reduced-basis diagnostic against the same grouped
answer. The initial build failed before emitting a measurement. A
successful native run prints elapsed nanoseconds for each call,
the observed route, the plan and a final `done` marker.

```sh
mkdir -p "$work/spill"
sed 's/:with ?owner ?group ?rank //' "$bench/composition-workload.edn" > "$work/reduced.edn"
"$candidate" "$fixtures/data-32768" "$work/reduced.edn" heldout-rollup direct 1 "$work/spill"

candidate="$work/m24-bin/query-bench"
run_composition_matrix recheck --arms m24
run_composition_comparison 1000000 recheck composition --trials 1 --iterations 1 \
  --arms m24 --modes direct --cases reading-values owner-region heldout-rollup
"$candidate" "$fixtures/data-32768" "$work/reduced.edn" heldout-rollup direct 1 "$work/spill"
```

Run regression and differential checks separately from timed comparisons.

```sh
script/build-jank-benchmark recovery "$root/src" "$work/recovery"
script/test-jank --recovery-binary "$work/recovery/recovery-driver"
mkdir -p "$work/generated"
script/jank -O 3 run test/jank/compiler_properties.jank -- \
  "$work/generated" all-disk 5000 100 "$work/generated/failure.edn"
```

After the suite, run the additional control diagnostic in isolation. It
uses the separate allocation counter mode and repeats the two engine
orders with longer warm sequences.

```sh
run_composition_comparison 32768 controls-diagnostic disjunction \
  --trials 2 --iterations 25 --modes direct --allocation --arms m23 m24 \
  --cases unsupported-negation negation-control projection
```
