# Same-volume sync control

Can an unrelated file stall while DLMDB waits? We ran the
[writer](README.md) twice beside a second process on the same APFS
volume. Every 50 ms that process rewrote one preallocated 16 KiB page
and called `fsync`. It skipped missed deadlines. The writer verified
all 61,440 commits in each run.

| Run | Data fsync | Samples | p50 | p99 | Maximum |
| --- | --- | ---: | ---: | ---: | ---: |
| [1](results/control/summary.csv) | DLMDB | 61,440 | 166 µs | 367 µs | 137.398 ms |
| 1 | Independent file | 1,209 | 23 µs | 87 µs | 139.818 ms |
| [2](results/control-repeat/summary.csv) | DLMDB | 61,440 | 164 µs | 387 µs | 179.005 ms |
| 2 | Independent file | 1,201 | 23 µs | 106 µs | 162.248 ms |

In run 1 the [largest guaranteed overlap](results/control/overlap.csv) covered
the entire **115.340 ms** independent flush at sample 549. DLMDB
transaction 27,800 spent 137.398 ms in its data flush. The two calling
threads used 91.9 µs and 120.7 µs of CPU respectively. The independent
file's longest flush occurred in a different sample.

The native probe records commit start and stage durations. It does
not record the exact start of the syscall. The dirty-page flush must
finish before data sync, and the metadata write follows it. The earliest
possible sync end is commit start plus flush and fsync durations. The
latest is commit end less the metadata duration. These bounds put
DLMDB's sync end **28–41 µs** after the independent flush ended.
The [analysis](control.py) uses only the interval common to every
possible placement of that sync and excludes the independent page write.

In run 2 the [longest DLMDB flush](results/control-repeat/overlap.csv)
overlapped at least **162.247 ms** of the independent file's 162.248 ms
flush. DLMDB used 94 µs of calling-thread CPU and the independent
process used 35 µs. Both runs support a shared wait. They cannot
isolate the filesystem, kernel, device or another source of delay.
The extra writes also change the workload.

## Reproduce

After the [private build](README.md#reproduce-on-macos), run the
control separately. The runner compiles the [sentinel](../../ycsb/contention/sync-sentinel.c)
and retains the raw samples and summaries under a fresh directory.

```sh
python3 "$probe/control.py" "$work/bin/replication-bench" "$work/control"
python3 "$probe/control.py" "$work/bin/replication-bench" "$work/control-repeat"
```

All four native runs used M6 `a4527d4e`. The private executable's
SHA-256 was `60b0fc80e36ae3015d43292f3948a999e618846ad7abd6d42e741b21ff7adf38`.
The instrumented library's SHA-256 was
`5b6d485a7b474ff0332051425ea5a7b79aad95f8e4ee0d9ba8aa0edb1f4d544b`.
