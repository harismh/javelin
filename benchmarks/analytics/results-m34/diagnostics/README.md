# Stage-level diagnostics

These instrumented builds use copies of the frozen engine source and unchanged fixture driver. The instrumentation only adds stage timers and, in M34, captures the actual forward selection trace. Every timed result still runs the original exact oracle. These eight-observation diagnostic processes are excluded from the matched comparison. A lease timing contains its child stages and individual medians need not sum. The diagnostics may overlap other development compilation; use the serial scored processes for comparisons of overall query latency.

To reproduce, from the repository root create separate M33 and M34 source, driver and build directories. Extract `src` for M33 from `bcaaaa6c` and copy the checked-out M34 `src`. For each arm, copy `benchmarks/analytics/unified_search.cljc` and `unified_search_bench.jank` into its driver directory. Apply these scripts to the copied `src` and copied driver:

```sh
root=$PWD
diag="$root/benchmarks/analytics/results-m34/diagnostics"
arm=m33 # or m34
source_tree=/absolute/path/to/copied/src
driver_dir=/absolute/path/to/copied/driver
build=/absolute/path/to/isolated/build
cp "$diag/m33_profile.jank" "$source_tree/javelin/"
python3 "$diag/instrument.py" "$source_tree" "$driver_dir"
python3 "$diag/instrument-point.py" "$source_tree"
python3 "$diag/instrument-hybrid.py" "$source_tree" "$driver_dir" "$arm"
if [ "$arm" = m34 ]; then
  python3 "$diag/instrument-dense.py" "$source_tree"
fi
XDG_CACHE_HOME="$build/cache" jank -O 3 \
  --module-path "$source_tree:$driver_dir" \
  --target-dir "$build" --build-dir "$build/quick" \
  -I "$root/target/jank/dlmdb/libraries/liblmdb" \
  -L "$root/target/jank" -l dlmdb -l z \
  --name unified-search-bench compile unified-search-bench
for n in 1000 5000; do
  "$build/unified-search-bench" "$build/db-$n" "$n" 8 > "$build/$arm-$n.edn"
done
python3 "$diag/profile-summary.py" "$build"/"$arm"-*.edn
```

The profile splits the original broad forward point matching and final projection, and the broad grouping lease and aggregate. M34 also times the dense forward column lease, selection and survivor materialization, and the dense group leaf scan and group-value projection. Match order, query windows, matched transactional edits and untimed vector replacement are validated against the same original fixture oracle as the scored processes.

## Cohort controls

The `crossover.jank` driver uses the original 5,000-film distribution with seven nested document cohorts. Each of 21 forward, count-only or predicate-filtered group shapes is warmed and checked against a fixture-derived oracle, timed eight times and traced. Both engine versions compile the same driver and use their ordinary adaptive planner. These controls measure additional query shapes and are outside the matched comparison.

Compile the driver with the same flags above, adding both `$root/benchmarks/analytics` and `$diag` to the module path, using `--name crossover compile crossover`. Run each arm in a separate fresh process.

```sh
"$build/crossover" "$build/cohort-db" > "$build/$arm-cohorts.edn"
```

The additional `forward_crossover.jank` diagnostic alternates the adaptive path with a forced point route in the same M34 process. The forced route temporarily returns nil from `selection/domain`, leaving the original point-access path and result oracle intact. Each arm executes twelve timed observations per cohort with alternating order, and a separate trace verifies which route actually executed. The diagnostic includes the original 1,000-film broad forward shape and an additional 1,280-root cohort near the dirty-overlay crossover. Compile and run it using `--name forward-crossover compile forward-crossover`. The earlier exploratory process used `forward_crossover_overlap.jank` without the 1,280-root cohort. To reproduce that build, copy the file to an isolated driver directory with the name `forward_crossover.jank` before compiling.

The initial profile and overlap/idle crossover records for M34 used the provisional selector with an absolute 512-root minimum. The final M34 source added a 25% required-root-population guard for dirty transactional bases without a current fixed-width delta. Reconstruct the precise provisional source from a copied final M34 tree by applying `provisional-cutoff.patch` from its root, then verify `provisional-m34-source.SHA256SUMS` from the copied `src` directory. The patch is reversible and changes only `hybrid.jank`. Records named `m34-provisional-*.edn`, `crossover-m34-overlap.edn`, `crossover-m34-idle.edn`, `forward-crossover-overlap.edn` and `forward-crossover-idle.edn` use that provisional source. Records named `m34-1000.edn`, `m34-5000.edn` and `forward-crossover-final.edn` use the final guarded source. The final production engine alone enters the main matched comparison.
