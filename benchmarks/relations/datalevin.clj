(ns relations-datalevin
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

(defn line! [& values]
  (println (apply str (interpose "," values)))
  (flush))

(defn seed! [data store]
  (let [{:keys [schema attrs facts]} (edn/read-string (slurp (io/file data "manifest.edn")))]
    (assert (not (.exists (io/file store))))
    (with-open [^AutoCloseable conn (d/create-conn store schema {:background-sampling? false})
                in (DataInputStream. (BufferedInputStream. (io/input-stream (io/file data "facts.bin"))))]
      (loop [remaining facts]
        (when (pos? remaining)
          (let [n (min 10000 remaining)]
            (d/fill-db @conn
              (vec (repeatedly n
                     #(let [eid (.readLong in)
                            a (attrs (.readUnsignedByte in))
                            v (if (= :db.type/string (get-in schema [a :db/valueType]))
                                (String. (.readNBytes in (.readInt in)) StandardCharsets/UTF_8)
                                (.readLong in))]
                        (d/datom eid a v)))))
            (recur (- remaining n)))))
      (assert (= -1 (.read in)))
      (assert (= facts (d/count-datoms @conn nil nil nil))))))

(defn verify [case expected actual]
  (let [tuple? (= :tuple (:shape case))]
    (when-not (if (or tuple? (:ordered? case))
                (= expected actual)
                (and (set? actual) (= (count expected) (count actual))
                     (every? #(contains? actual %) expected)))
      (throw (ex-info "Query disagrees with independent relation oracle"
                      {:id (:id case) :expected-head (take 4 expected)
                       :actual-head (take 4 actual)})))
    (if tuple? (if (some? actual) 1 0) (count actual))))

(defn measure! [data workload id mode iterations _scratch]
  (let [{:keys [schema]} (edn/read-string (slurp (io/file data "manifest.edn")))
        {:keys [form args] :as case} (some #(when (= (keyword id) (:id %)) %)
                                         (edn/read-string (slurp workload)))
        expected (edn/read-string (slurp (io/file data (str id ".edn"))))
        iterations (parse-long iterations)]
    (assert case)
    (with-open [^AutoCloseable conn (d/get-conn (str (io/file data "datalevin")) schema
                                                {:background-sampling? false})]
      (binding [q/*cache?* false cache/*cache?* false u/*reservoir-sampling-seed* 396]
        (let [db @conn
              prepared? (= mode "prepared")
              preparing (System/nanoTime)
              invoke (if prepared?
                       (let [prepared (d/prepare-q db form)] #(d/execute-prepared prepared args))
                       #(apply d/q form db args))
              prepare-ns (if prepared? (- (System/nanoTime) preparing) 0)]
          (line! "prepare" prepare-ns)
          (dotimes [pass (inc iterations)]
            (line! "begin" pass)
            (let [started (System/nanoTime)
                  rows (invoke)
                  actual (if (and (:ordered? case) (not= :tuple (:shape case))) (vec rows) rows)
                  elapsed (- (System/nanoTime) started)]
              (line! "measured" pass)
              (line! "end" pass (verify case expected actual) elapsed)))
          (line! "plan" "datalevin" "unclassified" "unclassified")
          (line! "route" "unclassified")
          (line! "done"))))))

(try
  (if (= "load" (first *command-line-args*))
    (apply seed! (rest *command-line-args*))
    (apply measure! *command-line-args*))
  (finally (plan/shutdown-pipe-thread-pool!) (shutdown-agents)))
