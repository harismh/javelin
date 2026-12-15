# Retaining a report inside a commit

A single DLMDB commit can contain several logical revisions. In this
[M1 experiment](../../doc/adr/0014-revision-bound-storage.md), the
first write changed an order total from 10 to **11**. A second write
in the same commit changed it to **12**. After another 511 commits,
compaction and cache eviction, both implementations returned 11 from
the old revision. A prepared query following the connection returned 12.

The [disk snapshot prototype](../../doc/snapshot-lifetime.md) keeps
the first report alive with an immutable set of changes over a shared
row file. The alternative keeps just the revision number and writes a
version of each changed row and attribute–value–entity (AVE) entry
inside the transaction, including tombstones. Both use the same live
disk store. This comparison measures the incremental cost of recording
history alongside the ordinary writes.

## Results

Each cell is the median of five trials per implementation. For latency
we report the median of the five per-trial percentiles.

| Measurement | Retained report | Additional versioned writes |
| --- | ---: | ---: |
| Commit, p50 / p99 | 265 / 435 µs | 323 / 445 µs |
| Old point read, p50 / p99 | 11 / 17 µs | 13 / 18 µs |
| Old range of 16 datoms, p50 / p99 | 5 / 7 µs | 15 / 23 µs |
| Compact live rows | 81.24 ms | 79.85 ms |
| Ordinary mutation bytes after seeding | 484,000 | 484,000 |
| Additional version bytes after seeding | 0 | 305,904 |
| Row file bytes while holding revision 2 | 648,718 | 324,359 |
| Version keys and values while holding revision 2 | 0 | 1,607,768 |
| Row file bytes after release | 324,359 | 324,359 |

Keeping the report avoided 58 µs per median commit and made the old
range read three times as fast in this trace. It pinned one additional
324,359-byte row file. The versioned arm seeded 1,301,864 bytes of
history, then added 63% to the logical mutation volume. A retained
report also owns in-memory changes and indexes. File counters exclude
those objects, caches and file handles. The version counts measure ASCII
key and value bytes and exclude DLMDB page overhead and physical I/O.

In every retained-report trial, the oldest live revision advanced from
2 to **1,025** after dropping the report, releasing its lease and forcing
collection. A prepared query stayed live throughout. The versioned arm
explicitly deleted its history prefix after the read phase. That frees
space for reuse within DLMDB. The test makes no claim about file shrinkage
or recovery after a crash.

## Method

The [driver](revision_bench.jank) seeds 4,096 rows at revision 1 and
makes 512 synchronous commits, each with two successive updates to a
single entity inside `d/with-transaction`. Each pair targets a different
entity. Both paths count ordinary writes inside the timer. The runs use
local DLMDB with the Javelin journal disabled.

After compaction each trial checks 1,024 point reads on other entities
and 1,024 ordered range reads including the intermediate total. We evict
decoded rows before each retained read, outside the timer. The operating
system's file cache remains uncontrolled. The versioned reader seeks
backward to the newest visible row and skips superseded or deleted AVE
keys. Both range readers can decode these integer datoms from keys alone.
The timers cover storage reads, separate from prepared query execution.

Trials alternate the order of the two implementations. Each starts a
fresh optimized jank 0.1-alpha process and a new store on an Apple M4 Pro
running macOS. This is a single-reader storage experiment with one old
report. More retained revisions and repeated compactions could change the
trade-off. Keep the disk store opt-in until those costs are measured.

## Reproduce

```sh
script/build-jank-benchmark revisions
python3 -B benchmarks/ycsb/revisions.py run target/jank/revision-results
python3 -B benchmarks/ycsb/revisions.py verify benchmarks/ycsb/results/2026-12-15/revisions
```

Use a fresh output directory for each run. Verification reads only the
[ten recorded trials](results/2026-12-15/revisions) and needs Python.
In each `seed`, `held` and `released` record the fields are row file
bytes, generations, active leases, oldest retained logical revision,
version bytes and root count. Timing records contain sample count,
p50 and p99 in nanoseconds.
