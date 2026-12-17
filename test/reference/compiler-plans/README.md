# Compiler plan checks

[`plans.edn`](plans.edn) is the reviewed physical-plan fixture for
[`compiler_plans.jank`](../../jank/compiler_plans.jank). The test keeps
methods, join edges, sort and distinct phases, kernel shapes, window
capacities, access keys, and fallback reasons. It omits estimated costs,
cache state, store and revision IDs, and generated code containing fresh
symbols. Maps are normalized for predictable diffs. Join stage order,
projection order, and edge directions are significant.

The golden compares planning evidence from public `d/explain`. Separate
test assertions check actual answers and operator calls observed through
test-only wrappers. These include a generated count branch and its JIT
variant, a fused arithmetic aggregate, typed minima, and prepared point and
range readers. The compiled relation cases exercise fused streaming, native
distinct projection, ordered top-k, and the separate distinct basis
required by `:with`. Execution checks cover narrow native batch insertion,
the text-cache branch on a repeated label, and the ordinary vector reader
used for wide fused projections. An oversized window uses the ordinary
compiled projection. A forced fused decline
verifies that this ordinary route remains available at runtime. An outdated
snapshot must decline borrowed columns.
The JIT plan and execution checks require the dynamic jank runtime.

The negation fixtures record the typed source strategy and verify that
the fused probe actually completes for missing, literal, input and
reference negation. They also check prepared execution, explicit
`not-join` variable scope, unsupported nested forms and the ordinary
compiled route after a forced late fused decline.

The bulk collision fixture keeps two unequal projected tuples with the
same runtime hash. It checks bulk completion through direct and prepared
queries. Under a smaller staging budget the same query actually drains
to the ordinary transient. Both paths preserve exact set membership.

The bounded sort fixtures deliberately include identical explain plans
for two inputs. One runs a fused order and distinct pass. The other
encounters a mixed numeric row late, declines fusion, and runs distinct
and sort separately. A negative control makes a selected minima tree
decline while the general interpreter still returns the correct answer.
The execution check must detect that change.

## Review a plan change

The normal test reads the tracked fixture and fails on mismatches, printing
the differing key path, expected value, and actual value. It never writes
the tracked file. To inspect a proposed update from the repository root:

```sh
work=$(mktemp -d "$PWD/target/jank/compiler-plan-review.XXXXXX")
script/jank -O 3 run test/jank/compiler_plans.jank -- "$work" --emit-candidate > "$work/candidate.edn"
diff -u test/reference/compiler-plans/plans.edn "$work/candidate.edn"
```

Review the reason for each plan change and the accompanying execution and
answer assertions. Apply the intended fixture edits explicitly and run
`script/test-jank`. To try an alternate fixture without changing the
repository, pass `--check /path/to/fixture.edn` after the scratch path.
