# ADR-0072 · Explain how a query result changed

**Experiment · [M59](../../ROADMAP.md#m59-explain-how-a-query-result-changed)** · [Decision records](README.md)

## Which invoice changed?

Acme has three invoices for $3,000, $3,000 and $6,000. A report groups
invoices by the customer's current region.

```clojure
[:find ?region (count ?amount) (sum ?amount)
 :with ?sale
 :where [?sale :sale/customer ?customer]
        [?sale :sale/amount ?amount]
        [?customer :customer/region ?region]
 :order-by ?region]
```

The two $3,000 invoices count separately because `:with ?sale` keeps
the invoice identity in each distinct input to the aggregates. With
only these invoices, correcting Acme's region changes the answer from
`[["East" 3 12000]]` to `[["West" 3 12000]]`.

| What changed? | What the two snapshots show |
| --- | --- |
| Result | East disappeared and West appeared. |
| Inputs to the totals | The same three invoices moved between groups. |
| Supporting facts | All three joins now use Acme's West assignment. |
| Stored facts used by the query | Only Acme's East assignment left and its West assignment entered. The amounts and customer references stayed put. |

If the query selects only East, all three invoices disappear from the
answer. Their references stop contributing even though the database
still contains them. The new West assignment never helps prove an East
sale, so that narrower query only reports the lost East assignment.
A comparison can explain the evidence a query used. It cannot recover
an edit outside that evidence.

## Decision

Keep [differential provenance](../../src/javelin/query/provenance_diff.jank)
as an internal, on-demand operation. Compare one supported query with
fixed inputs and schema at two available snapshots. Keep the public
query API, transaction path and storage format unchanged.

* `compare` builds [factorized proofs](0065-factorized-provenance.md)
  for both snapshots. It works with exact change tracking off.
* `compare-states` uses proofs a reader already holds. The reader can
  [advance](0069-incremental-aggregates.md) one retained state to get
  the second. If the change window expired, a rebuild is sufficient.
  The comparison itself never reads the journal or change window.

The report distinguishes a change in the visible answer from a change
in the number of proofs of each distinct input. Replacing one proof
with another can preserve both. It therefore also compares the proof
expressions for each root entity and input. For a minimum, the report
keeps the [tied winners](0068-minimum-witnesses.md) at each end. Losing
one winner can leave the minimum unchanged.

Reordering factors or alternatives does not change a proof. The
comparison flattens nested products and sums of the same kind and
preserves repeated operands. It never distributes products over sums.
This works for a fixed plan. It does not establish equivalence between
arbitrary rewrites of a query.

To distinguish a lost contributor from a deleted fact, the reader
looks in the other snapshot. It checks only the facts that entered
or left the set of contributors. If one invoice stops using a customer
assignment but another still uses it, that assignment remains in the
set. The individual proofs still show which invoice changed.

## Limits

Both snapshots must carry the same store identity. The comparison
rejects expired read scopes, unknown origins, incompatible plans and
detached projections such as filtered snapshots. It never opens a
connection to recover facts outside the supplied values.

[ADR-0071](0071-history-policy.md) keeps durable history optional.
Comparing East with East cannot reveal a move to West and back. Even
when the result changes, the comparison cannot identify the actor,
time, order or intent of edits between the snapshots. Applications
that need that evidence must preserve it explicitly.

## Evidence and next step

The [endpoint tests](../../test/jank/provenance_diff.jank) exercise
changes to references, tied minima, unchanged totals and incompatible
inputs. The [witness test](../../test/jank/provenance_witnesses.jank)
independently enumerates the proofs for 128 subsets of seven facts.
It checks 127 transitions in both the graph and packed formats.

In the [M59 benchmark](../../benchmarks/provenance/M59/README.md),
one customer moved eight of 1,024 invoices. With exact changes
available, refreshing a retained graph and comparing it took **16.1 ms**
at the median. Including planning and constructing the first graph
raised the time to **30.3 ms**. Building both explanations from scratch
took **59.9 ms** including planning. The [writer's tracking cost](../../benchmarks/provenance/M58/README.md#write-study-results)
is separate.

The reader skipped proof comparisons for 1,016 shared roots, but still
visited both graphs to collect contributors and summarize groups. Even
comparing the same revision took **17.0 ms** with a retained graph.
Packed proofs require decoding during that traversal. Refreshing and
comparing them on the customer edit took **94.7 ms**.

Keep fresh comparison available for occasional use. For repeated
comparisons, test whether a reader can reuse contributor counts and
group summaries across shared roots. A fact can contribute to several
roots at once. Dropping one root must only remove the fact from the
explanation when its last contribution disappears. Measure the added
memory against the work saved on sparse changes and a full rebuild.

[M60](0073-reuse-unchanged-proofs.md) tests that tradeoff with a
reader that counts how many roots use each fact.
