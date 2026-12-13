# Worker allocation in jank

For the [steady-state YCSB comparison](../steady.md), see the allocation
controls for [prepared Datalog](prepared-costs.md) and
[key-value reads and scans](kv-prepared-costs.md). The
[runtime profiles](../contention/prepared-runtime.md) measure where
workers spend time at 2, 4 and 8 workers.

The [1–14 worker experiment](../scaling.md) measures allocation at three levels.

- [Point reads](lookup_probe.jank) measure bytes allocated per lookup and per public query.
- [Native allocation](matrix.py) times three BDWGC entry points for 88-byte requests in separate compiled processes.
- [Scratch builds](leaf_controls.py) vary just the ten-field result vector's backing storage during the full query replay. One uses the global free list. Another holds a list returned by `GC_malloc_many` on each worker's stack. The default build uses Immer's ordinary allocator.

The [reproduction steps](../scaling.md#reproduce) cover all three.
The [earlier lookup study](../identity.md) isolates key resolution and query inputs.

## Earlier 64-byte probe

Can a different allocator entry point help the [point lookup](../allocations.md)?
The [probe](allocator_probe.jank) checks that the main thread and each jank
future are registered with BDWGC, jank's garbage collector. Workers meet at a
barrier and start together. Each process runs one case.

Two loops each request 250,000 scanned 64-byte objects per worker.
The `thread-local` label selects `GC_malloc_kind`, which can use a local
free list. The `global-free-list` control uses `GC_malloc_kind_global`.
These names identify the APIs. The installed jank 0.1-alpha reports
`-DGC_THREADS`, `-DIMMER_HAS_LIBGC=1` and `-femulated-tls`. Those flags
alone cannot tell us which allocations actually hit a thread-local list.

The third loop constructs 250,000 jank maps per worker. Each map contains
a number, a string and a two-element vector. The worker retains the
collection until it counts the rows. This exercises object construction
and retention together, so its throughput cannot isolate allocator cost.

## Reproduce

Use the [jank toolchain](../../../examples/jank/README.md) and run from
the repository root. The runner uses three repetitions per case. Override
`ALLOCATOR_ITERATIONS` or `ALLOCATOR_REPEATS` for a shorter run.

```sh
sh benchmarks/ycsb/allocator/run-probe.sh > target/jank/allocator.ednl
```

Each line records a single process. The overall time starts when the main
thread releases the workers, including scheduling, JIT and result collection.
The individual worker times measure their loops. BDWGC heap sizes differ
from the process footprint sampled in YCSB.

[Results and interpretation](findings.md)
