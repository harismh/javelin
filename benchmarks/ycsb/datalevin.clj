(require '[datalevin.query.plan :as plan])
(load-file (first *command-line-args*))
(try
  (apply ycsb-bench/-main (rest *command-line-args*))
  (finally (plan/shutdown-pipe-thread-pool!) (shutdown-agents)))
