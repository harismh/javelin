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
`not-join` variable scope and the ordinary compiled route after a
forced late fused decline.

Logical filters record the leaf count under `:logical-probes` and the
probe method under `:logical-method`. The execution checks cover
`or`, `or-join`, nested negation and conjunctions inside branches.
Two successful arms must contribute one row to an aggregate. If an arm
fails, the next arm can bind the same names independently. Prepared checks
vary scalar inputs and compare current, overlaid and retained snapshots.

Branches that extend a row record `:branch-outputs` in slot order and
`:branch-stages` under the source. A branch-local negation can also use
this path with an empty output vector. The checks trace the producer and
the consuming operator separately. When the owner and recipient are the
same person, their name reaches the next join once. When they differ,
the aggregate counts both with `:with ?who` and only one without it.
Forced late declines verify that projection and aggregation can replay
the source into the ordinary compiled operators. An unsupported string
predicate inside an arm or an oversized tree uses the general evaluator.
A malformed plain `or` must report insufficient bindings.

For row extensions the fixture keeps both physical keys, the one
reported by the source and the one used by its consumer. The source
also reports `:dependencies` when all arms agree on a single-valued
lookup. The mixed pair retains the varying metric. The page orders
by post alone even though each arm binds a hidden label through a
different local name. M26 removes unused branch exports from the
row and records them in `:pruned-outputs`. An empty `:branch-outputs`
vector still records a row extension. It contributes at most one
row per matching input. A varying person can still determine a live
label when the aggregate requests both. Hiding the person output lets
the fused aggregate run when the post is retained. If the query hides
the post itself, M27's typed aggregate deduplicates the recipient
before updating the group. The fixture records the bounded hash
basis stage and checked runtime fallback. Three ordinary aggregate
fixtures exercise count-only string values, computed `:with` values,
multiple measures and a non-injective arithmetic expression.
The execution checks require the fused consumer in both direct and
prepared calls. A separate composable branch test forces a real capacity
retry after accepting more than one batch and verifies actual spill I/O
during the exact replay.

The [generated checks](../../jank/compiler_properties.jank) compare these
queries with an independent model over renamed variables, shuffled
clauses, optional fields, single and multiple values, and transaction
edits. They also record which disk queries reached a fused logical probe
or a row extension in direct and prepared execution. The generated
extension cases include overlapping multivalued labels, two output
variables, branch-private names, and a join through an emitted reference.
The checks distinguish unique fused aggregation from fused aggregation
requiring exact basis deduplication. They record proven dependencies
and the counts of live and pruned exports on the executed source.
The same tag lookup shared by both arms is deterministic in a
single-valued schema and can produce multiple answers in a multivalued
schema. A live tag requested by `:with` keeps those multiplicities.
An aggregate that keeps a score shared across posts still needs exact
distinct. Two additional generated families combine string count inputs,
computed aggregate or `:with` values, and group keys across renamed
schemas. A 100-case all-disk run requires branch routes before and after
edits and after compaction. The default sweep puts its first two cases on disk and requires a
successful distinct-measures route. Those two seeds repeat the score
pattern for the computed-measure family, exercising exact fallback.
The configured all-disk sweeps additionally require actual successful
typed distinct aggregation in both new families for direct and
prepared calls across all three current-snapshot phases.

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

## Composed compiler scenarios

[`compiler_scenarios.jank`](../../jank/compiler_scenarios.jank) runs a
bounded grammar of score filters, correlated negation, tag and owner
lookups, overlapping unions, projections and aggregates. The independent
model uses maps and sets. The quick run covers every pair of filter,
branch and output mode. A run of at least ten seeds covers the full
cross-product. Variable renaming and independent lookup order vary with
the seed. Each prepared query is reused across current, simulated and
retained snapshots after individual edits.

The checked-in [scenario](scenarios.edn) records each transition as
overlapping witnesses disappear. A separate multivalue count detects
loss of `:with`. The harness also checks a deliberately injected mismatch,
shrinks it, saves and reloads the case, and verifies the clean replay.

The [incremental check](../../jank/incremental_witnesses.jank) uses the
same seven initial facts. It assigns a token to each fact, lists the
ways each answer can be derived and tests every subset. For each
present fact it commits a retraction and then adds the fact back.
It checks automatic selection and forced incremental execution against
the same model, including each post's contribution. Direct and prepared
queries verify the visible rows. A separate case changes the category
of a shared owner. The visible answer stays the same after a rebuild,
but the next tag removal depends on the new counts.

The [provenance check](../../jank/provenance_witnesses.jank) compares
the actual facts used in each derivation across all 128 subsets of
the same fixture. It expands the small expressions and compares
multisets of products. Using the owner link twice must leave two
copies of its token in a product. Both the in-memory graph and the
decoded packed form must agree with the independent model. A separate
film example checks that 30 credits stay factored when they support
200 actor and director pairs.

The delivery example in the same test joins parcels to routes through a
shared depot ID and routes to shifts through a driver. It changes the
references and the driver ratings across 32 states. Both clause orders
must yield the same rows, counts and original facts, even after a
retained result advances to a new revision.

The [planning check](../../jank/provenance_planning.jank) verifies when
the compiler builds instructions for visiting individual facts. Asking
twice must reuse the same branch descriptors. The
[column check](../../jank/provenance.jank) verifies that a successful
weighted count can leave those instructions and both alternative
operator templates unused.

The [minima check](../../jank/provenance_minima.jank) follows tied
winners and optional values across revisions. The [column
test](../../jank/provenance_native_minima.jank) checks that a minimum
can use the typed operator without constructing its witnesses. The
[JOB corpus](../job/README.md) checks all 113 original queries through
the logical evaluator.

The [aggregate tests](../../jank/provenance_aggregates.jank) compare
retained counts, sums and minima with fresh results after edits. The
[witness tests](../../jank/provenance_witnesses.jank) exchange two
drivers' scores across commits. Readers reaching the same revision
in one or two steps must agree on both the results and the facts
behind them. Five more queries cover all 64 subsets of six tags.
Each query has an independent rule for counting its supporting rows.
The [strategy tests](../../jank/provenance_strategy.jank) check when
the engine can reuse an answer, update it or rebuild it.

The [storage tests](../../jank/provenance_storage.jank) move 96 sales
between stores in two batches. The first changes the number of proofs
for each amount. The second removes one group. A reader that skips the
first batch must recover the same facts and totals as one that reads
both revisions. A separate check combines symbolic, numeric and Boolean
proofs on both sides of the small root cutoff.

The [differential tests](../../jank/provenance_diff.jank) compare
explanations at two snapshots. The [witness fixture](scenarios.edn)
also supplies seven facts with independently enumerated proofs.
For all 127 transitions between successive subsets, the witness test
checks both in-memory and packed proofs. It uses the original subsets
to decide which facts actually changed. For example, removing an owner
can stop a tag from contributing while leaving that tag in the store.

The [same test](../../jank/provenance_witnesses.jank) carries an
[indexed reader](../../../doc/adr/0073-reuse-unchanged-proofs.md)
through edits to overlapping branches, delivery routes, driver
ratings and tagged groups. Each explanation must match a fresh
comparison using only the two database values. One reader sees an
intermediate tie. Another reader skips it. Both must identify the
same winners and supporting facts at the final revision.

The witness test also compares retained proofs after the connection
closes. Changing the owner of a post with 32 tags preserves both the
answer and its support count. The proof must show the new owner. Both
directions of comparison cover compressed and uncompressed packages,
mixed formats, and an independently rebuilt target.

From the repository root, use a writable scratch directory.

```sh
work=$(mktemp -d)
script/test-jank --focus compiler_scenarios
script/test-jank --focus query_maintenance --focus incremental_witnesses
script/test-jank --focus provenance --focus provenance_storage --focus provenance_witnesses
script/test-jank --focus provenance_graph --focus provenance_native --focus provenance_planning
script/test-jank --focus provenance_minima --focus provenance_native_minima --focus provenance_job
script/test-jank --focus provenance_aggregates --focus provenance_strategy --focus provenance_diff
script/test-jank --focus compiler_scenarios --jit --seed 5000 --cases 10
script/test-jank --focus compiler_scenarios --replay /path/to/replay.edn

# Direct invocation
JANK_MODULE_PATH="$PWD/test/jank" script/jank run test/jank/compiler_scenarios.jank -- "$work"
```

Failures retain `initial.edn` and, when reproducible, `replay.edn` in a
unique directory under the scratch root. The reducer preserves the
failure signature and tries at most 24 reductions. The entrypoint rejects
files from other suites. The generated model currently uses two entity
types and one multivalued attribute.
