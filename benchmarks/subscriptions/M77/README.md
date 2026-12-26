# M77 · Listener wakeup routing

The [M77c checkpoint](../../../doc/adr/0090-listener-dependencies.md)
routes plain subscription wakeups by changed attributes.
At 128 plain readers, after forty unrelated writes all 128 M76e
automatic cursors had advanced their source revision in both
runs. No M77c cursor had advanced. Both engines delivered no
noise callbacks and exactly 128 reports on the following visible
write. Process-wide allocation during the paced noise interval
fell from 178.95 to 5.08 MiB and summed writer clocks from
18.118 to 4.014 ms.

The final visible last-callback entry was slower after skipping
the noise, 2.650 to 9.550 ms at 128 readers and 0.816 to 2.681 ms
at 32 readers. The skipped interval crosses the bounded summary
coverage, so the subsequent visible barrier may require rebuilding.
At 32 readers the noise writer total rose from 3.132 to 3.713 ms
while noise allocation fell from 43.73 to 5.09 MiB.
For 32 live filtered readers, conservative wakeup retained similar
noise allocation, 98.07 to 98.06 MiB. The next visible change and
authorization-scope transfer each delivered exactly once to every
reader.

The [driver](tools/m77_bench.jank) creates one in-memory store with
64 posts and identical query subscriptions returning post IDs and
values. It issues 40 changes to an unrelated noise attribute,
paced with a 2 ms sleep after each verified receipt. A 30 ms
settling interval follows listener registration and the last noise
commit. The driver checks unchanged cached results and callback
silence, records the number of private or source cursor revisions
that have advanced, then commits a visible value change. The
filtered arm additionally transfers the live principal's scope.
Every visible report is checked against the independent prior/new
answers and a fresh query. Plain report-from revisions may differ
depending on coalescing, while filtered visible private versions
must be exact. All readers close and history bytes are released.

Two fresh alternating process pairs at each of 32/128 plain
listeners and 32 filtered listeners give 12 verified processes.
Writer clocks bracket actual transactions. The allocation counter
covers the whole noise interaction, including paced waits, writer,
verification work and concurrent reader work. The advanced cursor
count measures observed revision progress after settling. Refresh
attempts can coalesce and have no direct counter in this driver. Filtered private
versions remain unchanged on hidden/noise writes even if a worker
reauthorizes. The barrier clock is write start to last callback
entry. Query and callback validation are outside that clock.

| Shape | Listeners | Engine | Pairs | Startup (ms) | Noise writer total (ms) | Noise writer median/p99 (ms) | Paced interval (ms) | Allocated during noise (MiB) | Readers with advanced revision | Visible last entry (ms) | Policy last entry (ms) |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| filtered | 32 | m76 | 2 | 4.423 | 5.003 | 0.066 / 1.623 | 142.727 | 98.07 | 0, 0 | 2.406 | 1.946 |
| filtered | 32 | m77 | 2 | 3.988 | 4.861 | 0.076 / 0.568 | 143.111 | 98.06 | 0, 0 | 1.826 | 2.061 |
| plain | 32 | m76 | 2 | 3.457 | 3.132 | 0.075 / 0.137 | 139.482 | 43.73 | 32, 32 | 0.816 | — |
| plain | 32 | m77 | 2 | 3.419 | 3.713 | 0.092 / 0.200 | 140.418 | 5.09 | 0, 0 | 2.681 | — |
| plain | 128 | m76 | 2 | 7.389 | 18.118 | 0.450 / 1.303 | 162.612 | 178.95 | 128, 128 | 2.650 | — |
| plain | 128 | m77 | 2 | 7.741 | 4.014 | 0.076 / 1.898 | 138.576 | 5.08 | 0, 0 | 9.550 | — |

## Reproduction and evidence

Apply the M76 and M77 cumulative patches to archives of
`960455b6813303e7afaf59c14492751a14d57c9d` as in
[M73](../M73/README.md#reproduction), then build both.

```sh
scratch=target/jank/m77/reproduce
tools=benchmarks/subscriptions/M77/tools
sh benchmarks/subscriptions/M75/tools/build-wave.sh 77 "$scratch/baseline-source/src" "$scratch/baseline-build"
sh benchmarks/subscriptions/M75/tools/build-wave.sh 77 "$scratch/final-source/src" "$scratch/final-build"
python3 -B "$tools/score.py" "$scratch/baseline-build/m77-bench" "$scratch/final-build/m77-bench" "$scratch/wakeup" --rounds 2
```

- [Build and source identities](evidence/build.json), [M77 cumulative patch](evidence/m77-source.patch.gz) and [tool hashes](evidence/tools.sha256).
- [Paired listener noise and barriers](evidence/wakeup.json.gz) and [raw records](evidence/raw.tar.gz).
