(ns steady-bench
  "Run the prepared YCSB operations continuously on one warm store per case."
  #?(:jank (:include "time.h"))
  (:require [clojure.string :as str]
            [ycsb-bench :as y]
            #?(:jank [javelin.core :as d])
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

(defn- field? [x]
  (and (string? x) (= 100 (count x))))

(defn- valid-fields? [a b c d e f g h i j]
  (and (field? a) (field? b) (field? c) (field? d) (field? e)
       (field? f) (field? g) (field? h) (field? i) (field? j)))

(defn point-reader
  "Bind a prepared input vector to the ten-field check, without fetching a result in advance."
  [{:keys [conn lookup]} mode]
  (case mode
    :vector
    (fn [input]
      (let [v (lookup input)]
        (and (= 10 (count v))
             (valid-fields? (nth v 0) (nth v 1) (nth v 2) (nth v 3) (nth v 4)
                            (nth v 5) (nth v 6) (nth v 7) (nth v 8) (nth v 9)))))
    :consume
    #?(:jank (let [query (d/prepare-q @conn (y/projection false) {:consume valid-fields?})]
               (fn [input] (d/execute-prepared query input)))
       :clj (throw (ex-info "The JVM driver returns vectors" {})))))

;; Keep the deadline check on every read. On jank, leave the clock unboxed
;; until we actually save a sample or cross a window boundary.
(defn- point-window! [read! inputs offset stride warm? until]
  (let [size (count inputs)
        stride (long stride)
        deadline #?(:clj (long until) :jank (cpp/int64_t until))
        ts #?(:jank (cpp/timespec) :clj nil)]
    (loop [i (long offset) laps 0 skip 0 samples (transient [])]
      (let [input (nth inputs i)
            sample? (and (not warm?) (zero? skip))
            start (if sample? (y/nanos) 0)
            _ (require! (read! input) "Incomplete record")
            now #?(:clj (System/nanoTime)
                   :jank (do
                           (require! (cpp/== 0 (cpp/clock_gettime cpp/CLOCK_MONOTONIC (cpp/& ts)))
                                     "Clock failure")
                           (cpp/+ (cpp/* (cpp/int64_t (.-tv_sec ts)) 1000000000) (.-tv_nsec ts))))
            samples (if sample? (conj! samples (- (long now) start)) samples)
            next-i (inc i)]
        (if #?(:clj (< now deadline) :jank (cpp/< now deadline))
          (let [wrap? (= next-i size)]
            (recur (if wrap? 0 next-i) (if wrap? (inc laps) laps)
                   (if (zero? skip) (dec stride) (dec skip)) samples))
          ;; Only count complete laps on the hot path. The final partial
          ;; lap and the initial offset give the exact number of reads.
          [(+ (* laps size) (- next-i offset)) (long now) (persistent! samples)])))))

(defn- point-lane! [read! inputs stride start cpu-start deadlines]
  (loop [step 0 total 0 windows []]
    (let [[reads end samples] (point-window! read! inputs (mod total (count inputs))
                                             stride (zero? step) (nth deadlines step))
          total (+ total reads)
          windows (conj windows [total 0 (- end start) (- (cpu-ns) cpu-start) samples])
          step (inc step)]
      (if (= step (count deadlines))
        windows
        (do (require! (< end (nth deadlines step)) "Worker missed an entire window")
            (recur step total windows))))))

(defn replay!
  "Run a warmup and timed windows. The allocation probe also replays a fixed-record control."
  [db trace keys width stride durations point-mode]
  (let [ready (atom 0) entered (promise) start (promise)
        read! (when point-mode (point-reader db point-mode))
        lanes (when read!
                (mapv (fn [id] (mapv #(nth (nth trace %) 1) (range id (count trace) width)))
                      (range width)))
        worker (fn [id]
                 (when (= (swap! ready inc) width) (deliver entered true))
                 (let [[t cpu deadlines] @start]
                   (if read!
                     (point-lane! read! (nth lanes id) stride t cpu deadlines)
                     (lane! db trace keys width id stride [t cpu] deadlines))))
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

(defn- run-case! [out width base trace keys [api workload _ stride durations precomputed? point-mode]]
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
      (let [jobs (replay! db trace keys width stride durations point-mode)]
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
  (let [[api workload widths _ _ precomputed? point-mode :as config] (edn/read-string settings)
        _ (when precomputed?
            (require! (and (= api :datalog) (= workload :c)) "Input vectors require Datalog C"))
        _ (when point-mode
            (require! (and precomputed? (#{:vector :consume} point-mode))
                      "Point loop requires precomputed Datalog C inputs"))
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
      (run-case! out width base trace keys config))
    (if point-mode
      (y/log! "complete" (count widths) (name point-mode))
      (y/log! "complete" (count widths)))))

#?(:clj
   (try (apply -main *command-line-args*)
        (finally (plan/shutdown-pipe-thread-pool!) (shutdown-agents))))
