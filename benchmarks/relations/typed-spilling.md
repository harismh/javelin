# M28 bounded typed distinct spill aggregation

M28 extends the exact typed aggregate in M27 to support basis tuples that exceed its in-memory hash table. The existing native hash loop handles the small basis and unique-row paths. When a non-unique aggregate hits either hash table's capacity, the reducer discards its private totals, replays the same pinned revision and projects complete typed basis tuples into sorted spill runs. The merge removes equal tuples across all runs. Because the group fields prefix the basis, the reducer can stream one group at a time, including when the number of groups exceeds the hash table's capacity. See [ADR 0040](../../doc/adr/0040-typed-spill.md).

## Results at one million readings

The owner-witnesses stress query takes **895.87 ms** in M28, compared with **80,852.45 ms** for the archived M27 warm invocation on the identical sealed store and verified frozen M27 binary. Fresh original Datalevin takes 1,511.89 ms in the same stress case, although its single archived M27 warm sample was 979.00 ms. The current four warm samples are matched to this measurement session. The candidate is 1.69 times faster than Datalevin on these samples and 90.25 times faster than archived M27. M28's two isolated processes produced four warm samples ranging from 863.25 to 1,042.86 ms, all with complete oracle equality and the observed route `fused-batch-decline+typed-spill`. The maximum warm physical footprint falls from 320.8 MiB in the archived M27 sample to 63.5 MiB in the fresh M28 measurements, compared with 1,455.5 MiB for fresh Datalevin.

The independent cross-run-witnesses holdout takes **857.09 ms** in M28, compared with 142,181.41 ms for the single fresh M27 warm invocation and 1,105.84 ms in fresh Datalevin. M28 is 165.9 times faster than M27 on this holdout. Its four warm measurements range from 795.87 to 961.13 ms and the maximum warm physical footprint is 64.1 MiB, compared with 304.6 MiB in M27 and 1,351.0 MiB in Datalevin. The same typed path returns all nineteen exact groups. This case exercises duplicate elimination at the merge boundary. The independent logical oracle retains 250,496 of one million source rows.

### In-memory controls

All fresh M27 and M28 in-memory direct controls still complete the native fused path. At 32,768 readings, the candidate-to-baseline warm median latency ratios span 0.985 to 1.091, with a maximum increase of 0.23 ms. At 100,000 readings, the ratios span 0.999 to 1.035. At 1M readings, shared-ranks, held-out-gate and region-ranks span 0.996 to 1.029. These points preserve the original bounded hash-table route and the unique-input reducer.

The separate native-only follow-up alternates engine order every other trial and uses four independent processes per engine and case. It measures 24 warm calls per engine at 32,768 readings and 20 at 1M, with overlapping warm ranges on all five cases. The percentage changes below use unrounded warm medians.

| Scale | Case | M27 median ms | M28 median ms | Change |
|---:|---|---:|---:|---:|
| 32,768 | Held-out gate | 2.726 | 2.542 | −6.77% |
| 32,768 | Shared ranks | 2.759 | 2.742 | −0.62% |
| 1,000,000 | Held-out gate | 56.589 | 56.097 | −0.87% |
| 1,000,000 | Shared ranks | 57.517 | 57.583 | +0.12% |
| 1,000,000 | Region ranks | 103.077 | 104.447 | +1.33% |

The original million-reading projection control had two warm calls per engine and showed a higher candidate median (124.42 to 150.04 ms, +20.6%). A dedicated alternating projection-only follow-up gives 96.93 to 103.84 ms (+7.13%) over sixteen warm calls per engine, with overlapping ranges (94.97–149.88 and 96.40–156.99 ms) and maximum warm footprint of 1,259.5 and 1,269.1 MiB. Both native versions used their original bulk fused projection route and were slower than Datalevin's 50.93 ms original control median. The aggregate controls and the projection-only measurements are preserved independently in [interleaved.csv](results/2026-12-18/m28/interleaved.csv) and [projection-interleaved.csv](results/2026-12-18/m28/projection-interleaved.csv).

### Physical work

The archived [M27 owner-witnesses trace](results/2026-12-18/m27/m27-stress-trace.edn) reports 260,184,571 bytes written by boxed spill over 923,076 input rows. M28 writes 108,392,444 bytes, a 58.3% reduction in spill traffic. The smaller serialized records and native run merging remove the managed per-basis-row representation from the fallback.

The [untimed trace](results/2026-12-18/m28/trace-stress.edn) shows the failed hash-table pass accepted 196,608 rows in each query. Both had 19 groups and the distinct table reached 262,144 buckets at a 75% load limit. The initial reducer allocated 12,583,056 native scratch bytes and released that scratch before replaying the pinned source. The typed spill projector and reducer then allocated 131,200 scratch bytes, with the charged run buffer peaking at 8,323,002 bytes. The remaining spill budget covers merge input and output buffering and fixed bookkeeping.

| Counter | Owner witnesses | Cross-run witnesses |
|---|---:|---:|
| Input basis rows | 923,076 | 1,000,000 |
| Unique basis rows | 923,076 | 250,496 |
| Initial runs | 25 | 27 |
| Merge outputs | 4 | 4 |
| Simultaneous merge inputs | 8 | 8 |
| Total records written / read | 2,745,936 | 2,001,984 |
| Bytes written | 108,392,444 | 76,022,957 |
| Merge head comparisons | 9,067,593 | 10,556,822 |

All 749,504 duplicate suppressions in the holdout happened across initial runs. Each of the four merge outputs can contain at most 250,496 distinct records, so the 2,001,984 records written across all initial and merged files require at least 1,000,000 records written in the initial runs. The initial run files cannot contain more records than the original input. This proves the run-local sorting step retained every input row and the merge performed the complete deduplication.

## Workloads and oracle

All queries use the original Datalevin and Javelin column stores from M27. The immutable stores, corpus and prior expected relations were verified against their earlier hashes. The 32,768, 100,000 and 1,000,000 reading fixtures cover a small repeated basis, a larger in-memory basis and a genuinely oversized basis.

| Case | Basis and purpose |
|---|---|
| Shared ranks | Repeated two-field basis obtained through the original branch query. |
| Held-out gate | Unique source control that retains reader identity. |
| Region ranks | Independent typed join with count-only string input. |
| North ranks | Selective typed join with a repeated tag/rank basis. |
| Owner witnesses | Tag, rank, units and owner, retaining 30,247 / 92,307 / 923,076 keys. The 1M case exceeds the in-memory capacity. |
| Cross-run witnesses | Independent typed join with tag, rank, owner and region, retaining 32,768 / 100,000 / 250,496 keys. The 1M source contains 749,504 repeated logical tuples and exceeds the four-field in-memory capacity. |
| Skewed regions | Asymmetric repeated groups through a compiled logical filter and arithmetic. |
| With witness | Prepared unique branch control. |
| Projection | Non-aggregate compiled control. |

The [cross-run workload](typed-spill-workload.edn) and its full expected relations were defined before production source freeze, independently from the spill engine implementation. The [oracle](typed_spill_oracle.py) reads the original binary fact streams, explicitly constructs the four-field basis, removes duplicate tuples and computes exact group sums and counts. The existing [M27 aggregate oracle](distinct_aggregation_oracle.py) and [M26 fact oracle](liveness_facts_oracle.py) provide the other answer relations. Every scored invocation checks complete answers against those files, including requested ordering. Prepared operations include preparation time separately. The native executable replays each case following the timed invocations to identify the actual operator route, including capacity retry and successful typed spill.

The scores compare the frozen M28 executable to the verified frozen M27 executable and original Datalevin checkout. The measurement host and runtime match M27 (Apple M4 Pro, 24 GiB, Jank 0.1-alpha at `-O 3` and GraalVM 25.0.2). Each independent process opens its store and runs one first query followed by warm iterations. The runner records process physical footprint during each invocation, sampled every 10 ms and at completion. Managed allocations are measured separately through BDWGC counters where available. The native spill trace records charged run-buffer high-water bytes, caller scratch, bytes written, run count and merge work without instrumenting timed queries. Decoder/output buffers and native merge state are bounded by the configured budget.

## Full timing matrix

Each cell shows warm median and range in milliseconds, followed by maximum warm process physical footprint in MiB. The starred M27 owner-witnesses sample is the archived warm measurement. Its immutable corpus, stores, oracle and executable were verified against their previously sealed hashes. The fresh M27 cross-run-witness stress arm has one warm sample. Fresh M28 and Datalevin direct stress each have four warm samples per case. Prepared stress was scored on M28 and Datalevin, with M27 coverage of the oversized forms in direct mode.

| Scale | Mode | Case | M27 | M28 | Datalevin |
|---:|---|---|---:|---:|---:|
| 32,768 | direct | cross-run-witnesses | 5.28 [4.63–7.33] / 52.0 | 5.37 [4.82–6.14] / 52.2 | 35.43 [29.76–49.16] / 786.3 |
| 32,768 | direct | heldout-gate | 2.55 [2.42–4.42] / 48.0 | 2.79 [2.54–3.02] / 48.0 | 41.94 [36.07–61.33] / 789.0 |
| 32,768 | direct | north-ranks | 3.76 [3.55–5.32] / 54.1 | 3.70 [3.50–4.05] / 54.1 | 11.52 [7.68–19.60] / 759.2 |
| 32,768 | direct | owner-witnesses | 5.28 [4.11–6.73] / 52.2 | 5.22 [4.33–5.71] / 52.2 | 31.43 [19.24–36.66] / 766.9 |
| 32,768 | direct | projection | 3.42 [3.07–6.85] / 104.0 | 3.49 [3.19–3.94] / 98.8 | 5.74 [3.75–7.53] / 785.4 |
| 32,768 | direct | region-ranks | 3.83 [3.65–5.49] / 50.2 | 4.01 [3.88–4.22] / 50.2 | 22.53 [20.19–28.11] / 815.2 |
| 32,768 | direct | shared-ranks | 2.71 [2.58–4.42] / 54.0 | 2.90 [2.61–3.32] / 54.0 | 42.29 [35.56–75.44] / 816.5 |
| 32,768 | direct | skewed-regions | 5.55 [4.93–6.75] / 49.9 | 5.40 [5.17–6.70] / 50.2 | 50.14 [44.30–65.81] / 782.4 |
| 32,768 | prepared | region-ranks | 3.83 [3.73–5.22] / 50.2 | 3.85 [3.57–5.50] / 50.1 | 24.24 [17.77–28.87] / 787.8 |
| 32,768 | prepared | shared-ranks | 2.58 [2.45–4.29] / 54.0 | 2.55 [2.46–3.15] / 53.9 | 40.01 [32.70–64.40] / 811.2 |
| 32,768 | prepared | with-witness | 3.05 [2.68–4.44] / 49.1 | 2.94 [2.73–3.30] / 49.1 | 45.23 [40.10–64.87] / 762.9 |
| 100,000 | direct | cross-run-witnesses | 16.98 [15.22–19.05] / 52.1 | 17.46 [16.69–17.94] / 52.1 | 149.47 [131.53–200.01] / 784.3 |
| 100,000 | direct | heldout-gate | 6.50 [6.45–8.15] / 48.1 | 6.53 [6.43–7.09] / 48.0 | 95.31 [78.73–129.32] / 800.2 |
| 100,000 | direct | owner-witnesses | 15.27 [15.04–16.89] / 52.1 | 15.26 [14.47–15.93] / 52.2 | 91.97 [76.62–103.40] / 759.0 |
| 100,000 | direct | region-ranks | 10.91 [10.63–12.40] / 50.2 | 11.08 [10.90–11.63] / 50.1 | 59.48 [53.23–62.88] / 812.2 |
| 100,000 | direct | shared-ranks | 6.64 [6.44–8.44] / 54.1 | 6.88 [6.45–7.00] / 54.0 | 87.29 [75.03–105.33] / 790.6 |
| 1,000,000 | direct | cross-run-witnesses | 142,181.41 [142,181.41–142,181.41] / 304.6 | 857.09 [795.87–961.12] / 64.1 | 1,105.84 [1,038.67–1,215.79] / 1,351.0 |
| 1,000,000 | direct | heldout-gate | 55.41 [54.59–55.65] / 48.0 | 56.52 [56.14–56.67] / 48.1 | 770.06 [728.75–829.74] / 1,337.2 |
| 1,000,000 | direct | owner-witnesses | 80,852.45 [80,852.45–80,852.45] / 320.8* | 895.87 [863.25–1,042.86] / 63.5 | 1,511.89 [1,309.76–1,742.40] / 1,455.5 |
| 1,000,000 | direct | projection | 124.42 [96.83–152.00] / 1,217.7 | 150.04 [148.82–151.26] / 1,223.5 | 50.93 [44.97–56.88] / 931.5 |
| 1,000,000 | direct | region-ranks | 100.66 [98.38–101.33] / 50.2 | 103.61 [103.17–104.70] / 50.2 | 331.20 [317.58–356.14] / 932.7 |
| 1,000,000 | direct | shared-ranks | 58.10 [57.18–61.13] / 54.1 | 57.85 [57.03–65.73] / 54.0 | 681.83 [662.25–703.33] / 1,105.1 |
| 1,000,000 | prepared | cross-run-witnesses | — | 577.66 [576.22–579.11] / 64.2 | 634.88 [632.56–637.20] / 1,264.6 |
| 1,000,000 | prepared | owner-witnesses | — | 633.14 [630.69–635.60] / 62.6 | 1,014.61 [907.46–1,121.77] / 1,418.8 |

The separate [allocation archive](results/2026-12-18/m28/allocation.csv) measures cumulative managed allocation using BDWGC. Native scratch and peak residency are recorded separately. Across all eight matched in-memory allocation controls, the M28/M27 median allocated bytes differ by less than 0.3%. The million-reading M28 stress warm allocation medians were 51,447,944 bytes with two collections for owner-witnesses, and 24,133,672 bytes with one collection for cross-run-witnesses. These are separate diagnostic invocations and are excluded from the primary latency table.

The [full latency archive](results/2026-12-18/m28/latency.csv) contains 547 rows (545 fresh measurements plus the two original cold/warm M27 owner-witnesses rows). The [allocation archive](results/2026-12-18/m28/allocation.csv) contains 144 rows. The alternating aggregate and projection-only follow-up archives contain 256 and 40 rows, respectively. Corresponding `*.traces.log` files preserve the complete per-process timing and route records. [Build identities](results/2026-12-18/m28/builds.csv), [source manifest](results/2026-12-18/m28/m28-src.SHA256SUMS) and [artifact hashes](results/2026-12-18/m28/archive.SHA256SUMS) identify the executed source and archived evidence. Logs normalize checkout and OS scratch paths and trailing whitespace while preserving timings, counters and event order.

The first combined-workload pilot failed parsing the EDN corpus before any timing because a prior workload had a leading comment. After rebuilding and verifying the vector of case IDs, the frozen scored binary ran normally. The Datalevin 32,768/100,000 wrapper later exited while transitioning between completed segments due to an edit of its local shell script. All 22 independent process traces contained `done`, and their 100 timing rows were verified and retained. The million and later stages resumed separately. Neither recovery overlaps timed processes or replaces a completed measurement.

## Verification

The original `script/test-jank` call list was partitioned into six isolated shards. All 112 calls (106 Jank tests), the recovery driver and the additional 100-seed all-disk properties passed. The [QA archive](results/2026-12-18/m28/qa-verified.log) verifies exact call order and coverage. The first sandboxed attempt returned an LMDB file-locking `EPERM` error before disk-backed tests could proceed. The entire suite ran again with normal OS file locking. An independently generated call list verifies that concatenating the shards reproduces the complete suite, including the recovery AOT executable. A separate 100-seed all-disk compiler property sweep checks direct and prepared execution against independent models across before/after/compacted and retained snapshots. The generated large string join now also forces typed spilling on two unrelated aggregate forms under a low spill budget and verifies every result and observed basis count. Focused tests cover duplicate basis values across run boundaries, equal borrowed strings at different addresses with embedded NUL, signed extreme integers, arithmetic, count-only variables, `:with`, grouped and ungrouped results, offset/limit and count windows, capacity and cleanup on exceptional paths.

## Reproducing the comparison

Restore the M27 stores and original Datalevin checkout using the [M27 reproduction](distinct-aggregation.md#reproducing-the-comparison). Use the sealed M27 benchmark binary if it is still available. A source rebuild can use the original M27 driver from revision `43921e01` and an independent build directory. Build M28 from the reviewed source and verify both source manifests against the archived evidence before scoring.

```sh
root="$PWD"
bench="$root/benchmarks/relations"
fixtures="$root/target/jank/m28/sol"
work="$root/target/jank/relations-m28"
mkdir -p "$work/m27" "$work/m27-driver" "$work/m27-bin" "$work/m28-bin"
git archive 43921e01 src | tar -xf - -C "$work/m27"
git show 43921e01:benchmarks/relations/query_bench.jank > "$work/m27-driver/query_bench.jank"
(cd "$work/m27/src" && shasum -a 256 -c "$bench/results/2026-12-18/m27/m27-src.SHA256SUMS")
(cd src && shasum -a 256 -c "$bench/results/2026-12-18/m28/m28-src.SHA256SUMS")
# Preserve the original M27 driver, even if the current driver knows M28's new route.
XDG_CACHE_HOME="$work/m27-bin/cache" jank -O 3 --module-path "$work/m27/src:$work/m27-driver" \
  --target-dir "$work/m27-bin" --build-dir "$work/m27-bin/quick" \
  -I "$root/target/jank/dlmdb/libraries/liblmdb" -L "$root/target/jank" -l dlmdb -l z \
  --name query-bench compile query-bench
JANK_CACHE_HOME="$work/m28-bin/cache" script/build-jank-benchmark relations "$root/src" "$work/m28-bin"
for n in 32768 100000 1000000; do
  python3 -B "$bench/typed_spill_oracle.py" "$fixtures/data-$n" \
    "$fixtures/data-$n/cross-run-witnesses.edn"
done
python3 - "$bench" "$work/combined.edn" <<'PYTHON'
from pathlib import Path
import sys
bench, dest = map(Path, sys.argv[1:])
parts = []
for filename in ("liveness-workload.edn", "distinct-aggregation-workload.edn",
                 "typed-spill-workload.edn", "workload.edn"):
    text = (bench / filename).read_text().strip()
    parts.append(text[text.index("[") + 1:-1])
dest.write_text("[" + "\n".join(parts) + "]\n")
PYTHON
```

Run each segment on its own, without concurrent tests or builds. The archived M27 million-row owner-witness baseline is already present in [M27's raw latency table](results/2026-12-18/m27/latency.csv). The exact benchmark runner commands for the fresh measurements follow. Set `datalevin` to the original Datalevin checkout restored by the M27 reproduction.

```sh
run_matrix() {
  n=$1 label=$2
  shift 2
  python3 -B "$bench/run.py" --baseline "$work/m27-bin/query-bench" \
    --candidate "$work/m28-bin/query-bench" --baseline-label m27 --candidate-label m28 \
    --datalevin "$datalevin" --scale "$n" --data "$fixtures/data-$n" \
    --workload "$work/combined.edn" --output "$work/$label-$n" "$@"
}
for engine in m27 m28 datalevin; do
  run_matrix 32768 "$engine" --arms "$engine" --modes direct \
    --cases shared-ranks heldout-gate region-ranks north-ranks owner-witnesses cross-run-witnesses \
    --trials 2 --iterations 4
  run_matrix 100000 "$engine" --arms "$engine" --modes direct \
    --cases shared-ranks heldout-gate region-ranks owner-witnesses cross-run-witnesses \
    --trials 2 --iterations 3
  run_matrix 1000000 "$engine-main" --arms "$engine" --modes direct \
    --cases shared-ranks heldout-gate region-ranks --trials 2 --iterations 2
done
run_matrix 1000000 m27-stress --arms m27 --cases cross-run-witnesses \
  --trials 1 --iterations 1 --modes direct
for engine in m28 datalevin; do
  run_matrix 1000000 "$engine-stress" --arms "$engine" \
    --cases owner-witnesses cross-run-witnesses --trials 2 --iterations 2 --modes direct
done
run_matrix 32768 prepared --all-prepared --modes prepared \
  --cases shared-ranks region-ranks with-witness --trials 2 --iterations 4
run_matrix 1000000 prepared-stress --arms m28 datalevin --all-prepared --modes prepared \
  --cases owner-witnesses cross-run-witnesses --trials 1 --iterations 2
run_matrix 32768 holdout --cases skewed-regions --trials 2 --iterations 3 --modes direct
run_matrix 32768 projection-control --cases projection --trials 2 --iterations 4 --modes direct
run_matrix 1000000 projection-control --cases projection --trials 1 --iterations 2 --modes direct
run_matrix 32768 allocation --arms m27 m28 --cases shared-ranks heldout-gate region-ranks north-ranks owner-witnesses \
  --trials 2 --iterations 5 --modes direct --allocation
run_matrix 1000000 allocation --arms m27 m28 --cases shared-ranks heldout-gate region-ranks \
  --trials 1 --iterations 2 --modes direct --allocation
run_matrix 1000000 allocation-stress --arms m28 --cases owner-witnesses cross-run-witnesses \
  --trials 1 --iterations 2 --modes direct --allocation
# Independent interleaved follow-up (the runner reverses arm order every other trial).
run_matrix 32768 interleaved --arms m27 m28 --cases heldout-gate shared-ranks \
  --trials 4 --iterations 6 --modes direct
run_matrix 1000000 interleaved --arms m27 m28 --cases shared-ranks region-ranks heldout-gate \
  --trials 4 --iterations 5 --modes direct
run_matrix 1000000 projection-interleaved --arms m27 m28 --cases projection \
  --trials 4 --iterations 4 --modes direct
```

A separate route and physical-work diagnostic records the input rows observed before capacity failure and the full native spill stage.

```sh
case "$(uname -s)" in
  Darwin) library="$root/target/jank/libdlmdb.dylib" ;;
  *) library="$root/target/jank/libdlmdb.so" ;;
esac
trace="$work/trace"
mkdir -p "$trace"
XDG_CACHE_HOME="$trace/cache" jank -O 3 --module-path "$root/src" \
  --target-dir "$trace" --build-dir "$trace/quick" \
  -I "$root/target/jank/dlmdb/libraries/liblmdb" -l "$library" \
  run "$bench/typed_spill_trace.jank" -- \
  "$fixtures/data-1000000" "$work/combined.edn" direct owner-witnesses cross-run-witnesses
```
