(require '[datalevin.core :as d] '[datalevin.query.plan :as plan])
(load-file (first *command-line-args*))
(let [[_ path row-count n] *command-line-args*
      rows (parse-long row-count)
      writes (parse-long n)]
  (try
    (let [conn (writes/open-primary path)]
      (try
        (writes/seed! conn rows)
        (let [samples (writes/write-all! conn (writes/inputs writes) (atom 0))]
          (writes/verify! conn rows writes)
          (writes/report! samples))
        (finally (d/close conn))))
    (finally (plan/shutdown-pipe-thread-pool!) (shutdown-agents))))
