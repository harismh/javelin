# Vector graph replacement under concurrent writes

Deferring graph construction let Javelin acknowledge 257 vector updates
in **6.36 ms** and finish maintaining the graph in **1.51 s**. While that
work ran, another client could commit ordinary writes. On the default
path, the same client waited for the entire graph build.

These are medians of four rounds on December 16, 2026. Each round ran
the [M9 commit](https://github.com/harismh/javelin/tree/49d6df0917b8151c9c8392b1cda07b1b8b1cf135),
the current build in both modes and
[original Datalevin](https://github.com/datalevin/datalevin/tree/fc56446e29e0384e4ce5e373c29b6c524c263255).
All times in the tables are milliseconds. Each column uses its own
median, so stage times need not sum to the median total.

## One writer

| Configuration | Batch acknowledgment | Build and encode | Publish | Total | Journal growth |
| --- | ---: | ---: | ---: | ---: | ---: |
| M9 | 1,523.90 | — | — | 1,523.90 | 135.5 |
| M10 default | 1,526.87 | — | — | 1,526.87 | 135.5 |
| M10 deferred | 6.36 | 1,505.22 | 0.64 | 1,512.40 | 156.2 |
| Datalevin | 47.31 | — | — | 47.31 | — |

Journal growth is in KiB. A dash means the driver did not measure a
separate stage or a Javelin journal. The default path installs the
replacement in the same transaction as the edits. The deferred path
first commits the edits and markers, then commits the replacement.
Those two frames added 15.3% more bytes than the default path.
Datalevin finished its update in 47.31 ms, well ahead of the time
Javelin took to complete both steps.

## A second writer on the same store

| Configuration | Batch acknowledgment | Total | Slowest competing write | Writes completed during operation |
| --- | ---: | ---: | ---: | ---: |
| M9 | 1,504.00 | 1,504.00 | 1,499.77 | 0 |
| M10 default | 1,486.61 | 1,486.61 | 1,481.50 | 0 |
| M10 deferred | 5.01 | 1,549.93 | 2.60 | 283 |
| Datalevin | 46.63 | 46.63 | 43.54 | 0 |

The slowest competing write is the median of each round's maximum.
It ranged from 2.28 to 2.72 ms in deferred mode. All four deferred
runs completed between 236 and 284 independent writes during the
operation. In the other configurations, the first attempt finished
after the vector batch. The duration of the operation differs by
configuration, so these counts measure overlap. They cannot establish
a throughput ranking.

[Trials](results/rebuild/trials.csv) · [Individual writes](results/rebuild/probes.csv) ·
[Medians](results/rebuild/summary.csv) · [Build fingerprints](results/rebuild/hashes.json)

## What was measured

The [shared workload](rebuild_workload.cljc) seeds 1,024 eight-dimensional
vectors and a separate entity with one integer attribute. Javelin starts
with a complete, saved graph. Each store warms up with ten integer edits.
One transaction replaces 257 vectors, just over the threshold for
rebuilding the graph. All configurations use a local journal with strict
durability. Datalevin maintains its own indexes.

* **Isolated.** Measure the time from submission to acknowledgment.
  In deferred mode the same client then immediately calls
  `d/rebuild-vector-index!`. The [driver](rebuild_bench.jank) records the
  end of encoding. The remaining interval includes waiting for the writer,
  checking the current base, committing the graph and returning to the
  caller. The total covers both the write and all maintenance. Only this
  schedule can attribute Javelin journal growth to the vector work alone.
* **Contended.** A second client starts with the batch, waits 4 ms, then
  repeatedly updates the independent integer. It waits 4 ms after each
  acknowledgment. We count calls that finish before maintenance ends.
  We also time every call that starts during the operation to completion,
  even when it returns after the graph is published. This is a closed-loop
  client. A long stall stops it from making further requests. Longer pauses
  are possible on other runs.

The harness checks every changed vector, a nearest-neighbor answer and
the final integer before and after close. It checks that Javelin replaced
the saved graph, cleared the delta and actually loaded the replacement
on reopen. It rejects a missing completion marker or a schedule with
no attempted competing write. For the native engines, the second writer
touches an unrelated row, so the vector delta stays the same while the
builder runs. [Race tests](../../test/jank/vector_rebuild.jank) separately
cover edits to the vectors themselves.

The [runner](rebuild.py) starts a new process per configuration per round.
Each process runs both schedules on separate fresh stores, alternating
which goes first across rounds. Each round rotates the configuration order
by one place from M9, M10 default, M10 deferred and Datalevin. Times
exclude process startup, setup and verification. The machine and toolchains
match the [M9 experiment](README.md#what-the-clock-covers). This run uses
its own controls. The earlier M9 fixture had eight edits before reopening.

## Reproduce

Use the [build prerequisites](../../examples/jank/README.md#build-and-run),
Clojure CLI and the two historical commits below. Run from the repository
root on Apple silicon.

```sh
set -eu
work=$(mktemp -d)
mkdir "$work/m9" "$work/datalevin"
git archive 49d6df0917b8151c9c8392b1cda07b1b8b1cf135 src | tar -xf - -C "$work/m9"
git archive fc56446e29e0384e4ce5e373c29b6c524c263255 | tar -xf - -C "$work/datalevin"
(cd "$work/datalevin" && clojure -T:build compile-java)
script/build-jank-dlmdb
script/build-jank-benchmark vector-rebuild-base "$work/m9/src" "$work/previous"
script/build-jank-benchmark vector-rebuild src "$work/current"
python3 -B -m unittest discover -s benchmarks/search
python3 -B benchmarks/search/rebuild.py --previous "$work/previous/rebuild-base" \
  --binary "$work/current/rebuild-bench" --datalevin "$work/datalevin" \
  --rounds 4 --rows 1024 --out "$work/results"
```
