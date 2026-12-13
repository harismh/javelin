(ns ycsb-bench
  "Replay one fixed trace on the embedded KV or Datalog API of either engine."
  #?(:jank (:include "time.h" "cstdio"))
  (:require [clojure.string :as str]
            #?(:jank [javelin.core :as d] :clj [datalevin.core :as d])
            #?(:jank [javelin.edn :as edn] :clj [clojure.edn :as edn])
            #?(:clj [datalevin.kv :as kv])))

(defn- check! [ok message]
  (when-not ok (throw (ex-info message {}))))

(defn nanos []
  #?(:clj (System/nanoTime)
     :jank (let [ts (cpp/timespec)]
             (check! (cpp/== 0 (cpp/clock_gettime cpp/CLOCK_MONOTONIC (cpp/& ts))) "Clock failure")
             (long (cpp/+ (cpp/* (cpp/int64_t (.-tv_sec ts)) 1000000000) (.-tv_nsec ts))))))

(defn log! [& fields]
  (println (str/join "," fields))
  #?(:clj (flush) :jank (cpp/fflush cpp/nullptr)))

(def options #?(:jank {:wal? true} :clj {:wal? true :wal-durability-profile :strict}))
(def attrs (mapv #(keyword "ycsb" (str "field" %)) (range 10)))
(def schema (assoc (zipmap attrs (repeat {:db/valueType :db.type/string :db/noindex true}))
                   :ycsb/key {:db/valueType :db.type/string :db/unique :db.unique/value}))

(defn projection [scan?]
  (let [fields (mapv #(symbol (str "?field" %)) (range 10))
        clauses (map (fn [attr var] ['?entity attr var]) attrs fields)]
    (if scan?
      {:find (into '[?key] fields) :in '[$ ?start ?limit]
       :where (into '[[?entity :ycsb/key ?key] [(>= ?key ?start)]] clauses)
       :order-by '[?key] :limit '?limit}
      {:find [fields] :in '[$ ?key]
       :where (into '[[?entity :ycsb/key ?key]] clauses)})))

(defn- replace-field [values index value]
  (check! (some? values) "Update of a missing key")
  (assoc values index value))

(defn open-kv [path]
  (let [h (d/open-kv path (assoc options :mapsize 4096))]
    (d/open-dbi h "records")
    (let [point (d/prepare-get-value h "records" :string :data)]
      {:put (fn [rows]
              (d/transact-kv h "records" (mapv (fn [[k vs]] [:put k vs #{:nooverwrite}]) rows)
                             :string :data))
       :lookup #(d/execute-prepared point %)
       :change #(d/update-kv h "records" %1 replace-field :string :data %2 %3)
       :page #(vec (d/get-first-n h "records" %2 [:at-least %1] :string :data))
       :size #(d/entries h "records")
       :handle h :close #(d/close-kv h)})))

(defn open-datalog [path scan? & [precomputed-inputs?]]
  (let [opts (merge options {:kv-opts {:mapsize 4096}}
                    #?(:clj {:cache-limit 0 :background-sampling? false} :jank {}))
        c (d/create-conn path schema opts)
        point (d/prepare-q @c (projection false))
        page (when scan? (d/prepare-q @c (projection true)))]
    {:put (fn [rows]
            (d/transact-ack! c (mapv (fn [[k vs]] (assoc (zipmap attrs vs) :ycsb/key k)) rows)))
     :lookup (if precomputed-inputs? #(d/execute-prepared point %) #(d/execute-prepared point [%]))
     :change #(d/transact-ack! c [[:db/add [:ycsb/key %1] (nth attrs %2) %3]])
     :page (fn [k n] (mapv (fn [row] [(first row) (subvec row 1)]) (d/execute-prepared page [k n])))
     :size #(d/count-datoms @c nil :ycsb/key nil)
     :conn c :handle (d/datalog-kv c) :close #(d/close c)}))

(defn- check-record! [fields]
  (check! (and (= 10 (count fields)) (every? #(and (string? %) (= 100 (count %))) fields))
          "Incomplete record"))

(defn execute! [{:keys [put lookup change page]} [op k a b]]
  (case op
    :read (check-record! (lookup k))
    :insert (put [[k a]])
    :update (change k a b)
    :rmw (do (check-record! (lookup k)) (change k a b))
    :scan (let [rows (page k a) ks (mapv first rows)]
            (check! (and (<= 1 (count ks) a) (= k (first ks))
                         (every? neg? (map compare ks (next ks)))) "Invalid inclusive scan")
            (doseq [[_ fields] rows] (check-record! fields)))))

(defn- replay! [db requests width]
  (let [pending (into {} (for [[op k] requests :when (= :insert op)] [k (promise)]))
        ready (atom 0) entered (promise) start (promise)
        worker (fn [id]
                 (when (= width (swap! ready inc)) (deliver entered true))
                 @start
                 (try
                   (loop [i id times []]
                     (if (>= i (count requests)) times
                       (let [[op k :as request] (nth requests i)
                             gate (get pending k)]
                         (when (and gate (not= op :insert)) (check! @gate "Failed insert"))
                         (let [t (nanos)
                               _ (execute! db request)
                               elapsed (- (nanos) t)]
                           (when (= op :insert) (deliver gate true))
                           (recur (+ i width) (conj times elapsed))))))
                   (catch #?(:clj Throwable :jank :default) err
                     (doseq [gate (vals pending)] (deliver gate false))
                     {:failure err})))
        jobs (mapv (fn [i] (future (worker i))) (range width))]
    @entered
    (let [t (nanos)
          _ (deliver start true)
          times (mapv deref jobs)
          elapsed (- (nanos) t)]
      (doseq [job times] (when-let [failure (:failure job)] (throw failure)))
      [elapsed (mapv #(get-in times [(mod % width) (quot % width)]) (range (count requests)))])))

(defn audit! [{:keys [lookup size page handle]} base requests width scan?]
  ;; Each worker executes its writes in program order. For a raced field,
  ;; the winning value must be a participating worker's final write to it.
  (let [rows (into (into {} base) (for [[op k vs] requests :when (= :insert op)] [k vs]))
        writes (reduce-kv (fn [m i [op k f v]]
                            (if (#{:rmw :update} op) (assoc-in m [k f (mod i width)] v) m))
                          {} requests)
        marks (#?(:jank d/txlog-watermarks :clj kv/txlog-watermarks) handle)
        committed (:last-committed-lsn marks)
        durable (:last-durable-lsn marks)]
    (check! (and (:wal? marks) (pos? committed) (>= durable committed)
                 #?(:clj (and (:write-path-enabled? marks) (= :strict (:durability-profile marks)))
                    :jank true)) "Missing durable WAL commits")
    (check! (= (count rows) (size)) "Incorrect final record count")
    (doseq [[k original] rows]
      (let [actual (lookup k) changed (get writes k)]
        (check! (if changed
                  (and (= 10 (count actual))
                       (every? (fn [f]
                                 (if-let [writers (get changed f)]
                                   (some #{(nth actual f)} (vals writers))
                                   (= (nth original f) (nth actual f)))) (range 10)))
                  (= original actual)) "Wrong final field value")))
    (when scan?
      (doseq [keys (partition-all 100 (sort (keys rows)))]
        (check! (= (mapv #(vector % (get rows %)) keys) (page (first keys) 100))
                "Incorrect final scan membership")))
    [(count rows) committed durable]))

(defn- run-case! [dir out base [api workload width phase]]
  (let [id (str (name workload) "-" width "-" (name phase))
        label (str (name api) "-" id)
        requests (edn/read-string (slurp (str dir "/" id ".edn")))
        scan? (= workload :e)
        path (str out "/" label)
        db (case api :kv (open-kv path) :datalog (open-datalog path scan?))]
    (try
      (let [t (nanos)]
        (doseq [batch (partition-all 100 base)] ((:put db) batch))
        (check! (= (count base) ((:size db))) "Initial record count mismatch")
        (log! "loaded" label (- (nanos) t)))
      (let [[elapsed times] (replay! db requests width)]
        (log! "elapsed" label elapsed)
        (let [[rows committed durable] (audit! db base requests width scan?)]
          (spit (str path ".ns") (str/join "\n" times))
          (log! "verified" label rows committed durable)))
      (finally ((:close db))))))

(defn -main [dir out]
  (let [base (edn/read-string (slurp (str dir "/base.edn")))
        cases (edn/read-string (slurp (str dir "/cases.edn")))]
    (doseq [spec cases] (run-case! dir out base spec))
    (log! "complete" (count cases))))
