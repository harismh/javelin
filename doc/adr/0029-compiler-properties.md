# ADR-0029 · Differential checks for query compilation

**[M17](../../ROADMAP.md#m17-check-query-compilation-with-plans-and-generated-cases)** · [Decision records](README.md)

## Decision

Exercise the existing query compiler against deterministic, generated
small databases. The [property suite](../../test/jank/compiler_properties.jank)
uses a separate map-and-set model for transactions and answer construction.
It varies attribute names, cardinality, optional values, reference fanout,
variable names, clause order and duplicate clauses. Query families cover
ordered windows, projected distinctness, grouped counts, `:with`,
count-distinct, scalar counts and minima.

The [compiler plan corpus](../../test/reference/compiler-plans/README.md)
also fixes 15 normalized plan fixtures. Its verification checks actual
operator execution alongside the plan descriptions, including compiled
and runtime-compiled paths where available.

Compare direct and prepared execution on current, retained and simulated
snapshots. Two cases also import typed columns, apply edits and compact
them. Fact sources exercise the bounded and general evaluators. The suite
checks that ordered-distinct spilling actually occurs and runs a JIT
prepared scalar count when runtime compilation is available.

## Reproduction

From the repository root, use a fresh writable scratch directory.

```sh
scratch=$(mktemp -d)
script/jank run test/jank/compiler_properties.jank -- "$scratch"
script/jank run test/jank/compiler_properties.jank -- "$scratch" 5000 100 /tmp/compiler-failure.edn
# Only if a failure file was written
script/jank run test/jank/compiler_properties.jank -- "$scratch" replay /tmp/compiler-failure.edn
```

The optional arguments select the starting seed, case count and a new
failure file. The file is created only on failure and is never overwritten.
It contains the minimized schema, initial rows, edits, query forms and
inputs, so replay does not depend on the generator's current algorithm.
The runner prints the same case on failure when no file is requested.

The shrinker removes entities with their dependent posts, edits and
individual tags. It keeps the same failure kind, query, snapshot phase and
execution path. Exceptions must also retain their class and message.
A deliberately injected value mismatch checks that shrinking preserves
the failure and reduces the case. It also writes, reads and replays the
minimized fixture in private scratch storage.

The default seeds 1701–1706 and the extended seeds 5000–5099 passed.
The suite observed the ordered-distinct stage and a compiled JIT leaf.
Only the first two cases in each range use disk imports and compaction.
The plan corpus separately checks selected operators actually run.

## Consequences

This is a deterministic regression tool, not an exhaustive proof.
The small model covers selected query families and valid transactions.
It does not model arbitrary Datalog, concurrency or crash recovery.
The ordinary focused suites remain responsible for those behaviors.
