# Automatic column planning on STATS-CEB

At revision 257, the compacted store held 4,920,176 facts. Explain selected the
weighted tree for all 146 queries with both ordinary `d/db` snapshots and
explicit `d/with-transactional-columns` views. Neither mode fell back.

We timed 24 queries at six-query intervals after warming each once. Counts
matched in all 72 timed pairs. The median paired automatic-to-explicit time
ratio was **1.003×**, with a median difference of **+25.5 µs**. The individual
medians were 7.811 ms automatic and 7.611 ms explicit. Two explicit runs took
195–203 ms, so the paired median better reflects the typical call. [Raw results](paired.ednl)

This single JIT run used the compacted store on an Apple M4 Pro. Each explicit
query borrowed a fresh view, and connection opening and compaction were
outside the timer. These results cover query latency on a clean column base.

From the repository root, set `planner_store` to the Javelin store retained
after the [transaction benchmark's compaction checkpoint](../../../transactions.md).
Clone its data file while the benchmark is stopped, then run the comparison.

```sh
planner_store=/absolute/path/to/compacted/javelin-db
planner_scratch=$(mktemp -d "$PWD/target/jank/planner.XXXXXX")
mkdir "$planner_scratch/store"
cp -c "$planner_store/data.mdb" "$planner_scratch/store/data.mdb"
JANK_MODULE_PATH="$PWD/benchmarks/stats-ceb" script/jank -O 3 run benchmarks/stats-ceb/planner.jank -- \
  "$planner_scratch/store" "$PWD/target/jank/stats-ceb/queries.edn" \
  > "$planner_scratch/paired.ednl"
```
