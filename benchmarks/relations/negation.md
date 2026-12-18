# M22 typed negation

This study compares Javelin M21 at `57231f49`, M22, and original
Datalevin at `fc56446e`. It reuses the deterministic readings from
the [M21 projection study](bulk-projection.md). The engines use the
same facts and queries. Javelin reads imported typed columns except
for the indexed control, and Datalevin uses its ordinary disk indexes
with query caching and background sampling disabled. The host was a
Mac16,8 with Apple M4 Pro, 24 GiB RAM and macOS 27.0.1 (26A434). Both
Javelin builds used jank 0.1-alpha with `-O 3`. Datalevin used
GraalVM Community Edition 25.0.2.

The [workload](negation-workload.edn) covers a missing attribute, exclusion
by literal or scalar input, and a correlated reference probe using
`not-join`. An unsupported nested negation checks fallback separately.
The positive controls track an indexed point and a typed projection
without negation. The [oracle](negation_oracle.py) derives expected
tuples from the fixture generation formulas. Every timed answer must
match the entire oracle, including row counts and arity. The driver
checks the Javelin operator on an additional invocation outside timing.

Each engine, query, preparation mode, and trial runs in a fresh
process. A first observation is the first invocation after opening the
store or preparing the query. It excludes JVM startup, store open,
preparation and verification. The filesystem cache is left in place.
Process footprint is sampled every 10 ms and at invocation boundaries.
It includes the open store, runtime, output and memory retained from
setup. The largest M21 negation cases omit the extra route replay and
identify that omission in the results. Both timed answers are checked
exactly, and the plan is still recorded.

The 32,768-reading comparison runs two trials of one first and two warm
invocations per arm. It covers all four eligible queries in direct and
prepared modes, and all three controls in direct mode. At 100,000
readings, each eligible direct query has two trials of one first and one
warm invocation per arm. Trial 1 runs M21, M22, then Datalevin within
each case and mode. Trial 2 reverses that order. At one million readings
each direct eligible query has one first and one warm invocation per
engine. The four expensive M21 processes run in an earlier isolated
window, followed by M22 and Datalevin in a later window. The runner caps
a process at 600 seconds. Exploratory 95-second attempts are separate
from these measurements.

## Results

At 32,768 readings, the warm median for the missing-attribute query fell
from **629.17 to 1.75 ms** (359×), below the 10 ms target. Original
Datalevin took 53.10 ms. M22 returned the exact 2,296 tuples through fused
anti-join and ordinary owned-set construction. The other eligible direct
queries took 4.24–4.70 ms warm and used bulk set construction for their
22,427–28,330 result rows. All four M22 prepared warm medians were below
5 ms. M22 median preparation times ranged from 0.08 to 0.51 ms, measured
separately.

The 32,768-reading controls kept their previous paths. The unsupported
nested form still took about 1.66 seconds warm on both Javelin builds,
versus 20.47 ms on Datalevin. Positive projection medians were 3.52 and
3.42 ms. The indexed point control was about 0.003 ms on both Javelin
builds, with boundary-only memory samples at that duration.

At 100,000 readings, M22 took 4.64–13.04 ms warm across the direct queries.
At one million readings, M22 took **42.80–127.94 ms** warm. The corresponding
single M21 observations took 40.97–59.54 seconds and Datalevin took
568.78–1,327.57 ms. Treat the million-reading comparison as one
observation per arm. Its large M21 runs were isolated earlier in the
session. The 32,768-reading direct M22 missing-attribute calls ranged
from 1.69 to 1.76 ms warm.

M22's warm process footprint was lower than M21's on every eligible
case. At one million readings the three high-output cases used
1,622.5–1,759.4 MiB on M22 and 1,093.4–1,569.1 MiB on Datalevin. The
inputs were identical and each engine constructed its native set.
The missing-attribute case returned fewer rows and used 196.8 MiB
on M22 versus 829.7 MiB on Datalevin.

Each three-value cell gives M21 / M22 / original Datalevin. The smaller
scales report medians. All 270 timed invocations matched the full
oracle. All 28 post-timing M22 anti-join route checks ran a checked
pinned probe through fused projection. Four of those processes used
ordinary owned-set construction and 24 used bulk set construction.
A separate million-reading prepared correlated check returned all
684,466 expected rows, ran the same probe and bulk result path, and
left no spill files. It is excluded from the table.

| Readings | Query | Rows | First (ms) | Warm (ms) | Warm peak (MiB) |
| ---: | --- | ---: | ---: | ---: | ---: |
| 32,768 | Missing attribute | 2,296 | 621.20 / 3.76 / 146.04 | 629.17 / 1.75 / 53.10 | 52.1 / 39.6 / 739.1 |
| 32,768 | Missing attribute prepared | 2,296 | 626.43 / 1.92 / 121.83 | 637.88 / 1.65 / 48.49 | 50.8 / 39.9 / 753.4 |
| 32,768 | Excluded literal | 28,330 | 1,331.61 / 5.31 / 92.41 | 1,116.45 / 4.70 / 25.16 | 157.4 / 109.8 / 765.2 |
| 32,768 | Excluded literal prepared | 28,330 | 1,342.88 / 5.98 / 88.95 | 1,247.57 / 4.72 / 22.21 | 157.1 / 111.3 / 749.8 |
| 32,768 | Excluded input | 28,330 | 1,438.64 / 6.65 / 90.55 | 1,316.12 / 4.57 / 23.83 | 158.0 / 107.9 / 744.2 |
| 32,768 | Excluded input prepared | 28,330 | 1,452.21 / 6.00 / 90.33 | 1,290.45 / 4.83 / 20.91 | 157.9 / 109.3 / 758.7 |
| 32,768 | Correlated reference | 22,427 | 1,553.21 / 5.23 / 147.20 | 1,473.07 / 4.24 / 43.26 | 131.6 / 99.6 / 749.7 |
| 32,768 | Correlated reference prepared | 22,427 | 1,712.42 / 4.64 / 144.57 | 1,509.14 / 4.14 / 45.83 | 128.4 / 91.4 / 759.6 |
| 32,768 | Unsupported nested | 26,756 | 1,822.31 / 1,829.13 / 88.25 | 1,664.38 / 1,664.95 / 20.47 | 147.4 / 149.8 / 768.1 |
| 32,768 | Positive projection | 20,678 | 5.06 / 3.97 / 42.89 | 3.52 / 3.42 / 6.94 | 96.6 / 92.0 / 762.3 |
| 32,768 | Indexed point | 1 | 0.179 / 0.069 / 21.001 | 0.003 / 0.003 / 0.912 | 409.4 / 418.2 / 781.7 |
| 100,000 | Missing attribute | 7,018 | 2,331.50 / 4.68 / 310.81 | 2,412.84 / 4.64 / 124.37 | 66.5 / 51.0 / 763.2 |
| 100,000 | Excluded literal | 86,458 | 5,124.16 / 14.14 / 155.02 | 4,465.92 / 12.81 / 51.03 | 396.4 / 261.8 / 782.2 |
| 100,000 | Excluded input | 86,460 | 5,596.55 / 14.25 / 158.65 | 4,911.20 / 13.04 / 47.01 | 399.1 / 261.8 / 786.9 |
| 100,000 | Correlated reference | 68,446 | 6,177.30 / 13.71 / 266.09 | 6,254.67 / 12.34 / 121.42 | 339.4 / 196.1 / 785.3 |
| 1,000,000 | Missing attribute | 70,201 | 46,532.80 / 51.86 / 2,687.32 | 40,969.47 / 42.80 / 1,327.57 | 320.9 / 196.8 / 829.7 |
| 1,000,000 | Excluded literal | 864,588 | 55,124.22 / 149.72 / 753.53 | 58,813.23 / 127.45 / 568.78 | 4,027.9 / 1,754.7 / 1,093.4 |
| 1,000,000 | Excluded input | 864,588 | 63,686.31 / 133.49 / 835.48 | 59,542.18 / 127.94 / 610.68 | 3,695.4 / 1,759.4 / 1,189.4 |
| 1,000,000 | Correlated reference | 684,466 | 69,452.80 / 121.91 / 1,216.62 | 57,534.13 / 116.09 / 940.01 | 3,163.9 / 1,622.5 / 1,569.1 |

[Raw latency, footprint and routes](results/2026-12-18/m22/latency.csv)
· [Build and driver identities](results/2026-12-18/m22/builds.csv)
· [Frozen corpus](results/2026-12-18/m22/corpus.SHA256SUMS)
· [Reused store checksums](results/2026-12-18/m21/stores.SHA256SUMS)
· [Scored order](results/2026-12-18/m22/schedule-matrix.log)
· [Early correlated baseline](results/2026-12-18/m22/schedule-reference.log)
· [Other early baselines](results/2026-12-18/m22/schedule-baseline.log)
· [Prepared million-reading check](results/2026-12-18/m22/prepared-reference.log)

The 95-second feasibility runs used the prior M21 benchmark binary.
Correlation and input exclusion each completed the first exact
million-reading invocation before the process reached the cap during
the warm call. Missing-attribute negation completed both exact timed
calls before reaching the cap during extra route replay. All eight
million-reading M21 timed invocations completed under the final
protocol. [Exploratory outcomes](results/2026-12-18/m22/feasibility.csv)
· [Candidate-only 32,768-reading pilot](results/2026-12-18/m22/pilot.csv)

## Reproduce

Prepare the three deterministic datasets and the pinned Datalevin
checkout using the [M20 fixture commands](result-materialization.md#reproduce).
Run the commands below from the repository root with a fresh output
directory. Use the recorded M22 source for the candidate. These
commands assume a fresh fixture directory from the linked setup,
since the oracle generator refuses to overwrite output.

```sh
root="$PWD"
fixtures="$root/target/jank/relations-m20"
work="$root/target/jank/relations-m22"
mkdir -p "$work/m21" "$work/m22"
git archive 57231f49 src | tar -xf - -C "$work/m21"
git archive 92038942 src | tar -xf - -C "$work/m22"
script/build-jank-benchmark relations "$work/m21/src" "$work/m21-bin"
script/build-jank-benchmark relations "$work/m22/src" "$work/m22-bin"
for scale in 32768 100000 1000000; do
  python3 -B benchmarks/relations/negation_oracle.py "$fixtures/data-$scale"
done
cp benchmarks/relations/negation-workload.edn benchmarks/relations/negation_oracle.py "$fixtures"
(cd "$fixtures" &&
  shasum -a 256 -c "$root/benchmarks/relations/results/2026-12-18/m22/corpus.SHA256SUMS")
(cd "$work/m22/src" &&
  shasum -a 256 -c "$root/benchmarks/relations/results/2026-12-18/m22/m22-src.SHA256SUMS")

run_negation_comparison() {
  run_scale=$1 run_label=$2
  shift 2
  python3 -B benchmarks/relations/run.py \
    --baseline "$work/m21-bin/query-bench" --candidate "$work/m22-bin/query-bench" \
    --baseline-label m21 --candidate-label m22 --datalevin "$fixtures/datalevin" \
    --scale "$run_scale" --data "$fixtures/data-$run_scale" \
    --workload "$root/benchmarks/relations/negation-workload.edn" \
    --output "$work/$run_label-$run_scale" "$@"
}
run_negation_comparison 32768 anti --trials 2 --iterations 2 --all-prepared \
  --cases negation-control exclude-literal exclude-input reference-anti
run_negation_comparison 32768 controls --trials 2 --iterations 2 --modes direct \
  --cases unsupported-negation projection indexed-point
run_negation_comparison 100000 anti --trials 2 --iterations 1 --modes direct \
  --cases negation-control exclude-literal exclude-input reference-anti
for anti_case in reference-anti negation-control exclude-literal exclude-input; do
  run_negation_comparison 1000000 "baseline-$anti_case" --trials 1 --iterations 1 \
    --arms m21 --modes direct --cases "$anti_case" --skip-route-replay
done
run_negation_comparison 1000000 anti --trials 1 --iterations 1 --arms m22 datalevin \
  --modes direct --cases negation-control exclude-literal exclude-input reference-anti
```
