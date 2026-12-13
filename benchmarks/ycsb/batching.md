# Concurrent writes on embedded YCSB

Sharing durable commits raised eight-worker Datalog throughput from
5,240 to **12,928 requests/s** on A, a **2.47×** improvement. On B
it rose from 46,729 to **77,443 requests/s**. The slowest batched run
beat the fastest previous run on both mixes. Original Datalevin still
handled 4.05× as many requests/s on A and 4.71× on B at that width.

The effect was smaller on KV. Eight-worker A gained **20.0%** while
B fell **0.5%**. On B, only ten of 513 journal positions were saved
at the median. Single-worker KV A throughput fell **5.6%**.

![Prepared YCSB throughput at one and eight workers, with three-run ranges](results/2026-12-13/batching/throughput.svg)

## Results

The tables show medians of three [runs](results/2026-12-13/batching/rounds.csv)
per build on December 13, 2026. Change compares Javelin with the
preceding build on the same traces. The shortest phase lasted only
3 ms. Treat the results as short replays. Read-only Datalog C rose
18.2% at eight workers even though it never batched a timed write.
These measurements cannot attribute every difference to batching.

### Requests per second

#### Datalog

| Mix | Workers | Previous Javelin | Javelin | Change | Datalevin |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 1 | 5,641 | 5,600 | −0.7% | 16,407 |
| A | 8 | 5,240 | 12,928 | +146.7% | 52,360 |
| B | 1 | 48,881 | 48,200 | −1.4% | 98,344 |
| B | 8 | 46,729 | 77,443 | +65.7% | 364,918 |
| C | 1 | 241,680 | 305,129 | +26.3% | 237,651 |
| C | 8 | 131,596 | 155,502 | +18.2% | 1,091,897 |
| E | 1 | 1,743 | 1,722 | −1.2% | 8,468 |
| E | 8 | 1,772 | 1,759 | −0.7% | 43,816 |

#### Key-value

| Mix | Workers | Previous Javelin | Javelin | Change | Datalevin |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 1 | 7,023 | 6,628 | −5.6% | 20,406 |
| A | 8 | 6,709 | 8,053 | +20.0% | 66,186 |
| B | 1 | 21,380 | 20,897 | −2.3% | 192,541 |
| B | 8 | 19,066 | 18,967 | −0.5% | 541,062 |
| C | 1 | 28,419 | 27,955 | −1.6% | 742,193 |
| C | 8 | 26,833 | 25,880 | −3.5% | 3,091,429 |
| E | 1 | 1,289 | 1,286 | −0.2% | 23,758 |
| E | 8 | 568 | 564 | −0.7% | 123,228 |

### Journal activity

With eight workers, Javelin's median Datalog A run needed **78.5%
fewer journal frames** for updates. The table shows the median increase
in committed log positions above the read-only workload for each mix.

| API | Mix | Writes | Previous Javelin | Javelin | Datalevin |
| --- | --- | ---: | ---: | ---: | ---: |
| Datalog | A | 5,025 | 5,025 | 1,081 | 659 |
| Datalog | B | 513 | 513 | 182 | 127 |
| Datalog | E | 500 | 500 | 474 | 431 |
| KV | A | 5,025 | 5,025 | 2,092 | 657 |
| KV | B | 513 | 513 | 503 | 108 |
| KV | E | 500 | 500 | 500 | 354 |

For each [recording](results/2026-12-13/batching), subtract the fourth
field of the measured C `verified` row from the corresponding field
for A, B or E in the same API and worker count. The initial loads match.
One Javelin log position represents one frame. The Datalevin numbers
measure log position changes and do not count system calls. With one
worker, both engines advanced once per update or insert in every run.

### Write latency

Each entry is the median of the three per-run 99th percentiles for the
named operation at eight workers. The [full results](results/2026-12-13/batching/summary.csv)
also include p50, p95 and load time.

| API | Mix | Operation | Previous p99 | Javelin p99 | Datalevin p99 |
| --- | --- | --- | ---: | ---: | ---: |
| Datalog | A | Update | 14,570 µs | 10,329 µs | 728.5 µs |
| Datalog | B | Update | 13,309 µs | 10,872 µs | 591.2 µs |
| Datalog | E | Insert | 13,592 µs | 15,689 µs | 1,062.0 µs |
| KV | A | Update | 5,191 µs | 5,480 µs | 356.3 µs |
| KV | B | Update | 3,214 µs | 4,636 µs | 401.7 µs |
| KV | E | Insert | 6,397 µs | 6,744 µs | 1,353.5 µs |

On A, single-worker update p99 went from 393 to 409 µs for Datalog
and 301 to 302 µs for KV. At eight workers, KV B update p99 rose from
3.21 to 4.64 ms. Its 513 writes rarely overlapped enough to share a
commit. Datalog E insert p99 also increased, while overall scan-heavy
throughput changed by less than 1%.

Peak physical footprint across the three processes per build was
**369.0 MiB** for Javelin, **363.2 MiB** before batching and **1,104.0 MiB**
for Datalevin. Sampling ran every 100 ms from startup through the final
audit, including both APIs, database loads and warm-ups.

## How writes share a commit

The [writer](../../src/javelin/writer.jank) uses an atom containing an
immutable vector of waiting requests. An idle caller claims the writer
and immediately runs a single transaction. Other callers append their
requests and wait on individual promises. When the owner finishes, it
wakes the first waiter. That caller takes up to eight consecutive
compatible requests, commits them in order and hands off to the next
waiter. There is no timer or dedicated writer thread.

The queue sits outside the existing DLMDB lifecycle lock. Waiting there
lets callers collect while a commit is in progress. A thread that already
holds the lock takes the direct path so it cannot wait on a writer that
needs the same lock.

- **Datalog** shares a queue across ordinary local connections to the
  same journaled store. The [transaction path](../../src/javelin/store.jank)
  validates each request against the preceding immutable state. Successful
  requests have individual revisions, tempids and report snapshots. The
  writer persists the final header once and publishes only the last
  snapshot to the connections. Explicit write scopes, imported or sparse
  bases and stores retaining remote history keep their direct paths.
- **Key-value** groups plain puts and deletes on one handle. It checks
  all named databases in each request before changing any of them.
  Conditional puts, append flags and clears stay independent. In
  particular, KV inserts in E use `:nooverwrite`.
- **KV callbacks** form separate groups. Each `update-kv` callback can
  run on another submitting thread. The [implementation](../../src/javelin/kv.jank)
  restores the submitter's dynamic bindings and splits the queue wherever
  the sets of bound vars differ. It retains each computed result across
  map growth so a retry does not repeat callback side effects. Successive
  updates to one key see the preceding successful values.

### Failure and recovery

Validation errors and invalid callback results reject individual
requests. A storage failure aborts the shared transaction. No caller
receives a success until the journal flush and native commit finish.
If a durable frame outlives a failed commit, recovery can apply the
whole frame on reopen even though callers received errors.

The [Datalog tests](../../test/jank/datalog_batch.jank) pause after
`fsync`, check that no waiting caller has received success and interrupt
the native commit. On reopen, both logical revisions reappear together.
The [KV tests](../../test/jank/kv_batch.jank) exercise same-key ordering,
independent callback errors, map growth and a close racing admission.
The [queue tests](../../test/jank/writer_batch.jank) check bounded handoff,
reentrancy and failures with up to eight callers.

## Measurement

We compared [Javelin before batching](https://github.com/harismh/javelin/commit/481f3b11f617bd3a2225b5386a7a001dbe6ea027),
the batched build and [original Datalevin 1.2.11](https://github.com/datalevin/datalevin/tree/fc56446e29e0384e4ce5e373c29b6c524c263255).
All three ran on the same 14-core M4 Pro with 24 GiB on macOS 27.0.1.
The two Javelin builds used jank 0.1-alpha at `-O 3` and synchronous
WAL. Datalevin used strict WAL on Clojure 1.12.6 and GraalVM Community
JDK 25.0.2 with `-Xmx4g`, result caching and background sampling disabled.

The [manifest](results/2026-12-13/batching/manifest.json) matches all
19 input hashes in the [previous run](writes.md#measurement). The
[source fingerprints](results/2026-12-13/batching/source-sha256.csv)
cover the concatenated `.jank` files under `src` in sorted path order.
Each process
ran A, B, C and E at one and eight workers through both APIs. Each test
loaded 10,000 records in batches of 100, warmed up with 1,000 requests
and used a separate freshly loaded database for 10,000 measured requests.
A updates one field on 50% of requests and B on 5%. C is read-only.
E mixes 95% scans of 1–100 records with 5% inserts.

The runner rotated which build went first, second and last across three
rounds for **1,440,000 verified requests** in 144 measured phases.
It timed each phase from worker release to completion and ran the
[full audits](README.md#measurement-and-checks) after timing. These
check the final fields and record count, scan order and durable journal
position. Where two workers race on the same field, the final value can
be either worker's last write. The audit cannot prove linearizability.

### Reproduction

Follow [the setup instructions](README.md#reproduce) through JVM compilation.
Keep `$work` and `$tree` and allow about 12 GiB for builds and scratch
databases. From the repository root, run the following commands.

```sh
suite=benchmarks/ycsb
mkdir "$work/before" "$work/javelin"
git archive 481f3b11 src | tar -xf - -C "$work/before"
script/build-jank-benchmark ycsb "$work/before/src" "$work/before"
script/build-jank-benchmark ycsb "$PWD/src" "$work/javelin"
python3 -B "$suite/benchmark.py" prepare "$work/prepared" --tree "$tree" \
  --workloads a b c e --rounds 3 --baseline
python3 -B "$suite/benchmark.py" compare "$work/prepared" --tree "$tree" \
  --binary "$work/javelin/ycsb-bench" --before-binary "$work/before/ycsb-bench"
```

To verify the saved recordings and redraw the chart offline, run the
commands below. Only the chart requires Matplotlib.

```sh
results=benchmarks/ycsb/results/2026-12-13
python3 -B benchmarks/ycsb/benchmark.py verify "$results/batching"
python3 -B "$results/writes/plot.py" --results "$results/batching"
```
