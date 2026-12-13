# Removing temporary keys from point reads

The [next experiment](scaling.md) measures compact tuples, concurrent
revision checks and allocator choices at every worker count from 1 to 14.

Median allocation per ten-field Datalog point read fell from **1,328 to
800 bytes**, a **40% reduction**. About 416 bytes of the saving
came from changing how Javelin finds an entity. A second change saved
another 112 bytes by deferring work on query inputs. Neither change adds
an index, caches a result or changes which revision a reader sees.

## Which allocations disappeared?

The [previous profile](allocations.md#where-the-workers-waited) found
allocator waits inside a lookup that created a vector for every key.
A [materialized snapshot](../../src/javelin/store.jank) already has two
ways to reach a unique owner. For example, consider a query with
`:user/email` bound to `email`.

```clojure
(get (:identity-index db) [:user/email email])
(get (get (:ave db) :user/email) email)
```

The first expression returns the entity ID. The second returns a set of
IDs without creating a pair. For a unique attribute that set normally
contains one ID. The [lookup](../../src/javelin/query/projection.jank)
takes it directly from the supplied snapshot. A missing entry yields no
row. If the in-memory AVE index is unavailable or the set has multiple
owners, the lookup falls back to the identity index. Transactions still
maintain both indexes. A reader holding an old value can resolve the old
owner after a key moves.

The second change removes a redundant walk over the input arguments.
The [planner](../../src/javelin/query/planner.jank) tries a projection
before inspecting inputs for column comparisons. Prepared queries retain
the result of that analysis, including the case where substitution cannot
apply.

### Bytes allocated per checked read

| Build | Loop control | Direct lookup | Public `d/q` |
| --- | ---: | ---: | ---: |
| Previous Javelin | 0 | 832 | 1,328 |
| AVE lookup only | 0 | 416 | 912 |
| Deferred inputs only | 0 | 832 | 1,216 |
| Both changes | 0 | 416 | 800 |

The [allocation probe](allocator/lookup_probe.jank) reads BDWGC's
`GC_get_total_bytes` before and after each pass in one process per build.
It uses one thread, the same pinned view and 10,000 workload C keys.
The loop control returns the expected tuple directly. The direct lookup
uses an already validated plan. All paths compare every result with its
expected value. We warm up each path once, rotate the order for three
measured passes and report the median bytes per request rounded to the
nearest byte. These are cumulative allocations, distinct from peak
physical footprint. [Raw counters](results/2026-12-13/identity/lookup-bytes.csv)

## Reading an unchanged snapshot

![At eight workers the new Javelin build reads more pinned and published rows per second. Fresh reads remain slower than Datalevin.](results/2026-12-13/identity/scaling.svg)

The [snapshot driver](snapshot_bench.cljc) issues `(d/q query view key)`.
Each record has ten 100-byte fields. A pinned view holds one snapshot
throughout. Published reads dereference `@conn` each time. Fresh reads
call `(d/db conn)`, which checks DLMDB for external commits in Javelin.
Original Datalevin dereferences its connection on that call.

| View | Workers | Previous reads/s | AVE only | Deferred inputs only | Both | Change |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Pinned | 1 | 323,392 | 327,841 | 323,982 | 335,140 | +3.6% |
| Published | 1 | 330,509 | 334,685 | 326,289 | 337,337 | +2.1% |
| Fresh | 1 | 246,849 | 242,781 | 242,780 | 245,349 | −0.6% |
| Pinned | 8 | 383,082 | 523,539 | 430,631 | 607,948 | +58.7% |
| Published | 8 | 382,361 | 537,685 | 445,787 | 582,041 | +52.2% |
| Fresh | 8 | 239,974 | 234,205 | 228,882 | 215,639 | −10.1% |

Eight-worker p99 fell from 189 to 132.5 µs for pinned reads and from
181 to 121.5 µs for published reads. Fresh p99 rose from 156 to 182 µs.
The two runs tell different stories for that path. In the first order,
fresh throughput went from 241,565 to 202,504 reads/s. In reverse order
it went from 238,383 to 241,068. Both orders favored the new build for
pinned and published reads. A fixed slowdown on fresh reads is still
uncertain.

We ran the four native builds in table order, then reversed the order.
Each process ran the [same workload and checks](allocations.md#measurement-method)
for three rounds of 120,000 reads per view and worker count, after
warm-up. The table pools all six rounds per build. Each build completed
8.64 million timed reads. Rounds 1–3 in the recordings are the first
pass and 4–6 are the reverse pass. We reused the three original Datalevin
rounds from the preceding experiment. The chart shows medians and full
ranges. The shortest measured phase lasted 130 ms.

Maximum sampled physical footprint across the two native processes per
build was 279.2 MiB previously, 292.1 MiB with the AVE change, 291.1 MiB
with deferred inputs and 293.8 MiB with both. Datalevin peaked at 1,149.5
MiB. Lower allocation per request did not translate into a lower peak on
this workload.

[All worker counts and percentiles](results/2026-12-13/identity/snapshots/summary.csv) ·
[Individual rounds](results/2026-12-13/identity/snapshots/rounds.csv) ·
[Footprint and latency samples](results/2026-12-13/identity/snapshots)

## Allocator contention

In the [previous profile](results/2026-12-13/allocations/profiles.csv),
1,012 samples showed a worker waiting in the allocator while looking up
an entity outside tuple construction. In the [new profile](results/2026-12-13/identity/profile.csv)
we observed **zero** such samples. The direct allocation measurement
also found that the lookup saved about half its allocated bytes.

| Eight pinned readers | Previous | Current |
| --- | ---: | ---: |
| Worker samples | 4,840 | 5,960 |
| Allocator mutex waits | 3,323 (68.7%) | 2,240 (37.6%) |
| Waits in owner lookup outside tuple construction | 1,012 | 0 |
| Waits in tuple construction | 1,094 | 1,212 |
| Other waits inside `d/q` | 722 | 569 |
| Waits outside `d/q` | 495 | 459 |

Each profile samples worker stacks for two seconds during a separate
eight-worker pinned replay of 225 traces. The [same parser](profile_snapshots.py)
counts mutex waits under BDWGC allocation functions. The percentages describe
worker stacks across the whole replay loop, including benchmark bookkeeping. The target of fewer than 20% of worker samples
waiting on the allocator remains open.

Of the 2,240 remaining waits, 54% included tuple construction. The next
question is how much of that cost comes from creating the immutable result
vector itself. A lookup that returns just the owning ID would provide a
control for that experiment. The collector configuration is unchanged.

## Prepared YCSB

Eight-worker prepared Datalog reads rose **10.7%** in this replay.
The read and update mix fell **1.0%**, and the scan and insert mix fell
**2.2%** at that width. Their run ranges overlapped with the previous
build's. Key-value operations bypass this planner. Their eight-worker
update mix also fell 12.7%, a reason to be cautious about attributing
small differences to the code changes. Original Datalevin led all 12
prepared comparisons.

| Datalog workload | Workers | Previous requests/s | Current requests/s | Datalevin requests/s | Previous p99 | Current p99 | Datalevin p99 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A, reads and updates | 1 | 4,739 | 4,629 | 10,220 | 512 µs | 504 µs | 382 µs |
| A, reads and updates | 8 | 4,579 | 4,535 | 39,366 | 12,382 µs | 13,497 µs | 615 µs |
| C, reads | 1 | 218,322 | 216,713 | 226,071 | 7 µs | 7 µs | 7 µs |
| C, reads | 8 | 127,408 | 141,034 | 1,061,834 | 272 µs | 233 µs | 19 µs |
| E, scans and inserts | 1 | 1,649 | 1,587 | 7,238 | 1,246 µs | 1,534 µs | 528 µs |
| E, scans and inserts | 8 | 1,530 | 1,497 | 38,121 | 15,819 µs | 16,643 µs | 833 µs |

The [prepared driver](ycsb_bench.cljc) uses a separate trace per worker
count and checks materialized results inside every timed call. It tests
newly loaded stores and measures 10,000 requests after a 1,000-request
warm-up per case. We ran all 12 current cases in three separate processes
for 360,000 timed requests. The comparison reuses the previous Javelin
and Datalevin recordings with the [same manifest](results/2026-12-13/identity/prepared/manifest.json).
The rates and p99 values are medians. The highest sampled physical
footprints were 381.1 MiB previously, 361.2 MiB for the current Javelin
and 1,125.8 MiB for Datalevin. The shortest phase took 3.87 ms.

[KV and Datalog results by operation](results/2026-12-13/identity/prepared/summary.csv) ·
[All rounds](results/2026-12-13/identity/prepared/rounds.csv)

## Reproduce

From the repository root, use the [YCSB setup](README.md#reproduce) through
the JVM compilation step. Keep the `tree` and `work` variables. The
[previous source patch](results/2026-12-13/identity/previous.patch)
reconstructs the uncommitted engine measured in the preceding experiment.
Apply it only to the scratch copy. The [source digests](results/2026-12-13/identity/source-sha256.csv)
use the contents of all `.jank` files under each source root concatenated
in sorted path order.

```sh
suite=benchmarks/ycsb
saved="$suite/results/2026-12-13/identity"
prep="$work/prepared"
python3 -B "$suite/benchmark.py" prepare "$prep" --tree "$tree" \
  --workloads a c e --rounds 3 --baseline
mkdir "$work/before" "$work/owner" "$work/inputs" "$work/javelin"
git archive 9bf542c6 src | tar -xf - -C "$work/javelin"
patch -s -p1 -d "$work/javelin" < "$saved/../scaling/previous.patch"
cp -R "$work/javelin/src" "$work/before/"
patch -s -p1 -d "$work/before" < "$saved/previous.patch"
cp -R "$work/before/src" "$work/owner/"
cp "$work/javelin/src/javelin/query/projection.jank" "$work/owner/src/javelin/query/"
cp -R "$work/javelin/src" "$work/inputs/"
cp "$work/before/src/javelin/query/projection.jank" "$work/inputs/src/javelin/query/"
for engine in before owner inputs javelin; do
  build="$work/$engine"
  script/build-jank-benchmark snapshots "$build/src" "$build"
  script/build-jank-benchmark lookup "$build/src" "$build"
done
script/build-jank-benchmark ycsb "$work/javelin/src" "$work/javelin"
```

Run each process separately. The snapshot runner checks the original
input hashes. The prepared runner checks the complete manifest and each
store's durable log position. Profiling runs in a separate process.

```sh
for order in forward reverse; do
  if [ "$order" = forward ]; then
    set -- before owner inputs javelin
  else
    set -- javelin inputs owner before
  fi
  for engine in "$@"; do
    python3 -B "$suite/snapshots.py" "$engine" "$work/snapshots/$order" --widths 1 2 4 8 \
      --binary "$work/$engine/snapshot-bench" --inputs "$prep/inputs" --repeats 12
  done
done
python3 -B "$suite/benchmark.py" javelin "$prep" --binary "$work/javelin/ycsb-bench"
python3 -B "$suite/profile_snapshots.py" "$work/javelin/snapshot-bench" \
  "$prep/inputs" "$work/profile" --repeats 225
echo "variant,path,round,requests,allocated_bytes" > "$work/lookup-bytes.csv"
for engine in before owner inputs javelin; do
  "$work/$engine/allocator.lookup-probe" "$prep/inputs" "$work/$engine/probe-db" \
    | sed "s/^/$engine,/" >> "$work/lookup-bytes.csv"
done
python3 -B "$saved/summarize.py" --results "$work"
```

To verify the checked-in recordings offline, run the following commands.
The chart uses Matplotlib.

```sh
saved=benchmarks/ycsb/results/2026-12-13/identity
python3 -B "$saved/summarize.py"
python3 -B "$saved/../allocations/plot.py" --results "$saved"
```
