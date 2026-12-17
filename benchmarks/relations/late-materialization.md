# M19 late materialization

The comparison uses the five eligible typed Datalog forms frozen for
[M18](README.md). It compares Javelin M18 at `dc2d8fe6`, M19, and original
Datalevin at `fc56446e`. The input contains 32,768, 100,000, or
1,000,000 readings and the same 128 people and four groups at each scale.
The three datasets contain 128,939, 392,695, and 3,923,464 facts.
The generator streams fact and oracle files. The 32,768-reading facts and
answers match the archived M18 corpus byte-for-byte.

Both Javelin versions open the same immutable typed columns for the scan
and join queries. The point control uses the small fixture in a Javelin
in-memory row store. Original Datalevin uses the same facts in its ordinary
indexed disk store with query caching and background sampling disabled.
The native binaries use jank 0.1-alpha at `-O 3`. The host is a Mac16,8
with an Apple M4 Pro, 24 GiB RAM, and macOS 27.0.1 (26A434). The JVM is
GraalVM CE 25.0.2.

Each engine/case/mode/trial starts a fresh process and records one first
invocation and two subsequent invocations. Trial one runs M18, M19 and
Datalevin per case. Trial two reverses the engine order. All three scales
use direct queries. At 32,768 readings the matrix also includes three
prepared cases, the indexed point, and the negation control. Preparation
is measured separately. Timing excludes process startup, seeding, oracle
load, and answer checks. The operating system cache stays in place.

The harness verifies every result against the independent Python oracle. For
unordered results it checks equal cardinality and membership of each
unique expected row without constructing a second result set. For the
window, it checks exact order, offset and limit with an entity tie-breaker.
The fixture's repeated string labels test projection distinctness.
Test-only wrapping checks the actual native route in a separate,
fully verified query after the timed invocations. Scratch is checked for
leftover spill files.

Active footprint is the peak sampled for a process at invocation
boundaries and every 10 ms during the call. It includes the runtime,
resident storage and output, plus any retained heap from setup, oracle
loading or earlier calls in the process. Answer checks and route
diagnostics run outside active sampling. Tiny point queries usually have
boundary samples alone. The separate allocation diagnostic counts
process-wide BDWGC allocated bytes and collections across each invocation,
including allocations later reclaimed. It measures Javelin's managed heap.
Native `malloc` and mapped regions contribute to footprint separately.

## Results

All **360 timed invocations** matched the independent oracle. M19 used
fused projection in all **36 eligible processes** across the two trials,
including the prepared and two-hop chain cases. Both controls kept their
existing routes. M18 used ordinary compiled projection for every eligible
process.

Warm direct median latency improved **7.3–62.2×** at 32,768 readings,
**8.5–69.4×** at 100,000, and **5.6–71.0×** at 1,000,000. The largest
gains are on the 19-row distinct projection and the 128-row ordered
window. M19 beats original Datalevin on both at all three sizes. The
million-reading projection, filtered join and two-hop chain remain faster
on Datalevin in warmed calls. The same chain was originally held out of
M18 tuning and was included in M19's preflight.

Each three-value cell gives **M18 / M19 / original Datalevin**. First
invocation medians use two calls per arm and warm medians use four.
Footprint is the median of those four per-call sampled peaks.

| Readings | Query and mode | Output rows | First (ms) | Warm (ms) | Warm M18/M19 | Warm peak (MiB) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 32,768 | Projection direct | 20,678 | 157.9 / 7.6 / 43.9 | 158.1 / 8.8 / 7.5 | 17.90× | 108.0 / 98.9 / 751.0 |
| 32,768 | Projection prepared | 20,678 | 154.5 / 6.7 / 41.2 | 162.4 / 7.2 / 7.0 | 22.50× | 107.9 / 97.3 / 762.4 |
| 32,768 | Duplicates direct | 19 | 127.8 / 2.2 / 81.2 | 122.7 / 2.3 / 20.7 | 53.37× | 39.7 / 51.9 / 757.5 |
| 32,768 | Filtered join direct | 4,773 | 41.9 / 3.8 / 86.3 | 34.8 / 4.7 / 15.8 | 7.33× | 64.6 / 50.4 / 743.4 |
| 32,768 | Filtered join prepared | 4,773 | 36.8 / 3.9 / 75.4 | 33.9 / 4.5 / 15.9 | 7.54× | 64.4 / 50.4 / 745.9 |
| 32,768 | Join window direct | 128 | 154.4 / 2.6 / 120.9 | 153.8 / 2.5 / 33.9 | 62.22× | 39.7 / 39.9 / 769.9 |
| 32,768 | Join window prepared | 128 | 149.1 / 2.5 / 114.3 | 150.9 / 2.4 / 29.2 | 63.74× | 39.7 / 39.9 / 771.5 |
| 32,768 | Held-out chain direct | 14,877 | 151.1 / 7.0 / 101.0 | 151.2 / 6.9 / 24.5 | 21.98× | 94.1 / 77.2 / 782.6 |
| 32,768 | Indexed point direct | 1 | 0.553 / 0.066 / 20.896 | 0.004 / 0.003 / 1.034 | 1.33× | 406.1 / 407.7 / 767.8 |
| 32,768 | Negation direct | 2,296 | 625.8 / 740.0 / 237.0 | 632.6 / 671.1 / 66.1 | 0.94× | 51.6 / 52.8 / 731.7 |
| 100,000 | Projection direct | 63,106 | 503.5 / 37.7 / 70.1 | 520.5 / 42.8 / 8.3 | 12.17× | 265.2 / 195.8 / 766.5 |
| 100,000 | Duplicates direct | 19 | 399.3 / 7.9 / 136.0 | 393.5 / 6.0 / 35.0 | 65.46× | 39.7 / 51.9 / 770.2 |
| 100,000 | Filtered join direct | 14,563 | 120.4 / 13.8 / 158.9 | 116.3 / 13.6 / 22.4 | 8.55× | 94.6 / 78.1 / 766.9 |
| 100,000 | Join window direct | 128 | 453.2 / 7.6 / 191.5 | 466.1 / 6.7 / 68.7 | 69.43× | 39.7 / 40.0 / 749.7 |
| 100,000 | Held-out chain direct | 45,400 | 482.5 / 42.2 / 216.2 | 524.2 / 34.0 / 55.9 | 15.40× | 214.1 / 160.7 / 742.0 |
| 1,000,000 | Projection direct | 631,067 | 5,646.1 / 590.5 / 208.4 | 5,455.6 / 976.0 / 59.4 | 5.59× | 2,147.3 / 1,534.4 / 897.1 |
| 1,000,000 | Duplicates direct | 19 | 4,215.9 / 72.8 / 1,757.5 | 4,006.7 / 56.4 / 269.9 | 71.02× | 39.7 / 51.9 / 734.6 |
| 1,000,000 | Filtered join direct | 145,632 | 1,487.9 / 148.1 / 321.3 | 1,243.1 / 158.8 / 139.5 | 7.83× | 600.9 / 404.6 / 793.0 |
| 1,000,000 | Join window direct | 128 | 4,297.5 / 72.2 / 789.5 | 4,497.2 / 64.4 / 514.8 | 69.78× | 39.7 / 40.0 / 922.7 |
| 1,000,000 | Held-out chain direct | 453,973 | 5,912.9 / 362.1 / 712.7 | 5,545.0 / 799.2 / 335.0 | 6.94× | 1,800.6 / 1,212.5 / 976.5 |

Public preparation medians at 32,768 readings, in the same engine order,
were 0.171 / 0.051 / 3.684 ms for projection, 0.058 / 0.062 / 4.280 ms
for the filtered join, and 0.065 / 0.061 / 7.320 ms for the window.

### Variance and footprint

The million-reading projection emitted 631,067 rows. M19's warm calls
spanned **408.2–1,557.1 ms**, with one shorter and one longer call in each
trial. M18 spanned 5,196.9–6,748.8 ms. The two-hop chain also remains
sensitive to output ownership and collection. These small samples describe
the observed spread. They do not establish tail percentiles. In steady
calls at that size, M19's projection and two-hop chain take less active
footprint than M18 and more than Datalevin.

The distinct projection's active footprint rises from **39.7 to 51.9
MiB** at every scale despite returning 19 values. At the default budget,
its native one-field distinct table reserves 524,288 buckets, or 12 MiB
plus 48 bytes for metadata. Those allocations are outside BDWGC's counters.
The indexed control remains a microsecond-scale operation. The unsupported
negation control keeps the general evaluator. Its warm median was 6.1%
slower (632.6 to 671.1 ms), with overlapping observed ranges of
625.8–669.9 and 636.1–850.3 ms.

[Per-invocation latency and footprint](results/2026-12-17/m19/latency.csv)
· [Input checksums](results/2026-12-17/m19/corpus.SHA256SUMS)
· [Scored driver checksums](results/2026-12-17/m19/drivers.SHA256SUMS)

## Managed allocation

A separate diagnostic used one process per engine, workload and scale.
The table gives medians of the two warm calls as **M18 / M19**. All 90
diagnostic invocations matched the oracle, and all 15 M19 diagnostic
processes used the fused route.

At one million readings, projection allocates **10.51 GB → 367.10 MB**,
and the ordered window **10.81 GB → 7.28 MB**. The two warm M19 projection
calls allocated essentially the same managed bytes, with 14 collections
in the first and one in the second. Their diagnostic times were 1.44 s and
0.39 s. Several million-reading processes emitted BDWGC large-block
warnings. Every scored and diagnostic invocation completed and verified.

| Readings | Query | Allocated MB (decimal) | Collections |
| ---: | --- | ---: | ---: |
| 32,768 | Projection | 338.71 / 12.34 | 10.0 / 0.5 |
| 32,768 | Duplicates | 343.08 / 0.81 | 22.5 / 0.0 |
| 32,768 | Filtered join | 53.67 / 3.61 | 2.5 / 0.5 |
| 32,768 | Join window | 358.95 / 1.00 | 24.5 / 0.0 |
| 32,768 | Held-out chain | 326.74 / 9.90 | 10.5 / 0.5 |
| 100,000 | Projection | 1,038.95 / 39.01 | 12.5 / 1.0 |
| 100,000 | Duplicates | 1,046.56 / 1.23 | 69.5 / 0.0 |
| 100,000 | Filtered join | 164.20 / 9.77 | 5.0 / 0.5 |
| 100,000 | Join window | 1,085.72 / 1.42 | 74.0 / 0.0 |
| 100,000 | Held-out chain | 1,000.49 / 31.02 | 15.0 / 0.5 |
| 1,000,000 | Projection | 10,510.37 / 367.10 | 18.0 / 7.5 |
| 1,000,000 | Duplicates | 10,463.42 / 6.99 | 695.0 / 0.0 |
| 1,000,000 | Filtered join | 1,665.38 / 95.69 | 8.5 / 1.0 |
| 1,000,000 | Join window | 10,814.22 / 7.28 | 755.5 / 0.5 |
| 1,000,000 | Held-out chain | 10,091.01 / 289.59 | 18.5 / 6.0 |

[Per-invocation managed allocation and collection counts](results/2026-12-17/m19/allocation.csv)

## Diagnostic profiles

Separate macOS stack samples cover the 1,000,000-reading warm projection.
The M18 sample had 342 of 346 main-thread samples under scalar row-source
scanning, including 229 under its predicate `every?` path. In the much
shorter pre-final M19 sample, 44 of 45 were under the fused batch consumer
and 37 under output row construction. Vector creation there shows BDWGC
allocation. In this output-heavy case, owning the result remained a
substantial cost after moving scanning and filtering into typed loops.

These samples differ in duration and are diagnostic only. The sampled
M19 invocation took 2.40 s and the next unprofiled invocation in the same
process took 0.43 s. This sample predates the final invalid-offset guard.
The raw stack counts and binary identities are recorded separately.
[Stack counts](results/2026-12-17/m19/profile.csv) · [Build identities](results/2026-12-17/m19/builds.csv)

The reproduction runner adds a stricter post-run M19 route assertion to
the scored runner. It does not change the query driver or timed interval.
The archived rows independently passed that stricter check.
[Runner fingerprints](results/2026-12-17/m19/runner-versions.txt)

## Generated verification

Two final all-disk sweeps of seeds 5000–5099 passed. In each sweep, 94
seeds completed at least one fused query. The first attempt reported a
failure at seed 5008. Its shrink-and-replay step did not reproduce the
failure and discarded the original error details. The saved case replayed
successfully, and an independent diagnostic also passed 100 cases
including repeated runs of 5008. The cause of the original failure is
unknown. The harness now saves the initial case and error before shrinking.

## Reproduce

Run from the repository root with jank, DLMDB, Clojure CLI, and a JDK.
Use a fresh scratch directory for each run.

```sh
root="$PWD"
work="$root/target/jank/relations-m19"
mkdir -p "$work/m18" "$work/m19" "$work/datalevin"
git archive dc2d8fe6 src | tar -xf - -C "$work/m18"
git archive 0e56b488 src | tar -xf - -C "$work/m19"
git archive fc56446e29e0384e4ce5e373c29b6c524c263255 | tar -xf - -C "$work/datalevin"
(cd "$work/datalevin" && clojure -T:build compile-java)

for scale in 32768 100000 1000000; do
  data="$work/data-$scale"
  python3 -B benchmarks/relations/prepare.py "$data" --rows "$scale"
  script/jank-import "$data/facts.bin" "$data/schema.tsv" "$data/columns"
  (cd "$work/datalevin" &&
    clojure -M:dev "$root/benchmarks/relations/datalevin.clj" load "$data" "$data/datalevin")
done

script/build-jank-benchmark relations "$work/m18/src" "$work/m18-bin"
script/build-jank-benchmark relations "$work/m19/src" "$work/m19-bin"

run_relation_comparison() {
  scale=$1 output=$2
  shift 2
  python3 -B benchmarks/relations/run.py \
    --baseline "$work/m18-bin/query-bench" --candidate "$work/m19-bin/query-bench" \
    --baseline-label m18 --candidate-label m19 --datalevin "$work/datalevin" \
    --scale "$scale" --data "$work/data-$scale" --output "$work/$output-$scale" "$@"
}

run_relation_comparison 32768 score
for scale in 100000 1000000; do
  run_relation_comparison "$scale" score --modes direct \
    --cases projection duplicates filtered-join join-window heldout-chain
done
for scale in 32768 100000 1000000; do
  run_relation_comparison "$scale" allocation --allocation --trials 1 --modes direct \
    --cases projection duplicates filtered-join join-window heldout-chain
done
```

Use a separate process for warm stack sampling on macOS.

```sh
python3 -B benchmarks/relations/profile.py "$work/m18-bin/query-bench" \
  "$work/data-1000000" projection "$work/m18-projection.txt" 3
python3 -B benchmarks/relations/profile.py "$work/m19-bin/query-bench" \
  "$work/data-1000000" projection "$work/m19-projection.txt" 1
```

The generated check can be rerun independently of the benchmarks.

```sh
scratch=$(mktemp -d "$PWD/target/jank/m19-properties.XXXXXX")
script/jank -O 3 run test/jank/compiler_properties.jank -- \
  "$scratch" all-disk 5000 100 "$scratch/failure.edn"
```
