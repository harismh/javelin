# Reading an unchanged database

This experiment covers reader lifetimes and projection plan reuse through
`141e39a2`. The [next experiment](allocations.md) repeats the same three
paths after changing how Javelin builds and dispatches the result tuple.

How much does it cost to acquire a database view on each read? The
[driver](snapshot_bench.cljc) changes one expression in the same Datalog
point lookup. All workers share a connection to an ordinary, journaled
store. No writes occur during the read phase.

| Path | Query | What the caller asks Javelin to read |
| --- | --- | --- |
| Pinned | `(d/q query pinned k)` | The value returned by one `(d/db conn)` before starting the workers |
| Published | `(d/q query @conn k)` | The connection's most recently published value at each read |
| Fresh | `(d/q query (d/db conn) k)` | A snapshot checked against DLMDB at each read, including external commits |

The same expressions run on original Datalevin. At the
[pinned revision](https://github.com/datalevin/datalevin/blob/fc56446e29e0384e4ce5e373c29b6c524c263255/src/datalevin/conn.clj#L927-L930),
Datalevin's `d/db` dereferences the connection. The three labels describe
the calls, with no assumption that the engines provide identical snapshot
semantics under writes.

## Results

**Javelin peaked at two workers on all three paths.** Pinning a snapshot
and dereferencing the connection gave similar throughput. Checking DLMDB
on every read cost about 17% at one worker compared with `@conn`. At eight
workers even the pinned path slowed to 59,092 reads/s. Snapshot acquisition
alone cannot explain the scaling limit.

Median reads per second on December 13, 2026. The last column gives the
99th percentile of sampled query latency with eight workers.

| Engine | View | 1 worker | 2 workers | 4 workers | 8 workers | p99 at 8 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Javelin | Pinned | 143,784 | 191,686 | 105,808 | 59,092 | 528 µs |
| Javelin | Published | 144,841 | 196,996 | 106,691 | 59,090 | 552 µs |
| Javelin | Fresh | 120,047 | 163,124 | 112,149 | 57,139 | 514 µs |
| Datalevin | Pinned | 52,263 | 98,729 | 190,659 | 264,951 | 66 µs |
| Datalevin | Published | 50,947 | 99,135 | 179,100 | 265,841 | 72 µs |
| Datalevin | Fresh | 52,159 | 97,917 | 187,466 | 262,993 | 74 µs |

Javelin led at one and two workers. Datalevin led at four and eight.
Peak physical footprint across the process was 266 MiB for Javelin and
1,044 MiB for Datalevin. These fixed-size measurements reuse one query
object. The shortest round took 153 ms. Workloads that alternate between
queries, recreate their forms or mix reads and writes may behave differently.

[All medians](results/2026-12-13/snapshots/summary.csv) ·
[Individual rounds](results/2026-12-13/snapshots/rounds.csv) ·
[Timings, latency samples and footprint](results/2026-12-13/snapshots)

### Separating reader and planner changes

The intermediate build changes reader lifetimes and publication while
retaining the original query code. The final build adds plan reuse and
skips unnecessary column analysis. Rates are reads per second.

| View | Workers | Baseline | Reader changes only | Final | Final / baseline |
| --- | ---: | ---: | ---: | ---: | ---: |
| Pinned | 1 | 26,023 | 28,767 | 143,784 | 5.53× |
| Pinned | 8 | 6,399 | 5,980 | 59,092 | 9.23× |
| Published | 1 | 27,746 | 29,375 | 144,841 | 5.22× |
| Published | 8 | 6,469 | 6,080 | 59,090 | 9.13× |
| Fresh | 1 | 18,167 | 28,345 | 120,047 | 6.61× |
| Fresh | 8 | 13,947 | 5,901 | 57,139 | 4.10× |

The reader changes alone raised single-worker fresh throughput by 56%
but cut eight-worker throughput by 58%. Most of the improvement came
from doing less planning per read. At eight workers, fresh p99 fell from
8,615 µs on the baseline to 514 µs on the final build.

## What changed

The [store](../../src/javelin/store.jank) publishes the immutable snapshot
and the native transaction ID together. A fresh read checks the committed
ID under a short lock. On a mismatch it pins a native read transaction,
rebuilds the snapshot outside the lock if the header changed, then checks
that the previously published value is still current. If another thread
published in the meantime, the reader retries. Neither the pinned nor
the published lookup needs that refresh on this query.

That still left work shared by all three paths. In a separate two-second
macOS `sample` profile of the baseline with eight pinned readers, 3,545
of 4,416 worker samples were inside `projection/prepare`. Stacks frequently
showed mutex waits during allocation. The profile identifies a place to
reduce allocations. It cannot assign all contention to a single cause.

Javelin now remembers one [unbound projection](../../src/javelin/query/projection.jank)
per connection. Identity checks on the query form and schema allow a
reader to reuse the field layout. Each execution still binds its own
arguments, snapshot and range bounds. Replacing the cached plan cannot
change a plan another reader already obtained. Ordinary reads also skip
the scalar comparison analysis used by typed columns.

In a second two-second profile of the final build, 3,032 of 4,472
worker samples were in `projection/projected`, which checks the required
fields and builds the output tuple. In 3,860 samples, a worker was waiting
on a mutex inside the allocator. These categories overlap. Both profiles
sampled the eight-worker pinned phase after warm-up in separate processes
from the timed runs. These observations led to the
[projection and dispatch measurements](allocations.md#isolating-the-changes).

## Method

The [original YCSB comparison](README.md) uses prepared queries. Here
both engines use `d/q` so that exactly the same query accepts an explicit
database value in every case. Datalevin's prepared Datalog query at this
revision binds the view at preparation time. Rates from these two
experiments measure different operations.

- Load 10,000 records in batches of 100. Each value contains ten 100-byte
  fields. Use the same schema, write-ahead logging and database options
  as the [shared YCSB driver](ycsb_bench.cljc).
- Replay the same seed-17 workload C key sequence at every width. The
  runner checks the SHA-256 digests for both the base and the 10,000
  requests against the [original manifest](results/2026-12-13/manifest.json).
  Worker `i` reads positions `i`, `i + workers`, and so on.
- Warm up every combination with a full trace. Measure three rounds of
  five traces per combination, rotating path order and alternating
  ascending and descending worker counts. Each engine performs 1,800,000
  timed reads plus 120,000 warm-up reads.
- Start the clock after all workers signal readiness. Throughput includes
  releasing the workers, checking every result against all ten expected
  fields and waiting for all workers. Sample the acquisition and query
  together every 17th call per worker, excluding the result check. Report
  the median of three rates and the median of the three nearest-rank
  percentiles. The runner checks record count and durable journal position
  before and after the read phase.
- Run each engine in a separate process on the same Apple M4 Pro with
  24 GiB of memory. Javelin uses jank 0.1-alpha compiled at `-O 3`.
  Datalevin uses the same JVM settings as the original comparison. Sample
  physical footprint at 100 ms intervals across the whole process,
  including setup. Per-path memory cannot be inferred from that peak.

## Reproduce

From the repository root, follow the [YCSB setup](README.md#reproduce)
through the `prepare` command with the default inputs. Reuse its `work`
and `tree` variables. The baseline uses the current benchmark driver with
the engine sources from [c15a483d](https://github.com/harismh/javelin/commit/c15a483d87a94a4e68fc509983ef63c00cca34d8).
The intermediate build overlays only the three storage files on that
revision, leaving its query code in place. This separates changes to
snapshot acquisition from changes to planning.

```sh
mkdir "$work/before" "$work/readers"
git archive c15a483d src | tar -xf - -C "$work/before"
cp -R "$work/before/src" "$work/readers/"
git archive 141e39a2 src/javelin/store.jank src/javelin/lmdb.jank src/javelin/kv.jank | tar -xf - -C "$work/readers"
script/build-jank-benchmark snapshots "$work/before/src" "$work/before"
script/build-jank-benchmark snapshots "$work/readers/src" "$work/readers"
mkdir "$work/final"
git archive 141e39a2 src | tar -xf - -C "$work/final"
script/build-jank-benchmark snapshots "$work/final/src" "$work/final"
driver=benchmarks/ycsb/snapshots.py
out="$work/snapshots"
python3 -B "$driver" before "$out" --widths 1 2 4 8 --inputs "$work/inputs" --binary "$work/before/snapshot-bench"
python3 -B "$driver" datalevin "$out" --widths 1 2 4 8 --inputs "$work/inputs" --tree "$tree"
python3 -B "$driver" readers "$out" --widths 1 2 4 8 --inputs "$work/inputs" --binary "$work/readers/snapshot-bench"
python3 -B "$driver" javelin "$out" --widths 1 2 4 8 --inputs "$work/inputs" --binary "$work/final/snapshot-bench"
python3 -B "$driver" verify "$out"
```

To verify the recorded timings and rebuild the summaries without a database,
run the following command. Each compressed latency file follows the phase
order in its corresponding CSV and then worker order within each phase.
Round zero is the warm-up. Value equality checks run during replay.

```sh
python3 -B benchmarks/ycsb/snapshots.py verify benchmarks/ycsb/results/2026-12-13/snapshots
```
