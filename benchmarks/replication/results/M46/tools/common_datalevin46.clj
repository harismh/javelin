(require '[datalevin.core] '[datalevin.query.plan :as plan])
(let [[writes-file common-file & arguments] *command-line-args*]
  (load-file writes-file)
  (load-file common-file)
  (try (apply (resolve 'common46/-main) arguments)
       (finally (plan/shutdown-pipe-thread-pool!) (shutdown-agents))))
