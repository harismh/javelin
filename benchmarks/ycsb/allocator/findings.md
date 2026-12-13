# Allocator diagnostics

The [follow-up](../scaling.md#should-we-change-the-allocator) tests the
same choice on real point queries with up to 14 workers.

All workers reported successful BDWGC registration in all 36 processes.
The default allocation API had the shorter median loop at one and two
workers. The explicit global free list took less time at four and eight.

The [probe](README.md) ran independently of the database benchmarks on
December 13, 2026, on the same Apple M4 Pro and jank 0.1-alpha. Each cell
is the median of three fresh processes. For the two allocator columns,
we take the slowest worker's loop in each process. Each worker allocates
250,000 scanned 64-byte objects. The last two columns are from a separate
jank map, string and vector workload.

| Workers | `GC_malloc_kind` | `GC_malloc_kind_global` | jank rows/s | BDWGC heap after jank loop |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 4.68 ms | 5.21 ms | 1.240 M | 170.9 MiB |
| 2 | 11.10 ms | 13.10 ms | 1.083 M | 330.9 MiB |
| 4 | 58.99 ms | 41.05 ms | 0.677 M | 634.9 MiB |
| 8 | 181.08 ms | 103.24 ms | 0.345 M | 1,242.9 MiB |

At eight workers the slowest loops took 174.5–184.9 ms on the default
path and 100.4–105.8 ms on the global path. This is a reason to test
the allocator choice in a controlled runtime build. Actual queries
allocate a mix of sizes and retain objects for different lengths of
time. The synthetic loop cannot predict a change in query throughput.

The [database experiment](../allocations.md#where-the-workers-waited)
therefore kept the installed allocator and runtime unchanged. Javelin
reduced temporary allocations in query execution. More than two thirds
of sampled worker stacks still showed an allocator wait at eight readers.

[All 36 worker and heap recordings](../results/2026-12-13/allocations/allocator.ednl)
