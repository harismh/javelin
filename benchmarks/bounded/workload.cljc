(ns workload)

(defn rank-of [i] (mod (* 101 i) 29))

(def ordered-form
  '[:find ?score ?id :in $ :where [?id :rank ?score]
    :order-by [?score :desc ?id :asc]])

(defn ordered-input [n]
  (mapv (fn [i] [i :rank (rank-of i)]) (range (dec n) -1 -1)))

(defn ordered-expected [n]
  (for [score (range 28 -1 -1)
        i (range n)
        :when (= score (rank-of i))]
    [score i]))

(defn join-inputs [n skew]
  [(mapv (fn [i] [i :left (if (< i skew) 0 (- i (dec skew)))]) (range n))
   (mapv (fn [i] [i :right (if (< i skew) 0 (- i (dec skew)))]) (range n))])

(def join-form
  '[:find ?left ?right :in $left $right
    :where [$left ?left :left ?key] [$right ?right :right ?key]
    :order-by [?left :asc ?right :desc]])

(defn join-expected [n skew]
  (for [i (range n)
        j (if (< i skew) (range (dec skew) -1 -1) [i])]
    [i j]))

(defn parameters [workload n skew]
  (case workload
    "ordered" [ordered-form [(ordered-input n)] #(ordered-expected n)]
    "duplicates" [ordered-form [(mapv (fn [i]
                                        (let [id (mod (* 31 i) (quot n 8))]
                                          [id :rank (rank-of id)]))
                                      (range n))]
                  #(ordered-expected (quot n 8))]
    "top-k" [(conj ordered-form :offset 17 :limit 32) [(ordered-input n)]
             #(take 32 (drop 17 (ordered-expected n)))]
    "join" [join-form (join-inputs n skew) #(join-expected n skew)]))

(defn cardinality [workload n skew]
  (case workload
    "join" (+ (* skew skew) (- n skew))
    "duplicates" (quot n 8)
    "top-k" (min 32 (max 0 (- n 17)))
    n))

(defn verify-row [workload n skew [seen x y] [a b :as row]]
  (let [valid? (case workload
                 "ordered" (and (<= 0 b (dec n)) (= a (rank-of b))
                                (or (zero? seen) (> x a) (and (= x a) (< y b))))
                 "join" (and (<= 0 a (dec n)) (<= 0 b (dec n))
                             (if (< a skew) (< b skew) (= a b))
                             (or (zero? seen) (< x a) (and (= x a) (> y b)))))]
    (when-not valid?
      (throw (ex-info "Wrong reduced row" {:row seen :actual row})))
    [(inc seen) a b]))

(defn csv-line [fields]
  (apply str (interpose "," fields)))

(defn exact-result! [expected actual]
  (loop [left (seq expected) right (seq actual) n 0]
    (cond
      (and (nil? left) (nil? right)) n
      (and left right (= (first left) (first right))) (recur (next left) (next right) (inc n))
      :else (throw (ex-info "Wrong benchmark result" {:row n :expected (first left) :actual (first right)})))))

(defn verify-result [workload n skew expected rows]
  ;; For complete relations, cardinality plus strict order and membership
  ;; prove that every distinct answer appears once.
  (let [nrows (case workload
                "top-k" (exact-result! (expected) rows)
                "duplicates" (first (reduce (partial verify-row "ordered" (quot n 8) 0)
                                            [0 nil nil] rows))
                (first (reduce (partial verify-row workload n skew) [0 nil nil] rows)))]
    (assert (= nrows (cardinality workload n skew)))
    nrows))
