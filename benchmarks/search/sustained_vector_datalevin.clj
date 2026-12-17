(load-file (str (.getParent (java.io.File. *file*)) "/sustained_vector.cljc"))
(try (apply sustained-vector/-main *command-line-args*)
     (finally (shutdown-agents)))
