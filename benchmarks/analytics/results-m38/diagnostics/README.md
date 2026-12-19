# M38 original-workload load profiles

The profile executable invokes the unchanged unified-search fixture and its public ingestion function. It times the temporary typed transactions, public datoms traversal, column formatting/export, transactional typed fill and final document/vector transactions. Nested wrappers also time transaction and index logic, full-text build and updates, vector compaction, row persistence and the enclosing durable transaction. These nested timers overlap their parent stages and are not additive. The enclosing WAL measurement includes transaction work, header writes, native durability and other uninstrumented operations.

The three source variants isolate the changes. M37 uses the exact prior source. Search-only uses M37 with only the analyzer and vector-index modules replaced by their M38 versions. M38 uses the final combined source, including the canonical EAV traversal. All three run the same ingestion sequence with fresh databases, then independently verify the fact count and all 19 workload queries against the original fixture oracle. Vector build callbacks in the two new variants report how many nodes are inserted or reused. M37's full-build counts follow from the observed graph compaction input and output sizes. Final graph size and exact overlay size come from the last vector update in each profile.

The recorded profiles are one fresh quiet process for each variant and fixture size, with native stage instrumentation enabled. These timings are separate from the uninstrumented matched benchmark trials. The profile sources and source variants are identified by the archived hashes.

Reproduce from the repository root, with the final M38 source, the prior commit and local Jank/DLMDB toolchain.

```sh
root=$PWD
diag="$root/benchmarks/analytics/results-m38/diagnostics"
evidence="$root/benchmarks/analytics/results-m38"
work="$root/target/jank/m38-profile"
mkdir -p "$work/m37-src" "$work/search-only-src" "$work/m37" "$work/search-only" "$work/m38"
git archive c118a5b5 src | tar -xf - -C "$work/m37-src"
cp -R "$work/m37-src/src" "$work/search-only-src/"
cp "$root/src/javelin/search/analyzer.jank" "$root/src/javelin/search/vector_index.jank" \
   "$work/search-only-src/src/javelin/search/"
(cd "$work/m37-src/src" && shasum -a 256 -c "$evidence/m37-source.SHA256SUMS")
(cd "$work/search-only-src/src" && shasum -a 256 -c "$evidence/search-only-source.SHA256SUMS")
(cd "$root/src" && shasum -a 256 -c "$evidence/m38-source.SHA256SUMS")
shasum -a 256 -c "$evidence/drivers.SHA256SUMS"
build_profile() {
  source_tree="$1"
  binary_dir="$2"
  entry="$3"
  XDG_CACHE_HOME="$binary_dir/cache" jank -O 3 \
    --module-path "$source_tree:$root/benchmarks/analytics:$diag" \
    --target-dir "$binary_dir" --build-dir "$binary_dir/quick" \
    -I "$root/target/jank/dlmdb/libraries/liblmdb" \
    -L "$root/target/jank" -l dlmdb -l z \
    --name "$entry" compile "$entry"
}
build_profile "$work/m37-src/src" "$work/m37" load-profile
build_profile "$work/search-only-src/src" "$work/search-only" load-profile-vector
build_profile "$root/src" "$work/m38" load-profile-vector
for size in 1000 5000; do
  "$work/m37/load-profile" "$work/m37-db-$size" "$size" > "$work/m37-load-$size.edn"
  "$work/search-only/load-profile-vector" "$work/search-only-db-$size" "$size" > "$work/search-only-load-$size.edn"
  "$work/m38/load-profile-vector" "$work/m38-db-$size" "$size" > "$work/m38-load-$size.edn"
done
python3 "$diag/summarize.py" --directory "$work"
```
