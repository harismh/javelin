# M37 access crossover controls

The forward control uses the original 5,000-film fixture, with additional document membership flags. Compact and scattered cohorts vary candidate count, ID span and root predicate selectivity. Three non-round cohort sizes are held out from the original calibration sizes. Every route is checked against the fixture-derived result before and after the original matched edit, one pooled studio edit and 1,000 additional rating edits. The point, typed-ID and bounded-mask routes are forced independently where legal. The automatic route uses the ordinary M37 cost model. Each trace and actual field-coverage observation is collected separately from the twelve timed observations per arm.

The grouped control uses the same cohort fixture and the original grouped queries, including the child-year predicate. It compares the point scope with the typed-field scope and the automatic choice. Four phases cover the sealed snapshot, original matched child edit, one pooled root edit and a high-fan-out change redirecting up to 1,400 children to one parent. Count-only reduction and child-filtered reduction use the same exact reference postings. The trace records actual route, estimated fan-out and alternatives, setup and end-to-end stage timings, and root or child probe work. For typed block scans it records charged rows or the actual dense leaf span when scanned.

The diagnostic series runs independently of the scored comparison and overlaps regression work. Alternating the arms within each process gives a comparative control under the same changing workload conditions. The source includes the exact fixture oracle and all checks. The summary script verifies each expected route, the cost choice for automatic queries, complete observation counts, and timed medians. Independent route traces distinguish model decisions from transient process variation.

An additional original-fixture measured route pass verifies all 19 unmodified workload shapes in both sealed and edited phases at 5,000 films. It records owned execution events and checks the actual measured result against the same independent oracle. The reported latencies include instrumentation and are excluded from scored and crossover statistics.

The original group control alternates automatic access with forced field index probes and forced ordinary block scans. It uses both original document group shapes at 5,000 films before and after the original matched edit, verifies the actual leaf method and checks 144 timed outputs. The automatic broad route retains the fused block implementation, and the automatic small route retains point reduction.

The separate idle follow-up repeats the four cases whose automatic median exceeded the fastest forced median by more than 20% during regression work, plus the high-fan-out group case whose automatic median was approximately half the median of the same forced route. Each case uses the same fixture and edit sequence as the preceding crossover, with fresh forward and grouped databases. The 216 follow-up observations are separate from both the original diagnostics and scored trials.

Reproduce with the final M37 checkout, the original Jank/DLMDB toolchain and fresh scratch paths.

```sh
root=$PWD
diag="$root/benchmarks/analytics/results-m37/diagnostics"
build="$root/target/jank/m37-diagnostics"
mkdir -p "$build"
for entry in cost-crossover group-crossover cost-followup original-routes original-group-control; do
  XDG_CACHE_HOME="$build/cache" jank -O 3 \
    --module-path "$root/src:$root/benchmarks/analytics:$diag" \
    --target-dir "$build" --build-dir "$build/quick" \
    -I "$root/target/jank/dlmdb/libraries/liblmdb" \
    -L "$root/target/jank" -l dlmdb -l z \
    --name "$entry" compile "$entry"
done
"$build/cost-crossover" "$build/forward-db" 12 > "$build/forward-crossover.edn"
"$build/group-crossover" "$build/group-db" 12 > "$build/group-crossover.edn"
# Run the targeted follow-up separately on an idle machine.
"$build/cost-followup" "$build/followup-db" > "$build/idle-followup.edn"
"$build/original-routes" "$build/original-db" > "$build/original-routes.edn"
"$build/original-group-control" "$build/original-group-db" > "$build/original-group-control.edn"
python3 "$diag/summarize.py" --directory "$build"
```

The separate [score confirmation](score-followup/) repeats the unchanged original 5,000-film workload for M36 and M37, two fresh serial processes each, starting in reverse arm order from the main matrix. It has 988 oracle-checked timings across nineteen shapes. Reproduce by pointing the serial runner at verified M37 and M36 binaries in that order, selecting only size 5000, two trials and twelve iterations per sealed query. This archive supplies an independent check on the direction of the smaller sealed regressions.
