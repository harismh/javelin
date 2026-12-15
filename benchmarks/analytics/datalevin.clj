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

(defn measure! [dir workload phase]
  (let [{:keys [schema facts answers person] :as manifest}
        (edn/read-string (slurp (io/file dir "manifest.edn")))
        path (str (io/file dir "datalevin"))]
    (if (= "load" phase)
      (load-store! dir path manifest)
      (with-open [^AutoCloseable c (d/get-conn path schema {:background-sampling? false})]
        (let [db @c]
          (assert (= (inc facts) (d/count-datoms db nil nil nil)))
          (binding [q/*cache?* false cache/*cache?* false u/*reservoir-sampling-seed* 396]
            (doseq [[id form] (edn/read-string (slurp workload))]
              (let [args (if (#{:is1 :is3} id) [person] [])
                    start (System/nanoTime)
                    actual (vec (apply d/q form db args))
                    elapsed (- (System/nanoTime) start)]
                (when-not (= actual (get answers id))
                  (throw (ex-info "Answer differs from SQLite" {:id id :actual actual})))
                (println (str (name id) "," elapsed "," (count actual)))
                (flush)))))))))

(try
  (apply measure! *command-line-args*)
  (finally (plan/shutdown-pipe-thread-pool!) (shutdown-agents)))
