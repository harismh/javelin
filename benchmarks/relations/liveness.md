# M26 branch-output liveness

At one million readings, the query that discards a branch value took
**38.45 ms** on M26, **12.99 seconds** on M25 and **390.67 ms** on
original Datalevin. Two held-out queries tested whether the optimization
generalizes. A filter fell from 24.26 seconds to 54.00 ms. A query
that kept one branch value for a later join fell from 14.27 seconds
to 50.95 ms. Each million-reading figure represents one warm call.

All three queries beat the 10× speedup target at 32,768, 100,000 and
1,000,000 readings. Across these sizes the smallest direct speedup
was 33.56× over M25 and 10.16× over Datalevin. The first query's
sampled peak footprint at one million readings fell from 258 MiB on
M25 to 48 MiB on M26. A [separate diagnostic](#allocation-diagnostics)
measured allocation at 32,768 readings.

## Physical plan

M25 introduced branch functional dependencies for single-valued
attribute paths. Those proofs kept the outputs available for a later
join while shrinking the row identity key. M26 also finds fresh branch
outputs that no later clause, predicate, output, order expression or
`:with` needs. It compiles all local branch operations, preserves any
branch-local consumers of the register, and exports only the surviving
slots. Native union deduplication uses those live slots. An empty export
can stop after a complete witness in one arm. The row extension then
contributes at most once for each incoming row, even if several arms
match. A partial export still deduplicates the surviving tuple, using
only its valid dependencies.

The public explain plan describes the logical method as `:row-extension`,
shows live symbols in `:branch-outputs`, and records removed symbols
in `:pruned-outputs`. The source basis and its functional dependencies
match the remaining slots. The fused aggregate can consume the result
when the query's aggregate input retains a key for the physical rows.

## Frozen queries and independent answers

The original [M25 workload](dependencies-workload.edn) is unchanged.
Its `hidden-alternatives` branch emits either the reading's rank or its
optional units, yet the aggregate needs only reading, rank and tag.
The two [held-out queries](liveness-workload.edn) were sealed with an
independent [oracle](liveness_oracle.py), arm coverage and answer hashes
at 17:26:36 JST, before the M25 and candidate engines executed them. The
production compiler owner did not receive the new query forms before
M26's first scored pass. The SHA-256 of the [sealed manifest](results/2026-12-18/m26/liveness.SHA256SUMS) is `593ec1f9d612d4716e1c43b82bb09b691ae19be5b8c385fe6a2fb5aa04bda56a`.

| Case | What the plan must preserve |
| --- | --- |
| Hidden alternatives | Reading membership with unused alternative value |
| Held-out gate | Two possible witnesses, negated tag test and a branch-local person/region lookup |
| Held-out join | A person exported for subsequent group and label joins, with a token removed |
| With witness | The witness remains in `:with`, including two distinct witnesses when their values differ |
| Shared ranks | Membership per reading followed by exact cross-reading rank distinctness |

The gate and join each contain both matching and nonmatching arms.
For the million-reading fixture their restricted root sets contain
32,902 and 79,241 roots matching neither arm respectively. The gate
has 76,413 roots matching both arms and the join has 9,905. The
[coverage records](results/2026-12-18/m26/arms.csv) include all four
possibilities at every scale. Both queries change the group totals if
witness multiplicity is accidentally retained. The with-witness control
changes the gate totals if the witness is accidentally pruned. Shared
ranks has only 684 distinct tag/rank tuples at every scale despite the
increasing number of matching readings.

In addition to the original formula-based oracle, an [independent scan](liveness_facts_oracle.py)
of the actual serialized `facts.bin` files assembled sets of branch
witnesses, live tuples and aggregate inputs. All twelve held-out
answers matched the frozen EDN. Both engines compared each complete
answer against those fixtures for every timed invocation. The Javelin
runner additionally executed an untimed instrumented query and checked
its complete answer and executed consumer. The [cross-check log](results/2026-12-18/m26/oracle-crosscheck.log)
and [post-run fixture verification](results/2026-12-18/m26/fixtures-final.log)
record these checks.

## Measurement

The comparison ran Javelin M25 at `b8a2168e` and the production-frozen
M26 at jank `-O 3` on the same Mac16,8 with an Apple M4 Pro and 24 GiB
RAM. Original Datalevin was the archived `fc56446e` with its existing
GraalVM build. All used the same frozen fixture stores, generated from
one deterministic fact stream at each of the three sizes. The
[build identities](results/2026-12-18/m26/builds.csv) include the frozen
source and binary manifests as well as the shared driver hashes.

At 32,768 readings each engine ran two fresh processes per case per
mode, each with one first invocation and two additional timed invocations.
The 100,000-reading matrix used the same two processes for direct
queries. At one million readings each case/engine has one process and
one warm invocation in addition to its first invocation. Each process
opens the same existing store before timing. The native route replay
and complete result verification are outside the measured interval.
Preparation in the prepared arm is measured separately. Caches remain
disabled in original Datalevin as in the earlier comparison.

First and warm columns below report medians in M25 / M26 / Datalevin
order. Each 32,768 and 100,000 row therefore combines two first and
four warm samples. Each million row reports one of each. Physical
footprint is sampled from the process while the query is measured,
at approximately 10 ms intervals plus boundary samples. It includes
runtime and mapped pages and represents a sampled maximum, especially
coarse for short queries. The [individual trials](results/2026-12-18/m26/trial-latencies.md)
show first and warm invocations in order. The [raw latency data](results/2026-12-18/m26/latency.csv)
contains every valid timed invocation and its sample count, physical
footprint, preparation, plan and executed route. The [full traces](results/2026-12-18/m26/latency.traces.log)
retain every process completion and warning.

The initial workload failed to parse before timing began. We corrected
how the driver combined the EDN files and kept the query forms unchanged.
The first million-row M25 process was interrupted before emitting any
timed rows or operator trace. We reran all five unfinished cases in a
separate output folder. Editing a later section of the running shell
script caused the Datalevin wrapper to exit with an error after its
final trial. All 100 Datalevin timed rows had been saved and every
process trace ended in `done`.
The [parse failure](results/2026-12-18/m26/parse.log) and
[underlying parser error](results/2026-12-18/m26/parse.stderr.log),
[M25 initial schedule](results/2026-12-18/m26/m25.log),
[M25 resumed schedule](results/2026-12-18/m26/m25-1000000-resume.log),
[Datalevin schedule](results/2026-12-18/m26/datalevin.log) and
[M26 schedule](results/2026-12-18/m26/m26.log) preserve these details.
Archived schedules and traces use `<repo>` for the repository path.

## Results across sizes

| Readings | Query | Mode | Groups | First (ms) | Warm (ms) | Warm peak (MiB) | M25/M26 | Datalevin/M26 |
| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 32,768 | Hidden alternatives | direct | 19 | 108.78 / 2.65 / 119.41 | 113.66 / 2.59 / 31.88 | 95.8 / 47.9 / 784.0 | 43.85× | 12.30× |
| 32,768 | Held-out gate | direct | 19 | 204.10 / 3.35 / 160.36 | 219.81 / 3.20 / 54.04 | 119.1 / 47.9 / 811.1 | 68.67× | 16.88× |
| 32,768 | Held-out join | direct | 4 | 99.73 / 2.65 / 145.73 | 106.28 / 3.17 / 42.89 | 96.6 / 48.5 / 778.6 | 33.56× | 13.55× |
| 32,768 | With witness | direct | 19 | 3.45 / 3.60 / 158.67 | 2.99 / 3.10 / 57.41 | 48.8 / 48.5 / 833.9 | 0.96× | 18.53× |
| 32,768 | Shared ranks | direct | 19 | 44.79 / 33.74 / 150.12 | 40.58 / 30.49 / 51.48 | 52.2 / 51.8 / 762.9 | 1.33× | 1.69× |
| 32,768 | Hidden alternatives | prepared | 19 | 110.96 / 1.79 / 104.56 | 114.44 / 2.33 / 38.25 | 97.7 / 47.9 / 774.9 | 49.14× | 16.43× |
| 32,768 | Held-out gate | prepared | 19 | 201.43 / 2.42 / 150.07 | 216.95 / 3.08 / 55.68 | 119.4 / 47.9 / 798.5 | 70.44× | 18.08× |
| 32,768 | Held-out join | prepared | 4 | 102.92 / 2.38 / 142.39 | 107.32 / 2.36 / 47.07 | 97.9 / 48.5 / 775.3 | 45.53× | 19.97× |
| 32,768 | With witness | prepared | 19 | 3.20 / 2.95 / 156.42 | 2.99 / 3.56 / 56.66 | 49.1 / 48.4 / 814.3 | 0.84× | 15.92× |
| 32,768 | Shared ranks | prepared | 19 | 45.40 / 32.48 / 147.78 | 40.65 / 29.62 / 57.17 | 52.2 / 51.6 / 779.2 | 1.37× | 1.93× |
| 100,000 | Hidden alternatives | direct | 19 | 533.18 / 6.08 / 199.90 | 582.95 / 5.11 / 59.09 | 166.5 / 47.9 / 763.3 | 114.12× | 11.57× |
| 100,000 | Held-out gate | direct | 19 | 1,336.76 / 8.58 / 308.64 | 1,410.07 / 6.36 / 101.42 | 240.2 / 47.9 / 792.7 | 221.64× | 15.94× |
| 100,000 | Held-out join | direct | 4 | 530.64 / 6.83 / 260.46 | 582.02 / 6.58 / 92.23 | 171.3 / 48.5 / 768.9 | 88.46× | 14.02× |
| 100,000 | With witness | direct | 19 | 7.21 / 7.43 / 316.87 | 7.71 / 8.18 / 107.96 | 49.1 / 48.4 / 814.5 | 0.94× | 13.20× |
| 100,000 | Shared ranks | direct | 19 | 123.09 / 88.43 / 279.05 | 113.83 / 82.07 / 92.80 | 52.4 / 51.6 / 787.6 | 1.39× | 1.13× |
| 1,000,000 | Hidden alternatives | direct | 19 | 12,890.27 / 65.33 / 875.73 | 12,994.90 / 38.45 / 390.67 | 258.1 / 47.8 / 856.7 | 338.01× | 10.16× |
| 1,000,000 | Held-out gate | direct | 19 | 24,117.12 / 68.20 / 1,238.02 | 24,261.46 / 54.00 / 712.27 | 248.9 / 47.9 / 969.0 | 449.26× | 13.19× |
| 1,000,000 | Held-out join | direct | 4 | 14,094.51 / 56.72 / 1,370.25 | 14,272.20 / 50.95 / 747.64 | 241.7 / 48.5 / 1,016.3 | 280.10× | 14.67× |
| 1,000,000 | With witness | direct | 19 | 69.08 / 68.85 / 1,351.74 | 71.30 / 66.59 / 842.13 | 48.4 / 48.4 / 1,161.1 | 1.07× | 12.65× |
| 1,000,000 | Shared ranks | direct | 19 | 1,333.98 / 855.53 / 1,067.57 | 1,221.14 / 787.47 / 613.95 | 52.9 / 51.7 / 968.8 | 1.55× | 0.78× |

Preparation medians at 32,768 readings were 0.102 / 0.105 / 4.754 ms
for hidden alternatives, 0.157 / 0.150 / 4.670 ms for the gate and
0.183 / 0.180 / 5.690 ms for the join. The prepared with-witness and
shared-ranks controls measured 0.157 / 0.160 / 4.908 ms and
0.171 / 0.151 / 4.820 ms respectively.

Every target query, in both measured modes at 32,768 readings and
at both larger scales, ran `row-extension+fused-batch` with M26. The
M25 versions ran `row-extension+distinct-basis+compiled-aggregate`.
The gate and hidden alternatives had one exported branch symbol in M25
and zero in M26. The held-out join had two exports in M25 and retained
one live, functionally dependent export on M26. The common route and
basis evidence were independently checked on all native processes.

With witness still exports one varying symbol and uses the fused batch,
retaining all required contributions. Shared ranks prunes the unused
witness but still requires the distinct fold across physical rows.
It improved by 1.33–1.55× in direct queries, while original Datalevin
was faster at one million readings (613.95 ms versus 787.47 ms).

## Unchanged native controls

These controls repeated previously benchmarked plans at 32,768 readings.
Each engine ran four processes in alternating order with one first
invocation and fifteen subsequent timed invocations per process. All
results and routes were checked. The table reports four first and
sixty warm samples per engine, M25 / M26. The complete
[control rows](results/2026-12-18/m26/controls.csv) and
[traces](results/2026-12-18/m26/controls.traces.log) are included.

| Query | First (ms) | Warm (ms) | M26 change | Warm peak (MiB) |
| --- | ---: | ---: | ---: | ---: |
| Reading values | 4.077 / 4.075 | 3.755 / 3.716 | -1.0% | 95.5 / 95.8 |
| Owner region | 3.765 / 3.818 | 3.535 / 3.586 | +1.4% | 71.3 / 76.9 |
| Full rollup | 3.505 / 3.994 | 3.162 / 3.168 | +0.2% | 48.5 / 48.5 |
| Reduced rollup | 3.384 / 3.423 | 3.132 / 3.133 | +0.0% | 48.6 / 48.6 |
| Held-out chain | 2.689 / 2.722 | 2.488 / 2.447 | -1.6% | 49.1 / 49.1 |
| Negated or | 6.546 / 5.098 | 4.604 / 4.715 | +2.4% | 112.1 / 112.0 |
| Missing units | 1.684 / 1.710 | 1.560 / 1.557 | -0.2% | 44.4 / 44.5 |
| Projection | 3.674 / 3.719 | 3.223 / 3.240 | +0.5% | 98.2 / 101.6 |

The measured warm median changes ranged from a 1.6% reduction to a 2.4%
increase. Both the full and reduced rollups still fuse, and the
existing two-disjunction held-out chain retains both live dependencies.
The prior projection, anti-join and fused logical paths also remain
unchanged in the executed traces. Footprint variation on the owner and
projection controls is visible above and the raw results record every
sampled process.

### Repeat of the with-witness and shared-ranks controls

The first 32,768-reading prepared with-witness matrix showed a 19.2%
increase, based on four warm invocations per engine. To test whether
this persisted, an additional measurement after the full QA suite
alternated M25 and M26 over four fresh processes per case and mode,
with one first and fifteen warm invocations per process. The repeat
preserves every original observation and adds sixty warm samples per
engine for each case and mode.

| Query | Mode | M25 warm (ms) | M26 warm (ms) | M26 change |
| --- | --- | ---: | ---: | ---: |
| With witness | direct | 2.795 | 2.805 | +0.4% |
| With witness | prepared | 2.693 | 2.685 | −0.3% |
| Shared ranks | direct | 38.800 | 29.694 | −23.5% |
| Shared ranks | prepared | 37.598 | 29.098 | −22.6% |

The initial prepared with-witness increase did not recur in this
larger repeat. Both modes preserve the varying export. Shared ranks
continues to require the exact distinct fold in both modes, and the
warm improvement recurred. The [repeat data](results/2026-12-18/m26/witness-repeat.csv)
contains all 512 timed invocations with their preparation and footprint
records. Every result and route passed validation, as recorded in the
[repeat traces](results/2026-12-18/m26/witness-repeat.traces.log).

## Allocation diagnostics

The native driver measured BDWGC total allocated-byte deltas and
collection counts for the query interval. This was a separate run from
the latency matrix at 32,768 readings, with two alternating fresh
processes and five warm calls per process per engine. The column below
shows ten warm allocation samples per engine, using median bytes and
the sum of collection counts across those ten calls. Memory accounting
records the GC allocator's reported bytes and excludes allocations made
outside that allocator. The [raw diagnostic rows](results/2026-12-18/m26/allocation.csv)
and [traces](results/2026-12-18/m26/allocation.traces.log) support each
entry. Values use M25 / M26 order.

| Query | Warm (ms) | Allocated (KiB) | Collections |
| --- | ---: | ---: | ---: |
| Hidden alternatives | 110.433 / 1.751 | 504,206.5 / 1,585.0 | 230 / 2 |
| Held-out gate | 210.597 / 2.458 | 1,129,743.0 / 1,961.6 | 420 / 2 |
| Held-out join | 106.345 / 2.321 | 501,973.0 / 2,017.5 | 230 / 0 |
| With witness | 2.804 / 2.790 | 1,989.6 / 2,046.5 | 2 / 1 |
| Shared ranks | 38.340 / 30.240 | 133,008.8 / 103,556.1 | 66 / 50 |
| Reduced rollup | 3.075 / 3.099 | 2,130.4 / 2,189.2 | 2 / 0 |
| Held-out chain | 2.389 / 2.396 | 2,260.1 / 2,319.0 | 0 / 1 |

The largest reduction is in the gate, where median allocation fell
from roughly 1.08 GiB to 1.9 MiB per warm call (about 576×).
Hidden alternatives and the join likewise avoided hundreds of MiB of
GC-managed allocation. The with-witness control, by comparison, retains
roughly the same allocation pressure because it needs the branch values.
Shared ranks still uses a distinct fold and retains substantial allocation.

## Verification

The [compiler golden fixture](../../test/reference/compiler-plans/plans.edn)
records the live outputs, pruned outputs, dependent slots and consumer
route. Review of its emitted candidate changed only three existing
plans and added a control that explicitly retains both sibling outputs.
Direct and prepared execution checks compare complete answers and trace
those consumers. A deliberately changed prune symbol was rejected at
`[:branch-distinct :source :pruned-outputs 0]` by the
[negative golden test](results/2026-12-18/m26/wrong-golden.log).
The [accepted golden](results/2026-12-18/m26/golden-check.log) also passed.

The generated differential checks added independent models for retained
`:with` labels, shared aggregate scores, multivalued live labels and
proofs of actual export widths. The [all-disk 100-case run](results/2026-12-18/m26/properties.log)
covered 35 query families, renamed variables, shuffled clauses,
transaction edits, prepared execution and compaction. It observed a
branch extension for every one of the 100 generated seeds, included
JIT, and checked exact aggregate multiplicity on single- and
multivalued schemas. The ordinary six-case suite also checks the
same families, and the previously minimized failure was
[replayed successfully](results/2026-12-18/m26/replay.log).

The entire `script/test-jank` suite ran in six isolated scratch shards
whose call sequences were checked against the unmodified suite order.
The verification includes all 111 commands and 105 distinct Jank test
files, the signed-bounds AOT executable and the optional recovery test
using an M26 binary. Recovery verified 96 abrupt exits and damaged
segments, including repeated restores. The full [QA summary](results/2026-12-18/m26/qa.log)
and [coverage verification](results/2026-12-18/m26/qa-verified.log)
record the results. The production source remained byte-identical to
the scored build.

## Reproduce

Start in the repository root with fresh scratch directories. Use the
Datalevin setup and first fixture loop from the [M20 preparation](result-materialization.md#reproduce),
stopping before the benchmark builds. Generate the earlier answers
using the [M25 fixture checks](dependencies.md#reproduce). That block
needs the following variables.

```sh
fixtures="$PWD/target/jank/relations-m20"
bench="$PWD/benchmarks/relations"
reports="$bench/results/2026-12-18"
```

Run the M25 commands from `negation_oracle.py` through the corpus and
dependency hash checks. Then build both engines and generate the four
new answer files per scale. The oracle requires fresh output paths.

```sh
root="$PWD"
fixtures="$root/target/jank/relations-m20"
work="$root/target/jank/relations-m26"
bench="$root/benchmarks/relations"
reports="$bench/results/2026-12-18/m26"
mkdir -p "$work/m25" "$work/m25-bin" "$work/m26-bin"
git archive b8a2168e src | tar -xf - -C "$work/m25"
(cd "$work/m25/src" && shasum -a 256 -c "$bench/results/2026-12-18/m25/m25-src.SHA256SUMS")
(cd src && shasum -a 256 -c "$reports/scored-src.SHA256SUMS")
script/build-jank-benchmark relations "$work/m25/src" "$work/m25-bin"
script/build-jank-benchmark relations "$root/src" "$work/m26-bin"
printf 'readings,query,neither,left_only,right_only,both\n' > "$fixtures/arms.csv"
for scale in 32768 100000 1000000; do
  python3 -B "$bench/liveness_oracle.py" "$fixtures/data-$scale" >> "$fixtures/arms.csv"
  python3 -B "$bench/liveness_facts_oracle.py" "$fixtures/data-$scale"
done
cp "$bench/liveness-workload.edn" "$bench/liveness_oracle.py" "$fixtures/"
(cd "$fixtures" && shasum -a 256 -c "$reports/liveness.SHA256SUMS")
python3 - "$bench" "$work/combined.edn" <<'PY'
from pathlib import Path
import sys
bench, output = map(Path, sys.argv[1:])
files = ["liveness", "dependencies", "composition", "disjunction"]
parts = [(bench / (name + "-workload.edn")).read_text().partition("[")[2].strip()[:-1]
         for name in files]
output.write_text("[" + "\n".join(parts) + "]\n")
PY

run_matrix() {
  size=$1 label=$2
  shift 2
  python3 -B "$bench/run.py" --baseline "$work/m25-bin/query-bench" \
    --candidate "$work/m26-bin/query-bench" --baseline-label m25 --candidate-label m26 \
    --datalevin "$fixtures/datalevin" --scale "$size" --data "$fixtures/data-$size" \
    --workload "$work/combined.edn" --output "$work/$label-$size" "$@"
}
measure_liveness() {
  engine=$1 size=$2
  shift 2
  run_matrix "$size" "$engine" --arms "$engine" \
    --cases hidden-alternatives heldout-gate heldout-join with-witness shared-ranks "$@"
}
for engine in m25 datalevin m26; do
  measure_liveness "$engine" 32768 --trials 2 --iterations 2 --all-prepared
  measure_liveness "$engine" 100000 --trials 2 --iterations 2 --modes direct
  measure_liveness "$engine" 1000000 --trials 1 --iterations 1 --modes direct
done
run_matrix 32768 native --arms m25 m26 --trials 4 --iterations 15 --modes direct \
  --cases owner-region reading-values heldout-rollup reduced-rollup heldout-chain-rollup \
    unsupported-negation negation-control projection
run_matrix 32768 diagnostic --arms m25 m26 --allocation --trials 2 --iterations 5 --modes direct \
  --cases hidden-alternatives heldout-gate heldout-join with-witness shared-ranks \
    reduced-rollup heldout-chain-rollup
# After the QA suite completes, repeat the unchanged controls.
run_matrix 32768 witness-repeat --arms m25 m26 --trials 4 --iterations 15 --all-prepared \
  --cases with-witness shared-ranks
```

The four CSV files preserve all 2,004 timed calls, including first
invocations. The main comparison ran each engine separately. The
controls, allocation diagnostic and repeat alternated engine order.
Every call passed its complete answer check.
