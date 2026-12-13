(ns steady-bench
  "Run the prepared YCSB operations continuously on one warm store per case."
  #?(:jank (:include "time.h"))
  (:require [clojure.string :as str]
            [ycsb-bench :as y]
            #?(:jank [javelin.edn :as edn] :clj [clojure.edn :as edn])
            #?(:clj [datalevin.query.plan :as plan])))

(defn- require! [ok message]
  (when-not ok (throw (ex-info message {}))))

(defn- cpu-ns []
  #?(:clj (.getProcessCpuTime
            ^com.sun.management.OperatingSystemMXBean
            (java.lang.management.ManagementFactory/getOperatingSystemMXBean))
     :jank (let [ts (cpp/timespec)]
             (require! (cpp/== 0 (cpp/clock_gettime cpp/CLOCK_PROCESS_CPUTIME_ID (cpp/& ts)))
                       "Cannot read process CPU time")
             (long (cpp/+ (cpp/* (cpp/int64_t (.-tv_sec ts)) 1000000000) (.-tv_nsec ts))))))

(defn- alternate [[op _ _ v :as request]]
  ;; Replaying the same update can turn a transaction into a no-op.
  (if (= op :update)
    (assoc request 3 (str (if (= "a" (subs v 0 1)) "b" "a") (subs v 1)))
    request))

(defn- lane! [db trace keys width id stride [start cpu-start] deadlines]
  ;; A lane keeps its cursor through warmup and all timed windows. Its
  ;; insert ordinals are disjoint even if another lane stops making progress.
  (let [size (count trace)]
    (loop [step 0, until (first deadlines), offset id, completed 0, writes 0
           sample-in 0, samples (transient []), windows []]
      (let [request (nth trace offset)
            op (first request)
            insert? (= op :insert)
            request (if insert? (assoc request 1 (nth keys (+ id (* width writes)))) request)
            sample? (and (pos? step) (zero? sample-in))
            t (when sample? (y/nanos))
            _ (y/execute! db request)
            end (y/nanos)
            samples (if sample? (conj! samples (- end t)) samples)
            completed (inc completed)
            writes (if (or insert? (= op :update)) (inc writes) writes)
            next-offset (+ offset width)
            offset (if (< next-offset size) next-offset id)]
        (if (< end until)
          (recur step until offset completed writes (if sample? (dec stride) (dec sample-in))
                 samples windows)
          (let [result (conj windows [completed writes (- end start) (- (cpu-ns) cpu-start)
                                      (persistent! samples)])
                next-step (inc step)]
            (if (= next-step (count deadlines))
              result
              (do
                (require! (< end (nth deadlines next-step)) "Worker missed an entire window")
                (recur next-step (nth deadlines next-step) offset completed writes
                       0 (transient []) result)))))))))

(defn- replay! [db trace keys width stride durations]
  (let [ready (atom 0) entered (promise) start (promise)
        worker (fn [id]
                 (when (= (swap! ready inc) width) (deliver entered true))
                 (let [[t cpu deadlines] @start]
                   (lane! db trace keys width id stride [t cpu] deadlines)))
        jobs (mapv (fn [id] (future (worker id))) (range width))]
    @entered
    (let [cpu (cpu-ns)
          t (y/nanos)]
      (deliver start [t cpu (vec (rest (reductions + t durations)))]))
    ;; Join all workers before closing their shared handle, including on error.
    (let [outcomes (mapv (fn [job]
                           (try @job (catch #?(:clj Throwable :jank :default) err {:failure err})))
                         jobs)]
      (doseq [result outcomes]
        (when-let [failure (:failure result)] (throw failure))
        (require! (= (count durations) (count result)) "Worker returned incomplete windows"))
      outcomes)))

(defn- audit-trace [workload trace keys jobs]
  (let [width (count jobs)
        n (quot (count trace) 2)
        turns (quot n width)
        ends (mapv last jobs)]
    (case workload
      :c []
      :e (vec (mapcat
                (fn [id]
                  (let [inserts (into [] (comp (map #(nth trace %)) (filter #(= :insert (first %))))
                                      (range id n width))]
                    (map (fn [i]
                           (assoc (nth inserts (mod i (count inserts))) 1 (nth keys (+ id (* i width)))))
                         (range (second (nth ends id))))))
                (range width)))
      ;; The last cycle of each lane includes its last write to every
      ;; touched field. Interleave those suffixes to preserve worker IDs
      ;; in the original audit. Prefix empty slots for partial cycles.
      (mapv (fn [i]
              (let [id (mod i width)
                    pos (+ (- (first (nth ends id)) turns) (quot i width))]
                (when (>= pos 0)
                  (nth trace (mod (+ id (* pos width)) (count trace))))))
            (range n)))))

(defn- run-case! [out api workload width base trace keys stride durations precomputed?]
  ;; Reads can wrap independently. Write replay and the final write audit
  ;; both rely on having a whole number of turns per worker in each half.
  (require! (and (pos-int? width) (<= width (count trace))
                 (or (= workload :c) (zero? (mod (quot (count trace) 2) width))))
            "Expected nonempty lanes and evenly divided write traces")
  (let [label (str (name api) "-" (name workload) "-" width)
        path (str out "/" label)
        scan? (= workload :e)
        {:keys [put size close lookup] :as db}
        (case api :kv (y/open-kv path) :datalog (y/open-datalog path scan? precomputed?))]
    (try
      (doseq [batch (partition-all 100 base)] (put batch))
      (require! (= (count base) (size)) "Load count mismatch")
      (y/log! "loaded" label (size))
      (let [jobs (replay! db trace keys width stride durations)]
        (doseq [id (range width)
                step (range (count durations))]
          (let [[ops writes wall cpu samples] (get-in jobs [id step])]
            (y/log! "lane" label id step ops writes wall cpu (count samples))))
        (spit (str path ".ns") (str/join "\n" (mapcat #(mapcat last %) jobs)))
        (let [history (audit-trace workload trace keys jobs)
              ;; Audit the original scalar keys independently of the replay trace.
              audit-db (if precomputed? (assoc db :lookup #(lookup [%])) db)
              [rows committed durable] (y/audit! audit-db base history width scan?)]
          (y/log! "verified" label rows committed durable)))
      (finally (close)))))

(defn- prepare-point-read [[op k :as request]]
  (require! (and (= op :read) (= 2 (count request)) (string? k)) "Expected a point read")
  [op [k]])

(defn -main [dir out settings]
  (let [[api workload widths stride durations precomputed?] (edn/read-string settings)
        _ (when precomputed?
            (require! (and (= api :datalog) (= workload :c)) "Input vectors require Datalog C"))
        read-input (fn [file] (edn/read-string (slurp (str dir "/" file ".edn"))))
        base (read-input "base")
        raw (read-input (str (name workload) "-1-measured"))
        ;; Only the query arguments are reusable. Every read still executes the
        ;; prepared query and checks the returned record inside the timed loop.
        requests (if precomputed? (mapv prepare-point-read raw) raw)
        ;; Keep each read at offset i on worker (mod i width), even when
        ;; the trace length is not divisible by the number of workers.
        trace (if (= workload :c) requests (into requests (map alternate requests)))
        keys (when (= workload :e) (read-input "insert-keys"))]
    (require! (= 10000 (count base) (count requests)) "Wrong base or trace length")
    (doseq [width widths]
      (run-case! out api workload width base trace keys stride durations precomputed?))
    (y/log! "complete" (count widths))))

#?(:clj
   (try (apply -main *command-line-args*)
        (finally (plan/shutdown-pipe-thread-pool!) (shutdown-agents))))
