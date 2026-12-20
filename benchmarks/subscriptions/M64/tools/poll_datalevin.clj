;; Ordinary Datalevin answers for exactly the M64 disk trace, with a separate
;; endpoint report clock and one unscored prime store per scored JVM.
(require '[datalevin.core :as d] '[datalevin.query.plan :as plan]
         '[clojure.edn :as edn] '[clojure.java.io :as io] '[clojure.set :as set])

(defn same! [expected actual label]
  (when-not (= expected actual)
    (throw (ex-info "Datalevin polling control mismatch"
                    {:where label :expected-count (when (coll? expected) (count expected))
                     :actual-count (when (coll? actual) (count actual))}))))
(defn timed [f]
  (let [start (System/nanoTime) result (f)] [result (- (System/nanoTime) start)]))

(defn stable-answer [kind answer]
  (if (= kind :union) (into #{} answer) answer))

(defn endpoint-report [kind before after]
  ;; Datalevin's SpillableSet implements disjoin via mutation. Copy both
  ;; endpoints into immutable Clojure sets before computing differences.
  (let [before (stable-answer kind before) after (stable-answer kind after)]
    (cond-> {:changed? (not= before after) :result after}
      (= kind :union) (assoc :added (set/difference after before) :removed (set/difference before after)))))

(defn study! [fixture trace directory scored?]
  (let [conn (d/create-conn directory (:schema fixture) {:wal? false})
        {:keys [kinds forms initial]} fixture]
    (try
      (doseq [batch (partition-all 512 (:initial-tx fixture))] (d/transact! conn (vec batch)))
      (let [initial-actual (mapv (fn [reader kind form expected]
                                   (let [[answer first-clock] (timed #(d/q form (d/db conn)))]
                                     (same! expected answer [:initial reader])
                                     (when scored? (prn {:stage :startup :reader reader :kind kind :first-ns first-clock}))
                                     (stable-answer kind answer)))
                                 (range) kinds forms initial)]
      (loop [steps trace previous initial-actual previous-expected initial]
        (when-let [{:keys [i phase batches receipts answers]} (first steps)]
          (let [write-ns (reduce + 0 (map-indexed
                                  (fn [ordinal tx]
                                    (let [[report elapsed] (timed #(d/transact! conn tx))
                                          actual (set (map (juxt :e :a :v :added) (:tx-data report)))]
                                      (same! (nth receipts ordinal) actual [i ordinal])
                                      (when scored? (prn {:stage :write :i i :ordinal ordinal :write-ns elapsed :facts (count actual)}))
                                      elapsed)) batches))
                clocks (mapv (fn [reader kind form before expected-before expected]
                               (same! expected-before before [:previous i reader])
                               (let [[actual elapsed] (timed #(d/q form (d/db conn)))
                                     _ (same! expected actual [:answer i reader])
                                     [report report-ns] (timed #(endpoint-report kind before actual))]
                                 (same! expected actual [:answer-after-report i reader])
                                 (same! (endpoint-report kind expected-before expected) report [:report i reader])
                                 (when scored?
                                   (prn {:stage :poll :i i :phase phase :reader reader :kind kind :poll-ns elapsed
                                         :report-ns report-ns :changed? (:changed? report)
                                         :added-count (count (:added report)) :removed-count (count (:removed report))}))
                                 [elapsed report-ns (:result report)]))
                             (range) kinds forms previous previous-expected answers)
                read-ns (reduce + (map first clocks))
                report-ns (reduce + (map second clocks))]
            (when scored? (prn {:stage :step :i i :phase phase :writes (count batches)
                                :write-ns write-ns :read-ns read-ns :report-ns report-ns
                                :service-ns (+ write-ns read-ns)
                                :report-service-ns (+ write-ns read-ns report-ns)}))
            (recur (rest steps) (mapv #(nth % 2) clocks) answers)))))
      (when scored? (prn {:stage :done :steps (count trace) :readers (count kinds)
                          :writes (reduce + (map (comp count :batches) trace))}))
      (finally (d/close conn)))))

(try
  (let [[replay directory] *command-line-args*
        [fixture & trace] (with-open [file (io/reader replay)] (doall (map edn/read-string (line-seq file))))]
    (study! fixture trace (str directory "/prime") false)
    (study! fixture trace (str directory "/score") true))
  (finally (plan/shutdown-pipe-thread-pool!) (shutdown-agents)))
