;; Run from the pinned Datalevin source tree with its unmodified workload generator.
(ns generate
  (:require [clojure.java.io :as io]
            [clojure.string :as str])
  (:import [java.util Random]))

(let [[source] *command-line-args*] (load-file source))
(require '[ycsb-bench.workload :as w])

(def opts {:field-count 10 :field-length 100})
(def seed 17)

(defn trace [workload threads phase records n steady?]
  (let [{:keys [mix distribution]} (w/workloads workload)
        workers (mapv #(Random. (+ seed (* 1000003 (inc %)) (if (= phase :warmup) 0 999983)))
                      (range threads))
        insert-percent (get (into {} mix) :insert 0)
        state (case distribution
                :zipfian (inc (+ records (quot (* n insert-percent 2) 100)))
                :latest (w/zipf-cdf (+ records n)))]
    ;; Reserve inserts in trace order. During replay a reader of an inserted
    ;; key waits for its commit, regardless of the workers' relative speeds.
    (loop [i 0, visible records, ops []]
      (if (= i n) ops
        (let [^Random rng (nth workers (mod i threads))
              op (w/choose-operation rng mix)
              insert? (= :insert op)
              ;; Timed workers can finish different numbers of cycles. Keep
              ;; scan starts in the base so no lane waits for a stopped peer.
              key (w/application-key (if insert? visible
                                       (w/choose-key rng distribution state
                                                     (if steady? records visible))))
              request (case op
                        :read [op key]
                        :insert [op key (w/record-values rng opts)]
                        :scan [op key (inc (.nextInt rng 100))]
                        (:rmw :update) [op key (.nextInt rng 10) (w/random-value rng 100)])]
          (recur (inc i) (if insert? (inc visible) visible) (conj ops request)))))))

(let [[_ dir records warmup measured loads widths insert-pool] *command-line-args*
      records (parse-long records)]
  (when insert-pool
    (spit (io/file dir "insert-keys.edn")
          (pr-str (mapv w/application-key (range records (+ records (parse-long insert-pool)))))))
  (spit (io/file dir "base.edn")
        (pr-str (mapv (fn [i] [(w/application-key i) (w/initial-values seed i opts)]) (range records))))
  (doseq [load (str/split loads #",") width (str/split widths #",")
          [phase n] [[:warmup warmup] [:measured measured]]]
    (let [id (str load "-" width "-" (name phase))
          requests (trace (keyword load) (parse-long width) phase records (parse-long n) (some? insert-pool))]
      (spit (io/file dir (str id ".edn")) (pr-str requests)))))
