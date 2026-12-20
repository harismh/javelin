# ADR-0062 · Check compiled queries across revisions

**[M50](../../ROADMAP.md#m50-check-compiler-changes-across-revisions)** · [Decision records](README.md)

## What must stay true?

Prepare a query once. Run it against a database value, a proposed
edit from `d/db-with`, the committed edit and the original database
value again. At every step the prepared and ordinary queries must
agree with a separate model of the facts at that revision.

The [union example](../../test/reference/compiler-plans/scenarios.edn)
returns a label if it is a post tag or the author's category. When
both branches supply the same label, removing the tag leaves the
answer unchanged. Changing the category then removes the last reason
for that answer to appear. The original snapshot must still return it.

## Which combinations run?

The [scenario test](../../test/jank/javelin/test/compiler_scenarios.jank) combines
four filters, four ways to bind a label and four projections or
aggregates. For each filter and branch pair, choose the output by
adding their indices modulo four. The resulting 16 combinations
exercise every pair of choices. The test checks that coverage directly.
A bug that depends on a particular triple may escape this sample, so
the extended run exercises all 64 combinations.

Each seed supplies six edits. For each query the test checks the
initial state, three states per edit (simulated, committed and
retained), then the original snapshot and all six retained snapshots
again. That gives 26 comparisons per execution path. The two quick
seeds exercise 1,664 direct and prepared answers. Ten seeds with all
64 combinations exercise 33,280 answers.

The model uses ordinary maps and sets. It computes expected answers
from the input records and operations independently of query planning.
The [M17 checks](0029-compiler-properties.md) still compare physical
plans and observe actual execution. A correct result from the general
evaluator can hide a compiled operator that always declines.

The [JOB fixtures](../../test/reference/job/README.md) add another
independent check. An empty result alone cannot tell us whether a
join dropped every match. The two fixtures provide nonempty Datalevin
answers for 54 of the 113 original query forms, covering every family.
Removing one cast note makes query 10a empty while 10b keeps its match.

## What can be reused?

The [test runner](../../script/test-jank) can reuse a compiled executable.
Each invocation must still run the assertions and report the expected
completion markers. A compiler exit status alone is insufficient.
Some ahead-of-time failures print an exception and exit successfully.

The runner keys executables by the engine sources, selected tests,
test dependencies, compiler and build inputs. It rechecks the inputs
before publishing a build. This prevents an edit during compilation
from putting the new program under the old key. A test failure in a
shared process still fails the run. Any later tests that never started
get a separate attempt so their results remain visible.

Run the [full suite](../../examples/jank/README.md#tests) to exercise
the dynamic runtime, on-disk data and process boundaries. Use the
[timing study](../../benchmarks/testing/M50/README.md) to distinguish
the cost of a rebuild from the cost of rerunning a cached executable.

## Can the tests detect a wrong answer?

Run the [negative controls](../../test/jank/mutations.py) on demand
or in an extended test job.

```sh
python3 test/jank/mutations.py
python3 test/jank/mutations.py --only stale-prepared
```

Each selected test must first pass against unchanged sources. Then
each fault runs in a separate process with its own source copy and
compiler cache. A fault counts as detected only when the expected
assertion or scenario fails. A missing edit target, compile error,
crash or unrelated failure fails the control run.

| Fault | Expected evidence |
| --- | --- |
| Include a strict upper bound | A row at the cutoff enters the ordered page. |
| Invert negation | The set of entities without an outgoing edge changes. |
| Allow duplicate top-k tuples | The heap and the distinct set disagree about their size. |
| Drop `:with` during preparation | The first count loses a post and tag pair. |
| Capture the original database in a prepared query | The count after a simulated retraction still includes the removed tag. |
