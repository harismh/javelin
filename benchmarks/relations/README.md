# Compiled Datalog relations

This comparison uses the same public Datalog forms on Javelin M17 at
`bebafad4`, M18, and original Datalevin at `fc56446e`. The
[query corpus](workload.edn) and [deterministic fixture generator](prepare.py)
were frozen before tuning. An independent Python model uses the fixture's
rows and reference relationships to derive each complete answer. Every
pass checks it, including distinctness and the requested order.

See the [M19 late-materialization comparison](late-materialization.md),
the [M20 result-materialization comparison](result-materialization.md),
and the [M21 bulk projection experiment](bulk-projection.md)
for the same queries at three input sizes. The [M22 typed negation
comparison](negation.md) reuses those fixtures to measure negative clauses.
The [M23 disjunction study](disjunction.md) measures overlapping branches,
correlated references and the nested negation that fell back in M22.
The [M24 composition study](composition.md) follows new bindings from
disjunctions into joins, projections and a held-out grouped aggregate.
The [M25 dependency study](dependencies.md) removes `:with` from that
aggregate and tests when the compiler can safely skip duplicate removal.
The [M26 branch-liveness study](liveness.md) prunes hidden branch outputs
and tests two sealed queries and controls that require exact multiplicity.
The [M27 typed distinct aggregation study](distinct-aggregation.md)
moves exact logical-basis deduplication into the typed aggregate reducer.
The [M28 typed spill study](typed-spilling.md) extends that reducer to
oversized exact aggregates using bounded native sorted runs.

## Workload

The measurements used a Mac16,8 with Apple M4 Pro, 24 GiB RAM, and
macOS 27.0.1 (26A434). Both Javelin builds used jank 0.1-alpha at `-O 3`.
Datalevin used GraalVM Community Edition 25.0.2.

The main fixture has 32,768 readings, 128 people, 4 groups and 128,939
facts. Reading ranks and labels repeat. Every thirteenth reading lacks
units. The ordered window breaks rank ties by entity ID. The held-out
case adds a reference hop through people to their groups.

| Case | What it measures |
| --- | --- |
| Projection | Interval-filtered integer projection |
| Duplicates | The same interval with a repeated string projection |
| Filtered join | A reference join with filters on both endpoints and a required field |
| Join window | A directed join with complete ordering, offset and a limit |
| Held-out chain | A two-edge reference chain and a separate interval filter |
| Indexed point | A unique string tuple lookup on a row-backed snapshot |
| Negation control | A query that detects absent units through Datalog negation |

Javelin's scan and join arms open the same immutable typed columns from
canonical input. The indexed control loads the corresponding Javelin
row store in memory. Original Datalevin loads the same facts into its
own ordinary indexed disk store. These are comparable logical workloads
using each engine's local storage representation. JVM result caching
and background sampling are disabled. The diagnostic checks record actual
Javelin execution after timing, separately from `d/explain` estimates.
Datalevin is a behavior and speed control and uses its own planner.
This harness does not classify its internal operator routes.

Each engine, case, mode and trial starts a fresh process. The first
invocation is recorded separately from two later calls on the same
snapshot. Timings exclude process startup and native binary compilation.
The OS filesystem cache stays in place. The prepared arm records time
spent in public `prepare-q` before invoking the returned operation. Some
planning can still happen during invocation. Original Datalevin ordered
relations are fully realized inside the timer. Unordered results retain
their native set representation. Store setup and independent result
checks are outside the timer. Physical footprint is sampled at invocation
boundaries and every 10 ms during execution. Sampling is coarse for
one-row lookups.

The first trial runs M17, M18 and Datalevin in that order for each
case and mode. The second uses Datalevin, M18 and M17. Independent
answer verification and route diagnostics follow invocation timing.

## Results

All **180 timed invocations** returned the independent expected answer.
The test-only route probe ran after timing in each Javelin process. All
16 eligible M18 direct or prepared processes used compiled projection. The
two indexed point processes used unique lookup, and the two negation
processes used the general evaluator. M17 used the general evaluator
for all six relation cases, with or without preparation. The point
control used unique lookup in both versions.

M18 reduces warm direct latency by **3.3–7.4×** across the five compiled
cases. The held-out two-hop chain improves **5.2×**, and the ordered join
window rises from about **1.04 to 7.17 queries/s** in serial, based on
reciprocals of median warm latency. Datalevin is faster on every warm
relation case in this fixture. M18 has the faster first filtered join
in both modes and the faster direct indexed point lookup. The point
uses different storage representations and takes only a few microseconds
in Javelin, so its individual timing differences are noisy.

Medians below are in milliseconds except for footprint. Each cell lists
**M17 / M18 / original Datalevin**. First calls have two observations per
arm. Warm latency and the sampled per-call peak footprint each have
four. Footprint is for the whole process, including the runtime. It
does not measure query-owned allocations.

| Direct query | Result rows | First call (ms) | Warm (ms) | Warm peak (MiB) |
| --- | ---: | ---: | ---: | ---: |
| Projection | 20,678 | 571.4 / 147.2 / 44.5 | 479.1 / 143.9 / 6.4 | 118.3 / 95.4 / 753.2 |
| Duplicates | 19 | 1293.1 / 127.1 / 79.5 | 904.9 / 122.5 / 16.3 | 68.8 / 39.7 / 757.2 |
| Filtered join | 4,773 | 284.4 / 37.1 / 78.6 | 205.3 / 35.5 / 15.2 | 87.8 / 51.3 / 755.5 |
| Join window | 128 | 1048.0 / 141.4 / 132.1 | 960.7 / 139.5 / 32.7 | 86.3 / 39.7 / 734.9 |
| Held-out chain | 14,877 | 864.6 / 146.9 / 121.6 | 765.1 / 147.3 / 19.2 | 113.0 / 80.9 / 748.8 |
| Indexed point | 1 | 0.324 / 0.567 / 21.568 | 0.003 / 0.003 / 0.978 | 406.1 / 406.2 / 755.9 |
| Negation | 2,296 | 639.6 / 634.1 / 150.4 | 641.1 / 639.3 / 45.3 | 51.9 / 52.7 / 743.5 |

| Prepared query | Preparation (ms) | First execution (ms) | Warm (ms) | Warm peak (MiB) |
| --- | ---: | ---: | ---: | ---: |
| Projection | 0.322 / 0.155 / 3.569 | 565.1 / 139.7 / 41.9 | 484.4 / 140.9 / 6.3 | 117.3 / 95.4 / 763.2 |
| Filtered join | 0.038 / 0.061 / 3.761 | 284.7 / 36.7 / 71.7 | 202.9 / 34.5 / 12.8 | 87.8 / 52.2 / 769.7 |
| Join window | 0.027 / 0.322 / 5.006 | 1055.9 / 144.2 / 126.0 | 948.0 / 140.9 / 32.2 | 86.3 / 39.7 / 756.2 |

For example, warm direct join-window observations span 929.7–988.7 ms
on M17, 135.2–144.1 ms on M18, and 25.0–35.9 ms on Datalevin. This is
one fixture size on one host. The results quantify the cost of these
public queries on the listed storage paths and do not establish scaling
or retained heap per query.

[Per-invocation measurements and routes](results/2026-12-17/runs.csv),
[build identities](results/2026-12-17/builds.csv), and
[frozen corpus checksums](results/2026-12-17/corpus.SHA256SUMS).

## Reproduce

From the repository root with jank, DLMDB, Clojure CLI and a JDK:

```sh
work="$PWD/target/jank/relations-repro"
mkdir -p "$work/m17" "$work/m18" "$work/datalevin"
git archive bebafad4 src | tar -xf - -C "$work/m17"
git archive dc2d8fe6 src | tar -xf - -C "$work/m18"
git archive fc56446e29e0384e4ce5e373c29b6c524c263255 | tar -xf - -C "$work/datalevin"

bench="$PWD/benchmarks/relations"
cp "$bench/workload.edn" "$work/"
git show dc2d8fe6:benchmarks/relations/prepare.py > "$work/prepare.py"
python3 -B "$work/prepare.py" "$work/data"
(cd "$work" && shasum -a 256 -c "$bench/results/2026-12-17/corpus.SHA256SUMS")
script/jank-import "$work/data/facts.bin" "$work/data/schema.tsv" "$work/data/columns"
driver="$PWD/benchmarks/relations/datalevin.clj"
(cd "$work/datalevin" && clojure -T:build compile-java)
(cd "$work/datalevin" && clojure -M:dev "$driver" load "$work/data" "$work/data/datalevin")

script/build-jank-benchmark relations "$work/m17/src" "$work/m17-bin"
script/build-jank-benchmark relations "$work/m18/src" "$work/m18-bin"
python3 -B benchmarks/relations/run.py \
  --baseline "$work/m17-bin/query-bench" --candidate "$work/m18-bin/query-bench" \
  --datalevin "$work/datalevin" --data "$work/data" --output "$work/results"
```

To check the M18 source identity against the archived manifest digest,
run this in the same shell:

```sh
(cd "$work/m18/src" && find . -type f | LC_ALL=C sort | xargs shasum -a 256) | shasum -a 256
```
