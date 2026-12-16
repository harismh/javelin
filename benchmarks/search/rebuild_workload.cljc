(ns rebuild-workload
  "Measure a vector batch and independent single-row writes during graph replacement."
  #?(:jank (:include "time.h" "unistd.h" "filesystem"))
  (:require [clojure.string :as str]
            #?(:jank [javelin.core :as d] :clj [datalevin.core :as d])))

(defn check! [ok message]
  (when-not ok (throw (ex-info message {}))))

(defn nanos []
  #?(:clj (System/nanoTime)
     :jank (let [t (cpp/timespec)]
             (check! (cpp/== 0 (cpp/clock_gettime cpp/CLOCK_MONOTONIC (cpp/& t))) "Clock failure")
             (long (cpp/+ (cpp/* (cpp/int64_t (.-tv_sec t)) 1000000000) (.-tv_nsec t))))))

(defn- wal-size [path]
  #?(:clj 0
     :jank (long (cpp/std.filesystem.file_size
                   (cpp/std.filesystem.path (cpp/cast cpp/std.string (str path "/javelin.wal")))))))

(def schema {:embedding {:db/valueType :db.type/vec :db/noindex true}
             :tag {:db/valueType :db.type/long :db/noindex true}})

(defn- options [rebuild!]
  #?(:clj {:wal? true :wal-durability-profile :strict :background-sampling? false
           :vector-opts {:dimensions 8 :metric-type :euclidean}}
     :jank {:wal? true :vector-opts (cond-> {:dimensions 8} rebuild! (assoc :rebuild :deferred))}))

(defn- embedding [id]
  (mapv (fn [factor] (double (mod (* id factor) 65537))) [1 19 47 113 283 701 1741 4357]))

(defn- doc [e changed?]
  {:db/id e :embedding (embedding (if changed? (+ 32000 e) e))})

(defn- seed! [c n rebuild!]
  (d/transact! c (conj (mapv #(doc % false) (range 1 (inc n))) {:db/id (inc n) :tag 0}))
  #?(:jank
     (do
       (when rebuild! (rebuild! c))
       (check! (= n (count (get-in @c [:search-indexes :embedding :index :values])))
               "Expected a complete initial graph")
       (d/persist-search-indexes! c)))
  ;; Warm the exact same independent write path in both schedules.
  (doseq [i (range 1 11)]
    (d/transact! c [[:db/add (inc n) :tag (- i)]])))

(defn- probes! [c n ready go stop]
  (deliver ready true)
  @go
  (loop [i 1 samples []]
    ;; A single closed-loop client. Do not accumulate queued requests
    ;; behind a blocked update or count back-to-back catch-up writes.
    #?(:clj (Thread/sleep 4) :jank (cpp/usleep 4000))
    (if @stop samples
      (let [start (nanos)]
        (d/transact! c [[:db/add (inc n) :tag i]])
        (recur (inc i) (conj samples [start (nanos)]))))))

(defn- measure! [c path n batch probes? rebuild!]
  (let [ready (promise) go (promise) stop (atom false)
        worker (when probes? (future (probes! c n ready go stop)))]
    (when worker @ready)
    (try
      (let [before (wal-size path)
            start (nanos)
            _ (deliver go true)
            _ (d/transact! c batch)
            ack (nanos)
            edited (wal-size path)
            prepared (when rebuild! (rebuild! c))
            end (if rebuild! (nanos) ack)]
        (reset! stop true)
        (let [samples (if worker @worker [])]
          (when worker (check! (seq samples) "No competing write attempted"))
          {:samples samples :start start :end end
           :update (- ack start) :build (if rebuild! (- prepared ack) 0)
           :publish (if rebuild! (- end prepared) 0)
           :edit-bytes (- edited before) :total-bytes (- (wal-size path) before)}))
      (finally
        (reset! stop true)
        (when-not (realized? go) (deliver go true))
        (when worker @worker)))))

(defn- verify! [db n batch sample-count]
  (check! (= (if (zero? sample-count) -10 sample-count) (:tag (d/entity db (inc n))))
          "Lost an independent write")
  (doseq [{:keys [db/id embedding]} batch]
    (check! (= embedding (:embedding (d/entity db id))) "Wrong vector after batch"))
  (check! (= #{[1]} (d/q '[:find ?e :in $ ?v
                           :where [(vec-neighbors $ :embedding ?v {:top 1}) [[?e _ _]]]]
                         db (embedding 32001))) "Wrong nearest vector")
  #?(:jank
     (do
       (check! (= n (count (get-in db [:search-indexes :embedding :index :values])))
               "Missing graph nodes")
       (check! (empty? (get-in db [:search-indexes :embedding :index :delta]))
               "Replacement was deferred indefinitely")
       (check! (= 0 (get-in db [:search-generation :entries :embedding :edits]))
               "Unexpected saved delta"))))

(defn- emit! [& fields] (println (str/join "," fields)))

(defn- trial! [root n probes? rebuild!]
  (let [kind (if probes? "contended" "isolated")
        path (str root "/" kind)
        batch (mapv #(doc % true) (range 1 (+ 2 (quot n 4))))
        c (d/create-conn path schema (options rebuild!))
        result
        (try
          (seed! c n rebuild!)
          (let [id #?(:jank (get-in @c [:search-generation :entries :embedding :id]) :clj nil)
                r (measure! c path n batch probes? rebuild!)]
            #?(:jank (check! (not= id (get-in @c [:search-generation :entries :embedding :id]))
                             "Expected a new saved graph"))
            (verify! @c n batch (count (:samples r)))
            r)
          (finally (d/close c)))
        reopened (d/create-conn path schema (options rebuild!))]
    (try
      #?(:jank (check! (= :generation (get-in @reopened [:search-indexes :embedding :origin]))
                       "Reopen rebuilt the index from rows"))
      (verify! @reopened n batch (count (:samples result)))
      (finally (d/close reopened)))
    (let [{:keys [samples start end update build publish edit-bytes total-bytes]} result]
      (doseq [[a b] samples] (emit! "probe" (- a start) (- b start)))
      (emit! "verified" kind (count batch) (- end start) update build publish
             edit-bytes total-bytes (count samples)))))

(defn run-trials [root rows order rebuild!]
  (let [n (parse-long rows)]
    (check! (<= 256 n 32000) "Invalid row count")
    (doseq [probes? (case order "isolated" [false true] "contended" [true false])]
      (trial! root n probes? rebuild!))
    (println "REBUILD-OK")))
