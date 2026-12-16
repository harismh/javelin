(require '[datalevin.core :as d] '[datalevin.query.plan :as plan])
(load-file (first *command-line-args*))
(let [[_ path row-count n rate] *command-line-args*
      rows (parse-long row-count)
      writes (parse-long n)]
  (try
    (let [conn (writes/open-primary path)]
      (try
        (writes/seed! conn rows)
        (let [samples (writes/write-all! conn (writes/inputs rows writes) (atom 0)
                                         (some-> rate parse-long))]
          (writes/verify! conn rows writes)
          (writes/report! samples))
        (finally (d/close conn))))
    (finally (plan/shutdown-pipe-thread-pool!) (shutdown-agents))))
