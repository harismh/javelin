# M27 exact typed distinct aggregation

At one million readings, M27 runs the shared-ranks query in
**59.60 ms**, compared with **930.24 ms** on M26 and **694.03 ms**
on original Datalevin. The measured duplicate-heavy queries fit the logical basis
in the bounded native table. The oversized 923,076-key stress
query still falls back to exact boxed spill aggregation and takes
80.85 s on M27.

M27 fuses the common Datalog aggregate basis deduplication into the
borrowed typed row loop. Each input row is checked against a native hash table of complete
basis tuples kept across all input batches. A new tuple
updates its group. Existing unique input plans retain their direct
reducer. A capacity or arithmetic guard can discard this transient
state and replay the same pinned revision through the previous exact
compiled path.

The [architecture record](../../doc/adr/0039-distinct-aggregation.md)
documents the basis contract, string equality, scoped ownership and
budget. This study measures the cost of exact deduplication.

## Workloads and verification

The M26 binary at `d2e0d120` and the original Datalevin checkout at
`fc56446e` use the same [M26 column and JVM stores](liveness.md#reproduce)
as the frozen candidate. The prior fixture sizes are 32,768, 100,000 and
1,000,000 readings. The original public query forms and Datalevin stores
are unchanged. The additional forms are in
[distinct-aggregation-workload.edn](distinct-aggregation-workload.edn).

| Case | Logical basis and purpose |
| --- | --- |
| Shared ranks | Original M26 branch workload. Group tag, aggregate rank. At 1M there are 316,612 qualifying readings and 684 different tag/rank pairs. |
| Held-out gate | The corresponding M26 membership query counts readings. The required entity key makes the typed input unique. |
| With witness | Existing unique control that keeps the branch witness in `:with`. |
| Region ranks | Independent ordinary typed join over a region, rank and tag (the argument to count). Retains 5,700 tuples at each scale despite growing input. |
| North ranks | Selective ordinary typed join returning 1,957 different tag/rank keys. |
| Owner witnesses | Wider basis with tag, rank, units (count-only argument) and owner in `:with`. There are 30,247 / 92,307 / 923,076 keys, respectively. Exceeds the typed table's capacity at 1M. |
| Skewed regions | A post-freeze held-out logical filter retains 1,957 distinct keys in north and 103 in each other region. Aggregation uses the arithmetic result and a string count input. |

The first three additional query forms and their independent
expected relations were derived before the production source freeze,
then the skewed-regions form was defined and its expected answer
sealed at 22:25 JST after that freeze.
The [Python oracle](distinct_aggregation_oracle.py) reads actual
canonical binary facts from the existing stores, explicitly projects
each logical basis and removes duplicate tuples before computing group
counts and sums. It checks all rows, including ordering. The existing
[liveness fact oracle](liveness_facts_oracle.py) independently verifies
the three prior M26 forms. All scored invocations check complete
answers against these files. Separate replay instrumentation checks
the chosen operator and any actual retry.

The measurement host and runtime are those of the M26 results.
Each native scoring process opens its column store and performs one
first query followed by the specified warm calls. Original Datalevin
opens the same facts, disables its query and planning caches, and runs
ordinary public `d/q` or its prepared API. The runner samples process
physical footprint on start, completion and at 10 ms intervals during
each measured invocation. Short measurements can therefore miss
transient peaks. The native allocation diagnostic uses BDWGC managed
bytes and collection counters, which measure cumulative allocation
during the call. Native scratch allocated through libc is accounted
for separately in the untimed trace. JVM managed allocation counters
are outside this diagnostic.

The same measurement loop runs in both native benchmark executables.
M27's driver adds a checked-exception event to the post-measurement
route replay for distinguishing actual late rejection from a plan
decline. The M26 executable is the previously scored artifact with
verified SHA-256. The M27 executable was compiled from a frozen
source copy whose full tree matches the reviewed checkout.

The direct workloads ran in engine-specific segments. The initial
M26 32,768 trial overlapped a focused smoke check at 22:17 JST,
so the entire two-process block was repeated after the last stress
test. The initial block is preserved as
[unscored pilot evidence](results/2026-12-18/m27/m26-overlap-pilot.csv).
All published 32,768 M26 direct main points use the isolated repeat. The 100,000
baseline and both 1M main native segments ran separately from QA, as
did the candidate, allocation and original Datalevin segments.
Prepared and holdout arms alternate engine order by trial, followed
by separate stress runs. Full QA was deferred until scoring completed.
The final combined-workload hash includes the post-freeze
skewed-regions form, which the earlier baseline did not execute.
The build and answer identities are recorded in the
[benchmark manifest](results/2026-12-18/m27/builds.csv) and
[answer hashes](results/2026-12-18/m27/answers.SHA256SUMS).


## Measured results

At one million readings the original M26 shared-ranks query drops
from 930.24 to 59.60 ms, a **15.6×** speedup over M26 and **11.6×**
over original Datalevin. The previously fast reading-count control moves from a 58.07 ms
M26 median to 57.15 ms on M27. The independent ordinary
region-ranks query is 28.4× faster than M26 and 3.35× faster than
Datalevin at 1M. At 32,768 readings the post-freeze skewed-regions
query improves from 247.43 to 5.53 ms, compared with 55.55 ms on
Datalevin.

Cells show median warm milliseconds, the observed warm range and
maximum sampled warm physical footprint in MiB. Direct main rows have
two fresh processes with four warm calls at 32,768, three at 100,000
and two at 1,000,000. The prepared comparison has two fresh processes
and four warm calls per process. The independent holdout has two
fresh processes and three warm calls. The 1M high-cardinality
stress case has its own section. All 420 timed invocations, including
first calls, remain in the [latency CSV](results/2026-12-18/m27/latency.csv)
with their [route replays](results/2026-12-18/m27/latency.traces.log).

| Scale | Mode | Case | M26 | M27 | Datalevin |
| ---: | --- | --- | ---: | ---: | ---: |
| 32768 | direct | heldout-gate | 2.58 [2.42–4.52]; 48.1 | 2.62 [2.44–4.37]; 48.1 | 43.62 [38.16–63.40]; 735.0 |
| 32768 | direct | north-ranks | 82.98 [82.46–84.28]; 67.4 | 4.07 [3.62–5.28]; 54.1 | 12.66 [8.31–19.69]; 750.9 |
| 32768 | direct | owner-witnesses | 1,489.04 [1,339.75–1,557.52]; 291.0 | 5.42 [4.34–6.43]; 52.2 | 33.67 [30.77–48.67]; 737.8 |
| 32768 | direct | region-ranks | 176.04 [173.59–179.20]; 102.2 | 4.28 [3.70–5.45]; 50.2 | 27.90 [23.21–41.72]; 755.8 |
| 32768 | direct | shared-ranks | 33.92 [32.56–34.91]; 51.8 | 2.76 [2.53–4.65]; 54.0 | 40.14 [34.37–58.83]; 745.3 |
| 32768 | direct | skewed-regions | 247.43 [240.83–259.62]; 66.8 | 5.53 [4.95–6.75]; 50.2 | 55.55 [47.70–68.53]; 809.4 |
| 32768 | prepared | region-ranks | 179.30 [176.30–188.83]; 118.3 | 4.01 [3.74–4.40]; 50.2 | 28.43 [18.76–34.11]; 800.5 |
| 32768 | prepared | shared-ranks | 36.58 [35.65–37.45]; 51.8 | 2.67 [2.43–3.92]; 54.1 | 42.46 [35.48–63.51]; 811.3 |
| 32768 | prepared | with-witness | 2.96 [2.72–4.38]; 49.1 | 2.89 [2.70–4.71]; 49.2 | 46.68 [40.29–64.43]; 744.6 |
| 100000 | direct | heldout-gate | 6.61 [6.27–8.02]; 48.1 | 6.46 [6.20–8.28]; 48.1 | 101.01 [89.48–137.26]; 750.6 |
| 100000 | direct | owner-witnesses | 6,951.41 [6,769.45–7,082.30]; 308.2 | 16.30 [13.96–17.28]; 52.2 | 80.57 [62.51–105.35]; 762.6 |
| 100000 | direct | region-ranks | 392.07 [385.62–400.39]; 101.2 | 11.27 [11.05–12.60]; 50.2 | 54.56 [48.07–66.55]; 779.4 |
| 100000 | direct | shared-ranks | 100.62 [93.23–118.46]; 51.8 | 6.86 [6.66–8.56]; 54.0 | 86.16 [72.42–115.86]; 797.1 |
| 1000000 | direct | heldout-gate | 58.07 [57.42–59.99]; 48.1 | 57.15 [55.20–57.51]; 48.0 | 861.98 [833.13–949.34]; 1,310.0 |
| 1000000 | direct | region-ranks | 3,020.57 [2,919.13–3,154.63]; 102.3 | 106.41 [105.05–107.65]; 50.2 | 356.72 [352.71–363.57]; 1,025.8 |
| 1000000 | direct | shared-ranks | 930.24 [915.17–944.35]; 51.8 | 59.60 [58.85–59.93]; 54.1 | 694.03 [658.68–713.91]; 1,163.0 |

The observed warm ranges for the unique controls overlap across the
two builds, although short measurements are noisy. M27's resident scratch raises shared-ranks
peak sampled footprint slightly, from 51.8 to 54.1 MiB at 1M.
The ordinary region-ranks query falls from about 102 to 50 MiB.
The Javelin physical footprint figures include its native tables
and the loaded column mapping. They are independent of cumulative
allocation in the next section.

## Allocation diagnostics

Separate native-only runs use two fresh processes with five warm
calls each at 32,768 and one fresh process with two warm calls at
1,000,000. Mean allocated MiB per warm call and total BDWGC collections
across the warm calls follow. The JVM is not sampled with these
native counters. All 138 sampled calls are preserved in the
[allocation CSV](results/2026-12-18/m27/allocation.csv)
and [traces](results/2026-12-18/m27/allocation.traces.log).

| Scale | Case | M26 allocation | M27 allocation | M26 collections | M27 collections |
| ---: | --- | ---: | ---: | ---: | ---: |
| 32768 | heldout-gate | 1.92 | 2.04 | 2 | 2 |
| 32768 | north-ranks | 169.48 | 1.19 | 90 | 2 |
| 32768 | owner-witnesses | 7,827.83 | 1.45 | 1274 | 1 |
| 32768 | region-ranks | 544.73 | 1.23 | 223 | 2 |
| 32768 | shared-ranks | 101.13 | 2.06 | 50 | 2 |
| 1000000 | heldout-gate | 4.90 | 5.01 | 1 | 1 |
| 1000000 | region-ranks | 6,304.06 | 8.04 | 375 | 0 |
| 1000000 | shared-ranks | 2,632.10 | 5.03 | 275 | 0 |

The main target's GC allocation at 1M falls by about 524× and
collection count from 275 to zero across the two calls. The separate
scratch accounting includes native tables that BDWGC does not own.
The unique control has almost the same managed allocation on both
builds.

## High-cardinality fallback

The owner-witnesses basis has high distinctness. At 32,768 and
100,000 readings the new reducer completes the query without
spill. At 1M its bounded distinct table cannot retain the full
923,076-key basis. It checks a retry, discards partial native state,
and invokes the previous exact spill operator. The replay is
visible as `fused-batch-decline+distinct-basis+compiled-aggregate`,
and full answers still match both the facts oracle and Datalevin.

The 1M stress timing is a separate observation with one fresh process,
one first invocation and one warm invocation per arm. The table
reports seconds and peak sampled physical footprint during the warm call.

| Engine | First (s) | Warm (s) | Warm peak (MiB) |
| --- | ---: | ---: | ---: |
| M26 | 78.86 | 77.53 | 292.3 |
| M27 | 80.32 | 80.85 | 320.8 |
| Datalevin | 1.50 | 0.98 | 1,051.7 |

M27's warm observation is 4.29% slower than M26 with 9.8% higher peak
footprint. One warm observation per arm is insufficient to estimate
stable regression magnitudes. The native
fallback is considerably slower than the JVM for this high-cardinality
workload, despite using much less resident memory. The exact boxed
key path and spill are the remaining execution costs when the full
logical basis exceeds the bounded table.

## Untimed execution counters

The observer counts input rows at the producer callback and uses
native table counters while their scratch is valid. It also records
spill operator statistics during the ordinary exact execution.
These are diagnostic runs separate from scored invocations. The
[baseline traces](results/2026-12-18/m27/m26-trace-1000000.edn)
record boxed spill emissions and the existing unique-batch callback.
The [candidate traces](results/2026-12-18/m27/m27-trace-1000000.edn)
add independent producer counters to resolve a JIT observation
difference on the first query.

| Readings | Case | Physical input rows | Logical keys | M26 bytes spilled | M27 bytes spilled |
| ---: | --- | ---: | ---: | ---: | ---: |
| 32,768 | shared-ranks | 10,373 | 684 | 0 | 0 |
| 100,000 | shared-ranks | 31,662 | 684 | 0 | 0 |
| 1,000,000 | shared-ranks | 316,612 | 684 | 0 | 0 |
| 32,768 | region-ranks | 23,861 | 5,700 | 0 | 0 |
| 100,000 | region-ranks | 72,815 | 5,700 | 0 | 0 |
| 1,000,000 | region-ranks | 728,155 | 5,700 | 0 | 0 |
| 32,768 | owner-witnesses | 30,247 | 30,247 | 0 | 0 |
| 100,000 | owner-witnesses | 92,307 | 92,307 | 14,159,723 | 0 |
| 1,000,000 | owner-witnesses | 923,076 | 923,076 | 260,184,571 | 260,184,571 |

M27 allocates 14,680,160 bytes of native scratch for shared-ranks,
including its group and distinct tables, fixed metadata and row
scratch. Its distinct table accommodates 524,288 slots. The
independent region-ranks query uses 10,485,888 bytes. The existing
unique reading-count control uses 8,388,664 bytes on both compiled
engines. Both allocations are bounded by the same
16 MiB default budget. Reserved bytes and physical footprint
measure different properties.

Only the 1M owner-witnesses case triggered a checked retry on M27.
Its two tables and scratch reserve 12,583,056 bytes. The exact set
reached 196,608 keys, three quarters of its 262,144 slots. The typed
consumer completed 196,608 rows across 48 full batches. It rejected
the next 4,096-row batch, then replayed all 923,076 inputs into the
previous exact operator. Both M26 and M27 wrote 260,184,571 bytes,
including 3 merge runs in 32 total runs, and buffered at most
16,776,858 bytes with at most 8 simultaneously open runs. The
retry's exception has no structured reason field. Its distinct table
was at the load guard, the group table retained 19 groups, and the
query contains no overflowing arithmetic.

The M27 private batch hook observes just the initial 4,096 rows
on the first query in each JIT process. Independent producer
callbacks count every delivered and accepted batch. A second
[1M stress replay](results/2026-12-18/m27/m27-stress-trace.edn)
changes the first query to the unique control. It confirms all
78 shared-ranks batches at both observation points, with the
same 684 distinct keys and the same total of 316,612 rows.
The trace retains both counters explicitly to expose this
hook limitation. All reported input counts use producer callbacks,
and every distinct-key count agrees with the facts oracle.

## Verification

The 51 reviewed compiler plans include three new distinct aggregate
queries along with the plan change for an existing branch recipient
query. Execution tests require actual fused completion on direct
and prepared calls. Reducer regression tests distinguish equal
text stored at different addresses, embedded NUL bytes, colliding numeric buckets,
duplicate keys across batches, live computed `:with`, multiple groups
and empty inputs. They cover a new key arriving late in the second
batch, checked arithmetic overflow, and capacity rejection after a
successfully accepted batch. The composable-branch test observes the
actual exact replay and spill. Pipeline tests reuse prepared queries
across overlays, compaction and retained revisions.

The [generated full-disk evidence](results/2026-12-18/m27/properties-all-disk.log)
covers 100 deterministic cases, 37 query families, both schema
variants, and all 12 required new family execution combinations
over direct/prepared and before/after/compacted snapshots. The
usual short sweep compares every answer as well. Its first two
disk seeds contain a repeated score/rank pattern in the
computed-measure family, so those forms exercise the existing general
evaluator. A positive distinct-measures execution event is still
required. The strict all-disk and short-sweep route requirements are
checked independently. The repeated-clause cases are recorded in the
[generated-form probe](results/2026-12-18/m27/generated-decline-probe.log).

The frozen candidate passed every call in the local
`script/test-jank` suite. The
[verification record](results/2026-12-18/m27/qa-verified.log) checks
111 calls, including 105 Jank test files, the AOT recovery driver,
and the compiler plans. The columns shard's initial test run stopped
at a route-coverage assertion for a default generated case with a
repeated clause. After adjusting the assertion to the configured
all-disk sweep, the complete columns shard was rerun in two isolated
parts and its 21 successful calls verified in their original order.
The first-run diagnostic and the final
[columns log](results/2026-12-18/m27/qa-columns.log) are available
alongside all other shard logs. The strict 100-case sweep was rerun
with all 12 new route events enforced.

The [facts oracle recheck](results/2026-12-18/m27/oracle-verify.log)
reads all three canonical corpora again. The reused stores and corpus
files match their earlier [sealed hashes](results/2026-12-18/m27/reused-fixtures-verify.log).
The [new answer files](results/2026-12-18/m27/answers-verify.log)
and source manifests are checked after scoring.

## Reproducing the comparison

Start with the M26 stores and original Datalevin checkout from
the [M26 reproduction](liveness.md#reproduce). Build the base from the
archived revision and the candidate from the reviewed source. Generate
the new answers in each fixture directory once, or use `--verify` when
they already exist.

```sh
root="$PWD"
bench="$root/benchmarks/relations"
work="$root/target/jank/relations-m27"
fixtures="$root/target/jank/relations-m20"
reports="$bench/results/2026-12-18/m27"
mkdir -p "$work/m26" "$work/m26-bin" "$work/m27-bin"
git archive d2e0d120 src | tar -xf - -C "$work/m26"
(cd "$work/m26/src" && shasum -a 256 -c "$reports/m26-src.SHA256SUMS")
(cd src && shasum -a 256 -c "$reports/m27-src.SHA256SUMS")
script/build-jank-benchmark relations "$work/m26/src" "$work/m26-bin"
script/build-jank-benchmark relations "$root/src" "$work/m27-bin"
for scale in 32768 100000 1000000; do
  python3 -B "$bench/distinct_aggregation_oracle.py" "$fixtures/data-$scale"
  python3 -B "$bench/liveness_facts_oracle.py" "$fixtures/data-$scale"
done
python3 - "$bench" "$work/combined.edn" <<'PY'
from pathlib import Path
import sys
bench, dest = map(Path, sys.argv[1:])
parts = [(bench / (name + "-workload.edn")).read_text().strip()[1:-1]
         for name in ("liveness", "distinct-aggregation")]
dest.write_text("[" + "\n".join(parts) + "]\n")
PY

run_matrix() {
  n=$1 label=$2
  shift 2
  python3 -B "$bench/run.py" --baseline "$work/m26-bin/query-bench" \
    --candidate "$work/m27-bin/query-bench" --baseline-label m26 --candidate-label m27 \
    --datalevin "$fixtures/datalevin" --scale "$n" --data "$fixtures/data-$n" \
    --workload "$work/combined.edn" --output "$work/$label-$n" "$@"
}

for engine in m26 m27 datalevin; do
  run_matrix 32768 "$engine" --arms "$engine" --modes direct \
    --cases shared-ranks heldout-gate region-ranks north-ranks owner-witnesses \
    --trials 2 --iterations 4
  run_matrix 100000 "$engine" --arms "$engine" --modes direct \
    --cases shared-ranks heldout-gate region-ranks owner-witnesses \
    --trials 2 --iterations 3
  run_matrix 1000000 "$engine-main" --arms "$engine" --modes direct \
    --cases shared-ranks heldout-gate region-ranks --trials 2 --iterations 2
  run_matrix 1000000 "$engine-stress" --arms "$engine" --modes direct \
    --cases owner-witnesses --trials 1 --iterations 1
done

run_matrix 32768 prepared --all-prepared --modes prepared \
  --cases shared-ranks region-ranks with-witness --trials 2 --iterations 4
run_matrix 32768 holdout --modes direct --cases skewed-regions --trials 2 --iterations 3
run_matrix 32768 allocation --arms m26 m27 --allocation --modes direct \
  --cases shared-ranks heldout-gate region-ranks north-ranks owner-witnesses \
  --trials 2 --iterations 5
run_matrix 1000000 allocation --arms m26 m27 --allocation --modes direct \
  --cases shared-ranks heldout-gate region-ranks --trials 1 --iterations 2
```

For untimed scratch usage, input counts, actual fallback and spill bytes,
run the separate observer using the candidate source and the archived
M26 source in different build/cache paths. Each engine's diagnostic
independently replays the same complete answers. This instrumentation
reads live native counters while the aggregate's scratch is valid.

```sh
case "$(uname -s)" in
  Darwin) library="$root/target/jank/libdlmdb.dylib" ;;
  *) library="$root/target/jank/libdlmdb.so" ;;
esac
trace() {
  engine=$1 n=$2
  shift 2
  if test "$engine" = m26; then source="$work/m26/src"; else source="$root/src"; fi
  dest="$work/trace-$engine"
  mkdir -p "$dest"
  XDG_CACHE_HOME="$dest/cache" jank -O 3 --module-path "$source" \
    --target-dir "$dest" --build-dir "$dest/quick" \
    -I "$root/target/jank/dlmdb/libraries/liblmdb" -l "$library" \
    run "$bench/distinct_aggregation_trace.jank" -- \
    "$fixtures/data-$n" "$work/combined.edn" direct "$@"
}
for engine in m26 m27; do
  trace "$engine" 32768 shared-ranks heldout-gate region-ranks north-ranks owner-witnesses skewed-regions
  trace "$engine" 100000 shared-ranks heldout-gate region-ranks owner-witnesses
  trace "$engine" 1000000 shared-ranks heldout-gate region-ranks owner-witnesses
done
# Reverse the first two cases to observe both native callbacks for shared-ranks.
trace m27 1000000 heldout-gate shared-ranks owner-witnesses
```
