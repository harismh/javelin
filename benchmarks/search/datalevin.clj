(load-file (str (.getParent (java.io.File. *file*)) "/reopen_workload.cljc"))
(try
  (apply reopen-workload/trial (concat *command-line-args* [nil]))
  (finally (shutdown-agents)))
