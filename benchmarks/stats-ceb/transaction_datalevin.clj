;; Run with clojure -M:dev from Datalevin fc56446e. Read exactly the
;; same facts, schema, forms and transaction batches as the native driver.
(ns transaction-datalevin
  (:require [clojure.edn :as edn]
            [clojure.java.io :as io]
            [clojure.string :as str]
            [datalevin.core :as d]
            [datalevin.query :as q]
            [datalevin.query.cache :as cache]
            [datalevin.query.execute :as execute]
            [datalevin.query.plan :as plan]
            [datalevin.timeout :as timeout]
            [datalevin.util :as u])
  (:import [java.io BufferedInputStream DataInputStream]
           [java.lang AutoCloseable]))

(defn emit! [& fields]
  (println (str/join "," fields))
  (flush))

(defn load-facts! [conn data attrs]
  (let [file (io/file data "facts.bin")]
    (when-not (= (.length file) (* 4945922 17))
      (throw (ex-info "Unexpected fact count" {})))
    (with-open [in (DataInputStream. (BufferedInputStream. (io/input-stream file)))]
      (loop [left 4945922]
        (when (pos? left)
          (let [n (min 10000 left)
                datoms (vec (repeatedly n #(d/datom (.readLong in)
                                                    (attrs (.readUnsignedByte in))
                                                    (.readLong in))))]
            (d/fill-db @conn datoms)
            (recur (- left n))))))))

(defn commit! [conn step idx ops]
  (let [start (System/nanoTime)
        report (d/transact! conn ops)
        elapsed (- (System/nanoTime) start)
        effects (into #{} (map (juxt :e :a :v :added)) (:tx-data report))]
    (doseq [[op e a v] ops]
      (when-not (contains? effects [e a v (= :db/add op)])
        (throw (ex-info "Transaction missing requested effect" {:step step :batch idx :e e}))))
    (emit! "write" step idx (count ops) elapsed)))

(defn measure! [conn step run queries]
  (let [start (System/nanoTime)
        db @conn
        setup (- (System/nanoTime) start)]
    (emit! "view" step run setup (d/count-datoms db nil nil nil) (:max-tx db) "indexed")
    (doseq [{:keys [id query expected-count]} queries]
      (let [begin (System/nanoTime)
            result (binding [timeout/*deadline* (timeout/to-deadline 30000)]
                     (execute/count-plan* (cache/parsed-q query) [db]))
            elapsed (- (System/nanoTime) begin)]
        (when (and (zero? step) (not= result expected-count))
          (throw (ex-info "Wrong base result" {:id id :actual result :expected expected-count})))
        (emit! "query" step run id result elapsed)))))

(defn run-bench! [data changes store repeats & [mode]]
  (let [queries (edn/read-string (slurp (io/file data "queries.edn")))
        fixture (when (= "pages" mode) (edn/read-string (slurp changes)))
        stages (if fixture
                 [{:step 0 :total 0} {:step 1 :total (count (:edits fixture))}]
                 (edn/read-string (slurp (io/file changes "steps.edn"))))
        columns (mapv #(str/split % #"\s+") (str/split-lines (slurp (io/file data "schema.tsv"))))
        attrs (mapv #(edn/read-string (first %)) columns)
        schema (zipmap attrs (map (fn [[_ t]] {:db/valueType (case t "r" :db.type/ref "l" :db.type/long)})
                                  columns))]
    (when (.exists (io/file store))
      (throw (ex-info "Use a fresh database directory" {:store store})))
    (emit! "loading")
    (with-open [^AutoCloseable conn (d/create-conn store (merge schema (:schema fixture))
                                                  {:background-sampling? false})]
      (let [start (System/nanoTime)]
        (load-facts! conn data attrs)
        (when fixture (d/transact! conn (:initial fixture)))
        (emit! "ready" (- (System/nanoTime) start)))
      (binding [q/*cache?* false cache/*cache?* false u/*reservoir-sampling-seed* 396]
        (doseq [{:keys [step total batches]} stages]
          (emit! "step" step total)
          (when (and fixture (= step 1))
            (commit! conn step 1 (:edits fixture))
            (doseq [[op e a v] (:edits fixture)]
              (when-not (= (if (= :db/add op) [v] []) (mapv :v (d/datoms @conn :eav e a)))
                (throw (ex-info "Incorrect changed fact" {:entity e :attr a}))))
            (emit! "checked" step (count (:edits fixture))))
          (doseq [[i batch] (map-indexed vector batches)]
            (commit! conn step (inc i) (edn/read-string (slurp (io/file changes batch)))))
          (dotimes [run (inc (parse-long repeats))]
            (measure! conn step run queries))
          (emit! "end" step))))
    (emit! "done")))

(try
  (apply run-bench! *command-line-args*)
  (finally (plan/shutdown-pipe-thread-pool!) (shutdown-agents)))
