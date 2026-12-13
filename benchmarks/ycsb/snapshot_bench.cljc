(ns snapshot-bench
  "Hold the data, query and key sequence fixed while varying how we obtain the DB."
  (:require [clojure.string :as str]
            [ycsb-bench :as y]
            #?(:jank [javelin.core :as d] :clj [datalevin.core :as d])
            #?(:jank [javelin.edn :as edn] :clj [clojure.edn :as edn])
            #?(:clj [datalevin.kv :as kv])
            #?(:clj [datalevin.query.plan :as plan])))

(defn- read-loop [query acquire trace width id passes]
  ;; Stripe the concatenated trace across workers, including its remainder.
  ;; Sample every 17th request within each worker's lane.
  (let [n (count trace)
        end (* passes n)]
    (loop [i id, sample-in 0, samples []]
      (if (>= i end)
        samples
        (let [[k expected] (nth trace (mod i n))
              t (when (zero? sample-in) (y/nanos))
              row (d/q query (acquire) k)
              ns (when t (- (y/nanos) t))]
          (when-not (= expected row)
            (throw (ex-info "Wrong projection" {:key k :offset i})))
          (recur (+ i width) (if t 16 (dec sample-in))
                 (if t (conj samples ns) samples)))))))

(defn- measure! [out query trace round width [path acquire] passes]
  (let [ready (atom 0) entered (promise) start (promise)
        jobs (mapv (fn [id]
                     (future
                       (when (= width (swap! ready inc)) (deliver entered true))
                       @start
                       (read-loop query acquire trace width id passes)))
                   (range width))]
    @entered
    (let [t (y/nanos)
          _ (deliver start true)
          times (mapv deref jobs)
          elapsed (- (y/nanos) t)
          label (str round "-" width "-" (name path))]
      ;; Profiles still collect samples inside the loop, but only timed
      ;; benchmark runs need to format them for offline verification.
      (when out
        (spit (str out "/" label ".ns") (str/join "\n" (mapcat identity times))))
      (y/log! "pass" label (* passes (count trace)) elapsed))))

(defn- check-store! [{:keys [size handle]} records]
  (let [marks (#?(:jank d/txlog-watermarks :clj kv/txlog-watermarks) handle)
        committed (:last-committed-lsn marks)]
    (when-not (and (= (size) records) (:wal? marks) (pos? committed)
                   (>= (:last-durable-lsn marks) committed))
      (throw (ex-info "Missing records or durable commits" {})))
    committed))

(defn -main [dir out repeats rounds worker-counts]
  (let [settings (edn/read-string worker-counts)
        profile (:profile settings)
        widths (if profile [profile] settings)
        base (edn/read-string (slurp (str dir "/base.edn")))
        rows (into {} base)
        trace (mapv (fn [[op k]]
                      (when-not (and (= :read op) (= 10 (count (get rows k))))
                        (throw (ex-info "Invalid workload C input" {:key k})))
                      [k (get rows k)])
                    (edn/read-string (slurp (str dir "/c-1-measured.edn"))))
        query (y/projection false)
        {:keys [conn put close] :as db} (y/open-datalog (str out "/store") false)]
    (try
      (doseq [batch (partition-all 100 base)] (put batch))
      (let [pinned (d/db conn)
            paths [[:pinned (fn [] pinned)] [:published (fn [] @conn)] [:fresh (fn [] (d/db conn))]]
            lsn (check-store! db (count base))]
        (doseq [r (range (inc (parse-long rounds)))
                w (if (odd? r) (reverse widths) widths)
                i (range 3)]
          (measure! (when-not profile out) query trace r w (nth paths (mod (+ r i) 3))
                    (if (zero? r) 1 (parse-long repeats))))
        (when-not (and (= lsn (check-store! db (count base)))
                       #?(:jank (= (:revision pinned) (:revision @conn) (:revision (d/db conn)))
                          :clj true))
          (throw (ex-info "Store changed during replay" {})))
        (y/log! "verified" (count base) (count trace) lsn))
      (finally (close)))))

#?(:clj
   (try (apply -main *command-line-args*)
        (finally (plan/shutdown-pipe-thread-pool!) (shutdown-agents))))
