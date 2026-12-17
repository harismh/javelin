(ns sustained-vector
  #?(:jank (:include "time.h" "unistd.h" "stdio.h"))
  (:require [clojure.string :as str]
            #?(:jank [javelin.core :as d] :clj [datalevin.core :as d])))

(defn ns-now []
  #?(:clj (System/nanoTime)
     :jank (let [t (cpp/timespec)]
             (cpp/clock_gettime cpp/CLOCK_MONOTONIC (cpp/& t))
             (long (cpp/+ (cpp/* (cpp/int64_t (.-tv_sec t)) 1000000000) (.-tv_nsec t))))))

(defn pause! [us]
  #?(:jank (cpp/usleep (cpp/uint32_t us))
     :clj (java.util.concurrent.locks.LockSupport/parkNanos (* us 1000))))

(defn vector-at [seed]
  (mapv #(double (mod (+ (*' seed %) (quot (*' seed seed) %)) 8191))
        [3 19 47 113 283 701 1741 4357]))

(def ann '[:find ?e :in $ ?v :where
           [(vec-neighbors $ :embedding ?v {:top 10 :approximate? true}) [[?e _ _]]]])
(defn query [c v] (into #{} (map first) (d/q ann (d/db c) v)))
(defn emit [& xs] (println (str/join "," xs)))
(defn phase! [& xs]
  (apply emit xs)
  #?(:jank (cpp/fflush cpp/nullptr) :clj (flush)))
(defn elapsed [f] (let [start (ns-now)] (f) (-' (ns-now) start)))

(defn guarded [stage f]
  (try (f)
       (catch #?(:jank cpp/jank.runtime.object_ref :clj Throwable) e
         (phase! "failure" stage (pr-str e))
         (throw e))))

(defn -main [path rows-text rate-text seconds-text mode]
  (let [rows (parse-long rows-text) rate (parse-long rate-text) seconds (parse-long seconds-text)
        bounded? (#{"m11" "m11-reject" "m12" "m13"} mode) native? (not= mode "datalevin")
        schema {:embedding {:db/valueType :db.type/vec :db/noindex true}}
        opts #?(:clj {:wal? true :wal-durability-profile :strict :background-sampling? false
                      :vector-opts {:dimensions 8 :metric-type :euclidean}}
                :jank {:wal? true :vector-opts (if bounded?
                                                {:dimensions 8 :rebuild :bounded :max-pending-edits 64}
                                                {:dimensions 8 :rebuild :deferred})})
        c (d/create-conn path schema opts)
        seed (into {} (map (fn [e] [e (vector-at e)])) (range 1 (inc rows)))
        pending (fn [] #?(:clj 0 :jank (count (get-in (d/db c) [:search-indexes :embedding :index :delta]))))
        maintain! (fn [] #?(:clj :unsupported :jank (:status (d/rebuild-vector-index! c :embedding))))]
    (try
      (phase! "phase" "seed")
      (guarded "seed"
        (fn []
          (doseq [batch (partition-all 32 (sort-by key seed))]
            (d/transact! c (mapv (fn [[e v]] {:db/id e :embedding v}) batch))
            (when native? (maintain!)))))
      #?(:jank (d/persist-search-indexes! c))
      (phase! "phase" "live")
      (let [queries (mapv vector-at (range 1000000 1000016))
            start (ns-now)
            stop (+' start (*' seconds 1000000000))
            done (atom false)
            samples (atom [])
            maintenance (when (and native? (not= mode "m11-reject"))
                          (future (guarded "maintenance" (fn [] (loop [measurements []]
                                    (if @done measurements
                                      (if (>= (pending) 24)
                                        (let [a (ns-now) status (maintain!)]
                                          (recur (conj measurements [(-' (ns-now) a) status])))
                                        (do (pause! 1000) (recur measurements)))))))))
            reader (future (guarded "reader" (fn [] (loop [i (identity 0), measurements []]
                             (if (>= (ns-now) stop) measurements
                               (let [v (nth queries (mod i (count queries)))]
                                 (recur (inc i) (conj measurements (elapsed #(query c v))))))))))]
        (try
          (let [final (loop [i (identity 0), latest seed, writes [], high 0]
                        (let [deadline (+' start (quot (*' i 1000000000) rate))]
                          (if (>= deadline stop)
                            (do (reset! samples writes) (phase! "peak" high) latest)
                            (do
                              (loop []
                                (let [left (-' deadline (ns-now))]
                                  (when (> left 0) (pause! (min 10000 (inc (quot left 1000)))) (recur))))
                              (let [e (inc (mod i rows))
                                    v (vector-at (+' rows i 1))
                                    a (ns-now)
                                    status (try (d/transact! c [[:db/add e :embedding v]]) :ok
                                                (catch #?(:jank cpp/jank.runtime.object_ref :clj Throwable) e
                                                  (let [data (try (ex-data e) (catch #?(:jank :default :clj Throwable) _ nil))]
                                                    (if (= :vector-backlog (:op data)) :overload
                                                      (do (phase! "failure" "writer" (pr-str e)) (throw e))))))
                                    b (ns-now)]
                                (recur (inc i) (if (= status :ok) (assoc latest e v) latest)
                                       (conj writes [(-' a start) (-' b start) (name status)])
                                       (max high (pending))))))))
                _ (reset! done true)
                builds (when maintenance @maintenance)
                readings @reader
                recall! (fn [label]
                          (doseq [[ordinal v] (map-indexed vector queries)]
                            (let [score (fn [[e point]]
                                          [(reduce + (map (fn [a b] (let [x (- a b)] (* x x))) v point)) e])
                                  cmp (fn [[a e] [b f]] (if (= a b) (compare e f) (compare a b)))
                                  expected
                                  (try (into #{} (map second) (take 10 (sort cmp (mapv score final))))
                                       (catch #?(:jank :default :clj Throwable) _
                                         (throw (ex-info "Brute-force recall failed" {:query ordinal}))))
                                  actual
                                  (try (query c v)
                                       (catch #?(:jank :default :clj Throwable) _
                                         (throw (ex-info "ANN recall query failed" {:query ordinal}))))]
                              (emit label (count (filter expected actual))))))
                p (pending)
                _ (recall! "recall-before")
                a (ns-now)
                drain (when (and native? (pos? p)) (maintain!))]
            (emit "drain" p (pending) (-' (ns-now) a) (name (or drain :none)))
            (doseq [[duration status] builds] (emit "build" duration (name status)))
            (doseq [duration readings] (emit "read" duration))
            (doseq [row @samples] (apply emit "write" row))
            (recall! "recall")
            (doseq [[e v] final]
              (when-not (= v (:embedding (d/entity (d/db c) e)))
                (throw (ex-info "Wrong final vector" {:entity e}))))
            (emit "verified" (count final)))
          (finally (reset! done true) (when maintenance @maintenance) @reader)))
      (finally (d/close c)))))
