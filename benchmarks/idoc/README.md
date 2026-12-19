# Indexed document benchmark

The follow-up [M30 document generation benchmark](M30.md) compares saved and unsaved document indexes with fresh M29 and original Datalevin controls. The [M31 document index regression pass](M31.md) compares both M30 and M31 saved and unsaved arms with original Datalevin.

This focused port of the Datalevin idoc-bench workload at [fc56446e29e0384e4ce5e373c29b6c524c263255](https://github.com/datalevin/datalevin/tree/fc56446e29e0384e4ce5e373c29b6c524c263255/benchmarks/idoc-bench) compares original Datalevin, Javelin M28 (`99f76365`) and the transactional document index in M29. The sealed fixture retains the original document generator, language/entity/city/tag vocabularies and seed 42, with an additional deterministic seed 43 for queries and operations. All engines receive identical fixture bytes at each scale.

The public Datalog query is the original benchmark's ID-only relation binding.

```clojure
[:find ?e
 :in $ ?q
 :where [(idoc-match $ :mem/doc ?q nil) [[?e _ _]]]]
```

The six sealed query shapes include nested language equality, bounded numeric score range, array tag equality, single-level city wildcard, recursive event-entity wildcard and a same-event tag/kind conjunction. Each process executes 72 queries across the six shapes. A separate trace invocation per query records candidate, verification and fetch counters from each engine. The timed 120-operation mixed schedule rotates point read, transactional two-field patch, document query and transactional replacement. After the mixed schedule, tight score ranges around the prior and new values of the final patch and replacement check old and new posting membership, including after reopening.

An independently implemented fixture-specific oracle enumerates the precise expected entity IDs using paths, numeric inequalities and explicit per-event conjunction. Every returned ID set is compared as a whole to this oracle, and actual document values are checked after point reads and writes. Datalevin's query and result caches are disabled. The timed section excludes oracle work, logging and tracing. A warm-up call precedes each sealed, post-update and reopen-check timing. Both Javelin builds are compiled with `jank -O 3`. The Datalevin arm uses `clojure -M:dev`. Javelin enables durable WAL with `{:wal? true}`. Original Datalevin enables WAL with its `:strict` durability profile and disables background sampling. SHA-256 covers the complete EDN fixture bytes including documents, all predicates and the operation schedule, recorded per run. The reported process footprint includes the runner, fixture data and oracle. Directory physical usage comes from allocated file blocks, including the retained WAL and data files.

## Results

The score used a Mac16,8 with Apple M4 Pro, 24 GiB RAM and macOS 27.0.1 (26A434). The JVM was GraalVM CE 25.0.2, and the native compiler was Jank 0.1-alpha. All 12 fresh-process trials passed the complete ID oracle, document read checks, dirty posting witnesses and trace assertions. The six frozen regression-suite shards also passed 114 test calls (108 Jank files), the additional 100-case all-disk compiler property sweep, and 96 abrupt exit, corruption and repeated restore scenarios. [Raw results, verification and fixture/source manifests](results/) are archived alongside this report. Datalevin JVM warnings are EDN comments in the archived event streams, with diagnostic file paths normalized to the portable `$DATALEVIN_SOURCE` placeholder.

At 1,000 documents, M29 was faster than the M28 scan on all six sealed query shapes and faster than original Datalevin on five. At 10,000 documents, M29 still improved all six shapes over M28 by 6.1–40.4×, with only multi-condition matching faster than Datalevin. Nested equality, numeric range and array equality produced exact ID membership and fetched zero documents at both scales. At 10,000 documents their median candidate counts were 375.5, 1,498 and 1,531.5, respectively. The conservative conjunctive route verified a median of 276 candidates and fetched only those rows to preserve same-event semantics. Its median latency was 1.437 ms versus 58.038 ms for the scan and 2.817 ms for Datalevin.

Recursive wildcard matching is the largest remaining gap. At 10,000 documents M29 reduced the median candidate set from 10,000 to 1,106 and fetched and verified those 1,106 documents. Its median latency dropped from 704.586 ms to 67.085 ms. Datalevin returned exact match membership from 1,106 candidates with zero document fetches in 1.315 ms. Single wildcard matching also improved versus the scan and retained candidate verification in M29.

Mixed query medians improved from 3.833 to 0.473 ms at 1,000 documents and from 41.402 to 3.276 ms at 10,000 documents. The corresponding Datalevin medians were 1.122 and 1.533 ms. At 10,000 documents, point read, patch and replacement medians in M29 were 0.003, 0.396 and 0.541 ms. M28 measured 0.003, 0.420 and 0.877 ms. Datalevin measured 0.085, 1.074 and 1.727 ms. At 1,000 documents the M29 patch incurred a modest cost over M28 (0.331 vs 0.295 ms), and the replacement median was 0.407 vs 0.466 ms. The mixed operation sample covers 60 observations of each type across the two trials at each scale.

At 10,000 documents, maintaining the derived postings increased M29 load time to 1.693 s from M28's 0.461 s. Reopening took 2.039 s versus 0.782 s for M28 and 0.074 s for Datalevin. Sampled sealed-phase process footprint increased from 485.9 MiB in M28 to 915.7 MiB in M29, and the respective reopened-query peaks were 778.7 and 1057.6 MiB. Datalevin's sealed and reopened-query peaks were 853.8 and 838.9 MiB. Physical disk usage after closing was 15.95 MiB in M28, 15.99 MiB in M29 and 92.26 MiB in Datalevin, including engine-specific journal and snapshot files.

Each sealed query shape contributes 24 timed observations per arm and scale. Latency and each counter are the medians of their observations. In the table, each query cell shows milliseconds / candidates / verification count / document fetch count. Fractional candidate values result from the sample median.

### 1,000 documents

| Sealed query shape | M28 | M29 | Datalevin |
|---|---:|---:|---:|
| nested | 1.703 / 1000 / 1000 / 1000 | 0.145 / 39.5 / 0 / 0 | 0.531 / 39.5 / 0 / 0 |
| range | 1.665 / 1000 / 1000 / 1000 | 0.511 / 149 / 0 / 0 | 0.603 / 149 / 0 / 0 |
| array | 3.726 / 1000 / 1000 / 1000 | 0.465 / 155 / 0 / 0 | 1.010 / 155 / 0 / 0 |
| wildcard-one | 2.499 / 1000 / 1000 / 1000 | 0.218 / 29 / 29 / 29 | 0.459 / 29 / 0 / 0 |
| wildcard-depth | 58.256 / 1000 / 1000 / 1000 | 3.545 / 111 / 111 / 111 | 0.929 / 111 / 0 / 0 |
| multi | 3.295 / 1000 / 1000 / 1000 | 0.192 / 27.5 / 27.5 / 27.5 | 1.382 / 27.5 / 0 / 27.5 |

| Operation or footprint | M28 | M29 | Datalevin |
|---|---:|---:|---:|
| Mixed read ms | 0.003 | 0.002 | 0.089 |
| Mixed query ms | 3.833 | 0.473 | 1.122 |
| Mixed patch ms | 0.295 | 0.331 | 1.044 |
| Mixed replace ms | 0.466 | 0.407 | 1.638 |
| load ms | 37.669 | 123.316 | 217.846 |
| close ms | 0.220 | 0.182 | 8.104 |
| reopen ms | 63.349 | 150.785 | 32.218 |
| peak process load MiB | 88.0 | 121.8 | 792.7 |
| peak process sealed MiB | 105.5 | 140.2 | 828.0 |
| peak process mixed MiB | 105.7 | 140.4 | 842.8 |
| peak process reopen MiB | 105.7 | 156.7 | 843.0 |
| peak process reopen-check MiB | 123.1 | 174.0 | 843.7 |
| physical disk after exit MiB | 2.73 | 1.75 | 9.49 |

### 10,000 documents

| Sealed query shape | M28 | M29 | Datalevin |
|---|---:|---:|---:|
| nested | 32.346 / 10000 / 10000 / 10000 | 0.921 / 375.5 / 0 / 0 | 0.748 / 375.5 / 0 / 0 |
| range | 38.888 / 10000 / 10000 / 10000 | 6.353 / 1498 / 0 / 0 | 1.407 / 1498 / 0 / 0 |
| array | 59.499 / 10000 / 10000 / 10000 | 4.275 / 1531.5 / 0 / 0 | 1.598 / 1531.5 / 0 / 0 |
| wildcard-one | 45.404 / 10000 / 10000 / 10000 | 1.835 / 284 / 284 / 284 | 0.667 / 284 / 0 / 0 |
| wildcard-depth | 704.586 / 10000 / 10000 / 10000 | 67.085 / 1106 / 1106 / 1106 | 1.315 / 1106 / 0 / 0 |
| multi | 58.038 / 10000 / 10000 / 10000 | 1.437 / 276 / 276 / 276 | 2.817 / 276 / 0 / 276 |

| Operation or footprint | M28 | M29 | Datalevin |
|---|---:|---:|---:|
| Mixed read ms | 0.003 | 0.003 | 0.085 |
| Mixed query ms | 41.402 | 3.276 | 1.533 |
| Mixed patch ms | 0.420 | 0.396 | 1.074 |
| Mixed replace ms | 0.877 | 0.541 | 1.727 |
| load ms | 461.446 | 1693.467 | 906.212 |
| close ms | 0.220 | 0.208 | 15.854 |
| reopen ms | 782.400 | 2038.628 | 74.270 |
| peak process load MiB | 414.6 | 692.5 | 821.9 |
| peak process sealed MiB | 485.9 | 915.7 | 853.8 |
| peak process mixed MiB | 484.9 | 915.8 | 834.6 |
| peak process reopen MiB | 575.9 | 1005.5 | 832.7 |
| peak process reopen-check MiB | 778.7 | 1057.6 | 838.9 |
| physical disk after exit MiB | 15.95 | 15.99 | 92.26 |

## Reproduce

Generate the fixture files from an original Datalevin checkout/archive at the specified revision. Its Clojure dependencies and native classes must be available. Build the two Javelin binaries against the respective source trees with the same Jank toolchain and LMDB library.

```sh
# From the Javelin repository root.
root="$PWD"
work="$root/target/jank/idoc-bench"
datalevin_source=/absolute/path/to/datalevin-fc56446e
mkdir -p "$work/m28-src" "$work/m29-src" "$work/m28" "$work/m29"

# Generate exact matched fixtures with original Datalevin's Clojure runtime.
(
  cd "$datalevin_source"
  clojure -M:dev "$root/benchmarks/idoc/generate.clj" 1000 "$work/fixture-1000.edn"
  clojure -M:dev "$root/benchmarks/idoc/generate.clj" 10000 "$work/fixture-10000.edn"
)
(cd "$work" && shasum -a 256 -c "$root/benchmarks/idoc/results/fixture.SHA256SUMS")

git archive 99f76365 src | tar -xf - -C "$work/m28-src"
git archive 3164de2b src | tar -xf - -C "$work/m29-src"
build_arm() {
  source_tree="$1"
  binary_dir="$2"
  XDG_CACHE_HOME="$binary_dir/cache" jank -O 3 \
    --module-path "$source_tree:$root/benchmarks/idoc" \
    --target-dir "$binary_dir" --build-dir "$binary_dir/quick" \
    -I "$root/target/jank/dlmdb/libraries/liblmdb" \
    -L "$root/target/jank" -l dlmdb -l z \
    --name idoc-bench compile idoc-bench
}
build_arm "$work/m28-src/src" "$work/m28"
build_arm "$work/m29-src/src" "$work/m29"

python3 -B benchmarks/idoc/run.py \
  --m28 "$work/m28/idoc-bench" --m29 "$work/m29/idoc-bench" \
  --datalevin "$datalevin_source" \
  --fixture "$work/fixture-1000.edn" "$work/fixture-10000.edn" \
  --output "$work/results" --trials 2

python3 -B benchmarks/idoc/report.py "$work/results"
```

The driver runs engines serially, rotating execution order across trials, and records fixture SHA-256, each raw event, and phase-specific physical process and directory usage. Reported phase memory is the median of per-process peaks, sampled approximately every 10 ms using macOS physical footprint counters. The load phase begins before the initial connection opens and includes fixture-backed load. The reopen phase samples opening the retained directory separately. The generator is derived from Datalevin's EPL-2.0-licensed original workload.

## Interpretation and scope

The results cover the seeded 1,000- and 10,000-document fixtures, with two fresh local processes per arm and scale. Scope is limited to serial embedded operation and the six query shapes. The mixed workload measures serial transaction and query latencies. Durable local transaction behavior and the complete result oracle are the comparison controls.

The Javelin index is derived from the document rows on reopening and its maintained in-memory postings add process footprint and build work. Directory size and re-open cost can reflect differences in each engine's journal, snapshots, allocation granularity and open behavior. The counters measure logical document accesses within each engine's matching path. Datalevin's trace reports its verifier count separately from document fetches, and a zero verifier count there can coexist with positive fetches for multi-condition queries. The Javelin conservative candidate path records each candidate document verification directly.
