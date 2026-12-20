;; Replay the M62 disk/128/union trace, using ordinary answers only.
(require '[datalevin.core :as d] '[datalevin.query.plan :as plan]
         '[clojure.edn :as edn] '[clojure.java.io :as io])

(defn same! [expected actual label]
  (when-not (= expected actual)
    (throw (ex-info "Datalevin polling control mismatch" {:where label :expected expected :actual actual}))))
(defn timed [f]
  (let [start (System/nanoTime) result (f)] [result (- (System/nanoTime) start)]))
(defn study! [fixture trace directory scored?]
  (let [conn (d/create-conn directory (:schema fixture) {:wal? false})]
    (try
      (doseq [batch (partition-all 512 (:initial-tx fixture))] (d/transact! conn (vec batch)))
      (let [[answer first-clock] (timed #(d/q (:form fixture) (d/db conn)))]
        (same! (:initial fixture) answer :initial)
        (when scored? (prn {:stage :startup :first-ns first-clock})))
      (doseq [{:keys [i phase batches receipts answer]} trace]
        (let [write-ns (reduce + 0 (map-indexed
                         (fn [ordinal tx]
                           (let [[report elapsed] (timed #(d/transact! conn tx))
                                 actual (set (map (juxt :e :a :v :added) (:tx-data report)))]
                             (same! (nth receipts ordinal) actual [i ordinal])
                             (when scored? (prn {:stage :write :i i :ordinal ordinal :write-ns elapsed :facts (count actual)}))
                             elapsed)) batches))
              [actual elapsed] (timed #(d/q (:form fixture) (d/db conn)))]
          (same! answer actual i)
          (when scored? (prn {:stage :poll :i i :phase phase :poll-ns elapsed :write-ns write-ns}))))
      (when scored? (prn {:stage :done :steps (count trace) :writes (reduce + (map (comp count :batches) trace))}))
      (finally (d/close conn)))))

(try
  (let [[replay directory] *command-line-args*
        [fixture & trace] (with-open [file (io/reader replay)] (doall (map edn/read-string (line-seq file))))]
    (study! fixture trace (str directory "/prime") false)
    (study! fixture trace (str directory "/score") true))
  (finally (plan/shutdown-pipe-thread-pool!) (shutdown-agents)))
