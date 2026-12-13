# Checking for commits without locking every reader

A fresh read calls `(d/db conn)` before running the point query. With
six workers, handing off a DLMDB reader slot raised throughput from
761,169 to **938,142 reads/s** and cut p99 from 41 to 35 µs. The tradeoff
was a **5.1%** throughput loss at one worker. The peak moved from five
workers to six. At eight, Javelin still processed **10.6% fewer reads
than at four**, so this experiment stops at eight.

![Throughput for pinned, published and fresh Datalog reads](results/2026-12-13/lifecycle/scaling.svg)

We reran the [previous Javelin build](https://github.com/harismh/javelin/commit/eb6be0ff4398acacff577193c41b419e29775b62)
and [original Datalevin](https://github.com/datalevin/datalevin/tree/fc56446e29e0384e4ce5e373c29b6c524c263255)
alongside Javelin. The table shows medians of six passes on the same
warm database contents. Each query returned ten 100-byte fields.
Javelin checks the native transaction ID for external commits on every
fresh read. Datalevin's `d/db` dereferences the connection.

| Workers | Previous reads/s | Javelin reads/s | Change | Datalevin reads/s | Javelin p99 | Datalevin p99 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 334,724 | 317,531 | −5.1% | 53,614 | 4 µs | 32.5 µs |
| 2 | 544,995 | 541,623 | −0.6% | 104,469 | 6 µs | 31.8 µs |
| 3 | 687,468 | 731,048 | +6.3% | 152,855 | 11.5 µs | 32.1 µs |
| 4 | 753,476 | 858,995 | +14.0% | 197,425 | 16 µs | 32.0 µs |
| 5 | 765,568 | 904,774 | +18.2% | 238,250 | 23 µs | 33.6 µs |
| 6 | 761,169 | **938,142** | **+23.3%** | 277,325 | 35 µs | 39.1 µs |
| 7 | 708,113 | 863,400 | +21.9% | 312,716 | 51 µs | 50.6 µs |
| 8 | 674,284 | 768,335 | +13.9% | 343,353 | 73 µs | 59.4 µs |

Two controls isolate the cost of asking for a fresh view. Pinned reads
share one snapshot for the entire run. Published reads dereference
`@conn` on every request. At four workers these paths changed by less than
1% while fresh reads gained 14.0%. At eight, even the controls gained
9.9% and 10.7%. The eight-worker gain is harder to attribute to the
handoff alone. Datalevin had lower p99 latency at seven and eight workers.

![Median and range of per-pass p99 latency](results/2026-12-13/lifecycle/latency.svg)

[All medians](results/2026-12-13/lifecycle/snapshots/summary.csv) ·
[Individual passes](results/2026-12-13/lifecycle/snapshots/rounds.csv) ·
[Forward recordings](results/2026-12-13/lifecycle/snapshots/forward) ·
[Reverse recordings](results/2026-12-13/lifecycle/snapshots/reverse)

## What a reader can share

The [previous implementation](reader-reuse.md) reused one native read
transaction under the process-wide lifecycle lock. The snapshot itself
is immutable, but two threads cannot renew the same DLMDB transaction
at the same time. The new [DLMDB wrapper](../../src/javelin/lmdb.jank)
separates those two concerns.

1. A reader makes one compare-and-set attempt on an atom belonging to
   the environment. Success grants exclusive use of a reset transaction.
   The reader renews it, reads the committed ID and resets it immediately.
   Reset releases the revision, so an idle slot pins no old pages.
2. A cold or busy slot takes the guarded path. First use puts a reset
   transaction in the atom. Contending readers can use one guarded spare.
   There is no spin loop. This applies to `MDB_NOTLS` environments with
   locking enabled. The callback form of `committed-id` stays guarded.
3. The [store](../../src/javelin/store.jank) installs each connection's
   view before publishing the immutable pair of snapshot and transaction
   ID. A reader checks that the ID matches and that the same publication
   surrounds the probe and view lookup. A miss takes the guarded refresh
   path. This ordering matters when a commit is visible to DLMDB while a
   second connection still holds its old view.

The lifecycle lock still protects opening and closing, changing database
handles and resizing the map. Those operations detach idle slots before
touching native resources. A busy probe prevents a handle change or map
resize. Close rejects new work and reserves the path until the last
reader releases it. A full reader table can reclaim idle slots.

The [reader tests](../../test/jank/lmdb_readers.jank) hold the lifecycle
lock on another thread and require a warmed probe to finish. They also
pause a probe before it returns its slot. The
[snapshot tests](../../test/jank/snapshot_concurrency.jank) stop a writer
between connection updates and verify that the reader sees the commit.
They cover external writes, empty transactions and close during validation.

## Where readers still wait

| Fresh read | Lifecycle lock | Allocator mutex | DLMDB reader semaphore |
| --- | ---: | ---: | ---: |
| Previous, 4 workers | 18.4% | 6.0% | 0% |
| Javelin, 4 workers | 1.4% | 6.7% | 0% |
| Previous, 8 workers | 31.0% | 13.5% | 0% |
| Javelin, 8 workers | 3.8% | 18.2% | 0% |

These percentages describe [sampled worker stacks](results/2026-12-13/lifecycle/profiles.csv)
in separate replays. At eight workers, 294 of 7,832 samples showed a wait
on the lifecycle lock. All 1,429 allocator waits included a refill through
`GC_generic_malloc_many`. Of those, 1,015 occurred inside the query.
The next experiment should isolate allocation during result construction.
A stack sample alone cannot establish how much throughput a change would
recover.

## Measurement

We ran the [Datalog driver](snapshot_bench.cljc) on December 13, 2026
on a 14-core M4 Pro with 24 GiB running macOS 27.0.1. Javelin used
jank 0.1-alpha at `-O 3`. Datalevin 1.2.11 used Clojure 1.12.6 and
GraalVM Community JDK 25.0.2 with `-Xmx4g` and no result cache.

- Each process loaded 10,000 records with write-ahead logging and
  checked the durable log position before and after replay. The timed
  requests read a single unchanged revision. This measures lookup and
  freshness checks. It does not measure publishing snapshots under writes.
- Each path and worker count had a 10,000-read warm-up and three passes
  of 120,000 reads in each of two build orders. Workers split the same
  seed-17 workload C trace by stride. We rotated paths, alternated worker
  order and verified the fields of all **51,840,000 timed reads**.
- Throughput includes worker release and result validation. Latency
  samples cover view acquisition through query return, starting with
  each worker's first request and then every 17th. The charts show the
  median and range of rates or nearest-rank p99 values across passes.
  The shortest pass took 105 ms.
- Peak physical footprint across both runs was 279.2 MiB before,
  291.8 MiB with the handoff and 1,182.0 MiB for Datalevin. We sampled
  each process every 100 ms. Separately, the [profiler](profile_snapshots.py)
  sampled stacks at 1 ms intervals for two seconds per configuration.

## Reproduce

Follow the [YCSB setup](README.md#reproduce) through JVM compilation.
Keep `work` and `tree`. The [source digests](results/2026-12-13/lifecycle/source-sha256.csv)
cover concatenated `.jank` files in sorted path order under each `src` tree.

```sh
suite=benchmarks/ycsb
python3 -B "$suite/benchmark.py" prepare "$work/prepared" --tree "$tree" \
  --workloads a c e --rounds 3 --baseline
inputs="$work/prepared/inputs"
mkdir "$work/before" "$work/javelin"
git archive eb6be0ff src | tar -xf - -C "$work/before"
cp -R src "$work/javelin/"
for engine in before javelin; do
  script/build-jank-benchmark snapshots "$work/$engine/src" "$work/$engine"
done
for order in forward reverse; do
  if [ "$order" = forward ]; then
    set -- datalevin before javelin
  else
    set -- javelin before datalevin
  fi
  for engine in "$@"; do
    if [ "$engine" = datalevin ]; then
      set -- --tree "$tree"
    else
      set -- --binary "$work/$engine/snapshot-bench"
    fi
    python3 -B "$suite/snapshots.py" "$engine" "$work/snapshots/$order" \
      --inputs "$inputs" --repeats 12 --rounds 3 --widths 1 2 3 4 5 6 7 8 "$@"
  done
done
for engine in before javelin; do
  for n in 4 8; do
    python3 -B "$suite/profile_snapshots.py" "$work/$engine/snapshot-bench" \
      "$inputs" "$work/profiles/$engine-$n" --workers "$n" --paths fresh --repeats 330
  done
done
```

To verify the archived recordings and regenerate both charts with
Matplotlib, run the following commands. Use `saved="$work"` for a new run.

```sh
suite=benchmarks/ycsb
saved="$suite/results/2026-12-13/lifecycle"
python3 -B "$suite/snapshots.py" verify "$saved/snapshots" \
  --engines before javelin datalevin --orders forward reverse
plot="$suite/results/2026-12-13/allocations/plot.py"
python3 -B "$plot" --results "$saved"
python3 -B "$plot" --results "$saved" --latency
```
