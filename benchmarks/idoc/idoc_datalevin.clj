(require '[datalevin.query :as q] '[datalevin.query.cache :as cache])
(load-file (str (.getParent (java.io.File. *file*)) "/idoc_workload.cljc"))
(try (binding [q/*cache?* false cache/*cache?* false]
       (apply idoc-workload/-main *command-line-args*))
     (finally (shutdown-agents)))
