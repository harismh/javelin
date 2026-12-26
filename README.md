<h1 align="center">
  <a href="assets/javelin-logo.png">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="assets/javelin-banner-d.jpeg">
      <source media="(prefers-color-scheme: light)" srcset="assets/javelin-banner-l.jpeg">
      <img src="assets/javelin-banner-l.jpeg" alt="Javelin" width="100%">
    </picture>
  </a>
</h1>

**Javelin is an embedded Datalog database for transactions, search and
columnar analytics.** A single [`d/q` call](src/javelin/core.jank) can
combine graph traversal, joins and aggregation with document filters,
full-text search and vector similarity.

Every query reads an **immutable snapshot**. All indexes and columns
reflect the same revision throughout the query, even as writers commit
new transactions. Retain two snapshots to compare results before and
after a change.

Written in [jank](https://jank-lang.org/), Javelin uses a **multi-index
planner** to choose between index lookups and typed column scans. Its
**query compiler** turns eligible parts of the plan into efficient native
code. In an [eight-pass comparison on the Join Order Benchmark](benchmarks/JOB-bench/results/2026-12-12-paired/README.md#run-order),
Javelin’s median peak memory footprint was **80% smaller than PostgreSQL’s**
(201 MiB versus 1,019 MiB).

[Performance](#performance) · [Run locally](#run-locally) ·
[Pokémon example](#one-query-two-snapshots) · [Query planner](#query-planner) ·
[Search](#search) · [Architecture](#how-javelin-works) · [Roadmap](ROADMAP.md)

## Performance

[![IMDb Join Order Benchmark by query family. Javelin took 3.816 seconds for 113 queries on compressed columns. Earlier runs took 49.081 seconds on Datalevin, 109.386 on PostgreSQL and at least 846.094 on SQLite.](benchmarks/figures/job-compressed.svg)](benchmarks/figures/job-compressed.svg)

<p align="center">
  <a href="benchmarks/ycsb/m0.md#datalog-c"><img width="400" src="benchmarks/figures/point-reads.svg" alt="YCSB C throughput peaked at 2.76 million reads per second for Javelin at eight workers."></a>
  <a href="benchmarks/JOB-bench/results/M44/README.md#fresh-full-scale-query-pairs"><img width="400" src="benchmarks/figures/encoded-join.svg" alt="On one thread, Javelin took 39.15 seconds with compression and 56.50 without. Earlier DuckDB runs took 51.87 and 193.19 seconds."></a>
</p>

| Benchmark | Workload | Javelin | Comparison |
| --- | --- | ---: | ---: |
| [Join Order Benchmark (JOB)](benchmarks/JOB-bench/results/job-encoding/README.md#matched-candidate-validation) | 113 IMDb queries over 277,878,454 facts, median of six warm passes | **3.816 s** compressed | 3.908 s raw |
| [STATS-CEB after edits](benchmarks/stats-ceb/transactions.md#ordinary-connection-results) | Open a view and run all 146 counts after editing 25% of entities | 0.550 s | Datalevin 5.290 s |
| [64-column join](benchmarks/JOB-bench/results/M44/README.md#fresh-full-scale-query-pairs) | 10.78 billion synthetic facts, one thread, one run per layout | **39.15 s** compressed | 56.50 s raw |
| [YCSB C](benchmarks/ycsb/m0.md#datalog-c) | Prepared lookups returning ten fields | **2.76M reads/s** | Datalevin 1.69M reads/s |
| [YCSB A](benchmarks/ycsb/pages.md) | 50% reads, 50% updates | 15.3k–17.3k ops/s | Datalevin 94.7k–100.2k ops/s |
| [Documents and text](benchmarks/analytics/M38.md#query-time-on-the-initial-snapshot) | Sum of 14 warm query medians on 5,000 films | 27.56 ms | Datalevin 40.78 ms |

On the synthetic data, [sizing scans by bytes](benchmarks/JOB-bench/results/M43/README.md#fresh-matched-out-of-core-observations)
cut a 32-column count from 100.53 s to 31.25 s. Compression shrank
the store from **85.10 GiB to 21.76 GiB**. On 13 columns already in
memory, [eight workers](benchmarks/JOB-bench/results/M45/README.md#final-four-budget-worker-sweep)
counted 150 million matches in **0.685 s**, down from 4.95 s on one.

While a reader checked current and retained snapshots, Javelin completed
[30,720 writes and 30 compactions](benchmarks/replication/results/M46/README.md#sustained-native-comparison)
in 60 seconds plus 44 ms to finish. In a separate [row-store trial](benchmarks/replication/results/M46/README.md#common-row-store-comparison-with-datalevin),
write acknowledgment at p99 took 16.00 ms on Javelin and 0.55 ms on Datalevin.

The [benchmark guide](benchmarks/README.md) links the runs on a 14-core
Apple M4 Pro with 24 GiB of RAM. The JOB and join charts use earlier
results for the other engines. Both YCSB rows use eight workers. On YCSB A,
both engines flushed the journal and Javelin also synced the data file.

## Run locally

From the repository root on Apple silicon with the macOS command line
tools installed, build [DLMDB](https://github.com/datalevin/dlmdb)
and start a jank REPL.

```sh
brew install jank-lang/jank/jank
script/build-jank-dlmdb
script/jank repl
```

The [build guide](examples/jank/README.md#build-and-run) covers the
tested jank 0.1-alpha toolchain and custom library paths. The
[sales example](examples/jank/sales.jank) writes to disk and checks the
data from a second process. **Javelin is in development.** The storage
format can change between builds.

## One query, two snapshots

Who’s on Misty’s team before and after she catches Psyduck?

```clojure
(require '[javelin.core :as d])

(def schema
  {:trainer/name    {:db/valueType :db.type/string}
   :pokemon/name    {:db/valueType :db.type/string}
   :pokemon/trainer {:db/valueType :db.type/ref}
   :item/name       {:db/valueType :db.type/string}
   :item/owner      {:db/valueType :db.type/ref}})

(def roster
  [{:db/id 1 :trainer/name "Misty"}
   {:db/id 2 :trainer/name "Brock"}
   {:db/id 3 :trainer/name "Ash"}
   {:db/id 4 :pokemon/name "Staryu"  :pokemon/trainer 1}
   {:db/id 5 :item/name "Mystic Water" :item/owner 1}
   {:db/id 6 :item/name "Sitrus Berry" :item/owner 1}
   {:db/id 7 :pokemon/name "Onix"    :pokemon/trainer 2}
   {:db/id 8 :item/name "Hard Stone"   :item/owner 2}])

(def catch-report
  (d/with-conn [c (d/create-conn nil schema)]
    (d/transact! c roster)
    (d/transact! c [{:db/id 9 :pokemon/name "Psyduck" :pokemon/trainer 1}])))

(def before (:db-before catch-report))
(def after  (:db-after catch-report))

(def team-of
  '[:find ?species
    :in $ ?name
    :where [?trainer :trainer/name ?name]
           [?pokemon :pokemon/trainer ?trainer]
           [?pokemon :pokemon/name ?species]
    :order-by [?species]])

(d/q team-of before "Misty")  ;; (["Staryu"])
(d/q team-of after  "Misty")  ;; (["Psyduck"] ["Staryu"])
```

The shared `?trainer` links each Pokémon to its trainer. Pass `"Brock"`
instead and both snapshots return `(["Onix"])`.

`nil` selects an in-memory store. Pass a directory to persist it.
`d/with-conn` has already closed the connection when the queries run.
Both ordinary snapshots remain readable.

For more Datalog practice, [Try Datomic](https://trydatomic.org/) lets
you query the original 151 Pokémon in your browser. Run the trainer
examples in the [Javelin REPL](#run-locally) with the roster above.

### Incoming references

The catch adds the fact `[9 :pokemon/trainer 1]`. You can follow that
link in either direction using Javelin’s [three index orders](src/javelin/index.jank).

| Start from | Lookup | What it finds |
| --- | --- | --- |
| Entity | `(d/datoms after :eav 9)` | Psyduck’s name and trainer |
| Attribute and value | `(d/datoms after :ave :trainer/name "Misty")` | Misty, entity 1 |
| Referenced value | `(d/datoms after :vae 1 :pokemon/trainer)` | Staryu and Psyduck, entities 4 and 9 |

Only reference attributes contribute to VAE. A level of 1 doesn’t
create a link to Misty.

### Refreshing a query

A team screen can keep its last answer until it’s ready to redraw.
Pass the same query and inputs to `d/subscribe` with a live connection.
Reading `@team` returns the cached answer. By default, `d/refresh!` advances it.

```clojure
(d/with-conn [c (d/create-conn nil schema)]
  (d/transact! c roster)
  (let [team (d/subscribe team-of c "Misty")]
    (d/transact! c [{:db/id 9 :pokemon/name "Psyduck" :pokemon/trainer 1}])
    @team              ;; (["Staryu"])
    (d/refresh! team)  ;; {:from 1 :to 2 :changed? true :result (["Psyduck"] ["Staryu"])}
    @team))            ;; (["Psyduck"] ["Staryu"])
```

The ordered query returns the full roster. For a plain set of tuples
on a primary connection, the [refresh report](examples/jank/README.md#query-subscriptions)
also includes `:added` and `:removed`. Two readers following the same
query and inputs can [share the answer](doc/adr/0079-shared-subscriptions.md)
at a snapshot. Each sees changes since their own last refresh. Closing
the connection closes its subscriptions. Use `(d/close team)` to stop
following the team sooner.

To redraw on changes, use [`(d/listen! team redraw!)`](examples/jank/README.md#listening-for-changes).
The listener takes over refreshing and calls `redraw!` with each changed
report. If the screen falls behind, it can skip intermediate rosters.

The same API can follow a [nested `pull`](examples/jank/README.md#query-subscriptions).
When a Pokémon moves between trainers, both trainers’ cards can change.
For eligible queries, Javelin follows the links in both snapshots and
reuses the cards of trainers the move didn’t affect.

You can also [compose a single screen](examples/jank/README.md#a-composed-pull-for-a-screen)
from smaller pull patterns. If one Pokémon changes its name, an eligible
scalar pull can reuse the other Pokémon on the same card. The listener
receives the whole card as one immutable value.

For a [report grouped by customer](examples/jank/README.md#following-totals-by-customer),
the same API can update counts and sums as orders move between customers.
Javelin can follow these changes on [paged rows](doc/adr/0091-paged-subscriptions.md)
and through a [live permission filter](examples/jank/README.md#authorized-reads).

## Query planner

```clojure
(d/explain {} team-of after "Misty")
```

```edn
{:access-path-selected? true
 :preferred-access-plan
 {:method :indexed-probe
  :first-clause [?trainer :trainer/name ?name]
  :clauses [[?trainer :trainer/name ?name]
            [?pokemon :pokemon/trainer ?trainer]
            [?pokemon :pokemon/name ?species]]
  :estimated-candidates 1}
 :selected-plan-alternative
 {:method :indexed-probe
  :first-clause [?trainer :trainer/name ?name]
  :clauses [[?trainer :trainer/name ?name]
            [?pokemon :pokemon/trainer ?trainer]
            [?pokemon :pokemon/name ?species]]
  :estimated-candidates 1}
 :typed-fallback-reason :no-transactional-columns}
```

The planner expects one trainer to match the name. This in-memory
snapshot has no typed columns, so the ordinary evaluator starts with
an index lookup. Use `d/explain {:run? true}` to see the route taken
during a local execution, its result and its elapsed time.

A prepared query can also run on an earlier snapshot. Each call
checks which indexes and columns are available at that revision.

```clojure
(def lookup (d/prepare-q after team-of))
(d/execute-prepared lookup before ["Misty"])
```

```edn
(["Staryu"])
```

### Grouped counts across blocks

How many ways can each trainer choose one Pokémon and one item
for it to hold?

```clojure
(def pair-counts
  '[:find ?name (count ?pokemon)
    :with ?item
    :where [?trainer :trainer/name ?name]
           [?pokemon :pokemon/trainer ?trainer]
           [?item :item/owner ?trainer]
    :order-by [?name]])

(d/q pair-counts before)  ;; (["Brock" 1] ["Misty" 2])
(d/q pair-counts after)   ;; (["Brock" 1] ["Misty" 4])
```

Misty has two items. Adding Psyduck doubles her options from two to
four. The query uses `:with ?item` so that Psyduck holding Mystic Water
counts separately from Psyduck holding a Sitrus Berry. Remove
`:with ?item` and Misty’s count drops to two, one per Pokémon. Ash has
no pairings in this roster, so the join produces no row for him.

On typed columns the [grouped plan](src/javelin/query/group_access.jank)
can count Pokémon and items independently across blocks, then multiply
the totals for each trainer. Six Pokémon and 50 items give 300 pairings
without creating 300 intermediate rows.

### Compiling more Datalog directly to jank

Both `:pokemon/trainer` and `:item/owner` store four-byte references to
trainers in this export. **One compiled loop can serve both branches.**
Javelin supplies the column addresses at execution time.

<details>
<summary>Inspect the compiled plan and generated jank for the roster</summary>

Export the snapshot to a fresh directory and run the same query
against the columns. Check its answer against the original snapshot
and compare the two branches of the plan.

```clojure
(d/export-columns! after "./roster-columns")

(def plan
  (let [db (d/open-column-db "./roster-columns")]
    (try
      (assert (= (d/q pair-counts after) (d/q pair-counts db)))
      (:selected-plan-alternative (d/explain {} pair-counts db))
      (finally (d/close-db db)))))

(assert (= :grouped-count (:method plan)))
(assert (= '#{?pokemon ?item} (set (map :leaf (:branches plan)))))
(assert (apply = (map :shape (:branches plan))))
(:jank (first (:branches plan)))
```

Here’s the inner loop from that function, with generated local names
shortened. It visits rows with a reference and adds one to the
corresponding trainer’s count.

```clojure
(javelin.query.masks/present-rows [row n] [existence ei ref-bits ri]
  (javelin.query.count-kernel/emit-parent! 4 cpp/uint32_t refs row emit!))
```

The [generator](src/javelin/query/count_kernel.jank) selects the
reference width before entering the loop. A wider column uses a
64-bit load. Default loops compile ahead of time. Selected counts
also support JIT compilation in the dynamic runtime.

</details>

<details>
<summary>Count 10,220,614 comment–badge pairs on STATS-CEB</summary>

With the [STATS-CEB columns](benchmarks/stats-ceb/README.md#run-javelin)
in `target/jank/stats-ceb/columns`, count pairs of zero-score comments
and badges belonging to the same user, up to a badge date.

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
    (d/execute-prepared (d/prepare-q db pairs) [1410445986])
    (finally (d/close-db db))))
;; 10220614
```

The [prepared count guide](examples/jank/README.md#prepared-counts)
shows how to inspect the generated form for the badge cutoff.
In the [17-query experiment](benchmarks/stats-ceb/README.md#seventeen-prepared-queries),
one cached function handled 20 branches per pass with different inputs.

</details>

### Counting multivalued attributes

A Pokémon can have more than one type. For a multivalued attribute
like `:pokemon/type`, the importer packs each Pokémon’s values together.
A [count for one Pokémon](src/javelin/query/many_count.jank) can subtract
two offsets. Counting distinct types across a team must account for
types shared by multiple Pokémon, even across blocks.

### Other query patterns

| Query pattern | Work the compiler can avoid |
| --- | --- |
| Find the first trainer alphabetically with both a Pokémon and an item | A [semijoin](src/javelin/query/reduce_tree.jank) discards trainers missing either before comparing names. |
| Join two large sets by reference | A [packed join](doc/adr/0053-query-locality.md#when-to-use-the-packed-join) filters targets once and reuses one bit per covered target ID as it scans source blocks. |
| Combine alternatives and exclusions | [Compiled relations](benchmarks/relations/composition.md) can carry bindings through `or`, joins and negation into a grouped result. |
| Rank groups by an aggregate | A [fused loop](src/javelin/query/fusion.jank) can filter and update totals in the same pass, then build rows for just the top groups. |

If a fused reduction fills its table or needs more precision, it can
restart on **the same snapshot** with a [reducer that spills to disk](src/javelin/query/spill.jank).
The [general evaluator](src/javelin/query.jank) handles other shapes,
including rules and pull expressions. `d/explain` can report why a
typed plan was unavailable.

## Search

Search clauses bind entity IDs for the rest of the query. Use
`idoc-match` for nested documents, `fulltext` for text and
`vec-neighbors` for proximity. All three read the same revision.

### Hybrid queries

Which of the two nearest trainers are Gym Leaders, and how many
Pokémon and item pairings can each choose? Both searches bind
`?trainer`, so the grouped count can use the matching IDs directly.

```clojure
(def nearby-pairs
  '[:find ?name (count ?pokemon)
    :with ?item
    :in $ ?words ?point
    :where [(fulltext $ :trainer/role ?words {:top 10}) [[?trainer _ _]]]
           [(vec-neighbors $ :trainer/xy ?point {:top 2}) [[?trainer _ _]]]
           [?trainer :trainer/name ?name]
           [?pokemon :pokemon/trainer ?trainer]
           [?item :item/owner ?trainer]
    :order-by [?name]])
```

Give each trainer a role and a location on a grid. Start with the
original roster, before Misty catches Psyduck.

```clojure
(def search-schema
  (assoc schema
    :trainer/role {:db/valueType :db.type/string
                   :db/fulltext true :db.fulltext/autoDomain true}
    :trainer/xy   {:db/valueType :db.type/vec}))

(d/with-conn [c (d/create-conn nil search-schema {:vector-opts {:dimensions 2}})]
  (d/transact! c roster)
  (d/transact! c [{:db/id 1 :trainer/role "Gym Leader" :trainer/xy [0 1]}
                  {:db/id 2 :trainer/role "Gym Leader" :trainer/xy [1 1]}
                  {:db/id 3 :trainer/role "Challenger" :trainer/xy [0 0]}])
  (d/q nearby-pairs (d/db c) "gym" [0 0]))
```

```edn
(["Misty" 2])
```

Each search takes its own top results before the intersection. Ash is
closest but doesn’t match “gym”. Brock matches the word but ranks
third by distance. That leaves Misty with two possible pairings.

Vector search defaults to exact squared Euclidean distance over
float32 components. Opting into HNSW with `:approximate? true` trades
recall for speed. Javelin checks recent vector edits exactly while
they await [graph maintenance](examples/jank/README.md#bounded-vector-maintenance).

For a persistent store, [save the search indexes](examples/jank/README.md#saving-search-indexes)
after a bulk load with `(d/persist-search-indexes! conn)`. Reopening
can restore document postings, text postings and vector graphs, then
revisit entities changed since the save.

## How Javelin works

### Immutable snapshots and mutable execution

Javelin can reuse a compiled plan across many snapshots. Each run
reads one revision and owns its mutable working memory.

```mermaid
flowchart TD
    query["Datalog query"] -->|Plan and compile| plan["Reusable query plan"]
    write["Transaction"] -->|Commit| db["Immutable snapshot"]
    plan --> run["Execute at one revision<br/>Indexes · Search · Columns"]
    db --> run
    run --> result["Immutable result"]
    classDef default fill:#f2f5f8,stroke:#7890a5,color:#203344
    classDef immutable fill:#e7f4dc,stroke:#629444,color:#203b16
    classDef mutable fill:#ffebdc,stroke:#d86c2a,color:#682d10
    class plan,db,result immutable
    class run mutable
```

The [planner](src/javelin/query/planner.jank) checks which indexes and
columns are available at that revision. A search can return ten IDs
on one call and thousands on the next. Javelin can then [choose](doc/adr/0049-costed-search-access.md)
to probe individual records, gather column values by ID or scan a
dense block with a bitmap. The plan retains none of the IDs, borrowed
pages or temporary buffers from a run.

In a [concurrent read on the 85 GiB store](benchmarks/JOB-bench/results/M42/README.md#sparse-transactional-reads-and-live-writer-overlap),
a writer committed 167 ms into an 805 ms count. The reader finished
with **71,529,411** matches. A new reader saw **71,529,410**.

| How long do you need the data? | Which API to use |
| --- | --- |
| Across requests or after closing a connection | Keep an ordinary snapshot. `d/db` checks for new commits. `@conn` returns the last locally published snapshot. |
| For one callback | `d/with-db` borrows a view. Finish reading it before returning. |
| For analytics on a large import | `d/with-transactional-columns` can skip building ordinary entity and index maps. Consume the results on the calling thread inside the callback. |

A borrowed column view can delay reuse of native pages. Holding one
across 60 replica compactions [pinned 390.4 MiB](benchmarks/replication/retention.md).
An ordinary snapshot at the same revision pinned none. In a
[one-minute test on the primary](benchmarks/replication/results/M46/README.md#retained-mapping-and-physical-memory),
the data file reached 3.00 GB while a reader held the initial revision
through 30,720 updates. Check [`d/storage-stats`](examples/jank/README.md#storage-diagnostics)
for the oldest reader and remaining map capacity.

### Authorized reads

[`d/filter`](examples/jank/README.md#authorized-reads) follows the lifetime
of its input. Filter a snapshot to keep a fixed set of facts. Filter a
local connection by principal to follow changes in access.

```clojure
(def jo (d/filter conn {:principal [:user/id "u17"]}))
(d/q sales jo)
```

When Jo moves to another branch, the same report sees the new branch's
orders on its next run. A policy in `:db/policies` selects individual
facts from the same revision as the branch assignments. The planner
receives an [ordinary indexed snapshot](doc/adr/0060-filtered-databases.md)
of those facts, so it can sum the visible totals before returning a
single number. A trusted application authenticates Jo, [selects the
tenant store](examples/jank/README.md#tenant-access) and controls writes.

Use `(d/subscribe sales jo)` to follow the report. For a request, call
`d/refresh!` to check Jo's current access. For a live display, attach
`d/listen!` to receive a replacement when the visible total changes.
Dereferencing the subscription reads the [last delivered answer](examples/jank/README.md#authorized-reads)
without checking permissions.

### Typed column importer

**Base columns are built before queries run.** The [importer](src/javelin/columns.jank)
groups values by attribute and splits large columns into immutable
segments by entity ID. A presence bit distinguishes a missing value
from zero. Strings use offsets into a pool. References can use 32 or
64 bits. On dense columns, [SIMD instructions](src/javelin/query/masks.jank)
can check 16 candidate rows at once against the presence bits.

When importing into DLMDB, Javelin can [compress integer values](doc/adr/0056-column-encoding.md)
one segment at a time. A column of Pokémon levels might need only seven
bits per value. A few widely separated values can share a dictionary.
Other segments keep their original integers. A lookup can read one
level without unpacking the rest of the column.

For a query on Pokémon above level 50, the planner can skip any
segment whose highest level is 50 or lower. For a [dense scan](doc/adr/0055-adaptive-scans.md),
the planner uses column widths to choose how many rows to read at a
time. Large counts and minima over one entity variable can [split the
work](doc/adr/0057-parallel-scans.md) across CPU cores. Each worker
reads the same revision and returns a partial answer. Packed joins
keep a separate 256 MiB working budget for selections and masks.

### Reading columns after a transaction

An [import into DLMDB](examples/jank/README.md#column-storage) can
accept edits. Javelin tracks [which attributes changed](doc/adr/0047-attribute-coverage.md).
A level change can leave names and trainer links untouched. At read
time, a [column view](src/javelin/columns/overlay.jank) combines the
unchanged segments with private pages for edited ranges. Compaction
folds the changes into a new base.

An older ordinary snapshot can still query its retained rows if the
current columns no longer match its revision. To edit existing IDs in
a large import without loading the whole database, use the
[column writer](examples/jank/README.md#editing-a-large-import).

### From a write to a replica

1. A persistent connection with `{:wal? true}` flushes a checksummed
   [journal record](src/javelin/wal.jank). Compatible writes can
   [share a commit](doc/adr/0007-journal-and-group-commit.md) while
   retaining their individual logical revisions.
2. DLMDB commits the data and replay position together. The connection
   publishes the new snapshot. On reopen, recovery replays complete
   records beyond the stored position.
3. A [local read replica](examples/jank/README.md#local-read-replicas)
   starts from a verified checkpoint. Each `d/sync-replica!` call
   pulls a bounded batch and publishes a snapshot after replay and
   index updates finish.

The [loopback service](examples/jank/README.md#loopback-service)
exposes Datalog and named key-value stores at `127.0.0.1`. Each
session owns its snapshot and prepared-query handles. Closing the
session expires them. Credentials travel in clear text, so use the
service only on a trusted local machine.

## What's missing from the Datalevin port

- **Search.** Saving secondary indexes is explicit. Phrase positions,
  automatic embeddings and a durable queue for index updates remain open.
  Some document queries require a scan or verification of candidate matches.
- **Memory.** Eligible joins and aggregates can spill intermediate data.
  Large returned relations and unsupported query shapes can still exhaust memory.
- **Deployment.** Replication is local and caller-driven. Network replication,
  automatic failover and promotion remain open.
- **Benchmark coverage.** The [upstream suites](https://github.com/datalevin/datalevin/tree/fc56446e29e0384e4ce5e373c29b6c524c263255/benchmarks)
  include further TPC-H, LDBC SNB, DSB, rules, write, TPC-C, document
  and text workloads.

See the [roadmap](ROADMAP.md) and [architecture decisions](doc/adr/README.md)
for design status. Run [`script/test-jank --quick`](script/test-jank) for
local checks or `script/test-jank --full` for the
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
