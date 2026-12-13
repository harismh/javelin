# Allocation costs of prepared Datalog reads and scans

A focused diagnostic on Javelin engine revision `59608db5` measured
prepared YCSB C point reads and E scan requests on the Apple M4 Pro.
It used jank `-O 3` in one process with 10,000 records from the
prepared YCSB fixture. Each pass verified 10,000 point results or 192
ordered, inclusive scan results against the fixture. The scan sample
returned 9,803 rows, about 51 per request.

| Path | Bytes/request at 2 workers | 4 workers | 8 workers |
| --- | ---: | ---: | ---: |
| C prepared, current view | 305 | 305 | 307 |
| C prepared, explicit pinned view | 545 | 546 | 548 |
| C acquire current view only | 0 | 0 | 0 |
| E prepared | 73,194 | 73,501 | 74,179 |
| E prepared with cached cursor EIDs | 20,176 | 20,423 | 20,511 |
| E prepared plus YCSB page wrapping | 126,031 | 126,403 | 127,207 |

The table shows the median of [three warmed passes](../results/2026-12-13/steady/allocations.csv).
Each pass divides the change in BDWGC's total allocated bytes by the
number of requests across all workers. Counters include result verification and phase overhead, and
exclude fixture loading and native allocations outside BDWGC. Returning
the precomputed result, the loop control, allocated at most 8 bytes per
request in its median. Worker count held the total work fixed.

## Point reads

The current-view prepared path selects its executor at prepare time. The
explicit pinned overload goes through the planner again, which plausibly
explains its extra ~240 bytes per query. A useful next experiment is to
call the compiled point executor on an explicit immutable view, preserving
schema and scope checks. Point returns still allocate immutable vectors.

For timing, we divide the elapsed time of each pass by the number of
requests across all workers. This is the reciprocal of throughput.
Individual request latency was not measured here.

The median view-only probe recorded zero BDWGC bytes even at eight
workers, yet elapsed time per completed request rose from 0.256 µs at
four workers to 1.080 µs at eight. The prepared current-view path itself
measured 1.399/0.618/0.613 µs at 2/4/8 workers. It calls the same
freshness check. The variation across short passes rules out simply
subtracting those times to estimate the cost of one lock.

## Scans

The current path seeks the native AVE cursor, owns a copy of its key,
decodes the entity ID suffix, and projects against the immutable view.
The cached-EID control replaces the scoped cursor with the exact ordered
IDs from the same static fixture. It executes the same prepared projection,
including bounds and limit setup. The control reduced allocation by
about 53 kB per scan, or 1.04 kB per returned row. This is the combined
cursor, snapshot setup, and decoding cost under this control.

Median elapsed time per completed E request at 2/4/8 workers was 87.1/71.9/67.7 µs for
the raw prepared scan and 51.0/28.6/33.2 µs with cached EIDs. The benchmark
wrapper, which builds `[key (subvec row 1)]` for each projected row,
raised allocations by another ~53 kB per scan. Report that adapter cost
separately when evaluating engine scan changes.

The first engine experiment to try is a scoped AVE cursor reducer
that decodes the fixed-width EID suffix directly from each native key
and passes only the ID into the existing projection. This would remove
the owned key and an intermediate function call without changing the
stored index, result shape, cursor lifetime, or revision pin. The
cached-EID control also removes cursor work that this change would keep,
so it only bounds the opportunity.

These are short, read-only controls in a single JIT process. E excludes
inserts. Timings varied across passes and do not establish allocator
lock attribution or steady-state mixed-workload throughput. Existing
[separate allocator profiles](../allocations.md#where-the-workers-waited)
sample pinned point reads and should not be read as profiles of these
prepared scans.

## Reproduce

Use the [YCSB setup](../README.md#reproduce) through JVM compilation.
Generate the original fixed-length traces, which include scan starts
from the growing key space. This read-only diagnostic uses the first
192 scans against the base records.

```sh
python3 -B benchmarks/ycsb/benchmark.py prepare "$work/prepared" --tree "$tree" \
  --workloads a b c e --widths 1 2 4 8 --rounds 3 --baseline
inputs="$work/prepared/inputs"
scratch="$PWD/target/jank/steady-sol"
mkdir -p "$scratch"
store=$(mktemp -d "$scratch/fixture.XXXXXX")
JANK_MODULE_PATH="$PWD/benchmarks/ycsb" JANK_CACHE_HOME="$scratch/cache" \
  script/jank -O 3 --target-dir "$scratch" \
  run benchmarks/ycsb/allocator/prepared_costs.jank -- "$inputs" "$store" \
  > "$scratch/prepared-costs.csv"
```

Ignore round zero when comparing medians. The CSV contains elapsed
nanoseconds and cumulative BDWGC bytes per whole phase. Divide by
the verified request count for per-request quantities.
