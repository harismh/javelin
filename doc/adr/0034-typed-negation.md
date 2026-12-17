# ADR-0034 · Compile typed negation as pinned anti-joins

**[M22](../../ROADMAP.md#m22-compile-typed-negation-and-anti-joins)** · [Decision records](README.md)

## Decision

Compile connected, positive fact patterns inside top-level `not` and
`not-join` into existence probes over the same revision-pinned columns as
the positive row source. Reject a row as soon as a witness exists. Scalar
presence and packed owner ranges handle missing attributes and wildcards.
For multivalued attributes, probe values until a complete witness is found.
No negative result relation is materialized.

Implicit `not` shares the outer bindings. Explicit `not-join` shares its
declared variables and global inputs, keeping other variables local to the
probe. The planner records negative-only attributes in the snapshot schema
and read lease. Both fused batches and the ordinary typed row producer apply
the same probes. A failed fused read discards its private result before
retrying through the existing execution path.

```clojure
[:find ?reading
 :where [?reading :reading/owner ?person]
        (not-join [?reading]
          [?reading :reading/owner ?owner]
          [?owner :person/region "west"])]
```

Only `?reading` is correlated. The probe stops when it finds a west-region
owner, and the reading is excluded.

## Boundaries

The initial compiler accepts up to 24 connected three-term patterns per
negation over long, reference and string columns. It supports literals,
scalar inputs, wildcards, repeated variables and reference chains.
Unsupported types, disconnected or unbound shapes, nested logical forms,
negative predicates and negation involving computed bindings retain the
general evaluator. Unindexed attributes and stale or incompatible views
follow existing fallback rules. The public query and preparation APIs
remain unchanged.

[Focused tests](../../test/jank/anti_join.jank) compare direct and prepared
queries against the general evaluator, including many-valued witnesses,
local variable scope, overlays and retained snapshots after compaction.
The [negation study](../../benchmarks/relations/negation.md) records
the measured cases, controls and fallback costs.
