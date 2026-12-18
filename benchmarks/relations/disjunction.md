# M23 disjunctions over typed columns

At 32,768 readings, M23 evaluated the [M22 nested negation](negation.md)
in **4.54 ms warm**, below the 10 ms target. It returned all **26,756**
expected rows. M22 took 1,496.86 ms and original Datalevin took 21.54 ms.
The four direct M23 warm calls ranged from 4.43 to 4.82 ms.

## Workload

The [query forms](disjunction-workload.edn) use the same
[deterministic readings](prepare.py) and rank threshold as the M22
negation study. Each qualifying reading contributes its ID and rank.
The oracle derives tuples from the fixture formulas independently of
all three engines. After each invocation, the driver checks every tuple
and the number of distinct results.

| Query | Condition after filtering to ranks of at least 9 |
| --- | --- |
| Negated or | Exclude readings tagged `tag-5` or `tag-7`. The original case ID is `unsupported-negation`. |
| Overlapping or | Accept a `tag-5` reading or one with units. |
| Reference or-join | Accept a `tag-5` reading or one whose owner is in the west. Only the reading ID crosses the branch boundary. |

The two positive disjunctions check that a reading matching both arms
contributes once. At one million readings the [oracle](disjunction_oracle.py)
counted 44,338 such readings for the overlapping case and 12,007 for
the reference case. The [overlap counts](results/2026-12-18/m23/overlap.csv)
cover all scales. The negated query uses the [M22 oracle](negation_oracle.py).
Two unchanged controls check for missing units through a flat `not`
and select ranks from 17 through 81 without a logical filter.

## Protocol

The host was a Mac16,8 with Apple M4 Pro, 24 GiB RAM and macOS 27.0.1
(26A434). Both Javelin builds used jank 0.1-alpha at `-O 3`. The archived
M22 executable matches its [published digest](results/2026-12-18/m22/builds.csv).
Its sources matched `git archive 92038942` byte for byte. M23 used a frozen
source copy and a private object directory. The build reused unchanged
objects and recompiled all changed modules and the benchmark driver.
The new driver distinguishes logical probes from flat anti-joins after
timing. Original Datalevin at `fc56446e` ran on GraalVM Community Edition
25.0.2 with query caching and background sampling disabled. Datalevin
used its disk indexes and Javelin used immutable typed columns. Both
stores were loaded from the same canonical facts.

Each engine, query, mode and trial runs in a fresh process. First means
the first invocation after opening the store and, where requested,
preparing the query. The timer covers invocation and result construction,
including per-call planning in direct `d/q`. Executable builds, startup,
loading the oracle, opening the store, preparation and verification are
excluded. The filesystem cache stays in place.
Process footprint is sampled at invocation boundaries and every 10 ms
during execution. Short calls often have only boundary samples.
Footprint includes the runtime, open store, outputs and retained memory
from earlier work in the same process.

- At 32,768 readings, direct and prepared queries each ran two trials
  with one first and two warm calls. Each direct control ran two trials
  with one first and five warm calls.
- At 100,000 readings, direct queries each ran two trials with one first
  and one warm call. At both smaller scales the first trial ran M22, M23,
  then Datalevin for each query and mode. The second reversed that order.
- At one million readings each engine ran one direct trial per query with
  one first and one warm call. The three costly M22 processes ran in an
  earlier isolated window. M23 and Datalevin ran later in that order.
  These are single observations. On the reference case M22 took 94.23
  seconds first and 20.21 seconds warm. M22's collector warned about
  repeated large allocations on the two high-output million-reading cases.

The Javelin driver checks a separate execution after timing and records
`d/explain` independently. Only the three million-reading M22 processes
skip the extra execution. The CSV marks them `not-replayed`. The first
two of those processes ran before the logical metadata columns were
added. Their absent fields are recorded as zero probes and method `none`,
consistent with the archived M22 driver. Datalevin operator routes are
unclassified. The process limit is 600 seconds.

## Results

The direct M23 warm medians at 32,768 readings were **2.99–4.74 ms**.
The negated query improved 330× relative to M22. The flat missing-units
control ran in 1.53 ms versus 1.56 ms on M22. The positive projection
took 3.36 ms versus 3.35 ms on M22. Both kept their existing routes.

At 100,000 readings M23 took 8.78–13.74 ms warm. At one million it took
**102.80–130.32 ms**. M22 took 20.21–68.53 seconds and Datalevin took
456.37–1,152.32 ms on those million-reading warm calls. The M23 reference
case was slower warm than first on its single trial. M23 used less
memory than M22 in every disjunction case. At one million readings its
warm footprint exceeded Datalevin's by 597 MiB on the negated query
and 430 MiB on the overlapping query. It used 817 MiB less than
Datalevin on the lower-output reference query.

At 32,768 readings, median M23 preparation took 0.076–0.089 ms. The
prepared overlap case took 4.39 and 4.44 ms on its first warm calls and
7.86 and 7.55 ms on its second warm calls. A separate [allocation and
collection diagnostic](results/2026-12-18/m23/overlap-allocation.csv)
ran two fresh processes per mode with 25 warm calls each. All 17 warm
calls with a garbage collection took 7.52–8.38 ms, including both
second warm prepared calls. The 83 other calls took 4.11–5.05 ms.
Across these longer runs warm medians were 4.67 ms direct and 4.52 ms
prepared. The scored invocations had no GC counters. The diagnostic
shows an association in separate runs.

Each triple gives **M22 / M23 / original Datalevin**. The table reports
median first and warm latency. For memory it reports the median of the
sampled peaks for individual warm calls. At one million readings each
cell is a single value per engine.

| Readings | Query | Rows | First (ms) | Warm (ms) | Warm peak (MiB) |
| ---: | --- | ---: | ---: | ---: | ---: |
| 32,768 | Negated or | 26,756 | 1,652.66 / 6.25 / 82.96 | 1,496.86 / 4.54 / 21.54 | 147.9 / 107.4 / 787.9 |
| 32,768 | Negated or prepared | 26,756 | 1,637.59 / 6.54 / 78.18 | 1,636.32 / 4.60 / 19.09 | 164.7 / 107.9 / 787.6 |
| 32,768 | Overlapping or | 27,729 | 1,224.04 / 4.93 / 112.12 | 1,024.99 / 4.74 / 33.83 | 159.2 / 110.8 / 794.2 |
| 32,768 | Overlapping or prepared | 27,729 | 1,232.48 / 4.83 / 111.29 | 1,028.19 / 5.99 / 30.28 | 162.2 / 109.6 / 782.2 |
| 32,768 | Reference or-join | 8,658 | 369.52 / 3.26 / 109.62 | 176.93 / 2.99 / 31.43 | 117.6 / 54.0 / 795.9 |
| 32,768 | Reference or-join prepared | 8,658 | 377.78 / 3.08 / 105.94 | 177.43 / 2.98 / 32.81 | 117.6 / 55.4 / 797.2 |
| 32,768 | Missing units | 2,296 | 2.66 / 1.68 / 114.98 | 1.56 / 1.53 / 30.20 | 39.7 / 39.9 / 783.3 |
| 32,768 | Positive projection | 20,678 | 3.71 / 3.58 / 41.48 | 3.35 / 3.36 / 5.40 | 97.1 / 98.2 / 775.4 |
| 100,000 | Negated or | 81,656 | 6,664.87 / 15.27 / 142.21 | 5,731.46 / 13.30 / 54.12 | 380.7 / 258.8 / 791.5 |
| 100,000 | Overlapping or | 84,614 | 4,686.38 / 17.57 / 221.35 | 3,977.35 / 13.74 / 104.46 | 411.0 / 256.8 / 813.4 |
| 100,000 | Reference or-join | 26,420 | 1,379.81 / 8.97 / 206.44 | 673.37 / 8.78 / 92.77 | 207.5 / 102.6 / 799.6 |
| 1,000,000 | Negated or | 816,555 | 68,722.79 / 132.44 / 693.11 | 68,531.87 / 130.32 / 456.37 | 3,484.5 / 1,705.4 / 1,108.8 |
| 1,000,000 | Overlapping or | 846,115 | 79,448.57 / 134.22 / 1,417.42 | 47,099.21 / 128.78 / 1,152.32 | 3,747.4 / 1,739.6 / 1,309.5 |
| 1,000,000 | Reference or-join | 264,181 | 94,231.20 / 83.38 / 1,345.55 | 20,208.02 / 102.80 / 1,001.86 | 2,535.7 / 558.1 / 1,375.1 |

[Raw latency, footprint and routes](results/2026-12-18/m23/latency.csv)
· [Build and driver identities](results/2026-12-18/m23/builds.csv)
· [Frozen corpus](results/2026-12-18/m23/corpus.SHA256SUMS)
· [Reused stores](results/2026-12-18/m21/stores.SHA256SUMS)
· [Early M22 order](results/2026-12-18/m23/schedule-baseline.log)
· [Matrix order](results/2026-12-18/m23/schedule-matrix.log)

The [M23](results/2026-12-18/m23/pilot-candidate.csv) and
[Datalevin](results/2026-12-18/m23/pilot-datalevin-native.csv) pilots
checked the new workload separately and are excluded from the table.

## Verification

All **234 timed invocations** matched the complete independent answers.
In 21 M23 disjunction processes, a separate verified replay observed a
logical probe tree feeding fused projection and bulk set construction.
Each plan reported two leaves under `:logical-probes` and the value
`:pinned-probe` under `:logical-method`. Flat negation retained the
M22 `:anti-joins` and `:anti-join-method` fields. All 18 smaller-scale
M22 disjunction replays ran the general evaluator.

The [plan tests](../../test/jank/compiler_plans.jank) check runtime
execution alongside [normalized plans](../../test/reference/compiler-plans/plans.edn).
They cover overlap in a `:with` projection and an aggregate, branch-local
binding rollback, scalar input rebinding, late projection fallback,
and a prepared query following its connection or reading an older
snapshot. Disjunctions that expose new variables or require local
bindings across a logical boundary must take the general route.
The [generated tests](../../test/jank/compiler_properties.jank) derive
expected results from maps and sets over varied schemas and edits.
All [100 extended cases](results/2026-12-18/m23/properties.log) from
seeds 5000–5099 passed across 22 query families. Seven logical projection
families exercised fused execution in both modes on the initial, edited
and compacted disk stores. An intentionally wrong probe method produced
a field-level difference at `[:logical-aggregate :source :logical-method]`.
A separate replay of the saved M19 regression from seed 5008 also passed.

All four shards of the [registered suite](../../script/test-jank)
passed, covering 102 jank test files, the compiled signed-bounds check,
remote queries, 96 abrupt exits, damaged segments, repeated restores
and all 113 JOB queries including overlay checks. After tightening the
generated assertions to require all 42 combinations of logical projection
family, disk state and execution mode, the six default cases and the
extended 100-case sweep passed again.

## Reproduce

Use the [M20 fixture setup](result-materialization.md#reproduce)
to generate the three datasets and original Datalevin checkout in a
fresh directory. Start from the M23 source revision and use the
following commands from the repository root. Both rebuilt native
executables use the current diagnostic driver. The scored M22 binary
used the archived driver, which lacks the two additional logical plan
fields.

```sh
root="$PWD"
fixtures="$root/target/jank/relations-m20"
work="$root/target/jank/relations-m23"
mkdir -p "$work/m22"
git archive 92038942 src | tar -xf - -C "$work/m22"
script/build-jank-benchmark relations "$work/m22/src" "$work/m22-bin"
script/build-jank-benchmark relations "$root/src" "$work/m23-bin"

for scale in 32768 100000 1000000; do
  python3 -B benchmarks/relations/negation_oracle.py "$fixtures/data-$scale"
  python3 -B benchmarks/relations/disjunction_oracle.py "$fixtures/data-$scale"
done
cp benchmarks/relations/negation_oracle.py benchmarks/relations/disjunction_oracle.py \
  benchmarks/relations/disjunction-workload.edn "$fixtures"
(cd "$fixtures" &&
  shasum -a 256 -c "$root/benchmarks/relations/results/2026-12-18/m23/corpus.SHA256SUMS")
(cd src &&
  shasum -a 256 -c "$root/benchmarks/relations/results/2026-12-18/m23/m23-src.SHA256SUMS")

run_disjunction_comparison() {
  run_scale=$1 run_label=$2
  shift 2
  python3 -B benchmarks/relations/run.py \
    --baseline "$work/m22-bin/query-bench" --candidate "$work/m23-bin/query-bench" \
    --baseline-label m22 --candidate-label m23 --datalevin "$fixtures/datalevin" \
    --scale "$run_scale" --data "$fixtures/data-$run_scale" \
    --workload "$root/benchmarks/relations/disjunction-workload.edn" \
    --output "$work/$run_label-$run_scale" "$@"
}
for branch_case in unsupported-negation overlap-or reference-or-join; do
  run_disjunction_comparison 1000000 "baseline-$branch_case" --trials 1 --iterations 1 \
    --arms m22 --modes direct --cases "$branch_case" --skip-route-replay
done
run_disjunction_comparison 32768 branches --trials 2 --iterations 2 --all-prepared \
  --cases unsupported-negation overlap-or reference-or-join
run_disjunction_comparison 32768 controls --trials 2 --iterations 5 --modes direct \
  --cases negation-control projection
run_disjunction_comparison 100000 branches --trials 2 --iterations 1 --modes direct \
  --cases unsupported-negation overlap-or reference-or-join
run_disjunction_comparison 1000000 branches --trials 1 --iterations 1 --arms m23 datalevin \
  --modes direct --cases unsupported-negation overlap-or reference-or-join
run_disjunction_comparison 32768 diagnostic --trials 2 --iterations 25 \
  --arms m23 --cases overlap-or --all-prepared --allocation
```

Run the regression suite and the extended disk sweep separately from
the timed comparisons.

```sh
script/build-jank-benchmark recovery "$root/src" "$work/recovery"
script/test-jank --recovery-binary "$work/recovery/recovery-driver"
mkdir -p "$work/generated"
script/jank -O 3 run test/jank/compiler_properties.jank -- \
  "$work/generated" all-disk 5000 100 "$work/generated/failure.edn"
```
