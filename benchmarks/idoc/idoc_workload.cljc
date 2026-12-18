(ns idoc-workload
  #?(:jank (:include "time.h" "stdio.h"))
  (:require #?(:clj [clojure.edn :as edn] :jank [javelin.edn :as edn])
            #?(:clj [datalevin.core :as d] :jank [javelin.core :as d])
            #?(:clj [datalevin.idoc :as idoc] :jank [javelin.idoc :as idoc])))

(def schema {:mem/doc {:db/valueType :db.type/idoc :db/domain "memory"}})
(def opts #?(:clj {:wal? true :wal-durability-profile :strict :background-sampling? false}
             :jank {:wal? true}))
(def query '[:find ?e :in $ ?q :where [(idoc-match $ :mem/doc ?q nil) [[?e _ _]]]])
(defn now []
  #?(:clj (System/nanoTime)
     :jank (let [t (cpp/timespec)]
             (cpp/clock_gettime cpp/CLOCK_MONOTONIC (cpp/& t))
             (long (cpp/+ (cpp/* (cpp/int64_t (.-tv_sec t)) 1000000000) (.-tv_nsec t))))))
(defn emit [x]
  (prn x)
  #?(:clj (flush) :jank (cpp/fflush cpp/nullptr)))
(defn spec-query [[shape v]]
  (case shape
    :nested {:profile {:lang v}}
    :range (list '< (first v) [:stats :score] (second v))
    :wildcard-one {:facts {:? v}}
    :wildcard-depth {:* {:entity {:name v}}}
    :array {:events {:tags v}}
    :multi {:events {:tags (first v) :kind (second v)}}))

;; Independent expectation for the generated document shape. Explicitly
;; preserves same-event conjunction and range boundaries.
(defn expected? [doc [shape v]]
  (case shape
    :nested (= v (get-in doc [:profile :lang]))
    :range (< (first v) (get-in doc [:stats :score]) (second v))
    :wildcard-one (= v (get-in doc [:facts "city"]))
    :wildcard-depth (boolean (some #(= v (get-in % [:entity :name])) (:events doc)))
    :array (boolean (some #(some #{v} (:tags %)) (:events doc)))
    :multi (boolean (some #(and (some #{(first v)} (:tags %)) (= (second v) (:kind %))) (:events doc)))))
(defn expected [docs spec]
  (into #{} (keep-indexed (fn [i doc] (when (expected? doc spec) [(inc i)]))) docs))
(defn check! [want got context]
  (when-not (= want got)
    (throw (ex-info "Oracle mismatch" {:context context :expected-count (count want)
                                      :actual-count (count got)}))))
(defn measure [f]
  (let [start (now) x (f)]
    [x (-' (now) start)]))
(defn query-ids [c spec] (set (d/q query (d/db c) (spec-query spec))))
(defn read-doc [c eid] (:mem/doc (d/entity (d/db c) eid)))
(defn changed [doc score seen]
  (-> doc (assoc-in [:stats :score] score) (assoc-in [:stats :last_seen] seen)))
(defn trace-query [conn spec phase want]
  (let [traces (atom [])
        got (binding [idoc/*trace* #(swap! traces conj %)] (query-ids conn spec))]
    (check! want got spec)
    (when-not (= 1 (count @traces))
      (throw (ex-info "Missing or repeated trace" {:spec spec :events @traces})))
    (emit {:phase :trace :source phase :shape (first spec) :spec spec :events @traces})))

(defn run-queries [conn docs predicates phase]
  (doseq [[shape :as spec] predicates]
    (let [want (expected docs spec)]
      (check! want (query-ids conn spec) spec)
      (let [[got duration] (measure #(query-ids conn spec))]
        (check! want got spec)
        (emit {:phase phase :shape shape :spec spec :ns duration :matches (count got)}))
      ;; Measure the actual trace separately from timing.
      (trace-query conn spec phase want))))

(defn -main [path fixture & [save-mode]]
  (let [{:keys [docs predicates schedule]} (edn/read-string (slurp fixture))
        current (atom docs)
        dirty (atom {})
        conn (do (emit {:stage :load}) (d/create-conn path schema opts))]
    (try
      (let [[_ duration] (measure #(doseq [batch (partition-all 500 (map-indexed
                            (fn [i doc] {:db/id (inc i) :mem/doc doc}) docs))]
                                     (d/transact! conn (vec batch))))]
        (emit {:phase :load :rows (count docs) :ns duration}))
      (emit {:stage :sealed})
      (run-queries conn docs predicates :sealed)
      #?(:jank
         (when (= save-mode "save")
           (emit {:stage :save})
           (let [[receipt duration] (measure #(d/persist-search-indexes! conn))]
             (when-not (= #{:mem/doc} (:attributes receipt))
               (throw (ex-info "Document generation not saved" {:receipt receipt})))
             (emit {:phase :save :bytes (:bytes receipt) :ns duration}))))
      (emit {:stage :mixed})
      (doseq [[op eid score seen spec] schedule]
        (let [prior (nth @current (dec eid))
              after (changed prior score seen)]
          (case op
            :read (let [[got duration] (measure #(read-doc conn eid))]
                    (check! prior got [:read eid])
                    (emit {:phase :mixed :op op :ns duration}))
            :query (let [[got duration] (measure #(query-ids conn spec))
                         want (expected @current spec)]
                     (check! want got spec)
                     (emit {:phase :mixed :op op :shape (first spec) :ns duration :matches (count got)})
                     (trace-query conn spec :mixed want))
            (:patch :replace)
            (let [tx (if (= op :patch)
                       [[:db.fn/patchIdoc eid :mem/doc [[:set [:stats :score] score]
                                                      [:set [:stats :last_seen] seen]]]]
                       [[:db/add eid :mem/doc after]])
                  [_ duration] (measure #(d/transact! conn tx))]
              (swap! current assoc (dec eid) after)
              (swap! dirty assoc op [(get-in prior [:stats :score]) score])
              (check! after (read-doc conn eid) [op eid])
              (emit {:phase :mixed :op op :ns duration})))))
      (emit {:stage :post-update})
      (run-queries conn @current (concat (take 6 predicates)
                               (for [op [:patch :replace] score (get @dirty op)]
                                 [:range [(- score 1e-9) (+ score 1e-9)]]))
                   :post-update)
      (finally
        (emit {:stage :close})
        (let [[_ duration] (measure #(d/close conn))]
          (emit {:phase :close :ns duration}))))
    (emit {:stage :reopen})
    (let [[conn duration] (measure #(d/create-conn path schema opts))]
      (emit {:phase :reopen :ns duration})
      #?(:jank
         (when save-mode
           (let [db (d/db conn)
                 origin (get-in db [:search-indexes :mem/doc :origin] :rows)
                 expected (if (= save-mode "save") :generation :rows)
                 manifest (:search-generation db)
                 descriptor (get-in manifest [:entries :mem/doc])
                 edited (count (into #{} (keep (fn [[op eid]]
                                                 (when (#{:patch :replace} op) eid))) schedule))]
             (when-not (and (= expected origin)
                            (if (= save-mode "save")
                              (and (= edited (:edits descriptor))
                                   (< (:base descriptor) (:revision db))
                                   (= (:through manifest) (:revision db)))
                              (nil? manifest)))
               (throw (ex-info "Unexpected document generation" {:expected expected :actual origin
                                                                  :edited edited :manifest manifest})))
             (emit {:phase :origin :origin origin :dirty-entities (get descriptor :edits 0)}))))
      (try
        (emit {:stage :reopen-check})
        (run-queries conn @current (concat (take 6 predicates)
                                   (for [op [:patch :replace] score (get @dirty op)]
                                     [:range [(- score 1e-9) (+ score 1e-9)]]))
                     :reopen-check)
        (emit {:phase :passed :rows (count docs)})
        (finally (d/close conn))))))
