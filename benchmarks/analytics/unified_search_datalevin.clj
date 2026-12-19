(require '[datalevin.query :as q] '[datalevin.query.cache :as cache])
(load-file (str (.getParent (java.io.File. *file*)) "/unified_search.cljc"))
(try (binding [q/*cache?* false cache/*cache?* false]
       (apply unified-search/-main *command-line-args*))
     (finally (shutdown-agents)))
