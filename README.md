<h1 align="center">
  <a href="assets/javelin-logo.png">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="assets/javelin-banner-d.jpeg">
      <source media="(prefers-color-scheme: light)" srcset="assets/javelin-banner-l.jpeg">
      <img src="assets/javelin-banner-l.jpeg" alt="Javelin" width="100%">
    </picture>
  </a>
</h1>

Javelin is a native [jank](https://jank-lang.org/) port of
[Datalevin](https://github.com/datalevin/datalevin), an embedded Datalog
database. The [`javelin.core` API](src/javelin/core.jank) exposes
transactions, queries, search and named key-value stores. The importer and
query engine run in jank and access storage through the DLMDB C API.

[How it works](#how-javelin-works) · [Roadmap](ROADMAP.md) ·
[Architecture decisions](doc/adr/README.md) · [Run locally](#run-locally)

## Performance on Join Order Benchmark (JOB)

Javelin ran all **113 queries** from the
[Join Order Benchmark](https://github.com/harismh/javelin/tree/master/benchmarks/JOB-bench)
over **277,878,454 IMDb facts** in **3.977 seconds**. Across eight
consecutive runs after warm-up, Javelin took **96.4% less time** than
PostgreSQL 18.6 and had an **80.3% smaller peak physical footprint**.

| Engine | Suite time | Peak physical footprint |
| --- | ---: | ---: |
| **Javelin** | **3.977 s** | **201.0 MiB** |
| Datalevin | 49.081 s | 2,446.0 MiB |
| PostgreSQL 18.6 | 109.386 s | 1,019.0 MiB |
| SQLite 3.51.1 | ≥ 846.094 s | 115.7 MiB |

![JOB query times by family for Javelin, Datalevin, PostgreSQL and SQLite](benchmarks/JOB-bench/results/2026-12-12-paired/job-family-latency.svg)

[All 113 queries](benchmarks/JOB-bench/results/2026-12-12-paired/job-query-latency.svg) ·
[Per-query timings](benchmarks/JOB-bench/results/2026-12-12-paired/per-query.csv) ·
[Time and footprint by run](benchmarks/JOB-bench/results/2026-12-12-paired/runs.csv) ·
[Method and reproduction](benchmarks/JOB-bench/results/2026-12-12-paired/README.md)

Javelin had a lower median than PostgreSQL on **106 of 113 queries**. Its largest
gain came on query 16b, which took 81.4 ms in Javelin and 9.44 s in
PostgreSQL. PostgreSQL had its biggest lead on query 6c, finishing in
3.8 ms to Javelin's 28.1 ms.

### How we measured

On December 12, 2026, Javelin and PostgreSQL each ran one warm-up and eight
consecutive passes on a 14-core Apple M4 Pro with 24 GiB of RAM. We timed queries
through result collection and sampled physical footprint every 100 ms
during those same passes. The table reports the median suite time and
median peak footprint for Javelin and PostgreSQL.

[Run order mattered](benchmarks/JOB-bench/results/2026-12-12-paired/README.md#run-order).
When we alternated which engine ran first, the median was **6.830 s** for
Javelin and **103.040 s** for PostgreSQL. All 3,616 timed answers across
both experiments matched their references.

Physical footprint measures memory charged by macOS. It generally excludes
clean file-backed pages, including much of Javelin's mapped data.
PostgreSQL includes the client, server and workers.

The [Datalevin and SQLite results](benchmarks/JOB-bench/results/2026-12-07-job-range-scans/README.md)
come from December 6–7 on the same machine. SQLite includes its JDBC host.
Its time is a lower bound because nine queries hit the 60-second limit.
Nine other answers differed under SQLite's default `LIKE` semantics.

### Where the time went

The first jank build decoded text for movies that other joins would discard.
Pruning candidates before reading strings, skipping empty ranges and checking
UTF-8 byte lengths before comparing strings cut the suite median from
[13.150 s to 5.035 s](benchmarks/JOB-bench/results/2026-12-12-jank/README.md).

A separate [SIMD experiment](benchmarks/JOB-bench/results/2026-12-12-jank-simd/README.md)
compared that build with two new versions. Checking 16 presence bits at
once reduced the median from 5.087 s to 4.657 s. Checking four reference
IDs at a time on dense columns brought it to **4.090 s**. The combined
build took **19.6% less time** than the baseline in the same experiment.

## Performance on STATS-CEB

On December 12, Javelin completed all **146** [STATS-CEB queries](benchmarks/stats-ceb/README.md)
in a median of **0.565 seconds**. Datalevin 1.2.11 took
**10.76× as long** in its fastest measured configuration, with a warm JVM
and plan reuse enabled. Javelin had a lower median on every query in all
three comparisons.

| Engine | Process and plans | Median suite time | Time relative to Javelin |
| --- | --- | ---: | ---: |
| **Javelin** | Fresh native process, fresh plans | **0.565 s** | **1.00×** |
| Datalevin | Fresh JVM, fresh plans | 7.710 s | 13.65× |
| Datalevin | Warm JVM, fresh plans | 6.471 s | 11.45× |
| Datalevin | Warm JVM, plan reuse enabled | 6.081 s | 10.76× |

[Per-query medians](benchmarks/stats-ceb/results/2026-12-12/datalevin/per-query.csv) ·
[Pass times](benchmarks/stats-ceb/results/2026-12-12/datalevin/runs.csv) ·
[Measurement details](benchmarks/stats-ceb/README.md#measurement)

We ran the engines in separate sessions on the same M4 Pro. Each setup
ran one warm-up and eight measured passes. All **4,672 timed counts**
matched the published answers. We timed planning and execution after
startup and data loading. Javelin read memory-mapped typed columns.
Datalevin used its standard indexes with result caching disabled.

The dataset has 1,029,842 rows across eight tables. Query 58 joins six
of them and counts **17,849,233,970 combinations**. By counting matches
on each branch of the join tree, Javelin computed that total in a median
of **5.65 ms**.

### Compiled join counts

On December 13, we reran both suites with the first
[Datalog-to-jank compiler](#compiling-more-datalog-directly-to-jank).
All 2,072 timed answers matched across eight passes. The table compares
the new suite medians with the archived Datalevin JVM runs. This check
measured elapsed time only.

| Workload | Javelin | Datalevin |
| --- | ---: | ---: |
| [STATS-CEB counts](benchmarks/stats-ceb/README.md#compiled-count-branches) | **0.544 s** | 6.081 s |
| [JOB minima](benchmarks/JOB-bench/results/2026-12-13-branches/README.md) | **4.087 s** | 49.081 s |

That compiler specialized one branch of a count query. In a
[paired test of 17 prepared queries](benchmarks/stats-ceb/README.md#seventeen-prepared-queries),
the generated loop took **7.5% less time** than the existing SIMD path
and finished within 1% of a hand-written loop. JOB exercises the
separate minimum executor.

We then tested generated loops on [four filtered minimum queries](benchmarks/stats-ceb/README.md#compiled-filtered-minima)
over the STATS-CEB columns. They took **27.4% to 89.1% less time** than
the previous Javelin build. These queries fall outside both standard
suites. The largest gain came from skipping gaps in post link IDs.

### Reading after writes

The results above time queries on prepared data. In a separate
[transactional STATS-CEB run](benchmarks/stats-ceb/transactions.md),
each pass opened a fresh view and ran all 146 counts. After 255 commits
changing **25% of entities**, Javelin took **0.550 s** and Datalevin
**5.290 s**. Javelin spent **7.36 ms** opening the view, down from
**24.90 s** before it tracked changes by cell. All counts agreed at all
six checkpoints. We measured compaction separately after the final pass.

The [column writer](benchmarks/stats-ceb/transactions.md#column-writer)
replayed the same edits without materializing full entity and AVE maps.
It admitted prepared columns in **0.298 s** and used **308 MiB** at peak.
Opening a view and running the 146 counts at 25% took **0.532 s**.
All counts agreed with the same Datalevin recording.

| Writer | Peak footprint | Median commit | 95th percentile commit |
| --- | ---: | ---: | ---: |
| Javelin column writer | 308 MiB | 54.84 ms | 61.47 ms |
| Javelin ordinary connection | 2,970 MiB | 50.43 ms | 236.57 ms |
| Datalevin | 3,793 MiB | 56.24 ms | 61.49 ms |

Commit latencies cover batches of 1,024 edits. This run used the column
writer with journaling disabled. It returns an acknowledgement. The
ordinary APIs return full transaction reports.
The [paged writer comparison](benchmarks/stats-ceb/column-writes.md)
replays the same edits and measures memory while views open and close.

## Performance on embedded YCSB

### Prepared queries and writes

In [two YCSB C runs](benchmarks/ycsb/m0.md#datalog-c), Javelin averaged
**2.76 million vectors/s** at eight workers and **2.16 million** at 14.
Datalevin averaged 1.69 million and 2.08 million respectively. At 14
workers each engine won one pass on throughput. Datalevin had lower p99
latency in both, at 12–13 µs against Javelin's 132–133 µs.

Javelin can also pass ten projected fields directly to a callback.
This separate result mode reached **4.50 million reads/s** at 14 workers
with a 7 µs p99 in both runs. Each request acquired a fresh view,
executed the prepared query and checked all ten fields.

Reading connection metadata once per snapshot accounted for most of
the [vector improvement](benchmarks/ycsb/m0.md#which-metadata-access-matters).
Datalevin led the [A and B write mixes](benchmarks/ycsb/m0.md#mixed-reads-and-updates)
at all three worker counts on both APIs. [Write traces](benchmarks/ycsb/m0.md#where-synchronous-writes-spend-time)
separate transaction processing, journal flush, native commit and publication.
The [eight-worker write study](benchmarks/ycsb/pages.md) measures how
scalar updates and unindexed fields affect CPU time, memory and page writes.

In the [earlier YCSB C sweep from 1 to 14 workers](benchmarks/ycsb/steady.md#datalog-c-from-1-to-14-workers),
Javelin peaked at **1.47 million Datalog reads/s with eight workers**.
Five workers delivered 96% of that rate with a p99 latency of 9 µs
versus 35 µs at eight. Datalevin peaked at **1.83 million reads/s
with 13 workers**. At 14 workers Javelin handled 1.03 million reads/s
and Datalevin handled 1.67 million. Both engines reused query input
vectors and checked all ten fields on every read.

The [original full YCSB comparison](benchmarks/ycsb/steady.md) ran Javelin
and original Datalevin at **2, 4 and 8 workers** on the same M4 Pro.
Javelin led on two-worker Datalog C with **559,416 reads/s** against
**498,711** for Datalevin. Datalevin led the other 23 comparisons.

Each case used synchronous logging, a five-second warmup and about
15 seconds of timed requests on the same store. The table gives total
requests divided by measured seconds. Write throughput varied across
windows, particularly on KV.

| Mix at 8 workers | Javelin Datalog | Datalevin Datalog | Javelin KV | Datalevin KV |
| --- | ---: | ---: | ---: | ---: |
| A · 50% updates | 12,487 | 95,242 | 3,629 | 90,339 |
| B · 5% updates | 43,091 | 437,235 | 15,040 | 386,487 |
| C · Reads only | 255,866 | 1,549,901 | 36,232 | 5,718,323 |
| E · 95% scans | 3,709 | 48,742 | 2,206 | 148,492 |

The benchmark's field checks affected Datalog C. In the main run Javelin
peaked at **636,494 reads/s** at four workers. A [second run with indexed
field checks](benchmarks/ycsb/steady.md#how-the-driver-affected-point-reads)
kept all ten checks on both engines. At four workers Javelin reached
**1,167,450 reads/s** and Datalevin reached **842,026**. At eight,
Javelin fell to **557,765** while Datalevin reached **1,463,473**.

The [Datalog write comparison](benchmarks/ycsb/application.md) revisits
A and B after changes to transaction processing. It reports results
separately from the eight-workload run above.

See the [chart, latency and CPU results](benchmarks/ycsb/steady.md),
[allocation controls](benchmarks/ycsb/allocator/README.md),
[worker profiles](benchmarks/ycsb/contention/prepared-runtime.md),
[fixed-length comparison](benchmarks/ycsb/projections.md) and
[original six-workload replay](benchmarks/ycsb/README.md).

### Snapshot reads

This separate test uses longer passes on a warm database, calls `d/q`
and samples latency on a subset of reads.
Javelin completed **1,040,457 point reads/s** with five workers sharing
one immutable snapshot. Checking DLMDB for external commits on every
request peaked at **938,142 reads/s** with six workers. Each query
returned ten 100-byte fields from a warm, unchanged 10,000-record database.

![Point reads per second with one to eight workers on three snapshot paths](benchmarks/ycsb/results/2026-12-13/lifecycle/scaling.svg)

| Workload C, reads/s | Javelin, 4 workers | Datalevin, 4 workers | Javelin, 8 workers | Datalevin, 8 workers |
| --- | ---: | ---: | ---: | ---: |
| Pinned snapshot | 1,014,199 | 196,730 | 681,217 | 342,995 |
| Published via `@conn` | 1,001,876 | 198,181 | 684,876 | 341,549 |
| Fresh via `(d/db conn)` | 858,995 | 197,425 | 768,335 | 343,353 |

With [atomic reader slot handoff](benchmarks/ycsb/lifecycle.md), fresh
reads gained **23.3%** at six workers and lost **5.1%** at one against
the previous build. At eight workers, fresh reads gained 13.9%, though
the two paths that skip the check also gained about 10%. Fresh p99
latency fell from 78 to 73 µs. Datalevin's `d/db` dereferences the
connection and had a p99 of 59.4 µs at that width. Peak process footprint
was **291.8 MiB** for Javelin and **1,182.0 MiB** for Datalevin.

All three Javelin paths still ran slower at eight workers than at four. The
[earlier 14-worker experiment](benchmarks/ycsb/scaling.md) also
measured allocation and contention.

## How Javelin works

By default, an ordinary [connection](src/javelin/store.jank) keeps entity
and attribute maps in memory. A writer publishes a new immutable snapshot after commit.
Readers can keep using the old value. Dereferencing `@conn` reads the last
locally published snapshot. Calling `d/db` also checks the DLMDB transaction
ID for commits made outside the connection. A reader can claim one of
eight cached reader slots, renew its transaction, read the ID and release
the revision. If no slot is available, the reader checks the ID under
the lifecycle lock.

The writer updates each connection's view before publishing the immutable
record that pairs the snapshot with its transaction ID. Readers verify
that the ID matches and the record stayed the same while they read their
view. On a mismatch, a reader can rebuild the snapshot while other readers
continue. If another publication wins, it retries.

For an ordinary row store, pass `{:snapshot-storage :disk}` to
`d/create-conn` to try [disk-backed snapshots](doc/snapshot-lifetime.md).
The connection builds a private file of rows from one DLMDB revision.
Each successful request shares the file and keeps its own changes,
including retractions. Two requests in the same physical commit can
therefore return different versions of a row. Indexes, offsets and
pending changes still occupy memory. `d/compact-rows!` folds edits into
new blocks without changing the logical revision. Retained snapshots
can still read the old blocks after eviction or connection close.

KV point and range reads can reuse the same slots. They resolve the
named database after claiming a slot and hold the transaction until the
value has been copied or the cursor closes. [Reader reuse](benchmarks/ycsb/m0.md#kv-reader-reuse)
improved two-worker KV point throughput by 48.7%. At eight workers,
allocator waits dominated and throughput fell 6.1% against the prior build.

Native readers pin the mapping for the lifetime of their transaction.
Closing the environment prevents new reads and delays unmapping until
the last reader exits. For large, read-only queries, Javelin can read typed columns
directly from a DLMDB transaction, as JOB does. STATS-CEB reads the same
column format from memory-mapped files.

### Typed column importer

The [importer](src/javelin/columns.jank) makes two passes over a stream of
entity–attribute–value facts. It measures each attribute first, then writes
fixed-width cells. References and offsets into the shared pool of strings
and integer pairs use 32 bits when they fit and 64 bits otherwise.

For a single-valued attribute, the entity ID determines the cell position.
A bitmap distinguishes missing values from zero. For `:db.cardinality/many`,
the importer packs each entity's values together. It records only entity
IDs that have values, in sorted order, with one more offset than IDs.
For example, these offsets give film 7 two tags and film 42 one.

```text
Entity IDs   [7, 42]
Offsets      [0, 2, 3]
Tags         ["A", "B", "B"]
```

After validating the counts, the importer publishes the directory with an
atomic rename. Applications can memory-map the files or load disjoint groups
of attributes into [DLMDB](src/javelin/columns/transactional.jank). An ordinary
connection walks the populated cells and builds immutable entity and
AVE maps for `@conn` and `d/db`.

For small edits to a large import, `d/fill-columns-lazy!` installs the
columns directly. A [column writer](src/javelin/store.jank) opens only
the rows touched by each batch. It reads the current entity replacement
when one exists, validates the edits and commits the new rows and deltas
together. It returns a revision and a count of changed entities.

```clojure
(d/fill-columns-lazy! directory schema columns-directory fact-count {:wal? true})
(let [writer (d/open-column-writer directory)]
  (try
    (d/transact-columns! writer [[:db/add 42 :posts/Score 10]])
    (d/with-transactional-columns directory #(d/entity % 42))
    (finally (d/close-column-writer! writer))))
```

The column writer accepts explicit adds and retractions for existing
entity IDs. Each operation on a multivalued attribute adds or removes
one member of the set. The example enables journaling at import.
Reopening the writer recovers the store before serving reads.
Use an ordinary connection for new entities, unique keys, derived tuples
or search indexes. Close one writer before opening the other.

### Reading columns after a transaction

`d/with-transactional-columns` borrows the imported columns and reads any
later changes in one DLMDB read transaction. The [writer](src/javelin/store.jank)
stores the current attributes for each changed entity. An empty record
marks a deletion. A reader sees the same revision throughout its callback,
even if another transaction commits. Collect results inside the callback.

For cardinality-one integers and references, the writer also maintains a
[delta](src/javelin/columns/delta.jank) for each changed cell. A second
edit replaces the pending value. Restoring the imported value removes
the delta. The reader groups those records by attribute and entity ID.

If the delta cannot describe the full revision, the
[overlay](src/javelin/columns/overlay.jank) compares the entity records
with the base. Both paths build private pages for changed ranges and
borrow the remaining ranges. For multivalued edits the reader uses entity
records and repacks only the affected pages. Strings and tuples use page-local pools.
A gap between sparse IDs costs no intervening pages. A query can still
exceed the execution mask budget and use the general evaluator.

Call [`d/compact-transactional-columns!`](src/javelin/columns/compact.jank)
on the write connection to fold a typed overlay into the base. One DLMDB
transaction writes the changed pages one at a time, publishes their
descriptors and retires pending records. Readers already in progress
keep their original revision. The [STATS-CEB page experiment](benchmarks/stats-ceb/pages.md)
checks every query before and after compaction and again after reopen.

### Query planner

The [planner](src/javelin/query/planner.jank) makes the same choice for
`d/q`, `d/count-query`, prepared queries and `d/explain`. Given an
ordinary snapshot of an imported store, it can borrow typed columns for
a supported minimum or count when the committed revision matches.
Older snapshots keep their original values. The
[general evaluator](src/javelin/query.jank) uses bound variables and
estimated match counts to pick the next clause when a typed plan
cannot apply. Look for `:typed-fallback-reason` in the explanation.

For a [unique-key projection](src/javelin/query/projection.jank),
`prepare-q` selects a point lookup or an ascending range scan once.
The compiler binds the output order and checks for required fields.
For up to 16 distinct output attributes, a jank macro generates the
field reads and tuple construction. Wider projections use a loop and
repeated fields share one lookup. The plan retains no rows.

For local point queries that return a tuple of one to ten fields,
`{:consume f}` passes those fields directly to `f` in `:find` order.
For example, given a unique `:item/sku` and two single-valued attributes,
this lookup checks stock without allocating an intermediate result vector.

```clojure
(def restock?
  (d/prepare-q db
    '[:find [?on-hand ?minimum] :in $ ?sku
      :where [?item :item/sku ?sku]
             [?item :item/on-hand ?on-hand]
             [?item :item/minimum ?minimum]]
    {:consume (fn [on-hand minimum] (< on-hand minimum))}))

(d/execute-prepared restock? ["A42"])
```

A hit returns the function's value, including `false`. A missing item
or required field returns `nil` without calling the function. A supplied
snapshot with an incompatible schema can fall back to materializing
the tuple before calling `f`. The ordinary API still returns a vector.

A point lookup takes the matching entity ID from the snapshot's
in-memory AVE index. A range scan pins the DLMDB cursor and immutable
snapshot to the same revision, then walks the index outside the
connection lock. It reads the entity ID from the end of each index key
and projects the fields from that snapshot, skipping the EDN payload.
The scan stops after enough complete rows. Later executions can see new
commits without recompiling.

[Binary AVE keys](src/javelin/index.jank) sort strings in Datalog's
UTF-16 order. A page starting at `"𐀀"` (U+10000) can include `"\uE000"`
even though UTF-8 would put them in the opposite order. The same rule
applies to strings in tuples. If a key exceeds DLMDB's limit, ordered
queries on that attribute use the snapshot's complete set of values.

The first ordinary connection to a format 1 store [rebuilds the index](doc/adr/0016-transactional-indexes.md#ordering)
from its rows in one transaction. This can make the first open slower.
The upgrade preserves the logical revision. Older builds cannot open
the resulting format 2 store.

An attribute marked `:db/noindex true` stays on the entity row. Javelin
omits it from both the persistent and in-memory AVE indexes. Bind the
entity before querying that attribute. A scan over all attributes
reads the snapshot's rows so it can still return unindexed values.

On a [compacted STATS-CEB store](benchmarks/stats-ceb/results/2026-12-13/planner/README.md),
both automatic and explicit column reads selected the weighted tree
for all 146 queries. In 72 timed pairs across 24 queries, every count
agreed and the median ratio of automatic to explicit time was 1.003×.
This comparison excludes opening the connection.

The [typed planner](src/javelin/query/semijoin.jank) recognizes queries
where the references form a tree. The result determines how it
evaluates that tree.

Given a typed snapshot `db`, this query finds the alphabetically first title
among films with both an actor credit and a director credit.

```clojure
(require '[javelin.core :as d])

(d/q '[:find (min ?title)
       :where [?film :movie/title ?title]
              [?a :credit/movie ?film] [?a :credit/role "actor"]
              [?d :credit/movie ?film] [?d :credit/role "director"]]
     db)
```

A film with 20 actors and two directors has 40 matching pairs. The query
only needs to know whether each kind of credit exists. The
[semijoin reducer](src/javelin/query/reduce_tree.jank) keeps a candidate mask
for each entity variable. It removes films missing either credit and finds
the minimum title among the survivors without building the pairs.

When a query asks for values from several branches, a second pass carries
restrictions back down just those branches. Each minimum can come from a
different row.

On large branches the reducer applies cheap numeric comparisons early and
delays [text filters](src/javelin/query/text_scan.jank) until joins have
narrowed the candidates.

Change the projection to `:find ?film ?a ?d` and call `d/count-query`.
The [count executor](src/javelin/query/count_tree.jank) multiplies the
number of actor credits by the number of director credits for each film
and sums across films. The example contributes 20 × 2 = 40 without
allocating 40 pairs.

This works when `:find` lists every entity variable or the query has only
a `:where` clause. Projecting only `?film` requires distinct results.
That query and other unsupported shapes use the general evaluator, where
large joins can require substantially more memory.

### Incoming references

Which entities point to entity 42, and through which attributes?
The [VAE index](src/javelin/index.jank) groups reference facts by value
(the target ID), attribute and entity (the source ID).

```clojure
(d/datoms db :vae 42)            ; every reference to 42
(d/datoms db :vae 42 :post/author) ; posts whose author is 42
```

Only attributes declared `:db.type/ref` contribute edges. A Datalog
pattern like `[?e ?a 42]` can also match a score of 42. The
[planner](src/javelin/query.jank) combines VAE with AVE lookups for
possible scalar matches. If one of those fields lacks an index, or the
VAE revision differs from the snapshot, the planner scans the rows.
`d/explain` reports the choice for the first clause.

Each transaction report keeps its own immutable index. Reopening a
store rebuilds VAE from the recovered AVE entries and shares their
source-ID sets. [Snapshot tests](test/jank/reverse_index.jank) compare
the indexed answers with a direct read of the rows.

### Compiling more Datalog directly to jank

The first [compiler](src/javelin/query/count_kernel.jank) handles one
branch of a join count. Consider a question from STATS-CEB. How many
pairs of a zero-score comment and a badge belong to the same user,
counting only badges awarded by a given date?

```clojure
(def pairs
  '[:find ?comment ?badge
    :in $ ?cutoff
    :where [?comment :comments/Id _] [?comment :comments/UserId ?user]
           [?comment :comments/Score 0]
           [?badge :badges/Id _] [?badge :badges/UserId ?user]
           [?badge :badges/Date ?date] [(<= ?date ?cutoff)]])

(def prepared (d/prepare-q db pairs {:result :count}))
(d/execute-prepared prepared [1410445986])  ;; 10220614
```

The [planner](src/javelin/query/branch.jank) recognizes a leaf with three
required columns, one reference to its parent and one signed integer
upper bound. The generated loop intersects the three presence bitmaps,
checks the cutoff and adds one to the matching user's count. It avoids
allocating a mask and a weight array for every badge. The rest of the
tree still combines counts in the usual way.

```text
Datalog query → weighted join tree → jank form → native function
                                                       ↑
                                      cutoff + columns at revision N
```

The cache key describes the operation, column types and reference width.
The function receives fresh column pointers and the cutoff on each call.
One shape covers 48 branches in 45 STATS-CEB queries across six tables.
[Prepared counts and explain plans](examples/jank/README.md#prepared-counts)
show how to inspect the emitted form and reuse it across snapshots.

The [minimum compiler](src/javelin/query/minimum.jank) handles a second
case. On a [STATS-CEB snapshot](benchmarks/stats-ceb/README.md#compiled-filtered-minima),
what is the lowest view count among posts with a score of at least five?

```clojure
(def fewest-views
  '[:find (min ?views) :in $ ?cutoff
    :where [?post :posts/Score ?score] [?post :posts/ViewCount ?views]
           [(>= ?score ?cutoff)]])

(d/q fewest-views db 5)  ;; ([17])
(get-in (d/explain {} fewest-views db 5)
        [:selected-plan-alternative :kernel :shape])  ;; :sparse-pair
```

The planner chooses among four loops generated when the namespace
compiles. The filter and minimum can use the same signed integer column
or two columns on one entity. Dense loops visit every row. Sparse loops
read packed presence bits and skip missing values. Each loop tests the
bounds and updates the minimum in one pass. The plan shows the generated
jank form, and each call supplies its own columns and bounds. For
[paged columns](test/jank/paged_minimum.jank) the compiler runs a loop
on each overlapping pair of intervals. A gap between widely separated
entity IDs costs no mask space. The same loops handle a single signed
integer minimum without a filter.

Following [Gravity's approach](https://pgrust.com/blog/programming-at-light-speed/),
the [branch experiment](benchmarks/stats-ceb/README.md#compiled-count-branches)
measures compilation separately from execution. The
[compiler roadmap](ROADMAP.md#m4-compile-more-datalog-to-jank) describes
how selectivity and reuse could guide the next operator choices.

### Filtered sums and existence checks

Two [TPC-H queries](benchmarks/analytics/README.md) illustrate when it is
safe to combine filtering and aggregation. In Q6, two line items can
produce the same revenue. Keeping the line ID in `:with` ensures both
contribute to the sum. The [compiled sum](src/javelin/query/filtered_sum.jank)
checks presence and numeric bounds, then multiplies price by discount
and accumulates the result directly from the surviving rows.

In Q4, several late line items on the same order contribute **one** order
to its priority group. The [existence check](src/javelin/query/group_exists.jank)
compares commit and receipt dates on each line. It marks each matching
order in a mask shared across batches. When the order IDs are too far
apart for that mask, the reducer deduplicates order IDs across spill runs.

### Composing joins and aggregates

A query can filter readings, follow references from sensor to site,
scale each reading and rank regions by their totals. The
[planner](src/javelin/query/pipeline.jank) connects a typed row source
to the arithmetic and grouping steps. Several aggregates share one
traversal. For a small ordered window on integer keys, counts or sums,
the reducer ranks groups in the aggregate table and builds result rows
only for the requested page.

Which rows should count twice? For scalar references, the reading ID
determines the joined values. Traversing a multivalued reference adds
the destination to that key. If the query drops part of the key, the
reducer deduplicates the projected bindings before aggregating them.

When the key survives, the [batch planner](src/javelin/query/fusion.jank)
can fuse integer arithmetic with grouped sums, averages and counts.
The scan fills a reusable buffer of up to 4,096 rows. The reducer
updates group totals directly from that buffer. If a value overflows
or the group table fills, Javelin discards the partial totals and
restarts the query on the same snapshot with the spillable reducer.
See the [worked tests](test/jank/pipeline.jank), the
[operator fusion results](benchmarks/analytics/fusion.md) and the
[longer comparison with Datalevin](benchmarks/analytics/heap.md).

### Grouped counts across blocks

How many actor–director pairs are there in each genre? With a separate
reference for each kind of credit, the film example becomes

```clojure
(def by-genre
  '[:find ?genre (count ?a) :with ?d
    :where [?film :movie/genre ?genre]
           [?a :actor/film ?film]
           [?d :director/film ?film]
    :order-by [?genre]])

(d/q by-genre db)
(get-in (d/explain {} by-genre db) [:selected-plan-alternative :method])
;; :grouped-count
```

With `:with ?d`, a film with 20 actors and two directors contributes
**40 pairs**. Drop `:with ?d` and it contributes **20 actors**. A director
must still exist. Replace the aggregate with `(count-distinct ?film)`
and the film contributes **one**. Calling `d/count-query` on this query
counts the returned genres.

The [planner](src/javelin/query/group_plan.jank) checks which branches
affect the count. For a few matching films, Javelin can read the number
of incoming credits directly from a reverse index. If a query also filters
credits, it must visit those credits. A film with many credits can make a
scan cheaper on the actor branch while the director branch still uses
the index.

The [choice](src/javelin/query/group_access.jank) is per branch and per
execution. A prepared query can take different paths as inputs or the
snapshot change. `d/explain` shows `:root-access` and `:leaf-access` under
`:selected-plan-alternative`. An `:adaptive` branch waits for a column
filter or ranked search to supply film IDs. See the
[probe and scan measurements](benchmarks/stats-ceb/README.md#probes-and-scans-for-grouped-counts).

Generated jank loops scan eligible reference columns in batches of up to
4,096 rows. The [reducer](src/javelin/query/block_counts.jank) sums each
branch's contributions per film across blocks before multiplying them.
It merges genres by string value even when blocks use different string pools.

This path handles a single entity count with group keys on one root of a
typed join tree. Prepared queries reuse input slots and compiled loops.
Other shapes use the general evaluator. The [STATS-CEB check](benchmarks/stats-ceb/README.md#grouped-counts)
regroups all 146 joins and checks each total against its SQL answer.

### Counting multivalued attributes

```clojure
[:find ?genre (count ?tag)
 :where [?f :film/genre ?genre]
        [?f :film/tag ?tag]]
```

Suppose two dramas have tags `#{"A" "B"}` and `#{"B"}`. The query returns
`["Drama" 2]` because both films produce the same genre and tag for
`"B"`. Adding `:with ?f` before `:where` keeps the film ID in each
binding, so the count becomes 3. With `count-distinct` it stays 2.

The [packed count path](src/javelin/query/many_count.jank) handles one
entity variable or a join through one incoming multivalued reference.
For `[:find ?f (count ?tag) :where [?f :film/tag ?tag]]`, it subtracts
adjacent offsets without decoding tags. Look for `:strategy :packed-many`
and `:offset-count? true` under `:selected-plan-alternative` in `d/explain`.
Unsupported shapes and counts that exceed the execution limits use the
general evaluator.

### Cyclic joins and top-k results

Which ten people start the most friendship triangles? If each friendship
is stored in both directions, ordering the three IDs counts each triangle
once. Keeping `?c` in `:with` preserves separate triangles that share
their first two people.

```clojure
[:find ?a (count ?b) :with ?c
 :where [?a :person/knows ?b]
        [?b :person/knows ?c]
        [?c :person/knows ?a]
        [(< ?a ?b)] [(< ?b ?c)]
 :order-by [1 :desc 0 :asc] :limit 10]
```

The [cyclic join](src/javelin/query/cyclic.jank) intersects the outgoing
neighbors of `?b` with the incoming neighbors of `?a`. Without a reverse
index it can check the closing edge directly. The planner recognizes
simple cycles of three to eight typed reference edges.

For this count, the [triangle operator](src/javelin/query/triangle.jank)
marks the IDs that point to `?a` and scans the packed neighbors of each
`?b`. It sends one count per qualifying `?a` to the reducer. Keeping
the three variables in the count's basis makes that shortcut safe.

The [group reducer](src/javelin/query/spill.jank) buffers keys and counts.
When the buffer fills, it writes a sorted run to a temporary directory and
merges equal keys across runs. The [top-k operator](src/javelin/query/top_k.jank)
keeps the best `offset + limit` rows in a heap, so this query sorts just
ten final rows. See the [analytics checks](benchmarks/analytics/README.md)
for the query, reference answers and spill measurements.

### Search

[Datalog search](src/javelin/search.jank) reads the same revision as the
rest of the query. Each transaction publishes [immutable search indexes](src/javelin/search/snapshot.jank)
with its rows. Older snapshots keep their own postings and vectors.
Opening a store rebuilds the indexes from recovered facts. If an index is
missing or belongs to another revision, the query scans the requested
snapshot. `d/explain` reports the strategy and any fallback reason.

For a string attribute with `:db/fulltext true` and
`:db.fulltext/autoDomain true`, [full-text search](src/javelin/search/fulltext.jank)
groups each term's postings into blocks of 1,024 entity IDs. Editing a
document changes only the affected blocks and corpus statistics. The
[standalone index](src/javelin/search/lexical.jank) persists its own
postings in a named key-value database. Both paths rank documents by
the number of matching terms, then by TF-IDF within each group.

For a single-valued `:db.type/vec` attribute, [vector search](src/javelin/search/vector_index.jank)
defaults to exact squared Euclidean distance with float32 components.
Set `:approximate? true` on `vec-neighbors` to search a hierarchical
navigable small world (HNSW) graph. The optional `:ef-search` controls
the search width and defaults to at least 64 or the requested result
count, whichever is larger. Javelin checks recent vectors exactly and
excludes deleted and replaced graph entries. Approximate search can
miss a neighbor in the graph. `idoc-match` still checks documents by scan.

### Hybrid queries

Bind the same entity in two search clauses to intersect their results.
This query takes the 50 best text matches and the 50 nearest vectors,
keeps the books present in both sets, then returns up to five recent
books in order of distance.

```clojure
(d/q '[:find ?book ?title ?dist
       :in $ ?words ?vector
       :where
       [(fulltext $ :body ?words {:top 50}) [[?book _ _]]]
       [(vec-neighbors $ :embedding ?vector {:top 50 :display :refs+dists})
        [[?book _ _ ?dist]]]
       [?book :year ?year]
       [(>= ?year 2020)]
       [?book :title ?title]
       :order-by [?dist ?book]
       :limit 5]
     db "graph databases" embedding)
```

The [hybrid planner](src/javelin/query/hybrid.jank) runs each independent
search once. On a current transactional column store, it can use the
matching IDs from either search or their intersection to read individual
cells and follow references. A replacement row shadows the entire original
row, including retracted fields. If the column revision has moved on,
the evaluator reads the requested snapshot. `d/explain` lists the chosen
searches and column probes under `:selected-plan-alternative`.

### Write-ahead journal

With `{:wal? true}`, the [journal](src/javelin/wal.jank) records each
physical commit in a checksummed frame. For imports and compaction, the
[encoder](src/javelin/wal_frame.jank) first streams binary values in chunks
of at most 1 MiB. The commit frame lists their checksums in order. The
journal calls `fsync` before DLMDB commits the data, applied sequence
number and commit checksum together.

Local `d/transact-ack!` shares validation, persistence and snapshot
publication with `d/transact!`. It skips building the transaction report
and returns `:transacted`. Both APIs use the same durability settings.

When a writer is idle, it commits immediately. When several callers
are waiting, the [next writer](src/javelin/writer.jank) can commit up
to eight compatible requests together. Each successful Datalog request
advances the revision. Each `d/transact!` report preserves that request's
before and after snapshots. Readers see the final immutable snapshot
after commit. KV updates to the same key run in
queue order. A validation error rejects one request. A storage failure
fails the entire batch. The [batching experiment](benchmarks/ycsb/batching.md)
describes the eligible operations and recovery tests.

The [KV codec](src/javelin/kv_codec.jank) stores common typed scalars and
vectors of strings as tagged binary values. A vector stores its count
and the byte length of each field. The decoder checks those lengths
and builds the result in one pass. Other data uses EDN. Journal frames
carry the encoded bytes unchanged.

On reopen, recovery checks the store identity, sequence and checksum chain.
It replays complete commits beyond the applied marker and trims an
incomplete tail. Both writers can import and compact journaled columns.
Keep the connection or column writer open when borrowing those columns.

### Checkpoints and recovery

`d/checkpoint!` accepts a local journaled Datalog connection, column writer
or KV store. It captures a physical commit boundary while writes continue.
`d/export-journal!` seals
the later commits through a specific sequence number. Keep both artifacts
to [restore a fresh directory](examples/jank/README.md#checkpoints-and-recovery).
Rotation retains the old journal. Once other consumers have released it,
`d/retire-journal!` verifies a restore and checks the live history before
removing that one archive.
The [recovery tests and measurements](benchmarks/recovery/README.md)
cover concurrent writes, process exits and damaged inputs. Earlier
development journals lack the new store identity and checksum chain.
This build cannot reopen those journals.

### Local read replicas

A [read-only replica](examples/jank/README.md#local-read-replicas) starts
from a verified Datalog checkpoint. The primary can keep writing during
bootstrap. Call `d/sync-replica!` to pull a batch of whole journal commits
from a local primary, or `d/apply-replica-segment!` to replay a sealed
export. The replica verifies the store identity and checksum chain and
syncs new records to its own journal before replay.

For ordinary row edits, the replica reads the final values of the
touched rows and applies their net changes to the existing immutable
indexes. Imports, compaction and schema changes rebuild the snapshot.
`d/trim-replica!` can reclaim the local journal through the last
published commit while older readers keep their snapshots.

Readers keep the previous immutable snapshot until all the rows, columns
and search indexes for the new revision are ready. Use `d/db` for the
latest published view or `(d/replica-db reader minimum-revision)` to get
an explicit lag error when the replica is behind. The caller schedules
each sync. Reopening recovers durable commits after an interruption.

In a [512-write burst](benchmarks/replication/README.md), incremental
refresh and a shorter lock around each native commit cut p99 replica
lag from **2.31 s to 177 ms**. Primary write p99 fell from **7.72 ms
to 0.79 ms**. The primary alone measured 0.48 ms.

### Loopback service

The [server](src/javelin/server.jank) listens on `127.0.0.1`. A
[`javelin://` client](src/javelin/remote_client.jank) authenticates against a
file that grants read and write access per user and store. Each session
holds its snapshots and prepared queries on the server. Closing the session
invalidates those handles.

The [wire protocol](src/javelin/remote_wire.jank) carries EDN in frames of
up to 16 MiB. Credentials travel in clear text, so use the service only on
a trusted local machine.

## What's missing from the Datalevin port

### Benchmarks

[JOB](benchmarks/JOB-bench/README.md) and
[STATS-CEB](benchmarks/stats-ceb/README.md) exercise read-only joins
over imported columns. We also run STATS-CEB after
[scattered writes](benchmarks/stats-ceb/transactions.md).
[YCSB](benchmarks/ycsb/README.md) covers the six embedded KV and Datalog
workloads. [Time-based runs](benchmarks/ycsb/steady.md) cover A, B, C
and E. Remote clients and timed runs of D and F remain open.
The [analytics checks](benchmarks/analytics/README.md) cover TPC-H Q4
and Q6 and LDBC SNB IS1 and IS3. The [composition experiment](benchmarks/analytics/composition.md)
adds TPC-H Q1 and Q3 and multihop queries on SNB data. The remaining work from
[Datalevin at `fc56446e`](https://github.com/datalevin/datalevin/tree/fc56446e29e0384e4ce5e373c29b6c524c263255/benchmarks)
includes the following suites.

- **Joins and analytics** — the remaining TPC-H queries and the TPC-DS-derived DSB workload.
- **Graph queries and rules** — the remaining LDBC SNB interactive reads, OpenRuleBench,
  Math Genealogy and DataScript.
- **Writes and concurrency** — Write and the TPC-C-derived transaction benchmark.
- **Search and access paths** — iDOC, Wikipedia full-text search and the
  access-path benchmark for adaptive limits and top-k queries.

### Indexes

Javelin exposes `:eav`, `:ave` and [`:vae`](#incoming-references) datom
orders. Datalevin also
maintains four kinds of [secondary index](https://github.com/datalevin/datalevin/blob/fc56446e29e0384e4ce5e373c29b6c524c263255/src/datalevin/secondary_index.clj)
as transactions add and retract facts.

| Index | Javelin today | Still missing |
| --- | --- | --- |
| Full-text | Transactions maintain immutable postings and ranking statistics. The standalone search engine persists its own postings. | Persisted Datalog postings and term positions for phrase search. |
| Documents (iDOC) | `idoc-match` checks each document for the attribute. | A persistent index of nested paths and values to narrow the candidate set. |
| Vectors | Exact nearest neighbors by default, optional HNSW with an exact scan of recent changes. | Persisted graphs and indexed multi-valued attributes. |
| Embeddings | Applications compute and supply their own vectors. | `:db/embedding` to generate and index vectors from strings and return the source datoms. |

Javelin also lacks Datalevin's durable queue for asynchronous index
updates, [custom sort keys](https://github.com/datalevin/datalevin/blob/fc56446e29e0384e4ce5e373c29b6c524c263255/doc/custom-data.md)
for user-defined types and
`index-attr`, which backfills AVE when an attribute was originally declared
with `:db/noindex true`.

### Large queries and deployment

Typed grouped counts can spill to disk. General evaluation, unbounded
sorting and returning large relations can still consume memory proportional
to their inputs or outputs. [Replication](#local-read-replicas) is local
and caller-driven. Network replication, promotion and automatic failover
remain open. The [server](#loopback-service) serves local clients only.

## What's next

The goal is to compile Datalog directly to jank across rows, columns and
indexes. **Every access path for a database value must see the same
immutable revision.** A lookup that starts on an index and finishes on
typed columns must return the same answer even if a writer commits
between those steps.

The [contention measurements](benchmarks/ycsb/m0.md) identify allocation
and durable writes as areas for further work. The [snapshot experiment](benchmarks/ycsb/revisions.md)
compares retaining a report over a shared generation with persisting each
logical revision of its rows and index entries.

| Milestone | What to prove |
| --- | --- |
| [M0 · Contention](ROADMAP.md#m0-measure-contention) | Separate connection and snapshot metadata costs, test KV reader reuse and time durable writes. |
| [M1 · Storage](ROADMAP.md#m1-make-snapshots-disk-backed) | Preserve each transaction report within a batch and compact sparse edits without copying entire columns. |
| [M2 · Recovery](ROADMAP.md#m2-make-checkpoints-recoverable) | Compare DLMDB copies and external blocks by restoring a fresh store after an interrupted commit or compaction. |
| [M3 · Indexes](ROADMAP.md#m3-maintain-transactional-indexes) | Extend hybrid queries to document paths and reverse references. Measure search recall, write cost and retained memory. |
| [M4 · Compilation](ROADMAP.md#m4-compile-more-datalog-to-jank) | Extend compiled aggregation to more analytical queries and measure [cyclic joins and top-k results](#cyclic-joins-and-top-k-results) on larger graphs. |
| [M5 · Replication](ROADMAP.md#m5-replicate-and-serve-snapshots) | Keep up with sustained writes, bound journal scans and limit the old data retained by readers. |

See the [roadmap](ROADMAP.md) for validation plans and the
[architecture decision records](doc/adr/README.md) for accepted decisions
and proposed changes.

## Run locally

On Apple silicon with the macOS command line tools, run these commands from
the repository root.

```sh
brew install jank-lang/jank/jank
script/build-jank-dlmdb
script/jank repl
```

The [jank guide](examples/jank/README.md) covers the first transaction,
column imports, server configuration and current limits. Run
[`script/test-jank`](script/test-jank) for the regression suite.

## Credits

- Huahai Yang and the [Datalevin](https://github.com/datalevin/datalevin)
  contributors built the original database and translated JOB to Datalog.
  Javelin uses their [DLMDB](https://github.com/datalevin/dlmdb) storage engine.
- The [jank](https://jank-lang.org/) team provides Javelin's native compiler
  and runtime. The [earlier rewrite](https://github.com/harismh/javelin/tree/b4480dfcdab43a7018a2003b0de02c887519c3bd)
  paired [Jolt](https://github.com/jolt-lang/jolt) with a C++ column engine.
- Viktor Leis and coauthors introduced the
  [Join Order Benchmark](https://github.com/gregrahn/join-order-benchmark)
  in [How Good Are Query Optimizers, Really?](https://www.vldb.org/pvldb/vol9/p204-leis.pdf).
- The [STATS-CEB authors](https://github.com/Nathaniel-Han/End-to-End-CardEst-Benchmark/tree/670cb8d4bf4cbfa32f94fdf17f33973d3fd67d1b)
  published the simplified dataset, SQL queries and reference counts.
  Javelin adapts [Datalevin's translation to Datalog](https://github.com/datalevin/datalevin/blob/fc56446e29e0384e4ce5e373c29b6c524c263255/benchmarks/stats-ceb/scripts/prepare.py).
- Brian Cooper and the [YCSB contributors](https://github.com/brianfrankcooper/YCSB)
  defined the record workloads. Javelin replays traces generated with
  [Datalevin’s YCSB port](https://github.com/datalevin/datalevin/tree/fc56446e29e0384e4ce5e373c29b6c524c263255/benchmarks/ycsb-bench).

[Eclipse Public License 2.0](LICENSE)
