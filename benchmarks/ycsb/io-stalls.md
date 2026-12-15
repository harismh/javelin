# When a commit stalls, does another file stall too?

**The two longest Javelin calls finished within 70 µs of an independent
sync on the same volume.** The writer used less than 0.12 ms of CPU in
each call. A shared delay in the system's I/O path is plausible. These
traces cannot distinguish filesystem work, device queues and scheduling.

| Eight-worker replay | Javelin call | Elapsed | Writer CPU | Control write + sync | Control finished |
| --- | --- | ---: | ---: | ---: | ---: |
| A · 50% updates | Data `fsync` after 9 pages | 204.163 ms | 111 µs | 157.038 ms | 15 µs later |
| B · 5% updates | Journal `write` of 5,972 bytes | 204.961 ms | 66 µs | 155.437 ms | 70 µs earlier |

The [event log](results/2026-12-15/io-stalls/io-events.csv) links each
call to its [control sample](results/2026-12-15/io-stalls/control.csv).
Both slow control writes took at most 13 µs to submit. Almost all the
remaining time was in the control's `fsync`. The B journal append spent
only 10 µs outside `write`. The journal flush came afterward.

Across [45,985 commit groups](results/2026-12-15/io-stalls/io.csv),
every journal append completed in one write. Three journal writes and
five data syncs exceeded 10 ms. Only the two shown above overlapped a
control operation that also exceeded 10 ms. The control samples every
50 ms and can miss shorter pauses. Median journal writes took 9 µs on
both workloads. Median data syncs took 189 µs on A and 179 µs on B.

The [earlier multi-second pauses](pages.md#how-much-work-did-each-update-take)
did not recur. Those recordings timed the whole append loop. The 3.929 s
of data sync in one window was cumulative, with a longest individual
[sync phase](results/2026-12-15/pages/trace-base/outliers.csv) of 2.420 s.
The new measurements cannot assign a cause to those earlier events.

Keep the synchronous commit policy. Revisit these waits if a workload
repeatedly misses its latency target or a trace shows substantial time
outside the system calls. Use the [ordinary runs](pages.md#eight-worker-datalog-results)
for the Datalevin comparison. The extra syncs here can change contention.

## Method

We ran Javelin `0f4e0555` on an Apple M4 Pro with 24 GiB on macOS
27.0.1. Each [seeded workload](results/2026-12-15/io-stalls/manifest.json)
started from 10,000 rows with five seconds of warmup and three three-second
windows. The driver verified all final fields and durable log positions.
[Window counters](results/2026-12-15/io-stalls/windows.csv) and
[phase times](results/2026-12-15/io-stalls/phase-windows.csv) exclude
warmup. The diagnostic counts include it, marked as window zero.

The [private trace build](contention/build-write-trace) times the
[commit frame write](contention/journal_write.c) separately from the
journal flush and the [DLMDB data sync](contention/write_trace.c).
A separate [control process](contention/sync-sentinel.c) rewrites one
16 KiB page in a prefilled 1 MiB file, syncs it and buffers observations in
memory. Both use the host monotonic clock. The [analysis](contention/io_stalls.py)
counts each group once. It retains the longest call of each kind and any
phase over 10 ms, matching actual overlapping intervals. A positive
`control_end_delta_ns` means the control finished later.

## Reproduce

Follow the [macOS setup](sync.md#reproduce) through the `steady.py prepare`
step, replacing `209821ba` with `0f4e0555` in the source checkout. Then run

```sh
sh "$tools/build-write-trace" "$work" --stalls
cc -std=c11 -O2 "$tools/sync-sentinel.c" -o "$work/sync-sentinel"
python3 -B "$tools/io_stalls.py" "$work"
python3 -B "$tools/io_stalls.py" "$work" --verify
```

The last command verifies the saved run without issuing new database writes.
