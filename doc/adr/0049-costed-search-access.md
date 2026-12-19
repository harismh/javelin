# ADR-0049 · Choose search access paths at execution time

**[M37](../../ROADMAP.md#m37-costed-search-access-and-measured-explain)** · [Decision records](README.md)

## Why defer the choice

Consider a query that finds 384 movies, filters them by rating and
returns their studios. The movies might occupy 384 consecutive IDs or
span thousands of IDs. A transaction might have changed one rating or
only the documents used for search. The query text and the number of
matches are identical in all four cases. The cost of reading the ratings
can differ substantially.

Keep the logical plan reusable. After the ranked searches have finished
their own windows, choose a physical reader using the actual candidate
IDs and metadata from the supplied revision. Keep that decision local to
the invocation. The caller continues to use the same Datalog and `d/q`.

## Cost the eligible readers

For a [scalar forward join](../../src/javelin/query/hybrid.jank),
compare three routes.

| Reader | Work it pays for |
| --- | --- |
| Point probes | Look up fields for each candidate, consulting replacements for changed attributes. |
| Typed gather by ID | Prepare the required fields once, visit just the supplied IDs and check predicates as their operands become available. |
| Dense selection | Prepare the fields, build a mask over a bounded interval, filter the mask and gather the survivors. |

The [estimator](../../src/javelin/query/access_cost.jank) uses the
[change manifest](0047-attribute-coverage.md) to estimate how many
records and blocks a read may have to patch. For a field that could
span multiple blocks, it samples at most 64 owner IDs across at most
16 values in the attribute index. Two large IDs on unrelated movies
should have little effect on the estimated cost of reading credits.
The model also considers the number of steps, output width and
estimated predicate selectivity.
The weights represent relative work on the calibration machine. They
can mispredict correlated filters or a very different storage device.

For [incoming references](../../src/javelin/query/group_access.jank),
distinguish counting the members of an index entry from fetching
individual children to test a predicate. Only the latter pays for
reading each child's fields. Bound the work spent estimating fan-out.
If the point path exceeds its budget, the field reader can still choose
between indexed access and a block scan.

## Keep eligibility separate from cost

An estimate cannot make an unsafe reader eligible. The [mask](../../src/javelin/query/selection.jank)
still requires a span of at most 65,536 IDs and density of at least one
in eight. The point path for grouped counts admits at most 512 roots
and 8,192 children for an index count or 2,048 for a filtered count.
A reader must acquire the correct snapshot before touching
physical data. If access fails, retry a safe alternative or return to
the ordinary evaluator. No borrowed pages or mutable masks enter the
cached plan or the query result.

## Observe one execution

`d/explain {}` describes the plan without running the query. An
eligible operator can list alternatives whose selection depends on
the search result. To see the decision, use a local database and
inspect the execution returned by the same API.

```clojure
(let [{:keys [execution]} (d/explain {:run? true} query db)]
  (select-keys execution [:route :result-size :elapsed-ns :events]))
```

The call runs the query once, including any user callbacks, and
returns its value under `:execution :result`. The [collector](../../src/javelin/query/measurement.jank)
keeps up to 64 events for that invocation. Nested queries and other
threads have separate scopes. Events for instrumented readers can
compare the planned and completed routes, setup cost, estimates and
actual counts. For example, a forward join can emit several rows that
project to the same distinct output. Compare the operator's
`:actual-rows` with the final `:result-size` to see the difference.
If a grouped count declines a query that also computes a sum, its
reason stays in the event list. When the compiled pipeline handles
that query, the final route is `:pipeline`. Timing includes the cost
of collecting events. Use ordinary `d/q` for benchmark timings.

## Evidence

[Execution tests](../../test/jank/measured_explain.jank) compare the
reported value with ordinary execution and exercise callbacks,
retained snapshots, nested calls and remote rejection. [Route tests](../../test/jank/costed_access.jank)
cover sparse and dense ID sets, widely separated replacements, missing
coverage and a parent with many children. [Gather tests](../../test/jank/forward_gather.jank)
exercise the scalar readers. The [M37 study](../../benchmarks/analytics/M37.md)
compares alternative readers on the same inputs. The [overall report](../../benchmarks/analytics/M34-M37.md)
compares all four milestones with Datalevin.

In the [route experiment](../../benchmarks/analytics/results-m37/diagnostics/),
after a fixed-width edit, 384 scattered candidates took 9.501 ms
with forced point reads and 1.391 ms with a typed gather. Their ID
span ruled out a mask. With 16 parents and many children, a pure count
took 1.109 ms with point reads and 11.620 ms with typed fields. Adding
a child predicate reversed the choice, at 51.035 ms and 12.311 ms
respectively. These controls ran alongside the test suite. The serial
comparison measures end-to-end query latency separately.
