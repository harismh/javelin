# ADR-0009 · Compile reusable query shapes directly to jank

**Accepted · Current design** · [Decision records](README.md)

## Context

Many queries differ only in attribute names or parameter values. A
compiled loop can serve several queries if it receives the right inputs
at execution time and preserves Datalog result semantics.

## Current decision

[Normalize a supported branch](../../src/javelin/query/branch.jank)
by operation, types and reference width. [Count kernels](../../src/javelin/query/count_kernel.jank)
can use ahead-of-time functions or compile a generated jank form in a
dynamic runtime. Each call supplies its own columns and cutoff.
[Filtered minima](../../src/javelin/query/minimum.jank) choose dense or
sparse loops. Prepared [point projections](../../src/javelin/query/projection.jank)
can pass one to ten fields directly to a caller's `{:consume f}`.

## Consequences

Generated code can be reused across revisions. Cached code must never
retain a borrowed pointer or a row. A callback changes the result
contract. On a miss it is skipped. A hit can return `false`.

At eight workers the [YCSB C point loop](../../benchmarks/ycsb/point-consumer.md)
returned 2.33M vectors/s against Datalevin's 1.51M. Javelin's callback
reached 2.74M reads/s with 3 µs median and 8 µs p99 latency. The separate
single-worker control measured zero BDWGC bytes per warmed fixed-arity
callback lookup. This counter excludes some native allocations.
