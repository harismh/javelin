# ADR-0058 · Check reader and writer progress at the same time

**[M46](../../ROADMAP.md#m46-mixed-transactional-and-analytical-workloads)** · [Decision records](README.md)

## Check one revision at a time

A writer updates one score, moves to the next entity and eventually
wraps around. Every score is the sequence number of the write that set
it. After 12 writes to eight entities, the current scores are 5 through
12. Their sum is 68. A point lookup on the last entity written should
return 12.

The [mixed workload](../../benchmarks/replication/results/M46/tools/sustained46.jank)
checks both answers against the revision acquired by the reader. The
last write of each batch also switches a searchable word between
`amber` and `violet`. A search must find the active word and exclude
the other. Compaction advances the revision without changing any of
those answers. Count the user writes separately.

Keep two views of the initial revision. An ordinary snapshot supplies
the old entity and search results. A transactional column view keeps
the original pages live for an analytical query. Check them again as
new revisions replace pages. Finally close and reopen the database
and verify the last state.

## Account for waiting

Use the [same schedule](../../benchmarks/replication/writes.cljc) for
each build. Each request has a due time even if the previous commit
is still running. Measure both the time spent committing and the
response time from the scheduled arrival. A writer can have a short
commit time and still be working through a queue.

Count how many read cycles actually overlap a commit or compaction.
Report the peak queue, the queue at the end of the schedule and the
time to finish outstanding work. Distinguish that queue from
the [replication lag](0020-replica-columns.md) measured between two
stores. This test follows readers of the primary.

## What the trials showed

In the [one-minute trial](../../benchmarks/replication/results/M46/README.md#sustained-native-comparison),
the new build completed 30,720 writes and 30 compactions. Of 2,530
reader iterations, 2,515 overlapped a write and 34 overlapped a
compaction. The queue peaked at 22 writes. One remained at the end
of the schedule. The last write and compaction finished 44 ms later.
The checks passed on both the live store and the reopened store.

The [capacity pilot](../../benchmarks/replication/results/M46/evidence/capacity-pilot.json)
exhausted a 1 GiB map after about 23 seconds on M42. With a 16 GiB map
on each build, the data files grew to about 3 GB while a reader held
revision 258. Releasing it brought the borrowed reader count to zero.
The existing file kept its size. Watch the oldest reader and remaining
map capacity alongside process memory when sizing a deployment.

The [ordinary row-store comparison](../../benchmarks/replication/results/M46/README.md#common-row-store-comparison-with-datalevin)
omits typed columns, explicit compaction and the borrowed snapshot.
One Javelin transaction took 4.11 s. Fourteen aggregate reads
overlapped it. Twelve started and finished within that interval.
A later write spent only 14 ms in the transaction but took 7.24 s
from its scheduled arrival. The [trace](../../benchmarks/replication/results/M46/README.md#transaction-and-queue-outlier)
shows where the queue grew. Identifying the stall requires timing
the stages of the write itself.

The [concurrency tests](../../test/jank/mixed_compaction.jank) also run
several readers across repeated edits and compactions. They check the
count and minimum against values read from the same view and compare
search results with the text on that revision.
