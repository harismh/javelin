(ns writes
  "The same synchronous transactions and post-run checks on both primaries."
  #?(:jank (:include "time.h" "unistd.h"))
  (:require [clojure.string :as str]
            #?(:clj [datalevin.core :as d] :jank [javelin.core :as d])
            #?(:clj [datalevin.kv :as kv])))

(def schema {:row/key {:db/valueType :db.type/long :db/unique :db.unique/identity}
             :row/score {:db/valueType :db.type/long}
             :row/parent {:db/valueType :db.type/ref}})

(defn check! [condition message]
  (when-not condition (throw (ex-info message {}))))

(defn nanos []
  #?(:clj (System/nanoTime)
     :jank (let [t (cpp/timespec)]
             (check! (cpp/== 0 (cpp/clock_gettime cpp/CLOCK_MONOTONIC (cpp/& t))) "Clock failure")
             (long (cpp/+ (cpp/* (cpp/int64_t (.-tv_sec t)) 1000000000) (.-tv_nsec t))))))

(defn emit! [& fields] (println (str/join "," fields)))

(defn open-primary [path]
  (d/create-conn path schema
    (merge {:wal? true :kv-opts {:mapsize 1024}}
           #?(:clj {:wal-durability-profile :strict :cache-limit 0 :background-sampling? false}
              :jank {}))))

(defn seed! [conn rows]
  (doseq [batch (partition-all 128 (range 1 (inc rows)))]
    (d/transact-ack! conn
      (mapv (fn [e] {:db/id e :row/key e :row/score 0 :row/parent 1}) batch)))
  ;; The first measured write replaces the last warm-up value.
  (dotimes [i 256]
    (d/transact-ack! conn [[:db/add 1 :row/score (- (inc i))]])))

(defn- parent [e lap] (+ 2 (mod (+ e lap) 63)))

(defn inputs [rows n]
  ;; Each lap changes both attributes, even when the working set wraps.
  (mapv (fn [i]
          (let [e (inc (mod i rows))]
            [[:db/add e :row/score (inc i)] [:db/add e :row/parent (parent e (quot i rows))]]))
        (range n)))

(defn- wait-until! [deadline]
  (loop []
    (let [left (- deadline (nanos))]
      (when (pos? left)
        #?(:clj (java.util.concurrent.locks.LockSupport/parkNanos (long left))
           :jank (cpp/usleep (cpp/uint32_t (min 500000 (inc (quot left 1000))))))
        (recur)))))

(defn write-scheduled! [conn requests completed rate after-ack]
  ;; Absolute deadlines keep slow calls in the queue. Never reset the clock
  ;; or discard a request when the writer falls behind the offered rate.
  (let [origin (nanos)
        samples (mapv (fn [i]
                        (let [form (nth requests i)
                              ;; Plain * can narrow this product to 32 bits in jank AOT.
                              _ (when rate (wait-until! (+' origin (quot (*' i 1000000000) rate))))
                              start (nanos)
                              _ (d/transact-ack! conn form)
                              end (nanos)]
                          (when after-ack (after-ack (inc i)))
                          (reset! completed (inc i))
                          [start end]))
                      (range (count requests)))]
    (when rate (emit! "schedule" origin rate))
    samples))

(defn write-all! [conn requests completed rate]
  (write-scheduled! conn requests completed rate nil))

(defn verify! [conn rows n]
  (let [marks (#?(:clj kv/txlog-watermarks :jank d/txlog-watermarks) (d/datalog-kv conn))
        query '[:find ?key ?score ?parent
                :where [?e :row/key ?key] [?e :row/score ?score] [?e :row/parent ?parent]]
        result (set (d/q query @conn))]
    (check! (and (:wal? marks) (pos? (:last-committed-lsn marks))
                 (>= (:last-durable-lsn marks) (:last-committed-lsn marks))
                 #?(:clj (and (:write-path-enabled? marks) (= :strict (:durability-profile marks)))
                    :jank true)) "Primary WAL is behind")
    (check! (= rows (count result)) "Unexpected row count")
    (doseq [i (range 1 (inc rows))]
      (let [lap (when (<= i n) (quot (- n i) rows))]
        (check! (contains? result (if lap [i (+ i (* lap rows)) (parent i lap)] [i 0 1]))
                "Incorrect primary row")))))

(defn report! [samples]
  (doseq [[start end] samples] (emit! "write" start end))
  (emit! "verified" (count samples)))
