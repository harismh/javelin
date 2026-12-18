# ADR-0039 · Fuse exact distinct aggregation

**[M27](../../ROADMAP.md#m27-fuse-exact-distinct-aggregation)** · [Decision records](README.md)

## Decision

Run sum, average and count over typed batches when the source does not
prove that the query's logical basis is unique. Keep the existing unique
reducer for sources with a proof. The public `d/q` contract is unchanged.

The logical basis contains the group variables, every aggregate input
(including inputs to count), and the variables retained by `:with`. A
new combination contributes once to its group.
Different groups remain independent. Computed values participate by their
evaluated value, so different inputs that produce the same value can
collapse to one combination.

For example, consider the following query over readings.

```clojure
[:find ?tag (sum ?rank) (count ?rank)
 :where [?reading :reading/tag ?tag]
        [?reading :reading/rank ?rank]]
```

If two readings share a tag and rank 7, the sum is 7 and the count is 1
for that tag. Replacing `(count ?rank)` with `(count ?reading)` retains
each reading identity, so the sum becomes 14 and the count becomes 2.
Keeping the original find and adding `:with ?reading` produces the same
sum and count of 14 and 2.

## Execution and bounds

The [typed reducer](../../src/javelin/query/fused_aggregate.jank) keeps a
hash table of complete basis tuples across batches and a second table
of group totals. Hash collisions are resolved by comparing every field.
Strings compare by content, including embedded zero bytes. Their addresses
are borrowed while the [fusion boundary](../../src/javelin/query/fusion.jank)
pins the requested snapshot. Results own their strings before that pin
ends. Only per-call runtime state holds addresses into the mapping.
Plans retain instructions, slots, types and query metadata for reuse.

Both tables and their scratch count against the spill budget. The group
table receives at most a quarter of the available table space, and an
ungrouped query needs only one group. The remaining space bounds the basis
table. A full table, unsupported type or checked arithmetic failure
leaves no partial result visible. Unsupported plans use the existing
exact path. Execution retries through that path when a guard fails,
against the same snapshot. In particular, exceeding the group or basis
capacity discards both tables before the exact path runs. The unique path
allocates no basis table.

## Verification

The [focused reducer tests](../../test/jank/fused_aggregate.jank) compare
typed batches with the general aggregate reducer, including string
content, computed fields, duplicate keys and guard failures. The
[generated compiler checks](../../test/jank/compiler_properties.jank)
exercise query compilation against the general evaluator on generated
cases. The [measurement report](../../benchmarks/relations/distinct-aggregation.md)
contains workload and control details.

At one million readings, the shared-ranks query took 930.24 ms on M26
and 59.60 ms on M27, compared with 694.03 ms on original Datalevin.
The query matched 316,612 readings and retained 684 distinct tag/rank
keys. Region-ranks took 3,020.57 ms on M26 and 106.41 ms on M27,
compared with 356.72 ms on Datalevin.

These direct-query results are medians of four warm calls per engine
over two fresh processes each. The earlier M26 study used one warm
call at one million readings, so its figures describe a different run.

The wider `:with ?owner` workload exposed the capacity limit. At one
million readings, 923,076 distinct keys exceeded the table capacity.
M27 fell back to the existing exact spill path and took 80.85 s versus
0.98 s on Datalevin. This stress result uses one warm call per engine.
The elapsed time includes the fallback and does not isolate retry overhead.

[M28](0040-typed-spill.md) adds a typed external path for oversized bases.
