# How much does returning a Datalog tuple cost?

The [M0 follow-up](m0.md#datalog-c) repeats the point-loop runs with
fewer metadata reads. The measurements here establish the earlier baseline.

At eight workers Javelin reached **2.74 million reads/s** when it passed
the ten fields directly to a function, 17.4% above the 2.33 million
reads/s with a result vector. At 14 workers both paths delivered about
1.09 million reads/s. The callback lowered p99 latency from 96 to 65 µs
there, but throughput still fell 60% from eight workers to 14.

| Javelin workers | Original loop, vector | Point loop, vector | Point loop, callback | Vector → callback p99 |
| ---: | ---: | ---: | ---: | ---: |
| 4 | 1,317,879 | 1,470,837 | 1,548,441 | 5 → 5 µs |
| 8 | 1,604,940 | 2,330,352 | 2,735,356 | 13 → 8 µs |
| 14 | 1,058,103 | 1,093,914 | 1,090,660 | 96 → 65 µs |

Rates are reads per second over the full measured interval. The two
point-loop columns use the same input order, clock and field validator.
Callback CPU time per read climbed from 2.89 µs at eight workers to
10.37 µs at 14, and median latency grew from 3 to 8 µs.

## Driver overhead

Holding the vector API fixed, the point loop raised Javelin's throughput
by 11.6% at four workers and 45.2% at eight. At 14 workers the 3.4%
difference was small relative to the variation within the run. The
[three point-loop windows](results/2026-12-13/steady/point-consumer/vector/windows.csv)
at 14 workers fell from 1.30 million reads/s to 1.19 million and then
0.80 million. CPU time grew from 6.79 to 9.40 µs per read compared with
the original loop, even as p99 latency fell from 152 to 96 µs.

## Matched vector results

| Workers | Javelin reads/s | Datalevin reads/s | Javelin p99 | Datalevin p99 |
| ---: | ---: | ---: | ---: | ---: |
| 4 | 1,470,837 | 877,802 | 5 µs | 6.67 µs |
| 8 | 2,330,352 | 1,509,448 | 13 µs | 7.21 µs |
| 14 | 1,093,914 | 1,485,824 | 96 µs | 13.46 µs |

Datalevin's [second pass with this same loop](results/2026-12-13/steady/point-consumer/consume/summary.csv)
reached 908,774, 1,504,619 and 1,698,948 reads/s respectively. Both
runs put Datalevin ahead on throughput and latency at 14 workers.

## Allocation and contention

The [compiled allocation probe](allocator/point_costs.jank) runs two
single-worker controls. These are the [median bytes per read](results/2026-12-13/steady/point-consumer/allocations.csv)
from BDWGC's total allocation counter over three passes after warmup.

| What the probe measured | Original | Changed |
| --- | ---: | ---: |
| Ten-field query and check, 100,000 reads per pass | Vector 208.05 B | Callback 0 B |
| Driver with a fixed record and latency sampling | Generic loop 160.23 B | Point loop 1.09 B |

The first control runs prepared lookups without per-read clocks. The
fixed-record reader and the fixed-arity callback each recorded zero
bytes in every warmed pass. The second control replaces the database
lookup with the same existing record in both loops. It includes worker
setup, 100 ms of warmup, 300 ms of timed reads, samples and joining the
worker. Its denominator includes warmup reads. The numbers measure
different things and should not be added. BDWGC does not count all native
allocations. User callbacks can allocate, and a query that falls back
can still build a vector.

We sampled Javelin workers separately for two seconds per configuration.
The percentages below are shares of sampled stacks. The last column is
a subset of the preceding column and includes execution inside the mutex
implementation as well as waits.

| Result | Workers | Allocator wait | Connection metadata | Shared mutex beneath metadata |
| --- | ---: | ---: | ---: | ---: |
| [Vector](results/2026-12-13/steady/point-consumer/vector/contention.csv) | 8 | 10.72% | 8.60% | 6.02% |
| Vector | 14 | 14.25% | 41.81% | 36.40% |
| [Callback](results/2026-12-13/steady/point-consumer/consume/contention.csv) | 8 | 0.00% | 6.04% | 4.15% |
| Callback | 14 | 0.01% | 50.64% | 43.44% |

At 14 workers only two of 14,532 callback samples waited for the
allocator, both in the driver. We observed no lifecycle lock waits.
[Reading connection metadata](../../src/javelin/store.jank#L186) showed
up in 7,359 samples, including 6,313 inside Folly's shared mutex.
The next experiment is to read the metadata once per snapshot acquisition
and reuse it for the closed, writer and store checks. These profiles
cannot establish how much throughput that would recover.

## What changed

We ran the same prepared YCSB C query three ways. The first change
isolates the benchmark driver. The second changes what the application
asks Javelin to return.

1. **Original loop.** Both engines run the mixed-workload driver with
   the [indexed field checks](contention/indexed-fields.patch). Every
   lookup returns a vector.
2. **Point loop.** Both engines still return a vector. The driver
   partitions the trace before warmup, binds the lookup and validator
   once and counts complete passes through each worker's inputs. On
   jank it keeps the monotonic clock reading unboxed until a sample or
   window boundary needs it.
3. **Direct callback.** Javelin prepares the same query with
   `{:consume valid-fields?}`. The compiled projection passes ten
   positional values to the same validator. Datalevin repeats the
   point loop with vector results, providing a second observation of
   that control. **Only the first two runs compare matching result APIs.**

Every timed operation acquires a current view, runs the query and
checks ten 100-character strings. Only input vectors are precomputed.
Each worker checks the deadline after every read and samples the first
read in each timed window and every 257th read thereafter. The driver
carries its position across window boundaries. Afterward the ordinary vector API
checks every record against the source data and the driver checks the
durable log position.

Each pair ran Javelin first, then Datalevin 1.2.11, at 4, 8 and 14
workers on the same 14-core M4 Pro. Each store started with 10,000
records. Rates cover three consecutive five-second windows following
five seconds of warmup. These are single runs, so the measurements
include run-to-run variation. See the [measurement details](steady.md#measurement).

## Reproduce

Follow the [steady-state setup](steady.md#reproduce) through the indexed
driver build. Use a fresh directory for each pair. The loop selection is
recorded in the manifest and checked against the completion marker from
each binary.

```sh
for run in baseline vector consume; do
  set -- --pair datalog-c --widths 4 8 14 --precompute-inputs
  if [ "$run" != baseline ]; then set -- "$@" --point-mode "$run"; fi
  python3 -B "$suite/steady.py" prepare "$work/$run" --tree "$tree" \
    --drivers "$drivers" "$@"
  diff -qr "$work/indexed/inputs" "$work/$run/inputs"
  python3 -B "$suite/steady.py" compare "$work/$run" --tree "$tree" \
    --drivers "$drivers" --binary "$work/indexed-bin/steady-bench"
done
```

Run the allocation probe and profiles separately from the timed pairs.
The probe uses the same ahead-of-time compiler settings and indexed
driver as the measured runs.

```sh
mkdir -p "$drivers/allocator"
cp "$suite/allocator/point_costs.jank" "$drivers/allocator/"
JAVELIN_YCSB_BENCH="$drivers" script/build-jank-benchmark point-costs "$PWD/src" "$work/costs-bin"
"$work/costs-bin/allocator.point-costs" "$work/vector/inputs" "$(mktemp -d "$work/cost.XXXXXX")" \
  > "$work/allocations.csv"
for run in vector consume; do
  python3 -B "$suite/contention/profile_steady.py" --indexed --precompute-inputs \
    --point-mode "$run" --widths 8 14 --work "$work" --output "$work/profiles-$run"
done
```

The [archived results](results/2026-12-13/steady/point-consumer) include
the input hashes, per-worker counters, latency samples, process footprint
and interval summaries. Regenerate the summaries without running a database.

```sh
for run in baseline vector consume; do
  python3 -B benchmarks/ycsb/steady.py verify \
    "benchmarks/ycsb/results/2026-12-13/steady/point-consumer/$run"
done
```
