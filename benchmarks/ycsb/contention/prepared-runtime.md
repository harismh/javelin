# Where prepared YCSB workers waited

We sampled Javelin's compiled driver in separate processes after the
[timed comparison](../steady.md). Each case started with a fresh
10,000-row store and ran for two five-second windows. We sampled
worker stacks for two seconds starting 5.5 seconds after loading.
Every case passed its final store audit. The profiler itself affects
throughput, so we use these runs only to locate waits.

## How the waits changed with worker count

Percentages are shares of all matched worker stack samples. A blocked
worker can appear in many samples while waiting for one operation.
The denominator includes running and blocked workers.

| API and workload | Wait | 2 workers | 4 workers | 8 workers |
| --- | --- | ---: | ---: | ---: |
| Datalog C | Allocator | 9.3% | 37.9% | 79.7% |
| Datalog C | Lifecycle lock | 0.0% | 0.7% | 0.1% |
| Datalog E | Allocator | 12.0% | 39.7% | 44.8% |
| Datalog E | Lifecycle lock | 11.0% | 20.4% | 34.7% |
| KV C | Allocator | 2.4% | 1.6% | 0.5% |
| KV C | Lifecycle lock | 46.9% | 72.4% | 86.6% |
| KV E | Allocator | 33.0% | 55.5% | 55.5% |
| KV E | Lifecycle lock | 8.7% | 11.8% | 23.5% |

[Worker sample counts](../results/2026-12-13/steady/contention.csv)
cover all 12 combinations. The profiler counts a mutex wait under a GC
allocation frame as an allocator wait. It assigns remaining waits to
the lifecycle lock only when the stack shows `javelin_lmdb$locked`,
`guarded-probe-id` or `committed-id`. Waits with only the broader
`read-transaction` frame have their own column.

## Allocation at eight workers

| Path | Worker samples | All mutex waits | Allocator in validation | Allocator in engine | Other allocator | Lifecycle lock |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Datalog C | 5,688 | 4,538 | 2,544 | 645 | 1,342 | 7 |
| Datalog E | 5,544 | 4,422 | 488 | 1,167 | 828 | 1,926 |
| KV C | 5,456 | 4,753 | 0 | 29 | 0 | 4,724 |
| KV E | 5,464 | 4,315 | 328 | 2,367 | 338 | 1,282 |

The three allocator columns are mutually exclusive. We first look for
`ycsb-bench/check-record!`, then for a visible `javelin_` frame.
The remaining samples have neither. Inlining limits how precisely
we can identify the caller. The sum of these three columns and the
lifecycle column can be smaller than the total mutex count because
other waits occur too.

**Datalog C.** At eight workers the record checker accounted for
2,544 allocator waits. A [separate run with indexed checks](../steady.md#how-the-driver-affected-point-reads)
kept all ten field checks and brought the sampled allocator waits
inside the checker to zero. Overall allocator waits still rose from
4.4% to 16.7% to 63.6% at 2, 4 and 8 workers in the
[indexed profiles](../results/2026-12-13/steady/indexed/contention.csv).
The original eight-worker profile recorded 108 samples on the fast
probe path and 11 on the guarded path. These are stack samples, so they
cannot establish the fraction of requests that needed the fallback.

**KV C.** The lookup starts and releases a DLMDB read transaction for
every key. At eight workers, 4,724 of 4,753 mutex waits had lifecycle
lock frames. At two workers, 900 of 2,336 worker samples were inside
`_jank_eval_str` under [transaction start](../../../src/javelin/lmdb.jank).
The stacks also show `forcefully_read_string` and map parsing. In the
compiled object the normal return path boxes the transaction pointer,
calls `_jank_eval_str` and attaches metadata with `reset_meta`.
The caller holds the lifecycle lock during this work.

The [KV allocation controls](../allocator/kv-prepared-costs.md) put the
empty read transaction near 48.5 kB per request. A useful next test is
to reuse the box metadata while keeping the same native transaction
ownership and reader lifetime. The current measurements do not isolate
how much of that allocation comes from metadata.

**Scans.** Both E workloads include inserts. The profiles show waits
for allocation and for the lifecycle lock. Transaction start also
appeared in both scan paths, with 498 Datalog and 501 KV samples under
`_jank_eval_str` at eight workers. The [read-only scan controls](../allocator/prepared-costs.md)
measure the cost of cursor traversal and result construction separately.

## Reproduce

Follow the [steady-state setup](../steady.md#reproduce) and keep its
`$work` directory. Run after timing, with fresh output directories.
The second command requires the separately built indexed driver.

```sh
python3 -B benchmarks/ycsb/contention/profile_steady.py \
  --work "$work" --output "$work/contention/profiles"
python3 -B benchmarks/ycsb/contention/profile_steady.py --indexed \
  --work "$work" --output "$work/contention/indexed"
```

The profiler keeps per-thread counts, raw samples and logs in the
output directory. Only threads with a driver worker frame contribute
to `contention.csv`. Each category counts the outermost matching frame
along a sampled stack branch. Add `--reclassify` to rebuild the counts
from saved profiles without launching the benchmark again.
