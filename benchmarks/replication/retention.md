# Native page retention during replica compaction

**An ordinary immutable snapshot blocked zero DLMDB pages.** A single
borrowed column view held across the same 61,440 writes and 60 compactions
prevented reuse of **24,984 pages (390.4 MiB)**. Reopening a view at each
compaction reduced that count to **352 pages (5.5 MiB)** at the last
boundary.

The distinction matters when choosing a reader. Keep an ordinary
`@replica` value for a stable revision across requests. Borrow columns
inside a short `d/with-transactional-columns` callback for a scan.
Reopening that callback can advance the revision. Keep related queries
together when they must see the same facts.

![Blocked pages become eligible at release while the data file stays the same size](results/retention/reuse.svg)

## Identical writes, different reader lifetimes

Three replicas started from one checkpoint of 8,192 imported rows.
All received the same journal. At each compaction the three readers
checked their own expected totals. Each replica also checked the current
total and both a full-text hit and a miss.

| Reader | What it kept across writes | Pages blocked at compaction 60 | Peak observed | Data file at 60 | Data file at 120 |
| --- | --- | ---: | ---: | ---: | ---: |
| Ordinary snapshot | Initial immutable rows and indexes | 0 | 0 | 1.94 MiB | 2.09 MiB |
| Renewed view | One native read per 1,024 writes, including compaction | 352 | 366 | 9.34 MiB | 9.34 MiB |
| Held view | One native read for all 61,440 writes | 24,984 | 24,984 | 391.86 MiB | 391.86 MiB |

At compaction 60 the held view still read native transaction 2. The
replica had committed transaction 3,902. Its main tree occupied just
31 pages. The oldest reader limited reuse across the entire store,
including pages retired long after that reader opened.

The two native callbacks returned after compaction 60. The ordinary
snapshot remained readable through compaction 120. Immediately after
release, **all 24,984 blocked pages became eligible** without a write
or change to the file length. The latest commit's 42 newly freed pages
still had to wait for DLMDB's normal reuse delay.

The next native commit reused six of the formerly blocked page IDs.
The held replica then served another 61,440 user writes and 60
compactions without extending the data file. The renewed replica already
had 174 eligible pages before release. Its next commit used none of the
352 newly eligible page IDs.

[Summary](results/retention/1024/summary.csv) ·
[All 729 samples](results/retention/1024/samples.csv)

## Does more frequent compaction help?

The second run compacted every 256 writes. Both schedules held the
original column view for the same 61,440 user writes and then ran
another 61,440 writes without a long native read. The table splits
growth in the held replica's committed page range by when it happened.

| Writes between compactions | Compactions while held | Blocked at release | Growth during updates | Growth during compaction | Growth after release |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1,024 | 60 | 390.38 MiB | 374.77 MiB | 16.73 MiB | 0 |
| 256 | 240 | 412.83 MiB | 350.05 MiB | 63.59 MiB | 0 |

At the original cadence, **95.7% of growth occurred during update
replay**. Compacting four times as often left the old reader in place
and increased the blocked inventory by 1,437 pages. The renewed view
held only 92 pages at the last boundary of the shorter interval.
That reader also switched revisions four times as often.

These measurements assign file growth to the interval in which it
occurred. They do not count all page writes or isolate the causal cost
of compaction. The workload toggles one search term before every
compaction, so the shorter interval also changes that term more often.
The untrimmed journal reached 229.77 MiB per replica at the original
cadence and 276.67 MiB at the shorter interval. Those bytes are separate
from the data file.

[Summary](results/retention/256/summary.csv) ·
[All 2,889 samples](results/retention/256/samples.csv)

## Counting pages

The [sampler](retention_pages.jank) uses the existing replica handle
between transfers. It reads active transaction IDs before opening its
own short transaction. Idle, reset reader slots do not pin a transaction.
It walks the free database using the same record layout as the pinned
DLMDB revision's `mdb_stat -f`.

For a last committed native transaction `L` and oldest reader `R`, the
next writer can draw on free records **strictly older than**
`min(R, L)`. With no active reader the cutoff is `L`. This splits the
free pages into three groups.

- **Eligible** pages were freed before the cutoff. The allocator can
  still need a contiguous run for a particular allocation.
- **Reader-retained** pages were freed at or after the cutoff but
  before `L`. Only this group counts toward the blocked totals.
- **Recent** pages were freed at `L` and are too new even without a reader.

At every sample, two metadata pages, the main tree, the free database
tree and all free pages must add up to the last page number plus one.
That count measures the committed address range. The sampler records
the file length independently. In one early ordinary-snapshot sample
the file was one page shorter than that range. The measurements above
use file length for file sizes and the native inventory for page counts.
Neither measures resident memory, physical disk allocation or the
heap retained by ordinary snapshots.

For the first commit after release, the sampler compares the old
reader-retained page IDs to the complete new free list. A missing ID
is back in use, possibly for free-list metadata. No page pointer
survives a sampling transaction. The [focused test](retention_pages_test.jank)
also checks that release alone preserves the free ID set.

## Reproduce

The [driver](retention_bench.jank) reuses the [mixed workload](refresh.md)
schema, 256 warm-up writes and score, parent and search edits. It drives
each set of replicas in sequence, without a timed arrival schedule.
The schedules ran in separate processes on the same machine. Each ran
once. This experiment measures space at commit boundaries.

A transfer normally carries 32 user commits in two native transactions.
The driver syncs the maintenance commit separately to sample both
sides of compaction. It splits the first batch after release into two
16-write transfers to sample after exactly one native commit. Each
maintenance transfer must refresh incrementally with zero changed rows.
The [runner](retention.py) checks the exact transaction IDs and reader
lifetimes. All three replicas must match the primary's rows and indexes
before and after reopen.

We used Javelin `c0c6b3aa` with the new benchmark driver, jank 0.1-alpha
at `-O 3`, stock synchronous DLMDB, 16 KiB pages and a 1 GiB mapping on
an Apple M4 Pro with 24 GiB of memory running macOS 27.0.1.
[Build fingerprints](results/retention/hashes.json) follow the
[M6 convention](coordination.md#how-we-measured).

```sh
script/build-jank-dlmdb
work=$(mktemp -d)
bench=benchmarks/replication
JANK_MODULE_PATH="$PWD/$bench" script/jank run "$bench/retention_pages_test.jank" -- "$work/test"
script/build-jank-benchmark retention src "$work/bin"
binary="$work/bin/retention-bench"
python3 "$bench/retention.py" "$binary" "$work/1024" --rows 8192 --every 1024 --hold 60 --after 60
python3 "$bench/retention.py" "$binary" "$work/256" --rows 8192 --every 256 --hold 240 --after 240
python3 -B -m unittest discover -s "$bench"
```
