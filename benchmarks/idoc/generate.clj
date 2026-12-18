;; Document generator adapted from Datalevin fc56446e, benchmarks/idoc-bench
;; Reproduces its original Java Random vocabulary and document construction.
(import (java.util Random))
(def tags
  ["urgent" "todo" "followup" "meeting" "project" "customer" "issue"
   "feature" "blocker" "idea" "note" "action" "bug" "enhancement" "question"
   "help" "wontfix" "duplicate" "invalid" "documentation" "security" "test"
   "refactor" "performance" "ux" "backend" "frontend" "mobile" "api" "database"])

(def langs
  ["en" "es" "fr" "de" "zh" "ja" "ko" "pt" "ru" "it" "nl" "pl" "sv" "da"
   "no" "fi" "cs" "hu" "ro" "tr" "ar" "he" "th" "vi" "id" "ms" "hi" "bn"])

(def personas
  ["developer" "manager" "founder" "analyst" "support" "designer" "architect"
   "qa" "devops" "sre" "pm" "cto" "ceo" "intern" "contractor" "consultant"])

(def topics
  ["roadmap" "billing" "onboarding" "incident" "design" "infra" "security"
   "performance" "migration" "integration" "deployment" "testing" "review"
   "planning" "retrospective" "standup" "demo" "release" "hotfix" "rollback"])

(def sources
  ["chat" "email" "call" "doc" "note" "slack" "teams" "zoom" "jira" "github"
   "confluence" "notion" "linear" "asana" "trello" "discord" "webhook" "api"])

(def cities
  ["SF" "NYC" "LA" "SEA" "LON" "BER" "PAR" "TOK" "SYD" "SIN" "HKG" "DUB"
   "AMS" "TOR" "VAN" "CHI" "BOS" "ATL" "MIA" "DEN" "PHX" "DAL" "HOU" "PDX"
   "AUS" "MSP" "DET" "PHL" "SLC" "STL" "ORL" "TPA" "CLT" "RDU" "IND" "CLE"])

(def teams
  ["red" "blue" "green" "yellow" "purple" "orange" "pink" "cyan" "alpha"
   "beta" "gamma" "delta" "epsilon" "zeta" "eta" "theta" "iota" "kappa"])

(def entities
  ["acme" "globex" "initech" "umbrella" "stark" "wayne" "oscorp" "lexcorp"
   "cyberdyne" "weyland" "tyrell" "massive" "abstergo" "aperture" "black-mesa"
   "vault-tec" "capsule" "waystar" "hooli" "pied-piper" "raviga" "endframe"])

(def kinds
  ["chat" "email" "note" "task" "ticket" "alert" "notification" "reminder"
   "event" "meeting" "call" "message" "comment" "review" "approval" "request"])

(def base-ts 1700000000000)

(defn- rand-choice
  [^Random r coll]
  (nth coll (.nextInt r (count coll))))

(defn- rand-tags
  [^Random r max-count]
  (let [n (inc (.nextInt r max-count))]
    (vec (repeatedly n #(rand-choice r tags)))))

(defn- rand-entities
  [^Random r]
  (let [n (inc (.nextInt r 3))]
    (vec (repeatedly n #(rand-choice r entities)))))

(defn- make-event
  [^Random r id idx]
  {:ts     (+ base-ts id (* idx 1000) (.nextInt r 100000))
   :kind   (rand-choice r kinds)
   :tags   (rand-tags r 3)
   :entity {:name (rand-choice r entities)}
   :score  (double (.nextDouble r))})

(defn- make-doc
  [^Random r id]
  {:profile {:age     (+ 18 (.nextInt r 50))
             :lang    (rand-choice r langs)
             :persona (rand-choice r personas)}
   :stats   {:score     (double (.nextDouble r))
             :last_seen (+ base-ts (.nextInt r 2000000))}
   :facts   {"city" (rand-choice r cities)
             "team" (rand-choice r teams)}
   :memory  {:topic    (rand-choice r topics)
             :source   (rand-choice r sources)
             :entities (rand-entities r)}
   :tags    (rand-tags r 4)
   :events  (vec (map-indexed (fn [idx _] (make-event r id idx))
                              (range (inc (.nextInt r 4)))))})

(defn- generate-docs
  [records seed]
  (let [r (Random. seed)]
    (vec (map (fn [id] (make-doc r id)) (range 1 (inc records))))))


(let [[size dest] *command-line-args*
      n (parse-long size)
      docs (generate-docs n 42)
      r (Random. 43)
      choose (fn [xs] (rand-choice r xs))
      predicates (vec (for [i (range 12)]
                        [[:nested (choose langs)]
                         [:range [(double (/ i 20)) (double (+ (/ i 20) 0.15))]]
                         [:wildcard-one (choose cities)]
                         [:wildcard-depth (choose entities)]
                         [:array (choose tags)]
                         [:multi [(choose tags) (choose kinds)]]]))
      schedule (vec (for [i (range 120)]
                       (let [id (+ 1 (.nextInt r n))
                             score (.nextDouble r)
                             seen (+ base-ts (.nextInt r 2000000))]
                         [(case (mod i 4) 0 :read 1 :patch 2 :query 3 :replace)
                          id score seen (nth (nth predicates (mod i (count predicates))) (mod (quot i 4) 6))])))]
  (spit dest (pr-str {:seed 42 :docs docs :predicates (vec (mapcat identity predicates)) :schedule schedule})))
