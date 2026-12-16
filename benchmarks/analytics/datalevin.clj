;; Run with the Datalevin fc56446e :dev classpath.
(ns analytics-datalevin
  (:require [clojure.edn :as edn]
            [clojure.java.io :as io]
            [datalevin.core :as d]
            [datalevin.query :as q]
            [datalevin.query.cache :as cache]
            [datalevin.query.plan :as plan]
            [datalevin.util :as u])
  (:import [java.io BufferedInputStream DataInputStream]
           [java.lang AutoCloseable]
           [java.nio.charset StandardCharsets]))

(defn read-fact [^DataInputStream in schema attrs]
  (let [eid (.readLong in)
        attr (attrs (.readUnsignedByte in))
        value (if (= :db.type/string (get-in schema [attr :db/valueType]))
                (String. (.readNBytes in (.readInt in)) StandardCharsets/UTF_8)
                (.readLong in))]
    (d/datom eid attr value)))

(defn load-store! [dir path {:keys [schema attrs facts patch]}]
  (assert (not (.exists (io/file path))))
  (with-open [^AutoCloseable conn (d/create-conn path schema {:background-sampling? false})
              in (DataInputStream. (BufferedInputStream. (io/input-stream (io/file dir "facts.bin"))))]
    (loop [left facts]
      (when (pos? left)
        (let [n (min 10000 left)]
          (d/fill-db @conn (vec (repeatedly n #(read-fact in schema attrs))))
          (recur (- left n)))))
    (assert (= -1 (.read in)))
    (d/transact! conn [patch])))

(defn passes [workload phase]
  (let [queries (edn/read-string (slurp workload))]
    (case phase
      ("composition" "steady")
      (let [forms (into {} queries)]
        (for [round (range (if (= "steady" phase) 21 4))
              :let [at (mod round (count queries))]
              [id spec] (concat (drop at queries) (take at queries))]
          [id (if (keyword? spec) (forms spec) spec)]))
      "traversal" (repeat 5 (first (filter #(= :triangles (first %)) queries)))
      "orders-repeat" (repeat 5 (first (filter #(= :q4 (first %)) queries)))
      queries)))

(defn same-answer? [form expected actual]
  ;; A JVM avg can land on the double adjacent to SQLite's rounded mean.
  ;; Only that projection gets a one-ULP allowance. All keys, counts and
  ;; monetary sums still require exact equality, in the requested order.
  (let [columns (take-while (complement keyword?) (rest form))]
    (and (= (count expected) (count actual))
         (every? true?
           (map (fn [xs ys]
                  (and (= (count xs) (count ys) (count columns))
                       (every? true?
                         (map (fn [column x y]
                                (or (= x y)
                                    (and (seq? column) (= 'avg (first column))
                                         (double? x) (double? y)
                                         (<= (Math/abs (- (double x) (double y)))
                                             (Math/ulp (double x))))))
                              columns xs ys))))
                expected actual)))))

(defn measure! [dir workload phase]
  (let [{:keys [schema facts answers person inputs] :as manifest}
        (edn/read-string (slurp (io/file dir "manifest.edn")))
        path (str (io/file dir "datalevin"))]
    (if (= "load" phase)
      (load-store! dir path manifest)
      (with-open [^AutoCloseable c (d/get-conn path schema {:background-sampling? false})]
        (let [db @c]
          (assert (= (inc facts) (d/count-datoms db nil nil nil)))
          (binding [q/*cache?* false cache/*cache?* false u/*reservoir-sampling-seed* 396]
            (doseq [[id form] (passes workload phase)]
              (let [args (if (#{:is1 :is3} id) [person] (get inputs id []))
                    start (System/nanoTime)
                    actual (vec (apply d/q form db args))
                    elapsed (- (System/nanoTime) start)]
                (when-not (same-answer? form (get answers id) actual)
                  (throw (ex-info "Answer differs from SQLite" {:id id :actual actual})))
                (println (str (name id) "," elapsed "," (count actual)))
                (flush)))))))))

(try
  (apply measure! *command-line-args*)
  (finally (plan/shutdown-pipe-thread-pool!) (shutdown-agents)))
