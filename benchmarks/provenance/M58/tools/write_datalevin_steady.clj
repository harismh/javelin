;; Same fixture and receipt oracle as write_datalevin.clj (primary control).
(require '[datalevin.core :as d] '[datalevin.query.plan :as plan])

(def schema {:post/owner {:db/valueType :db.type/ref}
             :person/kind {:db/valueType :db.type/string}
             :post/score {:db/valueType :db.type/long}
             :post/note {:db/valueType :db.type/string}
             :post/noise {:db/valueType :db.type/long}
             :post/value {:db/valueType :db.type/long :db/cardinality :db.cardinality/many}})
(def posts 1024)
(def warmup 64)
(def form '[:find ?kind (count ?score) (sum ?score) :with ?p
            :where [?p :post/owner ?o] [?p :post/score ?score] [?o :person/kind ?kind]])

(defn fixture []
  (merge
   (into {} (map (fn [owner]
                   [owner {:person/kind (case owner 1 "z" 2 "y" (3 4) "a" "m")}])
                 (range 1 (inc (quot posts 8)))))
   (into {} (map (fn [i]
                   (let [owner (inc (quot i 8))
                         score (cond (#{0 1 8 9} i) 1 (#{3 4} owner) 2 :else (+ 3 (mod i 5)))
                         note (cond (#{32 33 40 41} i) "aa" (and (>= i 16) (zero? (mod i 5))) "bb")]
                     [(+ 10000 i) (cond-> {:post/owner owner :post/score score} note (assoc :post/note note))]))
                 (range posts)))))

(defn initial-tx [data] (for [[e attrs] data [a v] attrs] [:db/add e a v]))
(defn edit [batch i]
  (mapv (fn [j] [:db/add (+ 10000 (mod (+ (* i batch) j) (if (= batch 1) 128 posts)))
                 :post/score (+ 1000000 (* i batch) j)]) (range batch)))
(defn expected-facts [data tx]
  (into #{} (mapcat (fn [[_ e a v]]
                     [{:e e :a a :v (get-in data [e a]) :added false}
                      {:e e :a a :v v :added true}])) tx))
(defn receipt-facts [facts]
  (into #{} (map (fn [f] {:e (:e f) :a (:a f) :v (:v f) :added (:added f)})) facts))
(defn reference [data]
  (->> (for [[_ attrs] data :let [owner (:post/owner attrs)] :when owner]
         [(get-in data [owner :person/kind]) (:post/score attrs)])
       (group-by first)
       (map (fn [[kind rows]] [kind (count rows) (reduce +' 0 (map second rows))]))
       (sort-by first) vec))
(defn verify! [expected actual label]
  (when-not (= expected actual) (throw (ex-info "Datalevin write control mismatch" {:label label :expected expected :actual actual}))))
(defn prime! [dir batch]
  ;; JVM compilation has a separate sacrificial store. The scored store
  ;; still receives exactly the same initial data and 64 warm-up writes.
  (let [conn (d/create-conn dir schema {:wal? false})]
    (try
      (doseq [tx (partition-all 512 (initial-tx (fixture)))] (d/transact! conn (vec tx)))
      (dotimes [i 512] (d/transact! conn (edit batch i)))
      (d/q form (d/db conn))
      (finally (d/close conn)))))

(defn prepare-input [data batch samples]
  (loop [i 0 data data txs (transient []) facts (transient [])]
    (if (= i samples)
      {:data data :txs (persistent! txs) :facts (persistent! facts)}
      (let [tx (edit batch (+ i warmup))]
        (recur (inc i) (reduce (fn [m [_ e a v]] (assoc-in m [e a] v)) data tx)
               (conj! txs tx) (conj! facts (expected-facts data tx)))))))

(defn timed-loop [conn txs]
  (let [start (System/nanoTime)
        recorded (loop [i 0 out (transient [])]
                   (if (= i (count txs)) (persistent! out)
                     (let [tx (nth txs i)
                           t (System/nanoTime)
                           report (d/transact! conn tx)
                           elapsed (- (System/nanoTime) t)]
                       (recur (inc i) (conj! out [elapsed (- t start) (:tx-data report)])))))]
    {:recorded recorded :wall-ns (- (System/nanoTime) start)}))

(defn steady! [dir batch samples]
  (let [conn (d/create-conn dir schema {:wal? false})]
    (try
      (let [initial (fixture)
            _ (doseq [tx (partition-all 512 (initial-tx initial))] (d/transact! conn (vec tx)))
            _ (verify! (reference initial) (vec (sort-by first (d/q form (d/db conn)))) :initial)
            warm (loop [i 0 data initial]
                   (if (= i warmup) data
                     (let [tx (edit batch i)
                           receipt (:tx-data (d/transact! conn tx))]
                       (verify! (expected-facts data tx) (receipt-facts receipt) :warmup-receipt)
                       (recur (inc i) (reduce (fn [m [_ e a v]] (assoc-in m [e a] v)) data tx)))))
            {:keys [txs facts data]} (prepare-input warm batch samples)
            {:keys [recorded wall-ns]} (timed-loop conn txs)]
        (verify! samples (count recorded) :sample-count)
        (doseq [i (range samples)]
          (let [[elapsed offset receipt] (nth recorded i)]
            (verify! (* 2 batch) (count receipt) :receipt-count)
            (verify! (nth facts i) (receipt-facts receipt) :receipt-facts)
            (prn {:stage :sample :i i :batch batch :facts (* 2 batch)
                  :write-ns elapsed :wall-offset-ns offset})))
        (verify! (reference data) (vec (sort-by first (d/q form (d/db conn)))) :final-answer)
        (prn {:stage :done :mode :plain :storage :disk :posts posts :batch batch :warmup warmup
              :samples samples :changed-facts (* 2 batch samples) :wall-ns wall-ns :jvm-prime-writes 512}))
      (finally (d/close conn)))))

(try (let [[dir batch samples] *command-line-args*
           batch (parse-long batch)]
       (prime! (str dir "/prime") batch)
       (steady! (str dir "/scored") batch (parse-long samples)))
     (finally (plan/shutdown-pipe-thread-pool!) (shutdown-agents)))
