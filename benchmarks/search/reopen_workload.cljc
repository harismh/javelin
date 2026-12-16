(ns reopen-workload
  "Identical inputs and observable checks for the two search engines."
  #?(:jank (:include "time.h" "stdio.h"))
  (:require [clojure.string :as str]
            #?(:clj [datalevin.core :as d] :jank [javelin.core :as d])))

(defn- check! [condition message]
  (when-not condition (throw (ex-info message {}))))

(defn- nanos []
  #?(:clj (System/nanoTime)
     :jank (let [t (cpp/timespec)]
             (check! (cpp/== 0 (cpp/clock_gettime cpp/CLOCK_MONOTONIC (cpp/& t))) "Clock failure")
             (long (cpp/+ (cpp/* (cpp/int64_t (.-tv_sec t)) 1000000000) (.-tv_nsec t))))))

(defn- schema-for [kind]
  (cond-> {}
    (not= kind "vector")
    (assoc :body {:db/valueType :db.type/string :db/fulltext true
                  :db.fulltext/autoDomain true :db/noindex true})
    (not= kind "text")
    (assoc :embedding {:db/valueType :db.type/vec :db/noindex true})))

(def options
  #?(:clj {:wal? true :wal-durability-profile :strict :background-sampling? false
           :vector-opts {:dimensions 8 :metric-type :euclidean}}
     :jank {:wal? true :vector-opts {:dimensions 8}}))

(defn- embedding [id]
  (mapv (fn [factor] (double (mod (* id factor) 65537))) [1 19 47 113 283 701 1741 4357]))

(defn- document [schema e changed?]
  (let [id (if changed? (+ 32000 e) e)]
    (cond-> {:db/id e}
      (:body schema)
      (assoc :body (str (if (= e 1) (if changed? "violet " "amber ") "")
                        "night train film director cast actor stage music city theatre "
                        "studio" (mod id 53) " score" (mod id 127) " title" id))
      (:embedding schema) (assoc :embedding (embedding id)))))

(defn- probes! [db schema]
  (when (:body schema)
    (check! (= #{[1]} (d/q '[:find ?e :in $ ?word
                              :where [(fulltext $ :body ?word) [[?e _ _]]]] db "violet"))
            "Missing text replacement"))
  (when (:embedding schema)
    (check! (= #{[1]} (d/q '[:find ?e :in $ ?vec
                              :where [(vec-neighbors $ :embedding ?vec {:top 1}) [[?e _ _]]]]
                            db (embedding 32001))) "Wrong nearest vector")))

(defn- verify! [db schema n]
  (when (:body schema)
    (check! (empty? (d/q '[:find ?e :where [(fulltext $ :body "amber") [[?e _ _]]]] db))
            "Stale posting"))
  (check! (= (* n (count schema)) (d/count-datoms db nil nil nil)) "Wrong fact count"))

(defn- emit! [& fields] (println (str/join "," (cons "verified" fields))))

(defn- prepare! [path schema n save!]
  (let [conn (d/create-conn path schema options)]
    (try
      (let [docs (mapv #(document schema % false) (range 1 (inc n)))
            edits (mapv #(document schema % true) (range 1 9))
            a (nanos)
            _ (d/transact! conn docs)
            b (nanos)
            receipt (when save! (save! conn))
            c (nanos)
            _ (d/transact! conn edits)
            end (nanos)]
        (probes! @conn schema)
        (verify! @conn schema n)
        (emit! (- b a) (if save! (- c b) 0) (or (:bytes receipt) 0) (- end c)))
      (finally (d/close conn)))))

(defn- replace-vectors! [conn n saved?]
  ;; Cross Javelin's synchronous rebuild threshold with fresh IDs. The
  ;; eight edits already present in a saved generation stay out of this set.
  (let [batch (inc (max 64 (quot n 4)))
        edits (mapv #(hash-map :db/id % :embedding (embedding (+ 32000 %))) (range 9 (+ 9 batch)))
        before @conn
        start (nanos)
        _ (d/transact! conn edits)
        end (nanos)
        db @conn]
    (check! (= (embedding 32009) (:embedding (d/entity db 9))) "Missing vector update")
    #?(:jank (let [graph [:search-indexes :embedding :index :graph]
                   base [:search-generation :entries :embedding :id]]
               (check! (not (identical? (get-in before graph) (get-in db graph))) "Expected graph rebuild")
               (when saved?
                 (check! (not= (get-in before base) (get-in db base)) "Expected new saved graph"))))
    (- end start)))

(defn- sample! []
  ;; Keep the connection live until the parent has sampled process footprint.
  (println "opened")
  #?(:clj (do (flush) (.read System/in))
     :jank (do (cpp/fflush cpp/nullptr) (cpp/getchar))))

(defn- reopen! [path schema n saved?]
  (let [a (nanos)
        conn (d/create-conn path schema options)]
    (try
      (let [db @conn
            b (nanos)
            _ (sample!)
            start (nanos)
            _ (probes! db schema)
            end (nanos)]
        #?(:jank (doseq [attr (keys schema)]
                   (check! (some? (get-in db [:search-indexes attr :index])) "Missing index")
                   (check! (= saved? (= :generation (get-in db [:search-indexes attr :origin])))
                           "Wrong index origin")
                   (when saved?
                     (check! (= 8 (get-in db [:search-generation :entries attr :edits]))
                             "Missing search edits"))))
        (verify! db schema n)
        (emit! (- b a) (- end start)
               (if (:embedding schema) (replace-vectors! conn n saved?) 0)))
      (finally (d/close conn)))))

(defn trial [path action kind rows save!]
  (let [schema (schema-for kind)
        n (parse-long rows)]
    (check! (and (#{"text" "vector" "mixed"} kind) (<= 80 n 32000)) "Invalid search workload")
    (case action
      "prepare" (prepare! path schema n save!)
      "open" (reopen! path schema n (some? save!)))))
