;; Generate a candidate with job.py's Datalevin JVM classpath.
(require '[clojure.string :as str] '[clojure.edn :as edn] '[datalevin.core :as d] 'datalevin-bench.core)
(defn format-answers [positive without-voice]
  (let [entries (fn [m]
                  (str/join "\n            "
                            (map (fn [[id rows]] (str id " " (pr-str rows))) (sort-by key m))))]
    (str "{:positive {" (entries positive) "}\n"
         " :without-voice {" (entries without-voice) "}}\n")))

(let [[fixture db-dir miss-dir output] *command-line-args*
      rows (edn/read-string (slurp fixture))
      schema (var-get (ns-resolve 'datalevin-bench.core 'schema))
      ids '[q-10a q-10b q-10c q-11c q-11d q-12a q-12b q-12c
            q-14a q-15a q-18a q-19a q-24a q-25a
            q-4a q-5a q-6a q-9a q-20a q-22a q-23a q-26a q-27a q-28a q-29a q-30a q-31a q-33a]
      queries (into {} (map (fn [id] [id (var-get (ns-resolve 'datalevin-bench.core id))]) ids))
      read-all (fn [db] (into (sorted-map) (map (fn [[id form]] [id (d/q form db)]) queries)))]
  (with-open [conn (d/get-conn db-dir schema {:wal? false}) miss (d/get-conn miss-dir schema {:wal? false})]
    (d/transact! conn rows)
    (d/transact! miss (mapv #(if (= 31 (:db/id %)) (dissoc % :cast-info/note) %) rows))
    (let [positive (read-all (d/db conn))
          negative (read-all (d/db miss))]
      (assert (every? (comp seq val) positive))
      (assert (contains? negative 'q-10a))
      (assert (empty? (get negative 'q-10a)))
      (assert (= (get positive 'q-10b) (get negative 'q-10b)))
      (doseq [[id result] positive] (println id (pr-str result)))
      (println "near-miss" (pr-str (get negative 'q-10a)))
      (spit output (format-answers positive (select-keys negative '[q-10a q-10b q-24a]))))))
