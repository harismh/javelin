(require '[datalevin.core :as d])
(load-file (str (.getParent (java.io.File. *file*)) "/workload.cljc"))

(defn line! [& fields]
  (println (workload/csv-line fields))
  (flush))

(try
  (let [[_ workload n skew iterations _ _] *command-line-args*
        [n skew iterations] (mapv parse-long [n skew iterations])
        [form args expected] (workload/parameters workload n skew)]
    (line! "ready")
    (dotimes [pass (inc iterations)]
      (line! "begin" pass)
      (let [t0 (System/nanoTime)
            rows (vec (apply d/q form args))
            elapsed (- (System/nanoTime) t0)]
        (line! "measured" pass)
        (line! "end" pass (workload/verify-result workload n skew expected rows) elapsed)))
    (line! "done"))
  (finally (shutdown-agents)))
