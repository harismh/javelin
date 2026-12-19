(ns common46
  "Common ordinary row-store queries and durable writes on either engine."
  #?(:jank (:include "unistd.h"))
  (:require [writes :as w]
            #?(:clj [datalevin.core :as d] :jank [javelin.core :as d])))

(def schema (assoc w/schema
              :row/unit {:db/valueType :db.type/long}
              :row/note {:db/valueType :db.type/string :db/fulltext true :db.fulltext/autoDomain true}))
(def total '[:find (sum ?weighted) :with ?e
             :where [?e :row/score ?s] [?e :row/unit ?u] [(* ?s ?u) ?weighted]])
(def search '[:find ?e :in $ ?term :where [(fulltext $ :row/note ?term) [[?e _ _]]]])

(defn word [epoch] (if (even? epoch) "amber" "violet"))
(defn total-at [rows count]
  (let [span (min rows count)] (quot (*' span (- (inc (*' 2 count)) span)) 2)))
(defn point-at [eid rows count]
  (if (< count eid) 0 (+' eid (*' rows (quot (- count eid) rows)))))

(defn seed! [conn rows]
  (doseq [ids (partition-all 128 (range 1 (inc rows)))]
    (d/transact-ack! conn
      (mapv (fn [eid]
              (cond-> {:db/id eid :row/key eid :row/score 0 :row/unit 1 :row/parent 1}
                (= eid 1) (assoc :row/note "amber"))) ids))))

(defn forms [rows n every]
  (mapv (fn [i tx]
          (if (zero? (mod i every))
            (conj tx [:db/add 1 :row/note (word (quot i every))]) tx))
        (range 1 (inc n)) (w/inputs rows n)))

(defn read! [conn completed n name query expected]
  ;; Each engine may choose its own per-query read snapshot. Between two
  ;; queries, a writer can commit. A successful ack is published before the
  ;; scheduled writer updates its completed counter, so allow one in-flight
  ;; commit at the upper edge. Every result must match an exact valid state.
  (let [lower @completed
        start (w/nanos)
        actual (query @conn)
        end (w/nanos)
        upper (min n (inc @completed))]
    (w/check! (boolean (some #(= actual (expected %)) (range lower (inc upper))))
              "Ordinary-store read differs from all allowable committed states")
    [name start end lower upper actual]))

(defn reading [conn completed rows n every]
  [(read! conn completed n "point" #(:row/score (d/entity % 1)) #(point-at 1 rows %))
   (read! conn completed n "sum" #(let [answer (d/q total %)]
                                    (w/check! (= 1 (count answer)) "Missing aggregate")
                                    (first (first answer))) #(total-at rows %))
   (read! conn completed n "amber" #(let [answer (d/q search % "amber")]
                                      (w/check! (or (empty? answer) (= #{[1]} answer)) "Wrong search entity")
                                      (if (seq answer) 1 0)) #(if (= "amber" (word (quot % every))) 1 0))
   (read! conn completed n "violet" #(let [answer (d/q search % "violet")]
                                       (w/check! (or (empty? answer) (= #{[1]} answer)) "Wrong search entity")
                                       (if (seq answer) 1 0)) #(if (= "violet" (word (quot % every))) 1 0))])

(defn -main [path rows-text n-text rate-text every-text]
  (let [rows (parse-long rows-text) n (parse-long n-text) rate (parse-long rate-text)
        every (parse-long every-text)
        conn (d/create-conn path schema
               (merge {:wal? true :kv-opts {:mapsize 1024}}
                      #?(:clj {:wal-durability-profile :strict :cache-limit 0 :background-sampling? false}
                         :jank {})))]
    (try
      (seed! conn rows)
      (let [completed (atom 0)
            input (forms rows n every)]
        (reading conn completed rows n every)
        (w/emit! "initial" rows n rate every)
        (let [writer (future (w/write-scheduled! conn input completed rate nil))]
          (try
            (let [reads (loop [out []]
                          (let [out (into out (reading conn completed rows n every))]
                            (if (realized? writer) out
                              (do #?(:jank (cpp/usleep 10000) :clj (Thread/sleep 10)) (recur out)))))
                  writes @writer]
              (doseq [sample (into reads (reading conn completed rows n every))]
                (apply w/emit! "read" sample))
              (w/verify! conn rows n)
              (w/report! writes))
            (finally @writer))))
      (finally (d/close conn)))))
