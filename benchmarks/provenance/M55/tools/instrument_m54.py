#!/usr/bin/env python3
"""Instrument only a private copy of the frozen M54 compiler."""
import argparse
import hashlib
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("source", type=Path, help="Path to scratch source/src")
a = p.parse_args()
path = a.source / "javelin/query/provenance.jank"
assert hashlib.sha256(path.read_bytes()).hexdigest() == "7f28349be3570c23c10608481476dfcd189474c9ee37579943fc31a9633264f4"
s = path.read_text()


def replace(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new)


replace('  (:require [clojure.set', '  (:include "time.h")\n  (:require [clojure.set')
replace('(def ^:private arm-limit 64)', '''(def ^:dynamic *phase-times* nil)
(defn- profile-nanos []
  (let [ts (cpp/timespec)]
    (cpp/clock_gettime cpp/CLOCK_MONOTONIC (cpp/& ts))
    (long (cpp/+ (cpp/* (cpp/int64_t (.-tv_sec ts)) 1000000000) (.-tv_nsec ts)))))
(defn- phase! [tag f]
  (let [start (profile-nanos) value (f) elapsed (- (profile-nanos) start)]
    (vswap! *phase-times* update tag (fnil +' 0) elapsed)
    value))
(def ^:private arm-limit 64)''')
replace('(query/sections form)\n        bindings', '(phase! :sections #(query/sections form))\n        bindings')
replace('(aggregates find with)\n          _', '(phase! :projection #(aggregates find with))\n          _')
replace('_ (try (query/prepare form (cons {:schema schema :entities {} :ave {} :vae {}\n                                           :vae-revision 0 :revision 0} inputs))\n                 (catch cpp/jank.runtime.object_ref _ (decline :query)))',
        '_ (phase! :validate-query #(try (query/prepare form (cons {:schema schema :entities {} :ave {} :vae {}\n                                           :vae-revision 0 :revision 0} inputs))\n                 (catch cpp/jank.runtime.object_ref _ (decline :query))))')
replace('(expand where (set params)))\n          root', '(phase! :expand #(expand where (set params))))\n          root')
replace('(mapv #(subst % values) patterns)', '(phase! :substitute #(mapv (fn [p] (subst p values)) patterns))')
replace('(tree schema patterns)))\n                         ', '(phase! :tree #(tree schema patterns))))\n                         ')
replace('(mapv #(numeric-test schema patterns %) predicates)', '(phase! :predicate-tests #(mapv (fn [p] (numeric-test schema patterns p)) predicates))')
replace('(or (semijoin/reference-graph schema patterns) (decline :tree))',
        '(phase! :reference-graph #(or (semijoin/reference-graph schema patterns) (decline :tree)))')
replace('(build root nil [])', '(phase! :build-factors #(build root nil []))')
replace('(reduce (fn [m [e a _]] (update m a (fnil conj #{}) (get paths e))) {} patterns)',
        '(phase! :routes #(reduce (fn [m [e a _]] (update m a (fnil conj #{}) (get paths e))) {} patterns))')
replace('(group-plan/prepare form)', '(phase! :group-template #(group-plan/prepare form))')
replace('(native/prepare form)', '(phase! :native-template #(native/prepare form))')
replace('(boolean (unique-basis? plan))', '(phase! :unique-basis #(boolean (unique-basis? plan)))')
replace('(defn compile-plan\n', '''(defn profile-compile [schema form inputs]
  (let [times (volatile! {}) start (profile-nanos)
        result (binding [*phase-times* times] (compile-result schema form inputs))]
    {:result result :phases @times :elapsed-ns (- (profile-nanos) start)}))

(defn compile-plan
''')
path.write_text(s)
