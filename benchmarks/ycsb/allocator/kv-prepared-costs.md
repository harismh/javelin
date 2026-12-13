# Prepared key-value allocation diagnostic

The [probe](kv_prepared_costs.jank) opens the real YCSB KV store and loads
the same fixture as the [Datalog diagnostic](prepared-costs.md). It checks
10,000 point results and 192 inclusive scan results per pass against
the input records. The scan sample excludes inserts. Keep the fixture
unchanged during this diagnostic.

For this fixture, KV stores tagged JKV2 vectors of strings. The
diagnostic verifies the stored encoding before timing. It measures
these paths at 2, 4, and 8 workers.

| Case | Timed operation |
| --- | --- |
| C control | Return the expected record |
| C prepared | YCSB prepared lookup |
| C cached codec | Same lookup with the codec result substituted from verified immutable data |
| C codec only | Decode a pre-copied encoded value |
| E control | Return the expected page |
| E page | YCSB range lookup and page construction |
| E cached codec | Same range and page path with cached codec results |
| E key only | Range lookup with values ignored, including key decoding |
| E copy | Range lookup that owns raw keys and values, without decoding |
| E codec only | Decode and build rows from a pre-copied raw page |

Cached codec controls retain the DLMDB reader, cursor, raw copy, and
result wrapper. They replace decoding with a hash lookup, which has
its own cost. The codec-only scan uses a separate `mapv` accumulator.
These controls help localize allocation costs. They cannot isolate
native allocator contention or predict mixed-workload throughput.

## Findings

The run used Javelin engine revision `59608db5` and jank 0.1-alpha
with `-O 3` on an Apple M4 Pro. All results matched. The 192 scans
returned 9,803 records, about 51 per request. This table gives median
BDWGC bytes per request across the three warmed passes.

| Path | 2 workers | 4 workers | 8 workers |
| --- | ---: | ---: | ---: |
| C prepared | 53,923 | 53,932 | 53,943 |
| C cached codec | 51,604 | 51,609 | 51,623 |
| C codec only | 2,322 | 2,325 | 2,329 |
| E page | 285,878 | 286,280 | 287,024 |
| E cached codec | 167,432 | 167,836 | 168,605 |
| E key only | 95,450 | 95,735 | 96,457 |
| E copy | 162,558 | 162,868 | 163,659 |
| E codec only | 149,460 | 149,626 | 150,004 |

Both return controls showed a median of zero bytes per request. At
eight workers the codec substitution saved about 2.32 kB per point
read, only 4% of the total. For scans it saved 118.4 kB per page, or the
same 2.32 kB per returned record and 41% of the total. For scans, a
transient page builder and codec decoding directly from scoped native
bytes are candidates worth testing independently.

Median elapsed wall time per request at 2/4/8 workers was
46.3/49.3/48.9 µs for C prepared and 45.7/49.0/49.2 µs for its cached
codec control. E page took 143.5/160.2/197.6 µs and its cached codec
control took 91.5/87.7/94.0 µs. Some short scan phases varied widely.
These times are aggregate elapsed time divided by request count. The
controls do not separate GC waits, reader locks, or scheduling, and
their times are not additive.

[Raw measurement CSV](../results/2026-12-13/steady/kv-allocations.csv)

### Isolating point-read setup

A second run repeated the 10,000 C reads and added three controls.
The raw lookup used pre-encoded keys and verified the complete copied
values. These are median BDWGC bytes per request over three warmed
passes.

| Path | 2 workers | 4 workers | 8 workers |
| --- | ---: | ---: | ---: |
| Empty `lmdb/read-transaction` | 48,455 | 48,460 | 48,472 |
| `kv/read-dbis` with named DBI resolution | 49,943 | 49,948 | 49,962 |
| `kv/read-dbis` with raw lookup | 51,351 | 51,356 | 51,370 |
| Prepared with cached codec | 51,603 | 51,608 | 51,622 |
| Prepared | 53,922 | 53,929 | 53,944 |

At eight workers the empty scope accounted for 94% of the allocation
remaining with cached decoding. It took 43.6 µs of aggregate wall
time per request, compared with 49.4 µs for the prepared lookup. The
scope measurement includes transaction entry and exit, the jank
callback, and handle bookkeeping. It does not separate those costs.
The public lookup and raw control also use different DBI adapters,
so treating the row differences as exact components would overstate
what the probe establishes. Further point-read work should isolate
the allocation inside the scoped transaction path first.

[Raw point controls CSV](../results/2026-12-13/steady/kv-extended.csv)

## Reproduce

Use the same `$work/prepared/inputs` and an empty scratch store, as in
the [Datalog diagnostic](prepared-costs.md#reproduce).

```sh
inputs="$work/prepared/inputs"
scratch="$PWD/target/jank/steady-sol"
mkdir -p "$scratch"

run_kv_probe() {
  store=$(mktemp -d "$scratch/kv-fixture.XXXXXX")
  JANK_MODULE_PATH="$PWD/benchmarks/ycsb" JANK_CACHE_HOME="$scratch/cache" \
    script/jank -O 3 --target-dir "$scratch" \
    run benchmarks/ycsb/allocator/kv_prepared_costs.jank -- "$inputs" "$store" "$@"
}

run_kv_probe > "$scratch/kv-prepared-costs.csv"
run_kv_probe 10000 192 point-controls > "$scratch/kv-extended.csv"
```

Ignore round zero when comparing medians. The CSV reports elapsed
nanoseconds and cumulative BDWGC allocation bytes per phase, with
request and returned-record counts. These measurements exclude
fixture loading and allocations outside BDWGC.
