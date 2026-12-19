# M35 field preparation and crossover controls

These controls use the frozen M35 source and separate builds. All diagnostic queries and borrowed field tuples are checked against the fixture-derived oracle. They were run during regression work and are excluded from the scored comparison. Alternating routes within a process reduces sensitivity to changes in background load, but timings remain diagnostic.

The `field_coverage.jank` driver uses the unchanged unified-search fixture and matched edit. For the forward and grouped queries it alternates the normal M35 attribute coverage route with the fallback triggered by returning nil from `delta/scoped`. Both variants use M35's compact-reference page patcher. Each process checks complete field tuples for both variants, warms each query, then times twelve field leases and twelve complete queries per phase and route. The lease stops after collecting owned view descriptors and copy statistics, before query projection. Trace records identify the actual preparation method, replacement rows inspected or fixed-cell records used, and the copied page size and physical width. The separate query oracle also verifies retained sealed snapshots after the matched edit.

Reproduce from the repository root with M35 checked out, the pinned Jank/DLMDB toolchain, and fresh scratch paths.

```sh
root=$PWD
diag="$root/benchmarks/analytics/results-m35/diagnostics"
prior="$root/benchmarks/analytics/results-m34/diagnostics"
build="$root/target/jank/m35-diagnostics"
mkdir -p "$build"
build_arm() {
  entry="$1"
  XDG_CACHE_HOME="$build/cache" jank -O 3 \
    --module-path "$root/src:$root/benchmarks/analytics:$diag:$prior" \
    --target-dir "$build" --build-dir "$build/quick" \
    -I "$root/target/jank/dlmdb/libraries/liblmdb" \
    -L "$root/target/jank" -l dlmdb -l z \
    --name "$entry" compile "$entry"
}
build_arm field-coverage
for size in 1000 5000; do
  "$build/field-coverage" "$build/field-db-$size" "$size" > "$build/field-coverage-$size.edn"
done
build_arm forward-crossover
"$build/forward-crossover" "$build/crossover-db" > "$build/forward-crossover.edn"
python3 "$diag/summarize-fields.py" "$build"/field-coverage-*.edn
python3 "$prior/summarize-crossover.py" "$build/forward-crossover.edn"
```

The forward crossover reuses the exact finalized M34 driver and eight document cohorts over a 5,000-film fixture plus the original 1,000-film broad forward shape. It alternates M35's actual planner against forcing the old point route by disabling construction of the dense selection domain. The checks and trace are the same as [M34's diagnostic](../../results-m34/diagnostics/README.md).
