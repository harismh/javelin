# M36 typed candidate projection controls

The driver uses the original unified-search fixture, exact rank oracle and matched edit. It alternates the normal typed route with the existing binding-row path, selected by temporarily disabling the new projection plan. Broad forward joining also runs with the bounded selection domain disabled to measure the typed point gather. The latter retains the same projection and candidate set. Each shape and route has twelve warm observations per phase and fixture size. Each observation and independently gathered route trace is checked against the exact fixture answer. The retained sealed snapshots are checked again after the matched edit.

Traces and explain reports come from separate untimed queries. The trace records the actual projection, number of native registers and output slots, the candidate count and the selected and surviving roots. Binding controls on the broad forward shape keep the dense selection and its pushed numeric filter. Root-only search controls use the preceding generic standalone or hybrid binding projection. The native typed point controls read the candidate roots through snapshot-checked probes.

The diagnostics ran during regression work and are excluded from scored medians. Their alternating order offers a within-process comparison, while background load and runtime variation remain relevant to absolute latency. The summary verifies the actual selected routes, matching result sizes and all 1,104 timing records.

Reproduce from the repository root with M36 checked out and the pinned Jank/DLMDB toolchain.

```sh
root=$PWD
diag="$root/benchmarks/analytics/results-m36/diagnostics"
build="$root/target/jank/m36-diagnostics"
mkdir -p "$build"
XDG_CACHE_HOME="$build/cache" jank -O 3 \
  --module-path "$root/src:$root/benchmarks/analytics:$diag" \
  --target-dir "$build" --build-dir "$build/quick" \
  -I "$root/target/jank/dlmdb/libraries/liblmdb" \
  -L "$root/target/jank" -l dlmdb -l z \
  --name typed-candidates compile typed-candidates
for size in 1000 5000; do
  "$build/typed-candidates" "$build/diagnostic-db-$size" "$size" > "$build/typed-candidates-$size.edn"
done
python3 "$diag/summarize.py" --directory "$build"
```
