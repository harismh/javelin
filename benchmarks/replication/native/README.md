# Inside DLMDB commit

The primary spent **77–79% of native commit time in the data-file
`fsync`** across two one-minute runs. The longest call took 220.747 ms
and used 0.083 ms of calling-thread CPU. One metadata write took
84.936 ms. Neither run reproduced the [earlier 3.51 s pause](../coordination.md#where-the-time-went).

| Run and role | Native commits | Data fsync share | Data fsync p99 | Longest fsync | Longest metadata pwrite | Longest native commit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Writer alone](results/writer/stages.csv) | 61,440 | 77.3% | 0.379 ms | 182.140 ms | 0.296 ms | 182.270 ms |
| [Live primary](results/follow/stages.csv) | 61,440 | 78.9% | 0.267 ms | 220.747 ms | 84.936 ms | 220.818 ms |
| [Live replica](results/follow/stages.csv) | 3,840 | 81.7% | 0.679 ms | 2.957 ms | 0.152 ms | 3.160 ms |

Native commit took 56.1% of [writer service time](results/writer/writer.csv)
alone and 54.5% [with a replica](results/follow/writer.csv). Service p99
was 1.027 and 0.656 ms respectively. From the scheduled deadline, response
p99 was 25.674 and 162.931 ms. A long pause can delay many later writes.
See the slowest commits [alone](results/writer/worst.csv) and
[with replication](results/follow/worst.csv).

Two [same-volume controls](control.md) caught independent flushes
stalling during DLMDB flushes. That supports a shared wait. The underlying
cause and the earlier multi-second pauses remain open. All runs kept the
ordinary synchronous settings.

## Measurement

We used the [M6 workload](../coordination.md#how-we-measured) on an
Apple M4 Pro with 24 GiB of memory and macOS 27.0.1. Each run scheduled
61,440 synchronous writes to 8,192 rows at 1,024/s. The live replica
pulled 32 entries at a time and committed them in groups of 16. These
diagnostic builds add clock reads and sample collection. Use a clean
build for throughput comparisons.

The instrumented library measures the final dirty-page flush, data
sync and metadata write inside `mdb_txn_commit`. On this Darwin build,
the data sync includes `fsync` on the data file and the metadata write
includes `pwrite` on the synchronous metadata descriptor. Each syscall
is part of its enclosing stage. The residual includes freelist work,
cleanup and timer overhead. The probe excludes earlier dirty-page spills.
Calling-thread CPU time cannot distinguish waiting for storage from
other reasons the thread might be off CPU.

The [probe](commit_trace.h) buffers up to 262,144 samples and writes
CSV at normal exit. The [summarizer](summarize.py) matches commits to
verified request intervals by monotonic timestamp and thread. It checks
the schedule, successful commits, synchronous flags, stage counts and
durations. Percentiles use nearest rank.

## Reproduce on macOS

Run from the repository root. The [builder](build.py) copies the
executable and compiles a private library from the pinned DLMDB revision
`32c59dd6e8eae08a7dd17ed8c2f0fa0a022bbec5`. Only the copy links to the
instrumented library. Run each mode separately on an idle machine.

```sh
script/build-jank-dlmdb
work=$(mktemp -d "$PWD/target/jank/native.XXXXXX")
mkdir "$work/m6"
git archive a4527d4e src benchmarks/replication | tar -xf - -C "$work/m6"
JAVELIN_REPLICATION_BENCH="$work/m6/benchmarks/replication" \
  script/build-jank-benchmark replication "$work/m6/src" "$work/m6/bin"
probe=benchmarks/replication/native
python3 "$probe/build.py" "$work/m6/bin/replication-bench" "$work/bin"
for mode in writer follow; do
  mkdir "$work/$mode-store"
  JAVELIN_NATIVE_COMMIT_TRACE="$work/$mode-native.csv" \
    "$work/bin/replication-bench" "$work/$mode-store" "$mode" 8192 61440 32 1024 \
    > "$work/$mode-events.csv" || exit
  python3 "$probe/summarize.py" \
    "$work/$mode-native.csv" "$work/$mode-events.csv" "$work/$mode" || exit
done
```
