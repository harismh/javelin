# Javelin on jank

Use [`javelin.core`](../../src/javelin/core.jank) for embedded databases,
column snapshots and loopback connections. jank compiles the database
engine in [src/javelin](../../src/javelin) and links DLMDB and zlib.

## Build and run

These steps were tested on Apple silicon with jank 0.1-alpha and the macOS
command line tools. Follow the [jank installation guide](https://book.jank-lang.org/getting-started/01-installation.html)
for the compiler. Run all commands from the repository root.

```sh
brew install jank-lang/jank/jank
script/build-jank-dlmdb
script/jank repl
```

The build checks out [DLMDB at the tested revision](https://github.com/datalevin/dlmdb/tree/32c59dd6e8eae08a7dd17ed8c2f0fa0a022bbec5)
and compiles its C sources into `target/jank`. To use your own build, set
`DLMDB_INCLUDE_DIR` to the directory containing `dlmdb.h` and
`DLMDB_LIBRARY` to the absolute path of the shared library.
`JANK` selects the compiler and `JANK_MODULE_PATH` adds source directories.
The launcher directs compiler caches to `target/jank` by default.

```clojure
(require '[javelin.core :as d])

(def schema {:customer/name {:db/valueType :db.type/string}
             :order/customer {:db/valueType :db.type/ref}
             :order/total {:db/valueType :db.type/long}})

(d/with-conn [conn (d/create-conn nil schema)]
  (d/transact! conn [{:db/id -1 :customer/name "Jo"}
                     {:db/id -2 :order/customer -1 :order/total 42}])
  (d/q '[:find ?name ?total
         :where [?order :order/customer ?customer]
                [?customer :customer/name ?name]
                [?order :order/total ?total]]
       (d/db conn)))
;; #{["Jo" 42]}
```

Use a directory in place of `nil` for a persistent database. Start with an
empty directory or reopen a store created by this build. Javelin rejects
unknown formats. During development the on-disk format can change.
[The sales example](sales.jank) checks a close and reopen in two processes.

```sh
dir=$(mktemp -d)
script/jank run examples/jank/sales.jank -- seed "$dir"
script/jank run examples/jank/sales.jank -- check "$dir" examples/jank/sales17.edn
```

## Connections and transactions

* `d/get-conn` reuses an open handle for the directory. `d/create-conn`
  creates an independent handle on the shared environment. Each environment
  serializes its writers and changes to native handles. Separate open
  stores can commit concurrently. Readers can run concurrently once they
  pin a read transaction. Close handles with `d/close` or `d/with-conn`.
* A transaction callback can read the previous committed snapshot through
  its parent connection. If a nested operation would wait for another
  store's lock, it throws with `:op :lifecycle-busy`. Run that operation
  outside the callback. Writes to different stores commit independently.
  Aborting the outer transaction cannot undo a nested commit elsewhere.
* `@conn` returns the last locally published immutable snapshot. `d/db` also
  checks for commits from other processes. Ordinary snapshots remain usable
  after a close. A view obtained through `d/with-db` is scoped to the callback.
* Use `(d/create-conn path schema {:snapshot-storage :disk})` for the
  experimental row store. This option applies to the open environment.
  Other handles can inherit the setting. Reopening defaults to `:memory`.
  On disk, DLMDB holds the latest state. Private files let old snapshots
  read evicted rows. This option requires an ordinary store without imported
  columns and still builds in-memory indexes. Use `(d/evict-rows! snapshot)`
  to clear decoded rows and `(d/row-stats snapshot)` to inspect the files.
  `(d/compact-rows! conn)` rewrites changed blocks at the current revision.
  The optional second argument `{:max-retired-bytes 67108864}` defers
  compaction with `:op :retention-limit` if it would leave more than 64 MiB
  in retired files across the process. Check `(d/row-stats)` before retrying.
* Bind `d/*sparse-fill*` to `true` around `d/fill-db` on a fresh or sparse disk
  store to persist revisioned EAV records. Supply explicit entity and reference
  IDs and declared attributes. Reads still materialize the current maps.
* `d/with-transaction` exposes a thread-bound write connection. Use that
  connection for nested writes. Call `d/abort-transact` on it to roll back.
  An exception leaving the body also rolls back. Explicit callbacks run once,
  so give them sufficient map space with `{:kv-opts {:mapsize 512}}` in MiB.
* `d/transact-async` and `d/transact-kv-async` order pending commits per
  handle. Closing a handle drains its writes. A callback runs after its commit.
* For ordinary on-disk stores, `{:wal? true}` enables the local `javelin.wal` journal
  with strict per-commit fsync. Recovery verifies frame checksums, contiguous
  sequence numbers and the applied marker. Named journaled databases require
  ASCII names. The journal has one process owner. Use
  `(d/txlog-watermarks (d/datalog-kv conn))` to inspect it.
* `d/open-kv` supports named databases, ordered scalar keys, EDN values,
  prepared reads, atomic updates and bounded scans in both directions.
  Give KV stores their own directory separate from Datalog stores.
  Opening a new database handle or dropping one can return `:dbi-busy`
  while a reader holds a cursor. A write that needs to grow the mapping
  can return `MDB_MAP_FULL` while a reader has it pinned. Retry after
  those reads finish. Closing the store prevents new work immediately.
  The native environment stays open until its last reader exits.

### Query subscriptions

Use `d/subscribe` when you need the same query at intervals. Pass a
live connection in place of the database you would pass to `d/q`.
If the query declares `:in`, put `$` first and supply the remaining
inputs in order. The query and input values stay fixed for the life
of the subscription.
This example uses the customer and order schema from [Build and run](#build-and-run).

```clojure
(def orders-for
  '[:find ?order ?total
    :in $ ?name
    :where [?order :order/customer ?customer]
           [?customer :customer/name ?name]
           [?order :order/total ?total]])

(d/with-conn [c (d/create-conn nil schema)]
  (d/transact! c [{:db/id 1 :customer/name "Jo"}
                  {:db/id 2 :order/customer 1 :order/total 42}])
  (let [orders (d/subscribe orders-for c "Jo")]
    (try
      (let [initial @orders]
        (d/transact! c [[:db/add 2 :order/total 50]])
        (d/transact! c [[:db/add 2 :order/total 60]])
        (assert (= initial @orders #{[2 42]}))
        (d/refresh! orders))
      (finally (d/close orders)))))
;; {:from 1 :to 3 :changed? true :result #{[2 60]}
;;  :removed #{[2 42]} :added #{[2 60]}}
```

The first answer is ready when `d/subscribe` returns. Treat the handle
as read-only. Dereferencing it reads the cache without checking the store.
A successful `d/refresh!` replaces the cache and returns a report.
Previously returned answers stay valid. After an ordinary query error,
the next refresh retries from the last successful revision. A failed
identity check closes a [filtered subscription](#authorized-reads).

* On a primary connection, `:from` and `:to` identify the two committed
  revisions. A second refresh without a commit returns the same revision
  for both.
* `:result` has the shape of a fresh `d/q` at the target revision.
  `:changed?` compares the answers. If the total went from 42 to 50 and
  back to 42 between polls on the primary, `:to` would advance with
  `:changed? false`.
* For a plain unordered set of variable tuples on that connection,
  `:added` and `:removed` give the net difference. Other shapes,
  including `pull`, `:with`, aggregates and ordered results, use the
  full answer. Changing the number of identical rows still counts as
  a change. For a collection returned as a vector, use `:order-by` to
  make the order predictable between refreshes.

#### Following totals by customer

An order for 42 and a second order for 42 should contribute 84. Use
`:with ?order` to count each sale once, including when the amounts are
equal. The same query works with `d/q` and `d/subscribe`.
This example groups by name. Include `?customer` in `:find` if two
customers can share a name.

```clojure
(def customer-totals
  '[:find ?name (count ?total) (sum ?total)
    :with ?order
    :where [?order :order/customer ?customer]
           [?customer :customer/name ?name]
           [?order :order/total ?total]
    :order-by ?name])

(d/with-conn [c (d/create-conn nil schema)]
  (d/transact! c [{:db/id 1 :customer/name "Jo"}
                  {:db/id 2 :order/customer 1 :order/total 42}
                  {:db/id 3 :order/customer 1 :order/total 42}])
  (let [totals (d/subscribe customer-totals c)]
    (assert (= [["Jo" 2 84]] @totals))
    (d/transact! c [[:db/add 3 :order/total 50]])
    (assert (= [["Jo" 2 92]] (:result (d/refresh! totals))
               (d/q customer-totals (d/db c))))))
```

Javelin can [maintain groups](../../doc/adr/0088-subscription-aggregates.md)
when a sale moves or its amount changes. If the change affects much of
the report, it can [rebuild the groups](../../doc/adr/0089-maintenance-budget.md).
You get the complete report either way.

#### Following a customer card

To follow an entity and its incoming references, put `pull` in the
query. For example, a change to order 2 changes Jo’s card even though
the customer record stays the same.

```clojure
(def customer-card
  '[:find (pull ?c [:customer/name {:order/_customer [:order/total]}]) .
    :in $ ?name
    :where [?c :customer/name ?name]])

(d/with-conn [c (d/create-conn nil schema)]
  (d/transact! c [{:db/id 1 :customer/name "Jo"}
                  {:db/id 2 :order/customer 1 :order/total 42}
                  {:db/id 3 :customer/name "Kai"}])
  (let [jo  (d/subscribe customer-card c "Jo")
        kai (d/subscribe customer-card c "Kai")]
    (d/transact! c [[:db/add 2 :order/customer 3]])
    [@jo (:result (d/refresh! jo)) (:result (d/refresh! kai))]))
;; [{:customer/name "Jo"  :order/_customer [{:order/total 42}]}
;;  {:customer/name "Jo"}
;;  {:customer/name "Kai" :order/_customer [{:order/total 42}]}]
```

The first card is Jo’s cached answer. Refresh removes the order from
Jo’s card and adds it to Kai’s. The reader checks the relationship at
both revisions to find everyone affected by the move. For a single
lookup at a fixed revision, use `(d/pull db pattern id)`.

#### A composed pull for a screen

For a screen with an order list, let the order component supply its
fields. Assemble the query once before subscribing. The following
definition gives the same `customer-card` as the example above.

```clojure
(def order-fields [:order/total])
(def card-fields [:customer/name {:order/_customer order-fields}])
(def customer-card
  {:find [(list 'pull '?c card-fields) '.]
   :in '[$ ?name]
   :where '[[?c :customer/name ?name]]})

(defn watch-card! [conn customer-name show!]
  (let [card (d/subscribe customer-card conn customer-name)]
    (show! @card)
    (d/listen! card (fn [report] (show! (:result report))))))
```

`(watch-card! c "Jo" show!)` sends the initial card to `show!` and
returns a subscription. Each [listener report](#listening-for-changes)
supplies the next complete card. Later calls run on a background worker,
so `show!` can queue a redraw on the UI thread. Call `d/close` on the
subscription when the screen closes. Include `:db/id` in `order-fields`
if the renderer uses entity IDs as keys.

On an eligible [nested pull](../../doc/adr/0082-nested-pull-sharing.md),
a price edit replaces the changed order and the path to the card.
The other orders keep their object identity. The subscription tracks
IDs internally even when a component only requests prices. When an
order moves to another customer, Javelin can [update the list in ID
order](../../doc/adr/0085-ordered-pull-membership.md) and reuse the
other order maps. Moving the first order shifts more entries than
moving the last. A callback receives the complete current card,
including `nil` if the customer is no longer visible.

[Incremental refresh](../../doc/adr/0076-incremental-pull-projections.md)
works with literal pull patterns over supported positive queries. A
result can have one row per root entity, including nested collections
of related entities. If the query orders rows, it must order by that
root ID alone to use this optimization. A scalar can have at most one
matching root. Other queries continue to run through `d/q`.

With a [live policy filter](#authorized-reads), the subscription can
also reuse children when it can trace the change from the reader's
[previous visible rows](../../doc/adr/0083-detached-view-transitions.md).
If a grant changes or the reader skips a view, the subscription can
rebuild from the current authorized data. The reader receives a
replacement only when the visible result changes.

#### Subscription lifetime and sharing

Close a subscription with `d/close` when you finish reading it. Closing
its connection also closes it. A closed handle dereferences to `nil`
and rejects refresh. Use `d/closed?` to distinguish a closed handle
from a live query whose answer is `nil`.

Two subscriptions to the same query with the same inputs on one
connection can [share an immutable answer](../../doc/adr/0079-shared-subscriptions.md).
If one reader saw 50 and another last saw 42, a refresh to 60 reports
different removals. Closing one leaves the other free to keep reading.
An oversized entry can [skip the shared cache](../../doc/adr/0092-subscription-resources.md).
Each reader still holds its own last answer until refresh or close.

Use one local primary connection or a [live policy filter](#authorized-reads).
Use ordinary queries for fixed snapshots, transactions and remote sources.
The [design record](../../doc/adr/0075-pull-based-subscriptions.md)
explains what the reader retains and when it recomputes an answer.

### Listening for changes

Read the initial answer from `@orders`. To receive subsequent changes,
attach one callback to the same subscription. This example uses
`orders-for` from [Query subscriptions](#query-subscriptions) and waits
for one report before closing the connection.

```clojure
(d/with-conn [c (d/create-conn nil schema)]
  (d/transact! c [{:db/id 1 :customer/name "Jo"}
                  {:db/id 2 :order/customer 1 :order/total 42}])
  (let [orders (d/subscribe orders-for c "Jo")
        changed (promise)]
    (assert (= #{[2 42]} @orders))
    (d/listen! orders (fn [report] (deliver changed report)))
    (d/transact! c [[:db/add 2 :order/total 60]])
    @changed))
;; {:from 1 :to 2 :changed? true :result #{[2 60]}
;;  :removed #{[2 42]} :added #{[2 60]}}
```

`d/listen!` returns the subscription. It checks for changes since the
last read, including writes between `d/subscribe` and `d/listen!`. It
skips the initial answer and any refresh that leaves the result unchanged.
The listener owns the cursor until close. A second listener or a manual
`d/refresh!` on that handle throws. Use a separate subscription for a
second reader.

Each local store shares [four background workers](../../doc/adr/0084-listener-scheduling.md)
across its listeners. A listener runs one callback at a time. Keep
callbacks short. If all four block, further deliveries wait for a slot.
The scheduler can [skip unrelated changes](../../doc/adr/0090-listener-dependencies.md)
for a query with known dependencies. A policy change can affect a
filtered reader even if the application data stays the same, so every
local write can trigger an access check for that reader.

If the callback is busy while the total changes from 60 to 65 to 70,
its next report can go straight from 60 to 70. A callback can transact
or call `d/close`. Closing cancels pending work and clears `@orders`.
A callback already given its report can finish. If a query or callback
throws, the listener closes its subscription. Catch errors inside the
callback when your application needs to handle them and keep listening.

Use this for live displays that can skip intermediate commits. Use
manual refresh for occasional reads or when another process writes
the database. The [delivery design](../../doc/adr/0080-subscription-delivery.md)
describes local wakeups and cancellation.

### Authorized reads

`d/filter` takes its lifetime from the first argument.

| Source | Second argument | What the next query sees |
| --- | --- | --- |
| `(d/db conn)` | A function of the snapshot and a datom | The selected facts at that revision, even after the connection closes |
| `conn` | A map containing a principal lookup ref | The facts allowed by the policies and assignments at the start of that read |

Jo manages the East branch. Each order has a sensitivity level and Jo
can read totals up to her clearance. The report below follows Jo when
she moves to West. A separate copy of the original totals stays fixed.

```clojure
(require '[javelin.core :as d])

(def sales-schema
  {:user/id        {:db/valueType :db.type/string :db/unique :db.unique/identity}
   :user/active?   {:db/valueType :db.type/boolean}
   :user/clearance {:db/valueType :db.type/long}
   :branch/manager {:db/valueType :db.type/ref :db/cardinality :db.cardinality/many}
   :order/branch   {:db/valueType :db.type/ref}
   :order/level    {:db/valueType :db.type/long}
   :order/total    {:db/valueType :db.type/long}
   :db/policies
   '{:order/read-total
     {:read [?order :order/total ?amount]
      :in [$ ?manager]
      :where [[?manager :user/active? true]
              [?branch :branch/manager ?manager]
              [?order :order/branch ?branch]
              [?manager :user/clearance ?clearance]
              [?order :order/level ?level]
              [(>= ?clearance ?level)]]}}})

(def sales '[:find (sum ?amount) . :with ?order
             :where [?order :order/total ?amount]])

(d/with-conn [conn (d/create-conn nil sales-schema)]
  (d/transact! conn [{:db/id 1 :user/id "u17" :user/active? true :user/clearance 1}
                     [:db/add 10 :branch/manager 1]  ;; East
                     {:db/id 21 :order/branch 10 :order/level 1 :order/total 42}
                     {:db/id 22 :order/branch 10 :order/level 2 :order/total 90}
                     {:db/id 23 :order/branch 11 :order/level 1 :order/total 75}])
  (let [totals (d/filter (d/db conn) (fn [_ fact] (= :order/total (:a fact))))
        jo     (d/filter conn {:principal [:user/id "u17"]})
        report (d/prepare-q jo sales)
        updates (d/subscribe sales jo)]
    (try
      (assert (= 42 (d/q sales jo)))
      (d/transact! conn [[:db/retract 10 :branch/manager 1]
                         [:db/add 11 :branch/manager 1]  ;; West
                         [:db/add 23 :order/total 80]])
      (assert (= 80 (report [])))
      (assert (= 80 (:result (d/refresh! updates))))
      (d/transact! conn [[:db/add 1 :user/active? false]])
      (assert (empty? (d/datoms jo :eav)))
      (assert (= (d/q sales jo) (:result (d/refresh! updates))))
      (assert (= 207 (d/q sales totals)))
      (finally (d/close jo)))))
```

The host supplies the database and Jo's entity ID to `:in`. The name
`?manager` is local to this policy. Only facts matching `:read` become
visible. Jo can use the report without seeing the assignments, levels
or clearance that the policy uses. Each policy grants its own matching
facts. An order outside every grant contributes nothing to the sum.

The snapshot predicate runs in trusted code with access to the entire
input snapshot. Here it selects **all three** initial order totals.
Keep that snapshot and the base connection in the application. Give the
report only the live source. Closing it also retires prepared reads
through it and leaves the base connection open.

Keep the subscription in trusted code. Call `d/refresh!` before serving
each request so the reader checks Jo's identity and permissions against
the same snapshot as the orders. `@updates` is the last delivered value.
It performs no authorization check. Closing `jo` closes `updates` too.

For a live filter, use the full `:result` to replace what the user sees.
Even a plain relation omits `:added` and `:removed` because a removed
row could contain information the reader can no longer see. The report's
`:from` and `:to` count changes to this subscription's answer, starting
at zero. Writes that leave the answer unchanged leave that count alone.

For a live display you can [attach a listener](#listening-for-changes)
to the filtered subscription. If Jo moves branches during evaluation,
the worker discards the stale result and checks her access again.
Losing all grants can yield an empty answer. Losing the bound identity
closes the subscription. Closing the live filter cancels pending work.

Live reads use a single local database with in-memory indexes. Both
ordinary and [paged row snapshots](../../doc/adr/0091-paged-subscriptions.md)
support filtered subscriptions. For paged rows use
`(d/create-conn path schema {:snapshot-storage :disk})`. The selected
facts and current answer still take memory. Keep a handle across reads
and close it when the session ends. Two readers can [share the visible
indexes](../../doc/adr/0061-policy-reuse.md) on one connection when
Javelin can verify that their permissions match. Each reader still
needs its own handle and prepared queries. See the [design record](../../doc/adr/0060-filtered-databases.md)
for policy syntax, supported sources and limits.

If several transactions commit between reads, Javelin can [refresh
affected rows together](../../doc/adr/0063-committed-changes.md).
The store records summaries for at most 32 revisions while a reader
needs them. A large edit can shorten that window. When a summary is
missing or a policy change can affect other rows, the reader rebuilds
its selection at the requested revision. A fixed snapshot keeps its
original facts in either case.

#### Tenant access

For a store per tenant, authenticate the user and check their membership
before selecting the connection from a trusted registry. Bind the stable
local user ID on that connection. Two stores can use the same user and
order IDs. A tenant switch requires a new handle and new prepared queries.
In the example, `:user/active?` is local to the tenant. Clearing it removes
access on the next operation, even when the branch assignment remains.
Every policy granting access must check membership. Only trusted writers
should be able to change these facts.

If tenants share a store, a user who belongs to two tenants needs a way
to select one of them. Bind a **membership** as the principal. Give each
user–tenant pair its own immutable, unique `:membership/id`. The host
verifies that the membership belongs to the signed-in user and the
requested tenant before passing it to `d/filter`. Here the manager
relation points to a membership. A branch belongs to one tenant
and an order belongs to one branch. The order inherits its tenant
through that branch.

```clojure
(def tenant-policies
  '{:order/read-total
    {:read [?order :order/total ?total]
     :in [$ ?membership]
     :where [[?membership :membership/active? true]
             [?membership :membership/tenant ?tenant]
             [?branch :branch/manager ?membership]
             [?branch :branch/tenant ?tenant]
             [?order :order/branch ?branch]]}})
```

Use this map as `:db/policies` and bind the membership with
`(d/filter conn {:principal [:membership/id "m17"]})`. Sharing
`?tenant` between the membership and the branch excludes orders on
another tenant's branch, even if the manager link is wrong. The writer
must enforce a single ownership path and authorize branch transfers.
Moving a branch changes the tenant of every order it owns. Javelin
does not insert tenant clauses into other grants or check the identity
of the caller.

### Saving search indexes

For a local on-disk Datalog connection, save after loading documents or
vectors. The operation takes the writer and returns the logical revision,
the attributes it saved and the total bytes in their encoded values.

```clojure
(def schema
  {:body {:db/valueType :db.type/string
          :db/fulltext true :db.fulltext/autoDomain true}
   :embedding {:db/valueType :db.type/vec}})

(d/with-conn [c (d/create-conn "catalog" schema {:wal? true :vector-opts {:dimensions 2}})]
  (d/transact! c [{:db/id 1 :body "Night Train" :embedding [1 0]}])
  (d/persist-search-indexes! c)
  (d/transact! c [[:db/add 1 :body "Night Bus"]]))

(def find-title
  '[:find ?e :in $ ?word :where [(fulltext $ :body ?word) [[?e _ _]]]])

(d/with-conn [c (d/get-conn "catalog")]
  [(d/q find-title @c "bus")
   (get-in (d/explain {} find-title @c "bus")
           [:selected-plan-alternative :index-origin])])
;; => [#{[1]} :generation]
```

The save leaves the Datalog revision unchanged. On a journaled store
it commits a new log record. It requires an ordinary writable connection
outside a transaction and at least one supported index. The standalone
lexical engine has separate storage.

Each later transaction marks the changed IDs once per saved attribute.
Another save replaces the bases and clears those markers. A vector graph
rebuild also replaces that attribute's base. On reopen, `:generation` means
Javelin loaded the saved index and applied changes from the current rows.
`:rows` means it built the index from facts. A failed validation falls
back to those facts. Save again to repair the stored copy. Changing stored
options or importing a new column group clears the saved indexes.

See the [design](../../doc/adr/0022-persistent-search-indexes.md) and
[reopen timings](../../benchmarks/search/README.md) for the tradeoffs.

### Rebuilding vector graphs

By default, a transaction rebuilds a graph when the number of pending
vector changes exceeds the larger of 64 and one quarter of the graph's
node count. A large update can hold the writer for the whole build.
Set `:rebuild :deferred` on a local connection to control when that work
runs. The option applies to all vector attributes in the store.

```clojure
(def nearest
  '[:find ?e :where [(vec-neighbors $ :v [0 0] {:top 1}) [[?e _ _]]]])

(d/with-conn [c (d/create-conn "vectors" {:v {:db/valueType :db.type/vec}}
                  {:wal? true :vector-opts {:dimensions 2 :rebuild :deferred}})]
  (d/transact! c (mapv (fn [id] {:db/id id :v [id 0]}) (range 1 81)))
  (when (get-in (d/explain {} nearest @c)
                [:selected-plan-alternative :rebuild-needed?])
    (d/rebuild-vector-index! c :v))
  (d/persist-search-indexes! c)
  (d/transact! c [[:db/add 2 :v [0 0]]])
  (let [job (future (d/rebuild-vector-index! c :v))]
    (d/transact! c [[:db/retractEntity 1]])
    @job
    (d/q nearest @c)))
;; => #{[2]}
```

The first rebuild turns the loaded vectors into a graph before saving
it. The later rebuild runs on the future's thread. Keep the connection
open until it finishes. You can rebuild at any delta size. Inspect
`:delta-count` and `:rebuild-needed?` in the query plan to schedule
work. Deferred mode has no automatic worker. Until you run one, the
delta can grow to include every vector. Even approximate queries score
all live entries in that delta.

The result includes `:attribute`, `:source-revision`, `:revision` and
a `:status` describing what happened.

| Status | Meaning |
| --- | --- |
| `:published` | A replacement graph now serves the current rows. `:delta-count` counts changes it still needs to check exactly. |
| `:unchanged` | There were no pending changes when the call started. |
| `:stale` | Another rebuild or save replaced the base first. Inspect the latest plan before retrying. |

The call runs outside a transaction and requires an ordinary writable
connection. It changes no facts. If the attribute already has a saved
base, publishing a replacement also updates that base in DLMDB. See
[the benchmark](../../benchmarks/search/rebuild.md) for write pauses,
total time and journal growth.

### Bounded vector maintenance

Use `:rebuild :bounded` with a positive `:max-pending-edits` to cap
distinct pending IDs per vector attribute.

```clojure
(d/with-conn [c (d/create-conn "bounded-vectors" {:v {:db/valueType :db.type/vec}}
                  {:wal? true :vector-opts {:dimensions 2 :rebuild :bounded
                                            :max-pending-edits 100}})]
  (d/transact! c [{:db/id 1 :v [1 0]}])
  (d/vector-maintenance-status c :v)
  (d/rebuild-vector-index! c :v))
```

Inspect `:pending-edits` and `:building-attribute` with
`d/vector-maintenance-status`. A write exceeding the cap fails with
`:op :vector-backlog`; schedule maintenance and retry the transaction.
A transaction with more distinct new IDs than the cap must be split or
the cap increased. On the same open store, requests for the active
attribute return `:coalesced`. Requests
for another attribute return `:busy`. Neither queues follow-up work.
A failed build releases the gate for retry. A publication exceeding the
cap after rebasing returns `:stale` with `:reason :vector-backlog`.
Check the status again before retrying.

Small insertion and replacement windows repair the graph incrementally.
Deletions or windows exceeding half the base node count (with a minimum
threshold of 64) trigger a full rebuild. Maintenance runs on the calling
thread outside the writer. Approximate rankings may change after repair.
For saved indexes, small repairs can be stored as node records and
replayed on reopen. Full rebuilds and periodic checkpoints replace the
saved base. The chain is capped at 32 patches and 16 MiB of patch
payload, and each patch must be smaller than the full base. A published
receipt reports `:persistence :patch` or `:base`, `:graph-bytes` and
`:patch-depth`. See [ADR-0025](../../doc/adr/0025-incremental-vector-persistence.md)
and the [persistence benchmark](../../benchmarks/search/vector-persistence.md).

## Loopback service

The [server](../../src/javelin/server.jank) binds to `127.0.0.1` and
requires an authorization file. Keep the file private and outside the
store directory. The following example grants one account read and write
access to a single Datalog database. Replace the password before use.

```clojure
{"analyst" {:password "replace-this"
            :stores {"sales" {:type :datalog :allow #{:read :write}}}}}
```

```sh
script/jank run-main javelin.server -- ./stores 8898 ./users.edn
```

In another jank process, pass a loopback URI to the same API. Percent-encode
reserved characters in the user name and password. Use `:type :kv` for
named key-value stores and connect with `d/open-kv`.

```clojure
(d/with-conn [c (d/get-conn "javelin://analyst:replace-this@127.0.0.1:8898/sales" schema)]
  (d/transact! c [{:db/id 1 :customer/name "Jo"}])
  (d/with-db c (fn [db] (d/q '[:find ?name :where [?e :customer/name ?name]] db))))
```

The [client](../../src/javelin/remote_client.jank) exchanges EDN frames of
up to 16 MiB. Set `JAVELIN_REMOTE_TIMEOUT_MS` to control the default
timeout in milliseconds. Credentials travel in clear text. Use the
service only on a trusted local machine. `d/db` refreshes a view from
the server. `@c` returns the last fetched view or transaction report's
snapshot. A session retains up to 1,024 snapshots and 128 prepared queries.
Closing a session invalidates its views. Ordinary on-disk Datalog stores
record entity history and retired index keys. The server still materializes
the current database in memory. Binary pages and asynchronous remote writes
are unsupported.

## Column storage

The bulk path accepts single-valued and multivalued attributes. Strings,
longs, positive references, doubles and pairs of longs have canonical encodings.
The importer chooses a 32-bit or 64-bit width for each eligible column.
The [column commands](../../src/javelin/columns/cli.jank) build a snapshot
from a big-endian fact stream and tab-delimited schema, then prepare
optional reference indexes.

In `schema.tsv`, append `+` to a type code for `:db.cardinality/many`.
For example, use `s+` for a set of strings and `r+` for a set of references.
The other codes are `l+`, `d+` and `t+`. Supply one fact per distinct
value. The importer rejects repeated facts. `d/export-columns!` writes
the type and cardinality from the database schema automatically.

```sh
script/jank-import facts.bin schema.tsv ./columns
script/jank-prepare-ref-index ./columns
```

Use a new destination directory. Add `--force-wide` to the import command
for 64-bit values. Large inputs automatically use
[segmented columns](../../doc/adr/0051-segmented-columns.md). Allow space
on the destination volume for a temporary partition of the fact stream
alongside the output. The importer keeps all values for one entity and
attribute together and fails if they exceed the segment limits.

The optional `jank-ref-index/*.refs` files use jank's own
sorted posting format. Opening a snapshot without them works. Missing,
stale or corrupt posting files fall back to rebuilding postings in memory.

```clojure
;; Export an ordinary snapshot to a new column directory.
(d/export-columns! (d/db conn) "./columns")

(let [db (d/open-column-db "./columns")]
  (try
    (d/q '[:find (min ?n) :where [?e :customer/name ?n]] db)
    (finally (d/close-db db))))

;; Read the imported groups and subsequent commits at one revision.
(d/with-transactional-columns "./typed-store"
  (fn [db]
    (d/q '[:find (min ?n) :where [?e :customer/name ?n]] db)))
```

`d/with-transactional-columns` opens a read-only transaction. Realize all
results on the calling thread inside its callback. The
[IMDb JOB benchmark](../../benchmarks/JOB-bench/results/2026-12-12-jank-simd/README.md)
reads an unchanged base, so it borrows every column directly.

On a store receiving writes, the oldest native read limits
[page reuse](../../benchmarks/replication/retention.md). Finish the
callback before waiting for another request. For a stable revision across
calls, retain an ordinary `(d/db conn)` value. Opening another column
view can give you a newer revision.

For single-valued integer and reference edits, the reader can apply a complete
per-cell delta directly. Other changes require comparing saved entity
records with the imported columns. The reader borrows untouched ranges
and builds private pages for edited ranges, including page-local pools
for strings and tuples. Inspect `(:copy-stats view)` inside the callback.
The `:bytes` counter covers private values, bitmaps, pools and the
entity IDs and offsets of multivalued pages (`:owner-index-bytes`). Replacement
records, query results and working memory are additional. Values outside
the typed encoding use a merged scan through the general evaluator.

An open connection can commit while the callback reads its original
snapshot. If a write needs a larger DLMDB mapping, it returns
`MDB_MAP_FULL` while the reader holds the old mapping. Retry the write
after the callback returns. In-memory stores have a fixed capacity.
Choose `:mapsize` in MiB when opening them.

To admit a column directory, use `(d/fill-transactional-columns! conn path n)`
with the exact fact count and matching schema. Multiple admissions require
disjoint attributes and no intervening regular writes. Alternatively, bind
`d/*transactional-column-fill*` to `true` around `d/fill-db` to build and
admit a temporary snapshot from datoms. For a journaled import use the
ordinary connection. Keep it open throughout `d/with-transactional-columns`
so the reader can use the recovered database.

### Storage diagnostics

Call `(d/storage-stats conn)` on a local connection, replica, column
writer or KV store. A sample describes that open environment.

| Field | Meaning |
| --- | --- |
| `:map-bytes`, `:page-size` | Current mapping size and native page size, in bytes |
| `:last-txn` | Latest committed DLMDB transaction ID |
| `:high-water-pages`, `:high-water-bytes` | Committed address range, including free pages |
| `:remaining-pages`, `:remaining-bytes` | Unused tail available before the allocator's end boundary |
| `:borrowed-readers` | Local column scopes that prevent a remap, including entry and exit |
| `:active-column-readers` | Active column reads, including internal query leases |
| `:oldest-column-txn`, `:oldest-column-revision` | Oldest tracked native transaction and its logical revision |
| `:oldest-column-age-ms` | Elapsed milliseconds for that read, measured with a monotonic clock |

The three oldest-reader fields are `nil` when idle. These counts exclude
ordinary retained snapshots and readers in other processes. DLMDB may
reuse pages below the high-water mark. The tail alone cannot predict
how many more writes will fit.

### Checkpoints and recovery

Use a local journaled Datalog connection, column writer or KV handle.
Each output path must be new. The source, checkpoint directory, exported
file and recovered database are independent.

```clojure
(d/with-conn [conn (d/create-conn "./live" {:score {:db/valueType :db.type/long}}
                                  {:wal? true})]
  (d/transact! conn [[:db/add 1 :score 10]])
  (d/checkpoint! conn "./base")
  (d/transact! conn [[:db/add 1 :score 11]])
  (d/export-journal! conn "./base" "./changes.wal"))

(d/restore-checkpoint! "./base" "./changes.wal" "./restored")
(d/with-conn [conn (d/get-conn "./restored")]
  (assert (= 11 (:score (d/entity @conn 1)))))
```

The default checkpoint contains a compact DLMDB image. Pass
`{:format :blocks}` to store the image in checksummed files of up to
8 MiB each. Both formats include the catalog, imported columns, private
pages that have been compacted and the applied journal position. A writer
that needs to grow the map during the copy can receive `MDB_MAP_FULL`.

Keep the checkpoint and its sealed export together. The export's
`:through` value identifies the last included physical commit. Later
writes require a new export. Restore checks the complete range and
publishes the destination only after replay succeeds. Use the export
file here, since a live journal can still be growing.

`(d/rotate-journal! conn "./base")` verifies the checkpoint, pauses
commits while it writes the suffix and replaces the live journal.
The receipt's `:archive` path retains the old file. Rotation never
deletes archives. To reclaim one, first confirm that no reader, older
backup or replica needs it. Javelin cannot track external users.

```clojure
(d/with-conn [conn (d/get-conn "./live")]
  (let [{:keys [archive]} (d/rotate-journal! conn "./base")]
    (d/export-journal! conn "./base" "./after-rotation.wal")
    (d/retire-journal! conn "./base" "./after-rotation.wal" archive)))
```

Export after rotation so the sealed file covers every commit through the
archive's last entry. Keep the checkpoint, export and live directory
stable during retirement and allow space for a temporary restore. Javelin
syncs the backup, restores it into scratch space and checks continuity
through the live commit before unlinking the named archive. A successful
call returns `:status :retired` and the archive's final LSN in `:through`.
Retrying after removal returns `:status :already-retired`. Keep the
checkpoint and sealed export for recovery.

The journal format now requires a persistent store identity and a
chain of commit checksums. Earlier development journals lack these
fields and cannot be opened by this build. An established journal
cannot be disabled by reopening with `{:wal? false}`.

### Local read replicas

Start with a local journaled Datalog connection. Give the checkpoint
and the replica separate, unused paths. Both `:copy` and `:blocks`
checkpoints work. Bootstrap installs a persistent read-only marker.
Use `d/open-replica` to reopen that directory, including after a crash.

```clojure
(d/with-conn [primary (d/create-conn "./scores" {:score {:db/valueType :db.type/long}}
                                     {:wal? true})]
  (d/transact! primary [[:db/add 1 :score 10]])
  (d/checkpoint! primary "./scores-base" {:format :blocks})
  (d/bootstrap-replica! "./scores-base" "./scores-reader")
  (d/with-conn [reader (d/open-replica "./scores-reader")]
    (let [before (d/db reader)
          report (d/transact! primary [[:db/add 1 :score 11]])
          required (:revision (:db-after report))]
      (let [receipt (d/sync-replica! reader primary)]
        (assert (= :incremental (:refresh receipt)))
        (assert (= 1 (:changed-rows receipt))))
      (d/trim-replica! reader)
      (assert (= 10 (:score (d/entity before 1))))
      (assert (= 11 (:score (d/entity (d/replica-db reader required) 1))))
      (println (d/replica-status reader)))))
```

Call `d/sync-replica!` whenever the reader should advance. A call
transfers up to 128 whole commits and 64 MiB of journal body by default.
Pass a third argument such as `{:max-commits 16 :max-bytes 8388608}`
to change those limits. If the next commit alone exceeds the budget,
the exception data includes `:op :journal-budget` and `:required-bytes`.
Retry with enough space for that commit. The receipt's `:caught-up?`
refers to the primary position captured for that call. A primary can
commit again before the call returns.

On a small map, you can ask the replica to pause while column readers
prevent resizing. For example, this call checks for 2 MiB of unused
space before appending new commits.

```clojure
(d/sync-replica! reader primary
  {:max-commits 32 :min-map-headroom-bytes (* 2 1024 1024)})
```

The same option works with `d/apply-replica-segment!`. It accepts a
nonnegative integer and defaults to zero, which skips the check. A
positive minimum applies only when a column reader prevents resizing
and the transfer has new work. The check reserves no space.

| Signal | What to do |
| --- | --- |
| `:op :replica-map-pressure` in `ex-data` | Finish the borrowed reads and retry on the same connection. The journal, watermarks and published snapshot are unchanged. |
| `MDB_MAP_FULL` during replay | Check `(:recovery-required? (d/replica-status reader))`. If true, finish the reads, close and reopen the replica to replay the durable suffix before pulling more work. |

A newer reader can still prevent resizing after the oldest one
finishes. The unused tail can stay small even when DLMDB has
[reusable pages](../../benchmarks/replication/pressure.md#when-the-check-pauses-too-early).
A large commit or a reader starting after admission can
[exhaust the map](../../benchmarks/replication/pressure.md#when-the-check-misses-a-failure)
despite a successful check.

The replica verifies and syncs all unseen frames before applying them.
One native transaction covers up to 16 journal commits or 8 MiB of
encoded frames. A larger individual commit runs alone. The applied
position can advance several times during a sync. Queries continue to
see the previous snapshot until the entire transfer is ready to serve.

The replica keeps its last verified primary journal offsets in memory.
The receipt's `:scanned-commits` counts primary commits read to locate
and fill the batch. After a warm sync, a 32-commit limit normally costs
32 reads. A byte limit can require one extra read to size the next
commit. An idle warm sync reads zero commits. Reopening either store,
rotating the primary journal or applying an independent segment can
require a new scan from the retained origin. Trimming the replica's
own journal leaves its primary offsets valid.

The sync receipt reports how the replica refreshed its immutable view.
Ordinary edits and [recognized column compactions](../../doc/adr/0020-replica-columns.md)
use `:refresh :incremental`. The replica checks each touched entity's
final replacement, looking in the new base if compaction folded it into
a page. The `:changed-rows` count excludes rows that returned to their
previous value. A transfer containing only a compaction can advance the
revision with zero changed rows. An empty sync or a proven duplicate
reports `:refresh :unchanged`.

Reopening builds a complete view. Schema changes, column imports, unknown
page changes, sparse stores and remote history require a full rebuild.
So does a transfer touching more than 32,768 distinct entity IDs or a
single compaction with more than 32,768 mutations. In these cases the
sync reports `:refresh :full` and omits the row count.

`d/replica-db` returns a snapshot at or beyond the requested revision or
immediately throws with `:op :replica-lag`, `:revision` and `:min-revision`
in the exception data. One journal entry can contain several transactions.
Compare logical revisions for reads and log sequence numbers (LSNs) for
transfer progress.

| Field in `d/replica-status` | Meaning |
| --- | --- |
| `:revision` | Logical revision visible to queries |
| `:received-lsn` | Last complete commit appended to the local journal |
| `:durable-lsn` | Last commit covered by a successful journal sync |
| `:applied-lsn` | Last commit applied to DLMDB with its replay marker |
| `:served-lsn` | Last commit included in the published snapshot |

If `:recovery-required?` is true, close and reopen the replica to replay
the durable suffix. If rotation removed required history, sync reports
`:op :journal-gap`. Apply a trusted, contiguous sealed export with
`(d/apply-replica-segment! reader "./changes.wal")` or bootstrap a new
directory from a newer checkpoint.

Call `(d/trim-replica! reader)` to reclaim the local journal through
the served LSN. It returns `:through`, `:before-bytes`, `:after-bytes`
and `:reclaimed-bytes`. The operation requires the durable, applied and
served positions to agree. It keeps the current database and pinned
views alive and leaves primary journals and backups alone. Schedule it
between syncs. A concurrent sync or trim reports `:op :replica-busy`.

The new journal retains the chain at the trim boundary. An export ending
there can still be recognized as a duplicate. An export crossing it can
advance the reader after its overlap is verified. An older export ending
before that boundary now produces `:op :journal-gap` because the proof
of its history has been retired.

The caller controls polling and retries. Use trusted local files.
Checksums detect damaged input and do not authenticate a sender.
Transfer limits cover journal bytes and commits. Standalone
`d/export-journal!` verifies the retained history it captures.
`d/sync-replica!` can resume at the last verified position.

### Editing a large import

When a process only needs to update existing entities, it can avoid
constructing the ordinary connection's full in-memory maps. With the schema
above and a three-fact export containing customer 1 and order 2, use a
fresh directory for the first call.

```clojure
(d/fill-columns-lazy! "./orders" schema "./columns" 3 {:wal? true})
(let [writer (d/open-column-writer "./orders")]
  (try
    (d/transact-columns! writer [[:db/add 2 :order/total 48]])
    (d/with-transactional-columns "./orders"
      (fn [view] (d/entity view 2)))
    (d/compact-columns-lazy! writer)
    (finally (d/close-column-writer! writer))))
```

Each batch is a vector of four-element `:db/add` or `:db/retract` forms.
Use existing positive entity IDs, declared attributes and literal values.
Pass one value per operation, even for a set. For example,
`[:db/retract 42 :film/tag "B"]` leaves all other tags in place.
Reference IDs must be positive and within the current ID range.
The receipt contains `:revision` and `:changed` (the number of affected
entities). Compaction is optional. Only one writer can hold the path.
Finish all borrowed reads before closing the writer or reopening the same
directory as an ordinary connection.

The optional fifth argument enables journaling on a fresh import.
`d/open-column-writer` follows the stored setting and replays committed
changes before returning. On a journaled store, keep the writer open
during borrowed reads. You can pass it directly to the checkpoint,
export, rotation and retirement operations above.

The writer requires a schema without unique keys, derived tuples,
full-text search, documents or vectors. Use the ordinary transaction
API for schema changes, entity creation, tempids, lookup refs and full
transaction reports.

### Inspecting query plans

For an ordinary snapshot of imported columns, `d/q` and
prepared queries can use the same typed execution paths as a borrowed
view. Check the selected method with `d/explain`. The explanation can include a
`:typed-fallback-reason` such as `:snapshot-not-current`. Passing an older
snapshot to `d/execute-prepared` preserves its results across writes.

## Prepared counts

Use the [comment and badge query](../../README.md#compiling-more-datalog-directly-to-jank)
as `pairs` with a typed STATS-CEB snapshot `db`. The scalar count includes
`?badge` in `:with` so each comment–badge pair contributes separately.

```clojure
(def prepared (d/prepare-q db pairs))
(d/execute-prepared prepared [1410445986])    ;; 10220614

(def report (d/explain {} pairs db 1410445986))
(def leaf (first (get-in report [:preferred-access-plan :branches])))
(select-keys leaf [:columns :cutoff :shape :implementation :cached?])
(:jank leaf)  ;; inspect the generated function form
```

Preparation records the argument positions for scalar integer comparisons.
Execution binds the values and checks the plan against the current column
layout. Pass a different open local view with
`(d/execute-prepared prepared view [cutoff])`. Use a borrowed view inside
its read callback. A closed view cannot supply data to a cached function.

The default `:generated` implementation selects a native loop emitted when
jank compiled the namespace. On the dynamic runtime, pass
`{:compile :jit}` to both calls to compile the same form
on the first cache miss. Standalone executables reject this option.
`d/explain` shows the selected branches without populating the cache.
Only the checked operation and reference width determine emitted code.
Query symbols, values and column addresses never enter the generated form.
Other branches retain the weighted executor and unsupported queries use
the general evaluator.

## Implementation and limits

| Area | Code and behavior |
| --- | --- |
| Import | [Ingestion](../../src/javelin/columns/ingest.jank) encodes datoms as a fact stream. [`javelin.columns`](../../src/javelin/columns.jank) defines the layout, imports the stream in two passes and opens immutable snapshots. |
| Column access | The [query source](../../src/javelin/columns/source.jank) provides scans, postings and cardinality estimates. [Transactional reads](../../src/javelin/columns/transactional.jank) borrow column groups from DLMDB and apply [overlays](../../src/javelin/columns/overlay.jank) for later writes. |
| Datalog | The [general evaluator](../../src/javelin/query.jank) handles input bindings, rules, expressions, joins, aggregates, ordering, windows, pull and projected counts. [Eligible joins and ordering](../../doc/adr/0028-bounded-general-joins.md) can use private disk spools. On typed columns the [tree planner](../../src/javelin/query/semijoin.jank) can compute [minima](../../src/javelin/query/reduce_tree.jank) and [join counts](../../src/javelin/query/count_tree.jank) without producing the full join. |
| Search | [Datalog search](../../src/javelin/search.jank) uses snapshot text indexes and scans documents. Vector search defaults to exact float32 squared L2. Set `:approximate? true` to request [HNSW](../../src/javelin/search/vector_index.jank). The [standalone lexical engine](../../src/javelin/search/lexical.jank) persists term postings in named KV databases. |
| Data operations | [Transactions](../../src/javelin/transaction.jank), [pull](../../src/javelin/pull.jank), [document operations](../../src/javelin/idoc.jank) and [text ranking](../../src/javelin/search/ranked_text.jank) run directly in jank. |
| Native interop | [DLMDB](../../src/javelin/lmdb.jank), [file mapping](../../src/javelin/columns/io.jank) and [journal I/O](../../src/javelin/wal_file.jank) use jank's C and C++ interop. The small raw adapters expose platform constants, errno and atomic publication. |

With `{:wal? true}`, compatible concurrent writes can
[share a durable commit](../../benchmarks/ycsb/batching.md#how-writes-share-a-commit).
A local `update-kv` callback may run on another submitting thread. It
retains the caller's dynamic bindings and runs once even if a resize
requires the storage engine to replay the write. Avoid relying on
thread identity inside a callback.

Typed grouped counts can [spill sorted runs to disk](../../doc/adr/0017-compiled-operators.md#group-memory-and-ordered-limits).
The group budget covers one reduction stage. Large joins in the general
evaluator and large returned relations can still require substantial memory.
Javelin does not use the USearch accelerator.

## Tests

```sh
script/test-jank --quick
script/test-jank --focus query
script/test-jank --changed --base HEAD
script/test-jank --full --jobs 2
```

`--quick` executes the transaction, index-build, query and semijoin checks
and the generated compiler scenarios (including their checked-in transition
fixture). The first run compiles two AOT executables. Subsequent runs reuse
those executables and run all selected assertions again. Engine and macro
changes invalidate the compiled executable. The scenario executable also
accepts a new seed or replay file without recompiling. `--jit` exercises the
same quick selection through jank's JIT compiler. Cold compilation and any
engine-source change can take minutes, so `--focus NAME --jit` is useful for
a single check immediately after changing engine code. Use `--quick --watch`
for repeated checks with the selected compiled inputs unchanged.

`--full` is the default and runs the entire historical regression inventory,
including all JIT compiler plan and execution checks, the expanded generated
cases, on-disk fixtures and separate-process tests. Only reviewed,
namespaced checks with no arguments or global overrides share a JIT process.
`--isolated` runs these checks separately for diagnostics. The signed bounds
check always uses an ahead-of-time build. Use `--jobs` to limit concurrent groups.
The default is one worker.

`--changed` follows source namespace dependencies from the chosen Git revision
(`HEAD` by default) and includes staged, unstaged and untracked changes. It
always selects the compiler plans, generated properties and scenarios,
JIT/AOT kernel checks and other correctness sentinels. Removed modules,
runner changes and unrecognized inputs select the full inventory. Core
namespace edits can select most of the suite. Use
`--list` with any selection to inspect its exact tests and process groupings.
`--focus` selects one named test and can be repeated. `--watch` reruns the
requested selection after source or test edits, checking the compilation
cache again each time. Bare `--watch` uses quick mode.

```sh
script/test-jank --focus compiler_properties --seed 1701 --cases 6
script/test-jank --stress --focus compiler_properties
script/test-jank --focus compiler_scenarios --cases 10
script/test-jank --focus compiler_scenarios --replay /path/to/replay.edn
script/test-jank --focus compiler_properties --replay /path/to/failure.edn
script/test-jank --stress --recovery-binary target/jank/recovery/recovery-driver
```

Stress mode runs the compiler properties on at least 100 disk seeds and the
scenario generator on 10 full-cross seeds by default. A compiled recovery
binary adds the abrupt process-exit driver. Build it with
`script/build-jank-benchmark recovery`. Stress can be narrowed with `--focus`.
The negative controls in [mutations.py](../../test/jank/mutations.py) exercise
isolated copies of the source with deliberate faults.

Logs, isolated compiler artifacts and failure replay files are recorded in
`target/jank/testing` by default. Use `--build-root` for an independent cache
and log tree. Successful temporary database stores are removed. Each test
must emit its own success marker and pass the process exit check, even on an
AOT cache hit. To check only the runner's scheduling, selection and cache
contracts without starting jank, run
`python3 -m unittest discover -s test/runner`.
[Measured local runner timings](../../benchmarks/testing/M50/README.md)
record cold and cached costs and the scope of the comparisons.

The suite uses temporary stores and ephemeral loopback sockets. A C++17
compiler builds the [reference importer](../../test/reference/columns/import.cpp)
to check the column files byte for byte. The suite runs all 113 JOB queries
on small [fixtures](../../test/reference/job/README.md) and compares the
results with saved Datalevin JVM answers.
The default run needs neither a JVM nor an IMDb download.

To regenerate those answers, point `--jvm-root` at a compiled Datalevin
checkout with the JOB query registry. The bundled answers came from
revision `cf77b26e`. Use a fresh file for `--corpus`.

```sh
python3 test/jank/job.py --jvm-root ../datalevin --corpus target/jank/fixture.edn --oracle-only
script/test-jank --job-corpus target/jank/fixture.edn
```

Compiler coverage includes [reviewable physical plan fixtures](../../test/reference/compiler-plans/README.md)
and [generated query comparisons](../../test/jank/compiler_properties.jank).
The plan test separately checks the operators that run and the expected
fallbacks. The generated cases check the answers against a relational oracle.

The [JOB guide](../../benchmarks/JOB-bench/README.md) covers the full IMDb
snapshot and the four-engine charts. The [STATS-CEB guide](../../benchmarks/stats-ceb/README.md)
shows how to verify all 146 join counts against the published answers.
