# M50 test feedback measurements

Engine revision `f5576135`, Apple silicon macOS 27.0.1, 14 logical CPUs,
jank 0.1-alpha. The engine sources were unchanged throughout these runs.
Timings are wall-clock seconds, local runs with fresh database scratch paths.
A cold measurement starts with a new compiler artifact/cache directory and
still uses the installed compiler and DLMDB library. A warm measurement uses
the same cache directory but executes the assertions in a new process.

## Results

| Selection and execution mode | Cold | Warm |
| --- | ---: | ---: |
| Quick, matched isolated JIT | 90.815 | 96.583 |
| Quick, cached AOT | ~328 estimate | **2.351** |
| Historical standalone query, JIT | 17.008 | 15.557 |
| Focused query, new AOT | 51.680 | 0.490 |
| Four historical quick checks, isolated JIT (sum of group times) | 30.39 | 29.99 |
| Four historical quick checks, new AOT group | 76.976 | 0.316 |
| Scenario AOT executable alone, two seeds | 250.57 | 1.94 |
| Actual default focused query | cached binary | 0.396 |
| Expanded scenario, 10 seeds and 64 families | same executable | 25.58 |
| Positive replay of one scenario | same executable | 0.25 |
| Signed-bounds AOT | 20.80 | not timed |

The warmed quick command was 41.1× faster than the matched isolated JIT
selection. Warmed focused query on the actual default cache took 0.396s,
versus 15.557s for its historical JIT run. These quick comparisons use the
new five-check selection, which includes a new scenario check beyond the
four historic checks. The complete historical 135-check suite was never
timed.

The isolated five-check JIT arms and warmed default AOT quick ran during
a clean timing window with no other requested compiler workloads. The
focused and four-check AOT builds ran while compiler correctness checks
were active. The scenario executable build used a previously warmed PCH but
fresh engine objects and also overlapped other compiler work. These are
observed local costs, with no CPU isolation. The default quick and focused
warm observations were taken after the other compiler work completed.
The scenario warm duration for two seeds is the group's reported 1.94 seconds
within the actual five-check default run. External timings for default quick
and focused query also include Python runner startup and reporting.

A fresh complete quick run would compile both groups. Its two separately
observed cold components total approximately 328 seconds, or 5.5 minutes.
A complete fresh-cache quick invocation remains unmeasured. The two validated
quick executables occupy 65,435,744 bytes (62.4 MiB). Build object directories
are removed once their first runtime check passes. Locally they were copied
to the default cache without replacing any existing executable, and the
actual documented `script/test-jank --quick`
then passed 5/5 from that cache. A clean checkout, different build root or
engine-source edit incurs the cold compilation cost. The focused query
executable was also placed under the default local cache.

The actual runtime marker outputs are preserved in
[runtime-markers.txt](runtime-markers.txt), together with the expanded
scenario and passing [replay case](replay-check.edn). The warm 10-seed command
executed a different workload without recompiling, reaching all 64 grammar
families. The test runner also detected a support-file edit during one
scenario build, rejected cache publication, and rebuilt against the stable
inputs. Its support-file dependency hashing now follows actual transitive
namespace references, avoiding unrelated test edits.

The full JIT inventory was checked for continuity by comparing registration
with the historical runner. All 31 batched tests and the isolated wire check
executed successfully in the review. The scheduling/cache tests (nine) and
the real signed-bounds runtime passed. See the [M50 correctness ADR](../../../doc/adr/0062-compiler-test-feedback.md)
for further integration and mutation evidence. Full-suite and all-disk
100-seed stress wall times were not measured here. Warm quick met the
15-second aspiration and warm focused query met the two-second aspiration.
Changed, PR and stress timing budgets remain unmeasured.

[Machine-readable timings](timings.jsonl) distinguish the warm default runs,
concurrent build observations and the discarded publication attempt.

## Scope and correctness

The former default runner contained 135 logical checks (136 top-level
commands, counting the sales seed and check separately). M50 preserves all
135, adds `compiler_scenarios`, and schedules the full set as 109 groups.
Four JIT batches contain 31 reviewed namespaced, no-argument checks. Tests
with redefinitions, concurrent state, sockets, custom native declarations,
and independent store arguments retain their process boundaries. The original
AOT signed-bounds sentinel remains AOT. The original compiler plans,
compiler property tests, and dynamic-runtime count kernel remain JIT.
A failed batch retries checks whose start marker never appeared in separate
processes. Full remains the default.

Quick selects four historical semantic tests (transaction, index build,
query and semijoin), plus the new scenario fixture and two generated seeds.
It uses content-addressed AOT executables for the memory group and scenario
separately. The AOT scenario uses real engine operations and an independent
oracle in the static runtime. Full and changed also run the JIT scenario,
with explicit dynamic compiler-route checks in the full compiler property
and plan tests. Each execution requires original test markers and successful
process status. `--jit --isolated` runs the same selected checks as
independent historical-style JIT invocations for matched comparisons.
The two quick scenario seeds cover 16 grammar families with 1,664 generated
direct/prepared comparisons (16 × 2 seeds × 26 snapshots × 2 paths), as
calculated from the scenario loop, plus the golden fixture and harness checks.

`--changed` intentionally expands through namespace dependencies and includes
correctness sentinels. During review a change to `top_k` selected 114 checks.
Unknown runner/fixture changes can select all 136. For clean source edits,
`--focus NAME --jit` can avoid the cost of rebuilding an AOT executable.
The cache is deliberately conservative across engine-source changes because
jank 0.1-alpha does not reliably invalidate already-compiled macro callers.
All engine-source edits invalidate the AOT executable. Test-only invalidation
follows its transitive namespace references. Each key compiles into its
own object directory. The quick AOT path provides repeated-check feedback
once those inputs are compiled.

The local historical baseline in [baseline-direct.jsonl](baseline-direct.jsonl)
was captured before replacing `script/test-jank`. One old standalone query
ran in 17.008 seconds with a fresh PCH and 15.557 seconds on a second run.
A second serial sample was interrupted after transaction, query and
projection completed, to release the machine for correctness checks. Its
individual durations are retained. The interrupted arm produced no aggregate timing.

## Reproduce

Build DLMDB once, then run the supplied measurement driver from the repo root.
It requires an empty destination and logs both compiler output and test
markers. Each arm uses the same cache path for cold and warm iterations and
separate paths from other arms. Use one job to compare wall time.

```sh
script/build-jank-dlmdb
python3 benchmarks/testing/M50/measure.py \
  --arm focused-aot --arm legacy-four-aot --arm quick-jit \
  --build-root target/jank/m50/reproduce
```

The additional `focused-jit`, `legacy-four-jit`, `batch-isolated`,
`batch-jit` and `quick-aot` arms can collect independent measurements of
those paths with fresh caches. The positive replay can be reproduced with
`script/test-jank --focus compiler_scenarios --replay benchmarks/testing/M50/replay-check.edn`.

The focused historical baseline can also be reproduced directly with the old
runner's JIT flags, using an isolated target and PCH location.

```sh
p="$PWD/target/jank/m50/direct-reproduce"
mkdir -p "$p/cache" "$p/build"
export XDG_CACHE_HOME="$p/cache"
/usr/bin/time -p "${JANK:-jank}" \
  --module-path "$PWD/src:$PWD/test/jank" --target-dir "$p/build" \
  -I "$PWD/target/jank/dlmdb/libraries/liblmdb" \
  -l "$PWD/target/jank/libdlmdb.dylib" run "$PWD/test/jank/query.jank"
# Repeat with the same cache for a warmed invocation.
```

The runner contract tests do not require jank or a native library.

```sh
python3 -m unittest discover -s test/runner -v
```
