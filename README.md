<h1 align="center">
  <a href="assets/javelin-logo.png">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="assets/javelin-banner-d.jpeg">
      <source media="(prefers-color-scheme: light)" srcset="assets/javelin-banner-l.jpeg">
      <img src="assets/javelin-banner-l.jpeg" alt="Javelin" width="100%">
    </picture>
  </a>
</h1>

**Javelin is an embedded Datalog database and query compiler written in
[jank](https://jank-lang.org/). It’s designed for fast transactions and
analytics over the same facts.**

Its hybrid storage model pairs indexed rows for lookups and updates with
typed columns for large scans and joins. Both share one Datalog API.

You write through a connection and query an **immutable snapshot**.
Every step of a query sees the same revision, even if another transaction
commits while the query runs.

Javelin grew out of [Datalevin](https://github.com/datalevin/datalevin).
It uses [DLMDB](https://github.com/datalevin/dlmdb) for storage and
compiles supported Datalog operations to native code through jank.

[Run locally](#run-locally) · [Query API](#one-query-two-snapshots) ·
[Architecture](#how-javelin-works) · [Benchmarks](#performance) ·
[Examples](examples/jank/README.md) · [Roadmap](ROADMAP.md) · [Decisions](doc/adr/README.md)

## Performance

In the [archived comparison](benchmarks/JOB-bench/results/2026-12-12-paired/README.md)
on the [Join Order Benchmark (JOB)](benchmarks/JOB-bench), Javelin ran
**113 queries over 277,878,454 IMDb facts in a median of 3.977 seconds**
across eight consecutive passes after warm-up. The queries read typed
columns built during import. Timing covered planning through result
collection and excluded import and opening the store.

<details>
<summary>JOB results, memory footprint and run order</summary>

| Engine | Time for 113 queries | Peak physical footprint |
| --- | ---: | ---: |
| **Javelin** | **3.977 s** | **201.0 MiB** |
| Datalevin | 49.081 s | 2,446.0 MiB |
| PostgreSQL 18.6 | 109.386 s | 1,019.0 MiB |
| SQLite 3.51.1 | ≥ 846.094 s | 115.7 MiB |

![JOB query times by family for Javelin, Datalevin, PostgreSQL and SQLite](benchmarks/JOB-bench/results/2026-12-12-paired/job-family-latency.svg)

Javelin took **96.4% less time** than PostgreSQL with an **80.3% smaller
peak physical footprint**. [Alternating the run order](benchmarks/JOB-bench/results/2026-12-12-paired/README.md#run-order)
changed the medians to 6.830 s for Javelin and 103.040 s for PostgreSQL.

The sampler measured physical footprint every 100 ms. This generally excludes
clean file-backed pages and includes the client, server and workers for
PostgreSQL. [Datalevin and SQLite](benchmarks/JOB-bench/results/2026-12-07-job-range-scans/README.md)
ran earlier on the same machine. Nine SQLite queries timed out and nine other
answers differed under SQLite's default `LIKE` semantics.

</details>

Javelin led on the analytical queries and eight-worker point reads below.
Datalevin handled more requests per second on the mixed read/write workload.

| Workload | Javelin | Datalevin |
| --- | ---: | ---: |
| [STATS-CEB](benchmarks/stats-ceb/README.md#compiled-count-branches) · 146 join counts, median pass | 0.544 s | 6.081 s |
| [Analytics](benchmarks/analytics/heap.md) · 80 passes of five queries, total query time | 3.66 s | 16.04 s |
| [YCSB C](benchmarks/ycsb/m0.md#datalog-c) · prepared reads, eight workers | 2.76M reads/s | 1.69M reads/s |
| [YCSB A](benchmarks/ycsb/pages.md) · 50% updates, eight workers | 15,336–17,263 ops/s | 94,684–100,226 ops/s |

These are separate experiments on a 14-core Apple M4 Pro with 24 GiB of RAM.
The analytics workload combines TPC-H Q1 and Q3 with three graph traversals
on LDBC SNB data. YCSB C shows the mean of two runs returning ten fields per read.
YCSB A shows the range of two runs with [different sync policies](benchmarks/ycsb/sync.md#what-each-engine-syncs).

The [M34–M37 benchmark report](benchmarks/analytics/M34-M37.md)
compares four Javelin revisions with Datalevin on the same 19 queries.
It separates document and text queries from vector search and shows
how the cost of a join changes after a transaction.

In the [M38 bulk ingestion study](benchmarks/analytics/M38.md), loading
55,016 facts for 5,000 films and building the search indexes took
**2.96 seconds**, down from **12.82 seconds** in M37. Datalevin loaded
the same data in **0.84 seconds**. Peak physical footprint during loading
was 203 MiB for Javelin and 799 MiB for Datalevin. Each figure is the
median of two fresh runs.

In the [M39 capacity test](benchmarks/JOB-bench/results/M39/README.md),
Javelin loaded **2,167,649,107 synthetic facts** from prebuilt columns
in **58.25 seconds** across two stages. After reopening the 20.75 GiB
store, it joined 550 million records to a table of 1,024 entities and
counted 129,411,915 matches in **5.65 seconds**.

The [M40 traversal study](benchmarks/JOB-bench/results/M40/README.md)
ran all 113 IMDb queries on M39 and M40. On the same segmented
file, the median suite time fell from **4.123 s to 3.862 s**
across four measured passes per build. On the original file the median
rose 0.6%. When the runs switched between files, the median fell
5.9% on segmented columns and rose 9.4% on the original layout.

The [M41 study](benchmarks/JOB-bench/results/M41/README.md) loaded
**10.78 billion synthetic facts** from prebuilt columns into an
85.10 GiB store. With 152 million entities on each side of a join and
shuffled references, a broad count fell from **7.94 s on M40** to
**546 ms on M41** (median of two runs per build). Two full scans took
1–3% longer in single runs.

In the [M42 study](benchmarks/JOB-bench/results/M42/README.md), a
64-column join on the same data counted **144,875,020 matches**.
With larger blocks and read-ahead for dense scans, single-threaded
execution fell from **281.0 s to 62.1 s** in one run per build.
Each build read about 73.1 GiB from disk on a machine with 24 GiB
of RAM. Timing varied across runs. The same query had taken 418 s
in the original M41 study.

DuckDB counted the same matches in **51.9 s** on one thread with its
default compression and **193.2 s** with compression disabled. With
14 threads those times fell to **23.0 s** and **44.8 s**. The values
in each payload column repeat every 1,024 rows. Bit packing helped
DuckDB store the two tables in 21.67 GiB, compared with 89.12 GiB
uncompressed.

## Run locally

From the repository root on Apple silicon with the macOS command line tools
installed, build DLMDB and start a jank REPL.

```sh
brew install jank-lang/jank/jank
script/build-jank-dlmdb
script/jank repl
```

The [build guide](examples/jank/README.md#build-and-run) covers the tested
jank 0.1-alpha toolchain and custom library paths. Javelin is in development.
The on-disk format can change between builds.

## One query, two snapshots

Who acts in *Night Train*? Work through the examples in order in the jank
REPL. You'll find the cast by title, add a credit and use the same query
to compare the cast before and after the edit.

### Load two films and their credits

Each film and each credit gets its own entity ID. The schema tells
[`javelin.core`](src/javelin/core.jank) which attributes hold strings
and which hold references to other entities. Both `:actor/film` and
`:director/film` point from a credit to a film.

```clojure
(require '[javelin.core :as d])

(def schema
  {:film/title    {:db/valueType :db.type/string}
   :credit/name   {:db/valueType :db.type/string}
   :actor/film    {:db/valueType :db.type/ref}
   :director/film {:db/valueType :db.type/ref}})

(def conn (d/create-conn nil schema))

(d/transact! conn
  [{:db/id 1  :film/title "Night Train"}
   {:db/id 2  :actor/film 1    :credit/name "Jo"}
   {:db/id 3  :director/film 1 :credit/name "Sam"}
   {:db/id 10 :film/title "Daybreak"}
   {:db/id 11 :actor/film 10   :credit/name "Rae"}])

(def before (d/db conn))
```

`nil` creates an in-memory database. Use a directory for a persistent
store. `d/transact!` writes all five entities in one transaction, and
`d/db` gives us a snapshot of the committed data.

Jo's credit contains two facts. `[2 :credit/name "Jo"]` gives credit 2
a name. `[2 :actor/film 1]` links it to *Night Train*, the film with ID 1.

### Start with one pattern

To list everyone with a credit, match the `:credit/name` facts. A Datalog
pattern has the same `[entity attribute value]` shape as a fact. A name
beginning with `?` is a variable that Javelin fills in for each match.

```clojure
(d/q '[:find ?credit ?name
       :where [?credit :credit/name ?name]
       :order-by [?credit]]
     before)
;; ([2 "Jo"] [3 "Sam"] [11 "Rae"])
```

The leading `'` lets us pass the query to `d/q` as data. `:where` specifies
the pattern, `:find` chooses the values to return in each row, and
`:order-by` sorts the rows by credit ID. The result includes Sam, who
directs *Night Train*, and Rae, who acts in a different film.

### Join credits to a film by title

Save the query as `cast-of` so we can reuse it for different films.
The `:in` clause declares the inputs in order. In
`(d/q cast-of before "Night Train")`, `$` receives the snapshot `before`
and `?title` receives `"Night Train"`.

```clojure
(def cast-of
  '[:find ?name
    :in $ ?title
    :where [?film :film/title ?title]
           [?actor :actor/film ?film]
           [?actor :credit/name ?name]
    :order-by [?name]])

(d/q cast-of before "Night Train")  ;; (["Jo"])
(d/q cast-of before "Daybreak")     ;; (["Rae"])
```

Two patterns that share a variable must agree on its value. For
*Night Train*, `?film` connects the first two patterns and `?actor`
connects the last two.

| Pattern | Matching fact | What we learn |
| --- | --- | --- |
| `[?film :film/title ?title]` | `[1 :film/title "Night Train"]` | The film ID is 1. |
| `[?actor :actor/film ?film]` | `[2 :actor/film 1]` | Credit 2 is an acting credit for film 1. |
| `[?actor :credit/name ?name]` | `[2 :credit/name "Jo"]` | The name on credit 2 is Jo. |

Sam's credit points to film 1 through `:director/film`. Rae's acting
credit points to film 10. Only Jo matches all three patterns.

### Add a credit and compare snapshots

Add Kai to *Night Train*. The transaction report includes `:db-before`
and `:db-after`, the database values on either side of the write.

```clojure
(def edit
  (d/transact! conn [{:db/id 4 :actor/film 1 :credit/name "Kai"}]))

(def after (:db-after edit))
(d/close conn)

(d/q cast-of before "Night Train")  ;; (["Jo"])
(d/q cast-of after  "Night Train")  ;; (["Jo"] ["Kai"])
```

Only the snapshot changed. `before` still holds the cast we read earlier.
In `after`, credits 2 and 4 both point to film 1, so the query returns
two names. Both snapshots remain readable after closing the connection.

### Reuse a query or try a change

Prepare a query once, then pass a snapshot and a vector of inputs to each
execution. Use a scalar count when only the number of results is needed.
`d/explain` shows the plan.

```clojure
(def lookup-cast (d/prepare-q after cast-of))
(d/execute-prepared lookup-cast before ["Night Train"])  ;; (["Jo"])
(d/execute-prepared lookup-cast after  ["Night Train"])  ;; (["Jo"] ["Kai"])

(d/q '[:find (count ?actor) .
       :in $ ?title
       :where [?film :film/title ?title] [?actor :actor/film ?film]]
     after "Night Train")  ;; 2
(get-in (d/explain {} cast-of after "Night Train")
        [:selected-plan-alternative :method])  ;; :indexed-probe
```

The planner starts with the title index. Once it knows the film ID,
it can look up the matching credits and read their names.

Use `(d/explain {} …)` to inspect a plan without executing the query.
To see which route a local query actually took, pass `:run? true`.
This runs the query once and includes its result in the report.

```clojure
(def run (:execution (d/explain {:run? true} cast-of after "Night Train")))
(:result-size run)  ;; 2
(select-keys run [:route :elapsed-ns :events])
```

To preview an edit without writing to the store, pass the facts to `d/db-with`.
It returns another database value.

```clojure
(def preview (d/db-with after [[:db/add 2 :credit/name "Jo Park"]]))

(d/q cast-of preview "Night Train")  ;; (["Jo Park"] ["Kai"])
(d/q cast-of after   "Night Train")  ;; (["Jo"] ["Kai"])
```

## How Javelin works

**One database value identifies one revision.** The planner can combine
index lookups, column scans and ranked search in a single query. The
snapshot determines which version of each fact every step can read.

### Immutable snapshots and mutable execution

Adding Kai changes the film's incoming references. The new snapshot can
share Jo's unchanged credit with the old one. A reader holding `before`
still sees just Jo, whether it starts from the title index or scans rows.

The database value and query plan stay immutable. Each execution owns
its mutable working memory and returns an immutable result.

```mermaid
flowchart TD
    db["Immutable database value"] --> plan["Immutable query plan"]
    plan --> run["Execution at revision N"]
    run --> buffers["Mutable buffers"]
    run --> bitmaps["Mutable bitmaps"]
    run --> totals["Mutable accumulators"]
    buffers --> result["Immutable result"]
    bitmaps --> result
    totals --> result

    classDef immutable fill:#e7f4dc,stroke:#629444,color:#203b16
    classDef mutable fill:#ffebdc,stroke:#d86c2a,color:#682d10
    class db,plan,result immutable
    class buffers,bitmaps,totals mutable
```

A scan can refill one buffer thousands of times, mark matching rows in a
bitmap and add their values to a running total. Another query reading the
same snapshot has its own buffers, bitmaps and totals.

| Boundary | What changes | What stays stable |
| --- | --- | --- |
| [Connection](doc/adr/0006-snapshot-publication.md) | A commit advances the current snapshot. | Existing readers retain their facts and indexes. |
| [Prepared query](doc/adr/0009-jank-compilation.md) | Each call binds inputs and checks the available access paths. | Compiled code can be reused across revisions. |
| [Execution](src/javelin/query/fusion.jank) | The query updates its bitmaps, buffers and totals. | Input pages stay read-only. Results outlive the buffers. |
| [Compaction](doc/adr/0005-column-overlays.md) | The writer folds edits into a new base. | Existing readers finish on the pages they pinned. |

On an open local connection, `(d/db conn)` checks for newly committed
data. `@conn` returns the last snapshot published locally.
An ordinary local snapshot can outlive its connection. A view borrowed
through `d/with-db` or `d/with-transactional-columns` expires when its
callback returns. Finish reading it inside the callback. In particular,
a borrowed column view belongs to the thread that opened it.

The difference matters for memory. By default, opening a connection builds
entity and index maps. A scoped column read can skip those maps. In the
[five-query experiment](benchmarks/analytics/heap.md#memory), holding one
column view across all passes reduced median peak footprint from **276 MB
to 64.5 MB**. The experimental [disk-backed row store](doc/snapshot-lifetime.md)
lets ordinary snapshots share row files while keeping indexes in memory.

On a replica receiving writes, a long column read also has a storage
cost. In the [page retention experiment](benchmarks/replication/retention.md),
one column view held across 60 compactions blocked reuse of **390.4 MiB**
of DLMDB pages. An ordinary snapshot at the same revision blocked **none**.
Use an ordinary snapshot when you need to keep a revision between queries.
For long scans, [`(d/storage-stats replica)`](examples/jank/README.md#storage-diagnostics)
shows the oldest active column read and the unused tail of the map.
A replica can
[pause before appending new commits](benchmarks/replication/pressure.md)
while those reads prevent resizing. This check is opt-in because
DLMDB can reuse pages even when little space remains at the end.

### Incoming references

The fact `[4 :actor/film 1]` says that credit 4 belongs to film 1.
Its three parts are the entity (E), attribute (A) and value (V). Javelin exposes
three [index orders](src/javelin/index.jank) over facts.

| Order | Starting point | Example |
| --- | --- | --- |
| EAV | Entity | `(d/datoms after :eav 4)` reads Kai's credit. |
| AVE | Attribute and value | `(d/datoms after :ave :film/title "Night Train")` finds the film. |
| VAE | Target of a reference | `(d/datoms after :vae 1)` finds the acting and directing credits pointing to film 1. |

Only references contribute to VAE. An integer rating of 1 never becomes
an edge to film 1. Restrict the lookup to one attribute to get just
the two acting credits.

```clojure
(mapv :e (d/datoms after :vae 1 :actor/film))  ;; [2 4]
```

### Typed column importer

For scans and large joins, Javelin can store facts by attribute. The
[importer](src/javelin/columns.jank) measures the input, then writes typed
values, presence bits and pools for variable-length data. For a single-valued
attribute, an entity ID locates its cell. A presence bit distinguishes a
missing value from zero.

**The base columns are built before queries run.** Export a snapshot to a
new directory and open it as a read-only database, or
[install the columns in DLMDB](examples/jank/README.md#column-storage)
for transactional edits.

For a large attribute, the importer splits the column into
[immutable segments](doc/adr/0051-segmented-columns.md) by entity ID.
Each segment has its own value pool. A film's title and studio can
fall in different segment ranges, so the join follows the film ID
across both columns.

When installing a group in DLMDB, the writer saves
[value bounds](doc/adr/0053-query-locality.md#which-segments-can-a-query-skip)
alongside the data. A query for films released since 2020 can skip
a segment whose latest year is 1999. If a transaction changes a year
to 2024, the reader checks the edited page separately.

### Reading columns after a transaction

An edit records the changed entity. The [change manifest](doc/adr/0047-attribute-coverage.md)
tracks which attributes have changed since import or compaction.
Updating a movie's document can leave its rating and studio columns
untouched. For eligible integers and references,
the writer also records a [cell delta](src/javelin/columns/delta.jank).
When a reader opens a view, it borrows untouched ranges and builds
[private pages](src/javelin/columns/overlay.jank) for the ranges that
changed at its revision.

`d/compact-transactional-columns!` folds the edits into the base. In the
[STATS-CEB replay](benchmarks/stats-ceb/paged-queries.md), all 146 counts
took **530 ms** after changes to 25% of rows and **524 ms** after
compaction, including a fresh view each time.

For small edits to a large import, the [column writer](examples/jank/README.md#editing-a-large-import)
reads just the affected entities. It accepts additions and retractions
on existing IDs. Use a regular connection to create entities or receive
full transaction reports.

## Query planner

The [planner](src/javelin/query/planner.jank) considers the requested
result as well as the facts in `:where`. To find the first title with
both an actor and a director, a [semijoin](src/javelin/query/reduce_tree.jank)
can eliminate films missing either credit and take the minimum title
among the survivors. The same join needs different work to count pairs.

When both the film and credit tables span many windows, an eligible
count or minimum can use a [packed reference join](doc/adr/0053-query-locality.md#when-to-use-the-packed-join).
It filters films once, keeps one bit per film ID in the covered ranges,
then scans credits in blocks. Each credit checks the bit for its film.
For a wide scan the planner can [enlarge the block](doc/adr/0054-scan-io.md#size-the-join-block-separately)
to read more of each column in sequence. It first reserves space for
the selected films. The remaining budget limits how many credits it
can process at once. `d/explain` reports `:packed-reference-join`, the
block size and the estimated memory for each part of the plan.

If many credits in a block still qualify, the scan can ask the operating
system to read those pages ahead of time. This choice is local to the
scan. Point lookups on the same snapshot keep their usual access path.

For an ordinary snapshot of an imported store, a typed plan must first
verify that the stored columns match the snapshot. If the writer has moved
on, the [general evaluator](src/javelin/query.jank) can read the retained
rows. `d/explain` reports the chosen plan and, when applicable, a
`:typed-fallback-reason`.

For eligible large general joins, the evaluator can use
[bounded disk spools](doc/adr/0028-bounded-general-joins.md).
`d/explain` reports `:bounded-join` when this path is selected.
The result returned by `d/q` still occupies memory.

### Grouped counts across blocks

How many actor–director pairs does each title have? Keep `?director` in
`:with` so each director contributes separately to the count.

```clojure
(def pairs-by-title
  '[:find ?title (count ?actor) :with ?director
    :where [?film :film/title ?title]
           [?actor :actor/film ?film]
           [?director :director/film ?film]
    :order-by [?title]])

(d/q pairs-by-title after)            ;; (["Night Train" 2])
(count (d/q pairs-by-title after))  ;; 1
```

The aggregate counts pairs. The outer `count` counts the rows in the answer.
*Night Train* has two actors and one director. *Daybreak* has no director
credit, so it contributes no pairs and produces no row.

A film with 20 actors and two directors contributes **40 pairs**. Remove
`:with ?director` and it contributes **20 actors**. A director must still exist.

Try the same query on typed columns. Use a fresh directory for the export.

```clojure
(d/export-columns! after "./film-columns")

(let [db (d/open-column-db "./film-columns")]
  (try
    [(d/q pairs-by-title db)
     (get-in (d/explain {} pairs-by-title db)
             [:selected-plan-alternative :method])]
    (finally (d/close-db db))))
;; [(["Night Train" 2]) :grouped-count]
```

The [grouped plan](src/javelin/query/group_access.jank) can probe a reverse
index on one branch and scan another. It sums each branch's credits per
film across blocks, then multiplies the two totals. It can count all 40
pairs without constructing any of them.

### Counting multivalued attributes

A film can have several tags. The importer packs each film's values together
and records an offset for each owner. An eligible [per-film count](src/javelin/query/many_count.jank)
subtracts adjacent offsets. Counting distinct tags across films requires
comparing the values, since two films can share the same tag.

### Compiling more Datalog directly to jank

Javelin generates jank functions for supported operations such as
[filtered minima](src/javelin/query/minimum.jank) and
[join counts](src/javelin/query/count_kernel.jank). A loop specialized for a
comparison and a reference width can serve many attributes. Each call
supplies the actual column addresses and comparison bound. The default
loops compile ahead of time. Selected counts also support `:compile :jit`
in the dynamic runtime.

<details>
<summary>Run a compiled count on STATS-CEB</summary>

With the [STATS-CEB columns](benchmarks/stats-ceb/README.md#run-javelin)
in `target/jank/stats-ceb/columns`, count pairs of zero-score comments
and badges belonging to the same user. The cutoff limits the badge date.

```clojure
(def pairs
  '[:find (count ?comment) . :with ?badge
    :in $ ?cutoff
    :where [?comment :comments/Id _]
           [?comment :comments/UserId ?user]
           [?comment :comments/Score 0]
           [?badge :badges/Id _]
           [?badge :badges/UserId ?user]
           [?badge :badges/Date ?date]
           [(<= ?date ?cutoff)]])

(let [db (d/open-column-db "target/jank/stats-ceb/columns")]
  (try
    (let [prepared (d/prepare-q db pairs)]
      (d/execute-prepared prepared [1410445986]))
    (finally (d/close-db db))))
;; 10220614
```

In a [test of 17 prepared queries](benchmarks/stats-ceb/README.md#seventeen-prepared-queries),
one cached function handled 20 branches per pass, each with its own inputs.
The [prepared count guide](examples/jank/README.md#prepared-counts) shows
how to inspect the emitted jank form with `d/explain`.

</details>

For more complex queries, the [planner](src/javelin/query/pipeline.jank)
can combine reference joins, arithmetic, grouping and ordered limits.
A [fused loop](src/javelin/query/fusion.jank) processes up to 4,096 rows
at a time. If the group table fills or the arithmetic needs more precision,
Javelin discards the partial totals and retries on **the same snapshot**
with a reducer that can [spill groups to disk](src/javelin/query/spill.jank).

## Search

### Indexed documents

Declare an Idoc attribute to query nested values with `idoc-match`.

```clojure
(require '[javelin.core :as d])

(def schema {:mem/doc {:db/valueType :db.type/idoc :db/domain "memory"}})
(def query '[:find ?e :in $ ?q
             :where [(idoc-match $ :mem/doc ?q nil) [[?e _ _]]]])

(d/with-conn [c (d/create-conn nil schema)]
  (d/transact! c [{:db/id 1 :mem/doc {:profile {:lang "en"}}}
                  {:db/id 2 :mem/doc {:profile {:lang "fr"}}}])
  (d/q query @c {:profile {:lang "en"}}))  ;; #{[1]}
```

Single-leaf ID matches, including eligible wildcards, can use postings
without fetching documents. Explicit positions and correlated conjunctions
may require verification. Save document postings with
`(d/persist-search-indexes! conn)` alongside text and vector indexes.
On reopen, saved postings are restored and dirty entities are revisited.
See [ADR-0042](doc/adr/0042-durable-document-postings.md) and the
[M30 document study](benchmarks/idoc/M30.md).

### Text and vectors

Text and vector indexes belong to the same revision as the rows they
describe. A transaction updates the affected [text postings](src/javelin/search/fulltext.jank)
and [vectors](src/javelin/search/vector_index.jank). Earlier snapshots retain
their own matches.

By default, opening a store rebuilds both indexes from facts. After a
bulk load, call [`(d/persist-search-indexes! conn)`](examples/jank/README.md#saving-search-indexes)
to save them on disk. Later transactions record which entities changed.
On reopen, Javelin loads the saved indexes and revisits those entities.
In the [reopen benchmark](benchmarks/search/README.md), saving the graph
for 1,024 vectors cut median open time from 1.61 s to 16.5 ms. That
store used 51% more space including its journal.

Vector search defaults to exact squared Euclidean distance over float32
components. With `:approximate? true`, Javelin searches an HNSW graph and
checks recent edits exactly. The graph search can miss a neighbor.

By default, once enough edits accumulate, Javelin updates the graph
before the write returns. If the graph was built in ID order in memory
and every pending edit adds a higher ID, Javelin [extends the graph](doc/adr/0050-bulk-ingestion.md#extend-a-vector-graph-built-in-id-order).
Otherwise it rebuilds the graph from the current vectors.

With [deferred rebuilds](examples/jank/README.md#rebuilding-vector-graphs),
the write commits the edits and you schedule `d/rebuild-vector-index!`.
Queries see those edits immediately. In a [two-writer test](benchmarks/search/rebuild.md#a-second-writer-on-the-same-store),
the slowest competing write fell from 1.48 s to 2.60 ms at the median
across four runs. Building the graph still took about 1.5 s.

For a bounded pending overlay, set `:rebuild :bounded` and
`:max-pending-edits` in `:vector-opts`. Writes exceeding the cap are
rejected until you schedule maintenance. [Bounded vector maintenance](examples/jank/README.md#bounded-vector-maintenance)
can repair small insertion and replacement windows incrementally.
Saved indexes can persist those repairs as a bounded chain of changed
nodes and their rewired neighbors. See [ADR-0025](doc/adr/0025-incremental-vector-persistence.md).
Graph maintenance reuses layer-search distances, and reopening a patch chain
materializes the final links for each changed node. The
[replay experiment](benchmarks/search/vector-replay.md) measures both paths.
Layer search uses a [private native workspace](doc/adr/0027-vector-search-workspace.md)
for its heaps and visited IDs. Published graphs remain immutable.

### Hybrid queries

Which of the two nearest films have “night” in the title? Bind the same
`?film` in both search clauses. Each search applies its own limit before
the [intersection](src/javelin/query/hybrid.jank).

<details>
<summary>Run the example with three films and two-dimensional vectors</summary>

```clojure
(require '[javelin.core :as d])

(def search-schema
  {:film/title  {:db/valueType :db.type/string
                 :db/fulltext true :db.fulltext/autoDomain true}
   :film/vector {:db/valueType :db.type/vec}})

(def catalog
  (d/with-conn [c (d/create-conn nil search-schema {:vector-opts {:dimensions 2}})]
    (d/transact! c [{:db/id 1 :film/title "Night Train" :film/vector [0 1]}
                    {:db/id 2 :film/title "Night Sky"   :film/vector [1 1]}
                    {:db/id 3 :film/title "Sunrise"     :film/vector [0 0]}])
    (d/db c)))

(def related
  '[:find ?title ?distance
    :in $ ?words ?vector
    :where [(fulltext $ :film/title ?words {:top 10}) [[?film _ _]]]
           [(vec-neighbors $ :film/vector ?vector {:top 2 :display :refs+dists})
            [[?film _ _ ?distance]]]
           [?film :film/title ?title]
    :order-by [?distance ?title]])

(d/q related catalog "night" [0 0])  ;; (["Night Train" 1.0])
```

*Sunrise* is nearest but fails the text search. *Night Sky* matches the
text but falls outside the two nearest vectors. Only *Night Train* survives.

</details>

On a transactional column store, Javelin can use the surviving IDs to
read individual cells and follow references at the same revision.
Document matches can also supply candidates for joins and grouped counts.
For example, count credits by genre for films with Japanese metadata.

```clojure
(require '[javelin.core :as d])

(d/with-conn [c (d/create-conn nil
                 {:film/doc   {:db/valueType :db.type/idoc}
                  :film/genre {:db/valueType :db.type/string}
                  :credit/film {:db/valueType :db.type/ref}})]
  (d/transact! c [{:db/id 1 :film/doc {:meta {:lang "ja"}} :film/genre "Drama"}
                  {:db/id 2 :credit/film 1}
                  {:db/id 3 :credit/film 1}])
  (d/q '[:find ?genre (count ?credit)
         :where [(idoc-match $ :film/doc {:meta {:lang "ja"}} nil) [[?film _ _]]]
                [?film :film/genre ?genre]
                [?credit :credit/film ?film]]
       @c)) ;; [["Drama" 2]]
```

The same query can run against imported transactional columns, where
eligible counts use incoming reference postings. See
[ADR-0044](doc/adr/0044-unified-search-and-analytics.md) for access paths
and fallback behavior.

## From a write to a replica

### Write-ahead journal

Open a persistent store with `(d/create-conn path schema {:wal? true})`
to enable the [write-ahead journal](src/javelin/wal.jank). The writer
flushes a checksummed record before DLMDB commits the data and its replay
position together. The connection then publishes the new snapshot.

**Two logical revisions can share one durable commit.** Suppose two
requests change the same title. With [group commit](doc/adr/0007-journal-and-group-commit.md),
their reports can show revisions 100 and 101 even though they share one
DLMDB transaction ID and one journal sequence number. The first caller
can still read the title at revision 100. Other readers see the final
publication at 101.

### Checkpoints and recovery

On reopen, Javelin verifies the journal and replays complete commits beyond
the stored position. A [checkpoint and sealed journal export](examples/jank/README.md#checkpoints-and-recovery)
can restore a fresh directory. The [recovery tests](benchmarks/recovery/README.md)
cover interrupted writes, compaction, damaged segments and repeated restores.

### Local read replicas

A [read-only replica](examples/jank/README.md#local-read-replicas) starts
from a verified checkpoint. Each call to `d/sync-replica!` pulls a bounded
batch. Readers keep seeing the previous snapshot until replay and index
updates finish. `(d/replica-db reader revision)` reports lag if the replica
has yet to publish the requested revision.

Verified [vector graph repairs](doc/adr/0026-replica-vector-refresh.md)
can refresh the follower's immutable indexes incrementally. A full graph
replacement still takes the full-refresh path.

A [verified cursor](doc/adr/0018-replicas-and-transport.md#local-implementation)
lets the next sync resume where the last one ended. Each store has its
own lifecycle lock. The replica syncs its journal before applying groups
of commits to DLMDB and publishes one snapshot for the whole transfer.

In [three one-minute trials](benchmarks/replication/coordination.md)
at 1,024 scheduled writes/s, the replica stayed within **80 acknowledged
commits** of the primary. Median p99 lag fell from **16.52 s to 191 ms**.
Lag starts at acknowledgement. The primary still had as many as 5,075
scheduled writes awaiting acknowledgement in one run.

For [imported columns](doc/adr/0020-replica-columns.md), the replica
tracks changed entities even when compaction folds edits into new pages.
It can reuse unchanged rows and indexes. If it cannot verify which rows
changed, it rebuilds the snapshot before publishing.

In [two one-minute trials](benchmarks/replication/refresh.md) with 8,192
rows and 1,024 scheduled writes/s, the replica handled **120 compactions
without a full rebuild**. A reader checked sums and full-text search on
old and current snapshots. The five queries together took **24.9–26.5 ms
at p99**, including snapshot acquisition and result checks.

### Loopback service

The [local server](examples/jank/README.md#loopback-service) exposes Datalog
and named key-value stores at `127.0.0.1`. Each session owns its snapshots
and prepared queries. Closing the session invalidates those handles.
Credentials travel in clear text. Use it only on a trusted local machine.

## What's missing from the Datalevin port

| Area | Current limits |
| --- | --- |
| [Secondary indexes](doc/adr/0022-persistent-search-indexes.md) | Saving indexes and scheduling deferred graph rebuilds are manual. Phrase positions, automatic embeddings and a durable queue for index updates are missing. |
| Documents | [Idoc postings](doc/adr/0042-durable-document-postings.md) require an explicit save. Multiple wildcards can require a scan, and correlated matches can require verification. |
| Large queries | Eligible joins, grouped counts and ordering can spill to disk. Unsupported shapes and large returned relations can still exhaust memory. |
| Deployment | Replication is local and caller-driven. Network replication, promotion and automatic failover remain open. |

The [analytics pilot](benchmarks/analytics/README.md) covers selected
TPC-H and LDBC SNB queries. The rest of those suites, DSB, rule workloads,
timed Write and TPC-C runs, and the full document and text benchmark suites are among
the [upstream workloads](https://github.com/datalevin/datalevin/tree/fc56446e29e0384e4ce5e373c29b6c524c263255/benchmarks)
still to port.

## What's next

The [roadmap](ROADMAP.md) links each milestone to its experiments.
The [architecture decisions](doc/adr/README.md) distinguish accepted designs
from proposals. Run [`script/test-jank`](script/test-jank) for the
[regression suite](examples/jank/README.md#tests).

## Credits

- Huahai Yang and the [Datalevin contributors](https://github.com/datalevin/datalevin)
  built the original database, [DLMDB](https://github.com/datalevin/dlmdb)
  and the Datalog versions of the join benchmarks.
- The [jank team](https://jank-lang.org/) provides the native compiler,
  runtime and C++ interop. The [earlier Javelin prototype](https://github.com/harismh/javelin/tree/b4480dfcdab43a7018a2003b0de02c887519c3bd)
  used [Jolt](https://github.com/jolt-lang/jolt) and C++.
- Viktor Leis and coauthors introduced [JOB](https://www.vldb.org/pvldb/vol9/p204-leis.pdf).
  The [STATS-CEB authors](https://github.com/Nathaniel-Han/End-to-End-CardEst-Benchmark/tree/670cb8d4bf4cbfa32f94fdf17f33973d3fd67d1b)
  published the join counts. Brian Cooper and the [YCSB contributors](https://github.com/brianfrankcooper/YCSB)
  defined the record workloads. The [analytics experiments](benchmarks/analytics/composition.md#what-was-held-out)
  use TPC-H and LDBC SNB data.

[Eclipse Public License 2.0](LICENSE)
