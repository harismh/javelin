(load-file (str (.getParent (java.io.File. *file*)) "/rebuild_workload.cljc"))
(try
  (apply rebuild-workload/run-trials (concat *command-line-args* [nil]))
  (finally (shutdown-agents)))
