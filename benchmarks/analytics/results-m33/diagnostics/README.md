# Reproduce the excluded diagnostics

Run from the repository root with the M33 sources checked out and the same Jank/DLMDB toolchain as the scored workload. The timing stage scripts operate on copied sources. They do not edit the scoring source or benchmark driver.

```sh
root="$PWD"
diag="$root/benchmarks/analytics/results-m33/diagnostics"
scratch="$root/target/jank/m33-diagnostics"
mkdir -p "$scratch/m32" "$scratch/m33" "$scratch/crossover/src"

git archive f7470151 src | tar -xf - -C "$scratch/m32"
cp -R src "$scratch/m33/"
cp -R src/. "$scratch/crossover/src/"
(cd "$scratch/crossover" && patch -p1 < "$diag/provisional-crossover.patch")

build_arm() {
  source_tree="$1"
  driver_dir="$2"
  target_dir="$3"
  entry="$4"
  XDG_CACHE_HOME="$target_dir/cache" jank -O 3 \
    --module-path "$source_tree:$driver_dir" \
    --target-dir "$target_dir" --build-dir "$target_dir/quick" \
    -I "$root/target/jank/dlmdb/libraries/liblmdb" \
    -L "$root/target/jank" -l dlmdb -l z \
    --name "$entry" compile "$entry"
}

for arm in m32 m33; do
  mkdir -p "$scratch/$arm/driver" "$scratch/$arm/build"
  cp "$root/benchmarks/analytics/unified_search.cljc" \
     "$root/benchmarks/analytics/unified_search_bench.jank" "$scratch/$arm/driver/"
  cp "$diag/m33_profile.jank" "$scratch/$arm/src/javelin/"
  python3 "$diag/instrument.py" "$scratch/$arm/src" "$scratch/$arm/driver"
  if [ "$arm" = m33 ]; then
    python3 "$diag/instrument-point.py" "$scratch/$arm/src"
  fi
  build_arm "$scratch/$arm/src" "$scratch/$arm/driver" "$scratch/$arm/build" unified-search-bench
  for size in 1000 5000; do
    "$scratch/$arm/build/unified-search-bench" "$scratch/$arm/db-$size" "$size" 8 \
      > "$scratch/$arm-$size.edn"
  done
done
python3 "$diag/profile-summary.py" "$scratch"/m32-*.edn "$scratch"/m33-*.edn

mkdir -p "$scratch/crossover/driver" "$scratch/crossover/build"
cp "$root/benchmarks/analytics/unified_search.cljc" "$scratch/crossover/driver/"
cp "$diag/crossover.jank" "$diag/clean_crossover.jank" "$scratch/crossover/driver/"
build_arm "$scratch/crossover/src" "$scratch/crossover/driver" "$scratch/crossover/build" crossover
build_arm "$scratch/crossover/src" "$scratch/crossover/driver" "$scratch/crossover/build" clean-crossover
"$scratch/crossover/build/crossover" "$scratch/crossover/mixed-db" > "$scratch/crossover.edn"
"$scratch/crossover/build/clean-crossover" "$scratch/crossover/clean-db" > "$scratch/clean-crossover.edn"
```

The `provisional-crossover.patch` reconstructs the earlier grouped access implementation from the final source and exposes the test-only dynamic root limit. Its permissive 8,192-child guard for filtered groups is intentional because this experiment measures the crossover before selecting the production guard. The control with limit zero exercises normal adaptive access planning with no point-route attempt on nonempty cohorts. The other arm uses limit 1,024. The mixed and clean controls use separate fixtures and complete result oracles.

The profile stage records in `m32-*.edn` and `m33-*.edn` are from separate diagnostic binaries. The total includes the instrumentation, the nested timers are inclusive and the respective stage medians may not add to the total. Neither these observations nor the cohort measurements enter the scored tables.

## Broad-group post-edit repeats

This extra diagnostic uses uninstrumented M32 and M33 sources. Its driver differs from the scored driver only in repeating the updated `doc-broad-group` query twelve times. Each fresh 5,000-movie process completes the ordinary sealed workload with twelve observations per shape and performs the same matched edit. All ordinary oracles, trace checks, retained snapshots and the separate vector-edit checks run as usual. These additional processes are excluded from the matched comparison.

```sh
mkdir -p "$scratch/broad-post-edit-m32" "$scratch/broad-post-edit-m33"
git archive f7470151 src | tar -xf - -C "$scratch/broad-post-edit-m32"
cp -R src "$scratch/broad-post-edit-m33/"
for arm in m32 m33; do
  d="$scratch/broad-post-edit-$arm"
  mkdir -p "$d/driver" "$d/build"
  cp "$root/benchmarks/analytics/unified_search.cljc" \
     "$root/benchmarks/analytics/unified_search_bench.jank" "$d/driver/"
  (cd "$d/driver" && patch -p1 < "$diag/broad-post-edit-driver.patch")
  build_arm "$d/src" "$d/driver" "$d/build" unified-search-bench
  "$d/build/unified-search-bench" "$d/db" 5000 12 \
    > "$d.edn"
done
```
