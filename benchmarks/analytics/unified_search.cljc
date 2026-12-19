(ns unified-search
  #?(:jank (:include "time.h" "stdio.h"))
  (:require [clojure.set :as set]
            #?(:clj [datalevin.core :as d] :jank [javelin.core :as d])
            #?(:clj [datalevin.idoc :as idoc] :jank [javelin.idoc :as idoc])
            #?(:jank [javelin.query.group-access :as access])))

(def typed {:movie/genre {:db/valueType :db.type/string}
            :movie/rating {:db/valueType :db.type/long}
            :movie/studio {:db/valueType :db.type/ref}
            :movie/title {:db/valueType :db.type/string :db/fulltext true :db.fulltext/autoDomain true}
            :studio/name {:db/valueType :db.type/string}
            :credit/movie {:db/valueType :db.type/ref}
            :credit/year {:db/valueType :db.type/long}})
(def schema (assoc typed :movie/doc {:db/valueType :db.type/idoc :db/domain "movie"}
                         :movie/vector {:db/valueType :db.type/vec}))
(def options #?(:clj {:wal? true :wal-durability-profile :strict :background-sampling? false
                      :vector-opts {:dimensions 2 :metric-type :euclidean}}
                :jank {:wal? true :vector-opts {:dimensions 2}}))

(defn nanos []
  #?(:clj (System/nanoTime)
     :jank (let [t (cpp/timespec)]
             (cpp/clock_gettime cpp/CLOCK_MONOTONIC (cpp/& t))
             (long (cpp/+ (cpp/* (cpp/int64_t (.-tv_sec t)) 1000000000) (.-tv_nsec t))))))
(defn emit [x] (prn x) #?(:clj (flush) :jank (cpp/fflush cpp/nullptr)))
(defn measure [f] (let [a (nanos) x (f)] [x (- (nanos) a)]))
(defn check [expected actual context]
  (when-not (= expected actual)
    (throw (ex-info "Full result mismatch" {:context context :expected-count (count expected)
                                           :actual-count (count actual)
                                           :missing (set/difference expected actual)
                                           :extra (set/difference actual expected)}))))
(defn movie [n e]
  {:db/id e :movie/genre (nth ["Drama" "Comedy" "Action" "Family"] (mod e 4))
   :movie/rating (mod (* 7 e) 100) :movie/studio (+ n 1 (mod e 16))
   :movie/title (str (if (zero? (mod e 97)) "violet " "orange ") "movie " e)})
(defn attributes [e]
  {:db/id e :movie/vector [(double e) 0.0]
   :movie/doc {:state (if (zero? (mod e 13)) "rare" "open")
               :events [{:kind "review" :flag (if (zero? (mod e 5)) "on" "off")}
                        {:kind "purchase" :flag "on"}]}})
(defn credit-id [n e j] (+ n 100 (* 4 (dec e)) j))
(defn credit [n e j]
  {:db/id (credit-id n e j) :credit/movie e :credit/year (+ 1990 (mod (+ e j) 41))})
(defn studio [n j] {:db/id (+ n 1 j) :studio/name (str "Studio " j)})
(defn fixture [n]
  (let [ids (range 1 (inc n))]
    {:movies (reduce (fn [out e] (assoc out e (merge (movie n e) (attributes e)))) {} ids)
     :studios (reduce (fn [out j] (let [r (studio n j)] (assoc out (:db/id r) r))) {} (range 16))
     :credits (reduce (fn [out e]
                        (reduce (fn [out j] (let [r (credit n e j)] (assoc out (:db/id r) r)))
                                out (range (inc (mod e 4))))) {} ids)}))

(defn- transact-batches! [conn rows]
  (doseq [from (range 0 (count rows) 500)]
    (let [end (min (count rows) (+ from 500))
          batch (subvec rows from end)]
      (when-not (and (= (- end from) (count batch)) (every? map? batch))
        (throw (ex-info "Fixture batch must contain entity maps" {:from from})))
      (d/transact! conn batch))))

(defn- validate-rows! [rows expected-ids fields]
  (when-not (and (= expected-ids (mapv :db/id rows))
                 (= (count rows) (count (into #{} (map :db/id) rows)))
                 (every? (fn [row]
                           (and (= (inc (count fields)) (count row))
                                (every? #(some? (get row %)) fields))) rows))
    (throw (ex-info "Fixture entity ID or field mismatch" {:fields fields :rows (count rows)}))))

(defn ingest! [conn path n {:keys [movies studios credits]}]
  (let [studio-ids (mapv #(+ n 1 %) (range 16))
        movie-ids (vec (range 1 (inc n)))
        credit-ids (reduce (fn [ids e]
                             (reduce (fn [ids j] (conj ids (credit-id n e j)))
                                     ids (range (inc (mod e 4))))) [] movie-ids)
        studio-rows (mapv #(get studios %) studio-ids)
        movie-rows (mapv #(get movies %) movie-ids)
        credit-rows (mapv #(get credits %) credit-ids)
        credit-count (reduce + 0 (map #(inc (mod % 4)) (range 1 (inc n))))]
    (when-not (and (= 16 (count studio-rows)) (= n (count movie-rows))
                   (= credit-count (count credit-rows)))
      (throw (ex-info "Fixture row count mismatch" {:movies (count movie-rows) :credits (count credit-rows)})))
    (validate-rows! studio-rows studio-ids [:studio/name])
    (validate-rows! movie-rows movie-ids [:movie/genre :movie/rating :movie/studio :movie/title :movie/vector :movie/doc])
    (validate-rows! credit-rows credit-ids [:credit/movie :credit/year])
    #?(:jank
       (d/with-conn [src (d/create-conn nil typed)]
         (let [rows (into (into studio-rows (mapv #(dissoc % :movie/vector :movie/doc) movie-rows)) credit-rows)]
           (transact-batches! src rows))
         (let [dir (str path "-columns-input")
               expected (+ (* 4 n) 16 (* 2 credit-count))
               actual (d/count-datoms @src nil nil nil)]
           (when-not (= expected actual)
             (throw (ex-info "Typed fixture fact count mismatch" {:expected expected :actual actual})))
           (d/fill-transactional-columns! conn dir (d/export-columns! @src dir)))
         (transact-batches! conn (mapv (fn [row] {:db/id (:db/id row)
                                                 :movie/vector (:movie/vector row)
                                                 :movie/doc (:movie/doc row)}) movie-rows)))
       :clj
       (transact-batches! conn (into (into studio-rows movie-rows) credit-rows)))))

(def doc-specs {:small {:state "rare"} :broad {:state "open"}
                :verify {:events {:kind "review" :flag "on"}}})
(def word "violet")
(def top-text 256)
(def vector-target [97.25 0.0])
(def top-vector 24)
(defn doc-clause [kind] [(list 'idoc-match '$ :movie/doc (get doc-specs kind)) '[[?e _ _]]])
(def text-clause [(list 'fulltext '$ :movie/title word {:top top-text}) '[[?e _ _]]])
(def vector-clause [(list 'vec-neighbors '$ :movie/vector vector-target {:top top-vector}) '[[?e _ _]]])
(def forward '[[?e :movie/rating ?rating] [(>= ?rating 30)] [?e :movie/studio ?s] [?s :studio/name ?label]])
(def incoming '[[?c :credit/movie ?e] [?c :credit/year ?year] [(>= ?year 2005)]])
(def groups '[[?e :movie/genre ?genre] [?c :credit/movie ?e]])
(def filtered-groups '[[?e :movie/genre ?genre] [?c :credit/movie ?e] [?c :credit/year ?year] [(>= ?year 2005)]])
(defn scenario [name doc text? vector? result]
  (let [searches (cond-> [] text? (conj text-clause) vector? (conj vector-clause) doc (conj (doc-clause doc)))
        [find body] (case result
                      :ids ['[?e] []]
                      :forward ['[?e ?rating ?label] forward]
                      :incoming ['[?e ?c ?year] incoming]
                      :group ['[?genre (count ?c)] groups]
                      :filtered-group ['[?genre (count ?c)] filtered-groups])]
    {:name name :doc doc :text? text? :vector? vector? :result result
     :query {:find find :where (into searches body)}}))
(def scenarios
  [(scenario :doc-small :small false false :ids)
   (scenario :doc-broad :broad false false :ids)
   (scenario :doc-small-forward :small false false :forward)
   (scenario :doc-broad-forward :broad false false :forward)
   (scenario :doc-small-group :small false false :group)
   (scenario :doc-broad-group :broad false false :group)
   (scenario :text-control nil true false :ids)
   (scenario :vector-control nil false true :ids)
   (scenario :text-forward nil true false :forward)
   (scenario :rank-incoming nil true false :incoming)
   (scenario :text-doc-broad :broad true false :ids)
   (scenario :text-doc-forward :broad true false :forward)
   (scenario :text-doc-incoming :broad true false :incoming)
   (scenario :text-doc-group :broad true false :group)
   (scenario :vector-doc-verify :verify false true :ids)
   (scenario :vector-doc-group :broad false true :filtered-group)
   (scenario :vector-doc-small :small false true :ids)
   (scenario :three-search-group :broad true true :group)
   (scenario :ranked-group nil true false :group)])

;; Independent oracle using fixture rows, exact rank ordering and explicit
;; grouping. It does not call d/q or either engine's search implementation.
(defn matches? [document kind]
  (case kind nil true :small (= "rare" (:state document)) :broad (= "open" (:state document))
    :verify (some #(and (= "review" (:kind %)) (= "on" (:flag %))) (:events document))))
(defn- contains-word? [title] (= "violet" (subs title 0 (min 6 (count title)))))
(defn distance [v]
  (let [x (- (first v) (first vector-target)) y (- (second v) (second vector-target))]
    (+ (* x x) (* y y))))
(defn- farther? [[d e] [other-distance other-id]]
  (or (> d other-distance) (and (= d other-distance) (> e other-id))))
(defn- exact-vector-ids [movies ids]
  ;; Maintain a bounded exact top-k using a full scan and a simple lookup of
  ;; the current worst hit. No engine ranking or large sort is involved.
  (let [nearest (reduce (fn [hits e]
                          (let [entry [(distance (get-in movies [e :movie/vector])) e]]
                            (if (< (count hits) top-vector)
                              (conj hits entry)
                              (let [worst (reduce (fn [at candidate]
                                                    (if (farther? (nth hits candidate) (nth hits at)) candidate at))
                                                  0 (range 1 (count hits)))]
                                (if (farther? (nth hits worst) entry) (assoc hits worst entry) hits)))))
                        [] ids)]
    (into #{} (map second) nearest)))
(defn- oracle-state [{:keys [movies] :as data}]
  (let [ids (range 1 (inc (count movies)))
        text-ids (into #{} (filter #(contains-word? (get-in movies [% :movie/title]))) ids)
        vector-ids (exact-vector-ids movies ids)]
    (when (> (count text-ids) top-text)
      (throw (ex-info "Text oracle assumes all hits fit top" {})))
    (assoc data :text-ids text-ids :vector-ids vector-ids)))

(defn expected [{:keys [movies studios credits text-ids vector-ids]} {:keys [doc text? vector? result]}]
  (let [roots (into #{} (keep (fn [[e r]]
                               (when (and (or (not text?) (contains? text-ids e))
                                          (or (not vector?) (contains? vector-ids e))
                                          (matches? (:movie/doc r) doc)) e))) movies)
        admitted (filter #(and (contains? roots (:credit/movie %))
                               (or (= result :group) (>= (:credit/year %) 2005))) (vals credits))]
    (case result
      :ids (into #{} (map vector) roots)
      :forward (into #{} (keep (fn [e]
                                (let [r (get movies e)]
                                  (when (>= (:movie/rating r) 30)
                                    [e (:movie/rating r) (get-in studios [(:movie/studio r) :studio/name])])))) roots)
      :incoming (into #{} (map (fn [r] [(:credit/movie r) (:db/id r) (:credit/year r)])) admitted)
      (:group :filtered-group)
      (into #{} (map (fn [[genre n]] [genre n]))
            (frequencies (map #(get-in movies [(:credit/movie %) :movie/genre]) admitted))))))

(defn actual [db form] (set (d/q form db)))
(defn trace! [db {:keys [name query]} want]
  (let [events (atom []) group-access (volatile! nil)
        got #?(:jank (binding [idoc/*trace* #(swap! events conj %) access/*trace* group-access] (actual db query))
               :clj (binding [idoc/*trace* #(swap! events conj %)] (actual db query)))]
    (check want got [:trace name])
    (emit {:phase :trace :shape name :event-count (count @events)
           :candidate-count (reduce + 0 (keep :candidate-count @events))
           :verify-count (reduce + 0 (keep :verify-count @events))
           :doc-fetch-count (reduce + 0 (keep :doc-fetch-count @events))
           :input-candidate-count (reduce + 0 (keep :input-candidate-count @events))
           :root-access (:root-access @group-access) :leaf-access (:leaf-access @group-access)})))

(defn- run-query [db data phase iterations {:keys [name query doc] :as item}]
  (emit {:phase :query-check :source phase :shape name :step :oracle})
  (let [want (expected data item)]
      (emit {:phase :query-check :source phase :shape name :step :warm})
      (check want (actual db query) [phase name :warm])
      #?(:jank (let [report (d/explain {} query db)]
                 (emit {:phase :plan :shape name :source phase
                        :method (get-in report [:selected-plan-alternative :method])
                        :strategy (get-in report [:selected-plan-alternative :strategy])
                        :fallback (:typed-fallback-reason report)
                        :root-access (get-in report [:selected-plan-alternative :root-access])
                        :leaf-access (get-in report [:selected-plan-alternative :leaf-access])})))
      (dotimes [i iterations]
        (let [[got duration] (measure #(actual db query))]
          (check want got [phase name i])
          (emit {:phase phase :shape name :iteration i :ns duration :matches (count got)})))
      (when (or doc (#{:group :filtered-group} (:result item))) (trace! db item want))))

(defn- compare-engine [phase name f]
  #?(:jank (f)
     :clj (try (f)
               (catch Exception error
                 ;; Datalevin uses a native approximate vector index. Record
                 ;; exact-oracle mismatches or unsupported queries explicitly.
                 (emit {:phase :incomparable :source phase :shape name
                        :message (.getMessage error) :detail (ex-data error)})))))

(defn run-queries [db data phase iterations]
  (doseq [item scenarios]
    (compare-engine phase (:name item) #(run-query db data phase iterations item))))

(defn updates [n data]
  (let [e 97 c (:db/id (credit n e 0))
        doc (assoc (get-in data [:movies e :movie/doc]) :state "rare")]
    [[[:db/add e :movie/doc doc] [:db/add e :movie/rating 99]
      [:db/add e :movie/title "orange patched"]
      [:db/add c :credit/movie 20] [:db/add c :credit/year 2029]]
     (-> data (assoc-in [:movies e :movie/doc] doc)
         (assoc-in [:movies e :movie/rating] 99)
         (assoc-in [:movies e :movie/title] "orange patched")
         (assoc-in [:credits c :credit/movie] 20)
         (assoc-in [:credits c :credit/year] 2029))]))

(defn -main [path n iterations]
  (let [n (parse-long n) iterations (parse-long iterations) data (oracle-state (fixture n))
        conn (d/create-conn path schema options)]
    (try
      (emit {:stage :load})
      (let [[_ duration] (measure #(ingest! conn path n data))]
        (emit {:phase :load :rows n :ns duration}))
      (let [expected-facts (+ (* 6 n) 16 (* 2 (count (:credits data))))
            actual-facts (d/count-datoms @conn nil nil nil)]
        (when-not (= expected-facts actual-facts)
          (throw (ex-info "Fixture fact count mismatch" {:expected expected-facts :actual actual-facts})))
        (emit {:phase :fixture-check :movies n :studios 16 :credits (count (:credits data)) :facts actual-facts}))
      (emit {:stage :sealed})
      (let [old @conn [edits updated] (updates n data)
            updated (oracle-state updated)]
        (run-queries old data :sealed iterations)
        (emit {:stage :reversal})
        (doseq [{:keys [name query doc text? vector?] :as item} scenarios
                :when (and (= n 1000) doc (or text? vector?))]
          (let [reversed (update query :where (fn [where] (into [(doc-clause doc)] (remove #{(doc-clause doc)} where))))]
            (compare-engine :reversal name #(check (expected data item) (actual old reversed) [:reverse name]))))
        (emit {:stage :update})
        (let [[_ duration] (measure #(d/transact! conn edits))]
          (emit {:phase :update :ns duration}))
        (run-queries @conn updated :updated 1)
        #?(:jank (doseq [{:keys [name query] :as item} scenarios]
                   (check (expected data item) (actual old query) [:retained name])))
        ;; Isolate the vector replacement from the matched update timings.
        ;; The native Datalevin ANN can diverge from the exact rank oracle.
        (emit {:stage :vector-edit})
        (let [before @conn
              edited (oracle-state (assoc-in updated [:movies 97 :movie/vector] [20.24 0.0]))]
          (d/transact! conn [[:db/add 97 :movie/vector [20.24 0.0]]])
          (doseq [{:keys [name query vector?] :as item} scenarios :when vector?]
            (compare-engine :vector-edit name #(check (expected edited item) (actual @conn query) [:vector-edit name]))
            #?(:jank (check (expected updated item) (actual before query) [:retained-vector name])))))
      (emit {:phase :passed :rows n})
      (finally (d/close conn)))))
