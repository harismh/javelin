# ADR-0001 · Build the embedded engine in jank

**Accepted · Current design** · [Decision records](README.md)

## Context

The Datalog API, planner and loops over native data need a shared view of
values, types and ownership. The earlier port split execution across
language boundaries.

## Current decision

Expose the embedded API through [`javelin.core`](../../src/javelin/core.jank).
Write the planner and operators in jank. Use its C and C++ interop for
[DLMDB](../../src/javelin/lmdb.jank), [mapped files](../../src/javelin/columns/io.jank)
and native loops. The build links the tested DLMDB library. DLMDB still
owns its storage engine, transactions and page management.

## Consequences

The same code can run in a dynamic process and an ahead-of-time build.
The compiler, runtime allocator and interop costs affect both. A native
call can return a borrowed address, so the caller must finish using it
before the transaction or mapping ends.

The [build instructions](../../examples/jank/README.md#build-and-run)
identify the dependencies. The [paired JOB runs](../../benchmarks/JOB-bench/results/2026-12-12-paired/README.md)
measure warm execution and peak physical footprint. Their 201 MiB figure
excludes much of the clean file-backed data mapped by the process.
