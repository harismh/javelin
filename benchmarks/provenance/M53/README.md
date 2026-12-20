# M53 factorized logical provenance

Can one plan answer a query, count the ways to derive each row and explain
which facts contributed? [M53](../../../doc/adr/0065-factorized-provenance.md)
does all three for a subset of positive queries. It runs separately from
the public planner.

With eight tags per post and 16 badges per owner, a query that returns
1,024 posts has 131,072 ways to derive those rows. Keeping the two choices
separate cut median warm execution from **856.056 ms** for ordinary `d/q`
to **28.634 ms**. Packed explanations took **241,478 bytes** against
**603,195 bytes** for a compressed list of derivations. For a union with
less repetition, the list was smaller.

The prototype missed its general performance target. All five STATS-CEB
queries it accepted stayed within 5% of ordinary and prepared execution
by reusing the native weighted tree. On the four M24 and M27 queries it
accepted, the generic evaluator took **72–115 times** as long as `d/q`.

## Plan and retention contract

The compiler returns a guarded logical plan for positive connected trees,
alternatives and supported aggregate bases. It evaluates that same plan in
`answer`, `support` and `symbolic` modes. An answer-only evaluation can reuse an
existing checked native kernel. A symbolic value records logical EAV facts,
products and sums, with repeated operands and alternative derivations intact.
The support interpretation sums those derivations per distinct projected basis.
The compiler keeps the ordinary query's distinct, grouped and scalar semantics.

The opt-in retained component uses the same compiler plan and symbolic
contributions. Its `:dag` representation retains the immutable expression
vectors. The `:packed` representation interns nodes in a topologically ordered
root-local graph, records logical EAV values and basis values in a dictionary
and serializes the node tags, child references and basis-root references as
variable-length integers. It retains zlib-compressed bytes only when smaller
than the uncompressed encoding. Each root package is self-contained and the
root map shares unchanged packages by identity across revisions. Both modes
keep the positive per-root and total support maps necessary to advance without
decoding or flattening every unaffected witness. The packed component decodes
expressions on demand and rebuilds a root package only when affected.

The packed byte counts include fact and basis dictionaries, nodes and edges.
Separate process measurements also include boxed collections, package
metadata, numeric summaries and the database snapshot. Each root has its
own dictionary, so several packages can repeat the same fact token.
Ordinary queries retain no explanations. The M52 baseline maintains
answers and support counts.

Each refresh checks the source, schema and revision history. It walks
references backwards in both snapshots to find which roots a change affects.
When history covers the change, the experiment replaces those packages,
updates total support and reconstructs the visible answer. A gap in coverage
or a different source triggers a full build. A schema change requires
recompilation, which can fail if the new schema no longer supports the query.
The previous immutable state remains usable. Callers opt into change tracking.

## Matched synthetic workloads

The [native driver](tools/provenance_bench.jank) reuses M52's 128- and
1,024-post balanced fixture, with eight posts per owner and four repeated
owner categories. The overlapping union, owner-category join, scalar count
and count with `:with` are the M52 query forms. The factor stress fixture adds
six tags to each post's original two and 16 badges to each owner. Its query
returns only the post identity.

```clojure
[:find ?p
 :where [?p :post/owner ?owner]
        [?p :post/tag ?tag]
        [?owner :person/badge ?badge]]
```

Each initial factor root contributes 8 × 16 witnesses to one projected key.
The three modes can reduce independent factors before their product, whereas
enumerating the complete assignment relation performs the full product.
An independent model computes answers and support counts from its own
owner, tag, category and badge facts. For the factor query it multiplies
the tag and badge counts. For the other four cases the M52 oracle counts
alternative derivations or contributions to the aggregate basis.
The [witness test](../../../test/jank/provenance_witnesses.jank) separately
checks the exact contributing facts across 128 small databases.

Each size and query has two fresh native processes, in reversed case order.
The startup calls execute ordinary `d/q`, ordinary prepare/execute, compile
the new logical plan, then its answer, support and symbolic evaluations. The
warm sequence uses five measured repetitions per process and rotates ordinary,
prepared and the three unified modes. The answer-only row counts have ten warm
observations per route. Compiling the unified logical plan is timed separately
from its evaluation. Startup calls run in a fixed order, so earlier
calls can warm caches for later calls.

Ten subsequent checked publications include a support-only tag edit, owner
category/badge edit, simultaneous owner and target edit, transaction net-zero,
unrelated edit, covered four-revision gap, all-owner edit, gap 33 beyond exact
coverage, and sparse removal/restoration after the rebuild. Each publication
runs ordinary and unified answers, the existing adaptive M52 advance, retained
DAG and packed advances, and full DAG/packed maintained-state builds on the
same new source. The order rotates. Old retained states and prepared values
are checked again. The comparisons validate both the independent aggregate
support and equality of the retained decoded graphs against the same compiler's
full symbolic build. The 20 scored synthetic processes pass **4,560 counted
checks**.

The engine snapshot and both native executables are identified by the [build
record](evidence/build.json) and [source manifest](evidence/source.sha256).
The previous committed engine is `2d302e57`. This build adds the two provenance
modules. The 102 reused engine objects match the recorded adaptive build
and [cache seed](evidence/cache-seed.json). The measurements use jank `-O 3`, the
same DLMDB library, and an Apple M4 Pro with 14 cores and 24 GB of memory on
macOS 27.0.1. The engine source is frozen across all scoring arms.

### Answer-only and richer transient modes

The table shows median warm times in milliseconds. The 5% target applies
to the three paths that return just the answer. The last two timings
include computing support counts or symbolic explanations.

| Posts | Query | Ordinary | Prepared | Unified answer | Unified support | Symbolic | Answer / ordinary |
|---:|---|---:|---:|---:|---:|---:|---:|
| 128 | Union | 3.431 | 4.704 | 2.357 | 2.950 | 2.616 | 0.69× |
| 128 | Join | 0.641 | 0.716 | 1.567 | 1.045 | 1.076 | 2.44× |
| 128 | Count | 0.523 | 0.479 | 0.757 | 0.822 | 2.130 | 1.45× |
| 128 | Count with `:with` | 0.774 | 0.666 | 0.907 | 0.908 | 0.934 | 1.17× |
| 128 | Factor | 113.573 | 112.371 | 2.956 | 3.171 | 3.840 | 0.026× |
| 1,024 | Union | 37.059 | 35.944 | 26.125 | 26.723 | 27.183 | 0.70× |
| 1,024 | Join | 6.654 | 4.739 | 10.489 | 10.396 | 10.490 | 1.58× |
| 1,024 | Count | 5.245 | 3.490 | 8.486 | 8.731 | 9.031 | 1.62× |
| 1,024 | Count with `:with` | 6.418 | 5.752 | 9.311 | 9.564 | 9.730 | 1.45× |
| 1,024 | Factor | 856.056 | 855.802 | 28.634 | 28.787 | 34.807 | 0.033× |

All ten unified synthetic cases use the generic factorized evaluator. Four
meet the target of no more than 5% additional answer latency against either
ordinary or prepared execution. Both union sizes and both factor sizes are
faster. The six simple join/count combinations are slower by 17–144% relative
to fresh ordinary evaluation. On the 1,024-root factor, the generic factorized
answer is about 30 times faster than ordinary and prepared execution.

The next table separates first execution, plan compilation and the cost of
building each kind of retained state at 1,024 posts.

| Query | First ordinary ms | Compile ms | First unified answer ms | M52 build ms | DAG build ms | Packed build ms |
|---|---:|---:|---:|---:|---:|---:|
| Union | 41.821 | 0.191 | 28.117 | 49.913 | 36.587 | 60.834 |
| Join | 6.127 | 0.107 | 11.537 | 7.608 | 13.672 | 24.852 |
| Count | 4.720 | 0.079 | 9.537 | 8.466 | 11.720 | 23.334 |
| Count with `:with` | 5.923 | 0.089 | 8.334 | 8.097 | 12.232 | 23.229 |
| Factor | 1,123.840 | 0.111 | 38.777 | 1,869.076 | 45.327 | 117.256 |

### Retained advances and rebuilds

The next table sums the ten publication clocks in each process, then takes
the median of the two totals. M52 is the existing adaptive answer-and-support
result, while DAG and packed retention add the logical explanations. Packed
advance also includes the encoding and compression of changed root packages.
Both retained modes use covered incremental repair even for the all-root
change in this experiment, and rebuild after loss of exact coverage. M52 uses
its existing adaptive dispatch. The separate full-build arms reconstruct the
same retained explanation state against every new snapshot.

| Posts | Query | M52 advance ms | DAG advance ms | Packed advance ms | DAG full build ms | Packed full build ms |
|---:|---|---:|---:|---:|---:|---:|
| 128 | Union | 14.172 | 11.136 | 17.605 | 35.157 | 63.227 |
| 128 | Join | 3.536 | 4.862 | 6.473 | 16.878 | 27.562 |
| 128 | Count | 5.034 | 2.570 | 4.990 | 13.171 | 25.125 |
| 128 | Count with `:with` | 2.737 | 3.228 | 7.795 | 14.762 | 28.672 |
| 128 | Factor | 538.362 | 18.915 | 37.612 | 99.606 | 166.607 |
| 1,024 | Union | 102.682 | 112.730 | 161.530 | 347.654 | 614.251 |
| 1,024 | Join | 19.864 | 38.769 | 61.593 | 129.093 | 237.000 |
| 1,024 | Count | 18.102 | 22.943 | 44.927 | 110.367 | 217.250 |
| 1,024 | Count with `:with` | 16.495 | 31.261 | 53.875 | 112.753 | 228.424 |
| 1,024 | Factor | 3,829.793 | 126.827 | 252.940 | 516.032 | 1,162.222 |

Both retained explanation paths avoid most of a full rebuild for the sparse
edits. The numeric M52-only state is still cheaper overall for the four
1,024-post simple query cases. The new retained path reconstructs its distinct
answer from total support after each advance, which adds work when the result
has many basis keys. The packed representation also pays to encode updated
roots. These costs are included in the observed advance times. For the factor
query its much more efficient representation of independent alternatives
outweighs those costs.

The following details isolate fan-out, all-root, and lost-coverage cases at
1,024 roots (M52, DAG and packed are median times across the same two runs).
The owner edit revisits eight roots and shares 1,016 of 1,024 packed and DAG
packages by identity. The simultaneous edit revisits nine, and the point
support-only union edit revisits one. The all-owner update replaces every
package. The gap-33 rebuild replaces the state and its packages because exact
coverage has expired. Subsequent sparse edits share the remaining unchanged
packages in both representations. The timing spikes and differences between
DAG and packed at individual edits are based on two observations only.

| Query | Owner 8 roots M52 / DAG / packed ms | All roots M52 / DAG / packed ms | Gap 33 M52 / DAG / packed ms |
|---|---|---|---|
| Union | .654 / 5.936 / 3.132 | 47.898 / 35.025 / 66.067 | 51.854 / 35.546 / 64.145 |
| Join | 1.486 / 1.483 / 2.966 | 9.145 / 14.649 / 24.476 | 8.302 / 13.110 / 22.994 |
| Count | .245 / .091 / .174 | 8.224 / 12.541 / 22.043 | 8.759 / 9.973 / 22.224 |
| Count with `:with` | .254 / .432 / .571 | 7.652 / 13.373 / 24.270 | 7.716 / 12.018 / 23.396 |
| Factor | 6.511 / 5.154 / 1.923 | 1,877.179 / 54.315 / 121.353 | 1,925.265 / 54.079 / 118.650 |

### Retained bytes and physical footprint

These are actual encoded byte counts for initial state witnesses. The DAG
EDN column prints nested symbolic expressions. Raw packed is the dictionary and
interned-node encoding before optional zlib compression. The next column is
the actual sum of retained raw/compressed root strings. The flat columns
materialize the complete bounded list of proof products and serialize them
with the same EDN codec and optional zlib policy. These lengths measure
the payload alone. The process measurements below include overhead.

| Posts | Query | Witnesses | Root-local unique nodes | DAG EDN B | Raw packed B | Packed B | Flat EDN B | Flat compressed B |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 128 | Union | 384 | 1,152 | 37,272 | 20,520 | 13,807 | 25,752 | 11,844 |
| 128 | Join | 128 | 384 | 10,480 | 9,328 | 8,919 | 7,792 | 7,533 |
| 128 | Count | 128 | 384 | 9,712 | 8,560 | 8,560 | 7,024 | 7,024 |
| 128 | Count with `:with` | 128 | 384 | 10,480 | 9,328 | 9,327 | 7,792 | 7,791 |
| 128 | Factor | 16,384 | 3,712 | 119,224 | 101,432 | 30,027 | 1,293,696 | 74,903 |
| 1,024 | Union | 3,072 | 9,216 | 301,856 | 166,136 | 112,472 | 209,696 | 96,621 |
| 1,024 | Join | 1,024 | 3,072 | 85,312 | 76,096 | 72,672 | 63,808 | 61,511 |
| 1,024 | Count | 1,024 | 3,072 | 79,168 | 69,952 | 69,944 | 57,664 | 57,664 |
| 1,024 | Count with `:with` | 1,024 | 3,072 | 85,312 | 76,096 | 76,081 | 63,808 | 63,690 |
| 1,024 | Factor | 131,072 | 29,696 | 966,304 | 823,968 | 241,478 | 10,537,984 | 603,195 |

Packed explanations are smaller than the printed DAG in every measured case,
but only the factor query beats the compressed flat encoding. The factor graph
represents many combinations without expanding the product. The other shapes
have little branching within a root, so per-root dictionary framing and node
records exceed the benefit of eliminating repeated witnesses. The flat
comparison allows at most 200,000 witnesses before expansion in this experiment.
The packed codec also has a 64 MiB bound per root. The factor is the largest
scored expansion and remains inside both bounds.

The memory study used 40 fresh native processes. Each of the five queries
at 1,024 roots ran twice for each of four states (ordinary result, M52,
DAG and packed). Each process keeps the state alive after explicit garbage
collection. We estimate heap use by subtracting free bytes from the Boehm
heap size and report the median of the changes within processes. A Darwin
`proc_pid_rusage` sampler polls every 20 ms. The before/after driver plateaus
last 150 ms and the last sampled process footprint approximates the retained
plateau. The sampled peak and final footprint medians happen to agree to the
shown precision in these runs. Footprint includes runtime, database and mapped
heap pages, temporary allocation pressure and operating-system accounting.
It is distinct from both the heap estimate and packed root payload byte count.

| 1,024-root query | Heap delta MiB, ordinary / M52 / DAG / packed | Sampled physical peak MiB, ordinary / M52 / DAG / packed |
|---|---|---|
| Union | .143 / .494 / 7.584 / 6.400 | 53.196 / 53.172 / 69.063 / 69.430 |
| Join | .682 / .473 / 2.887 / 3.861 | 53.079 / 53.055 / 53.118 / 53.391 |
| Count | −.316 / .600 / 2.623 / 3.445 | 53.110 / 53.086 / 53.047 / 53.305 |
| Count with `:with` | −.281 / .605 / 2.826 / 2.957 | 53.086 / 53.071 / 53.094 / 53.336 |
| Factor | −.195 / 5.908 / 22.596 / 12.896 | 72.461 / 141.946 / 90.969 / 107.438 |

On the factor query, packing reduced the estimated heap increase by
**9.7 MiB** relative to the DAG, yet sampled physical footprint rose by
**16.5 MiB**. M52 had the smallest heap increase of the three maintained
states and the highest physical peak. The measurements cannot isolate
the contribution of transient allocations or pages retained by the runtime.
Small negative heap changes for ordinary queries show that garbage collection
can free more memory than the result occupies.

## Exact corpus coverage and native execution

The coverage inventory compiles the exact archived forms against the matching
schema, including original scalar-count transformation for STATS and original
arguments, predicates and ordering clauses for M24/M27. Every accepted exact
form is then timed end to end against the current specialized engine using its
archived independently derived answer. The driver records native and
generic execution separately and excludes all declined queries from timing.

| Corpus (exact original forms) | Accepted / total | Decline reason |
|---|---:|---|
| JOB | 0 / 113 | 113 unsupported find shapes (`min`) |
| STATS-CEB | 5 / 146 | 141 unsupported connected-tree shapes |
| M24 composition | 1 / 3 | 2 unsupported clauses |
| M27 distinct aggregation | 3 / 4 | 1 unsupported clause |

The [per-query inventory](evidence/coverage.json) retains the compiler decline
reason and STATS static repeated-value classification. In the pinned
`workload.json`, 126 forms repeat a value variable that is also an EAV
subject, nine repeat a non-subject join key, six have both and five have
neither. The 141 queries with repeated keys account for all 141 tree
rejections. The first obstacle is the direction of reference traversal.
The five accepted counts use the actual 4,945,922-fact STATS column source and
its original expected counts. The three accepted M27 and one M24 case use the
recorded 32,768-reading column inputs and the archived Python oracle relations.
All their input and column file hashes remained identical before and after the
runs. The [corpus fingerprint record](evidence/corpus-fingerprints.json)
identifies these externally reusable data files.

The compiler declined every original JOB query at the `min` projection.
The separate JOB control tests a small join over movies, companies,
titles and countries.

```clojure
[:find ?mc ?title ?country
 :where [?mc :movie-companies/movie ?t] [?t :title/title ?title]
        [?mc :movie-companies/company ?cn] [?cn :company-name/country-code ?country]]
```

The driver enumerates the expected rows independently on the checked-in
miniature fixture. This control covers only the query above. The full
IMDb column store was outside this measurement.

The [corpus driver](tools/corpus_bench.jank) evaluates the same ordinary
answers by fresh, prepared and unified plan execution. Two processes in reverse
case order run five warm calls per arm, checking every answer. First query and
compile/evaluate costs are also reported in raw evidence. Warm medians follow.

| Exact case or labeled slice | Unified lowering | Ordinary ms | Prepared ms | Unified answer ms | Unified / ordinary |
|---|---|---:|---:|---:|---:|
| JOB positive miniature slice | Factorized | .273 | .286 | .117 | .43× |
| STATS 1 | Weighted tree | .467 | .457 | .470 | 1.009× |
| STATS 19 | Weighted tree | 1.877 | 1.849 | 1.881 | 1.002× |
| STATS 20 | Weighted tree | 1.524 | 1.478 | 1.511 | .991× |
| STATS 21 | Weighted tree | 2.220 | 2.201 | 2.225 | 1.002× |
| STATS 92 | Weighted tree | 1.808 | 1.813 | 1.800 | .996× |
| M24 reading-values | Factorized | 4.192 | 3.998 | 435.264 | 103.82× |
| M27 region-ranks | Factorized | 4.349 | 4.133 | 498.998 | 114.73× |
| M27 owner-witnesses | Factorized | 5.329 | 4.829 | 598.711 | 112.36× |
| M27 north-ranks | Factorized | 3.776 | 3.627 | 270.172 | 71.54× |

Five of the nine accepted original queries met the 5% target against both
ordinary and prepared execution. All five reused the existing native
weighted tree. Their times were 0.993–1.030× the prepared times.

The other four accepted queries took 74–124 times as long as prepared
execution. The generic evaluator constructs maps of bindings from logical
facts where the existing compiler can work on typed batches. The
[focused test](../../../test/jank/provenance.jank) also verifies a native
grouped count, a path these timed queries did not exercise. The miniature
JOB control is excluded from the nine original queries.

The first ordinary STATS call in each process took 3.763–27.760 ms.
Compilation took 0.178–0.391 ms and the first weighted-tree evaluations
after ordinary execution took 0.549–2.491 ms. The fixed order allows
cache warming. Across 20 processes, the driver checked 360 answers
including the miniature control.

Two accepted exact column cases also build and retain both expression
representations on their immutable source, confirming matching decoded graphs,
support and archived answers. Each timing covers a single build.
The read-only column inputs provide no change history to test refreshes.

| Exact case | Roots | Basis keys | Witnesses | DAG build ms | Packed build ms | DAG EDN bytes | Packed bytes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M24 reading-values | 10,180 | 19,421 | 19,575 | 575.025 | 647.606 | 1,680,219 | 678,111 |
| M27 north-ranks | 8,192 | 1,957 | 8,192 | 650.680 | 668.097 | 1,485,723 | 968,375 |

## Held-out query and storage checks

The [held-out form](tools/heldout.edn) was reserved by SHA-256 before the
compiler freeze (`ea08a97271ff17c99ba86c7c7593ba5b00ffe047c02f307289747ba2d05e591f`).
The compiler and storage were frozen before the query was disclosed.
It counts distinct pairs of label and owner category by including the
category in `:with`. The first native trial passed all transitions on
128 posts. The independent model counts both alternatives per pair,
including the case where support falls from eight to seven while the
visible count stays at nine.

| Revision step | Count answer | Total positive proof weight | `["x" "y"]` support | Revisited roots | Shared packed roots |
|---|---:|---:|---:|---:|---:|
| Initial | 8 | 384 | 0 | — | — |
| Change owner 1 category | 9 | 384 | 8 | 8 | 120 |
| Retract first overlapping tag | 9 | 383 | 7 | 1 | 127 |
| Retract remaining seven tags | 8 | 376 | 0 | 7 | 121 |
| Restore owner category | 8 | 376 | 0 | 8 | 120 |

The untouched original still gives count 8 and total weight 384. All first
trial clocks and route transitions are retained [verbatim](evidence/heldout-first.ednl).
The storage codec test additionally round-trips repeated operands, equal
logical timestamps on distinct facts, non-ASCII and embedded-NUL text, checks
identity sharing within the decoded graph, and validates cross-store, schema
extension, expired coverage and empty scalar count. The focused storage and
independent witness regressions also pass on the final frozen source.

## Evidence and reproduction

The [synthetic observations](evidence/synthetic.json.gz), [corpus timings](evidence/corpus-score.json.gz),
[retained corpus](evidence/retained-corpus.json.gz) and [memory observations](evidence/memory.json.gz)
contain every recorded native clock, payload, support check counter and memory
sample summary. Native transcripts are in the corresponding `*-raw.tar.gz`
archives. The memory transcripts record physical footprint and resident
bytes separately.
The [coverage inventory](evidence/coverage.json), [build record](evidence/build.json),
[source manifest](evidence/source.sha256), [object manifest](evidence/objects.json),
[driver hashes](evidence/tools.sha256), [query hashes](evidence/corpus-repo-inputs.sha256)
and [input fingerprints](evidence/corpus-fingerprints.json) identify the
measured engine, tools and fixtures.

Run the following from the checkout root after building DLMDB with
[`script/build-jank-dlmdb`](../../../script/build-jank-dlmdb). The physical
footprint sampler requires macOS.

```sh
scratch=$(mktemp -d)
mkdir -p "$scratch/source"
cp -R src "$scratch/source/src"
tools=benchmarks/provenance/M53/tools
sh "$tools/build.sh" "$scratch/source/src" "$scratch/build" provenance-bench
sh "$tools/build.sh" "$scratch/source/src" "$scratch/build" corpus-bench
"$scratch/build/provenance-bench" heldout heldout 128 "$tools/heldout.edn"
python3 -B "$tools/score.py" synthetic "$scratch/build/provenance-bench" "$scratch/synthetic" \
  --sizes 128 1024 --rounds 2 --repeats 5
python3 -B "$tools/score.py" memory "$scratch/build/provenance-bench" "$scratch/memory" \
  --sizes 1024 --rounds 2
```

For the original STATS data, run the pinned [STATS preparation](../../stats-ceb/README.md#run-javelin)
using the configured archive, with `--stats` subsequently pointing to its
output directory. M24 and M27 share a deterministic fixture. The two
oracle scripts generate their respective expected answers.

```sh
relations=benchmarks/relations
python3 -B "$relations/prepare.py" "$scratch/readings" --rows 32768
script/jank-import "$scratch/readings/facts.bin" "$scratch/readings/schema.tsv" "$scratch/readings/columns"
script/jank-prepare-ref-index "$scratch/readings/columns"
python3 -B "$relations/composition_oracle.py" "$scratch/readings"
python3 -B "$relations/distinct_aggregation_oracle.py" "$scratch/readings"
```

The corpus modes accept the actual archived directories or the freshly prepared
matching fixtures. They read the original checked-in JOB corpus directly.

```sh
python3 -B "$tools/score.py" inventory "$scratch/build/corpus-bench" "$scratch/coverage" \
  --stats target/jank/stats-ceb --m24 "$scratch/readings" --m27 "$scratch/readings"
python3 -B "$tools/score.py" corpus "$scratch/build/corpus-bench" "$scratch/corpus" \
  --stats target/jank/stats-ceb --m24 "$scratch/readings" --m27 "$scratch/readings" --rounds 2 --repeats 5
python3 -B "$tools/score.py" retained-corpus "$scratch/build/corpus-bench" "$scratch/retained-corpus" \
  --m24 "$scratch/readings" --m27 "$scratch/readings" --rounds 1 --repeats 0
```

The next experiment should reuse the planner's
[reference graph](../../../src/javelin/query/semijoin.jank) and measure how
many additional STATS queries it admits. The M24 and M27 regressions
provide a separate test of whether the compiler can preserve native
execution when the same logical plan supports explanations.
