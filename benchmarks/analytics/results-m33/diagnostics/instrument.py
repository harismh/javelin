from pathlib import Path
import sys
src=Path(sys.argv[1])
driver=Path(sys.argv[2])
def edit(name, pairs):
    path = src / 'javelin' / name
    s = path.read_text()
    s = s.replace('(:require ', '(:require [javelin.m33-profile :as profile]\n            ', 1)
    for old,new in pairs:
        assert old in s, (name,old)
        s=s.replace(old,new,1)
    path.write_text(s)

edit('columns/transactional.jank', [
('  (with-checked-base txn header\n    (fn [db clean?]\n      (let [cols', '  (let [t (profile/now)]\n    (with-checked-base txn header\n    (fn [db clean?]\n      (profile/record! :borrow-checked-base t)\n      (let [cols'),
('''(overlay/attribute-patches view
                (lmdb/reduce-prefix txn "e/" :keys
                  (fn [out key _]
                    (let [eid (parse-long (subs key 2))]
                      (assoc out eid (select-keys (get entities eid) attrs)))) {})))]
        (when (overlay/page-eligible? view header patches)
          (overlay/with-patches view header patches f))))))''', '''(let [rows (profile/timed :collect-replacements
                           #(lmdb/reduce-prefix txn "e/" :keys
                              (fn [out key _]
                                (let [eid (parse-long (subs key 2))]
                                  (assoc out eid (select-keys (get entities eid) attrs)))) {}))]
                (profile/timed :derive-patches #(overlay/attribute-patches view rows))))]
        (let [t (profile/now)]
          (when (overlay/page-eligible? view header patches)
            (overlay/with-patches view header patches
              (fn [typed] (profile/record! :prepare-pages t) (f typed))))))))))''')])
edit('query/group_count.jank', [
('(hybrid/candidate-ids ranked)', '(profile/timed :search-candidates #(hybrid/candidate-ids ranked))'),
('''(let [{:keys [root tree] :as physical} (plan/plan db request)
                              leaves (branch/leaves tree root (:columns db))
                              selected (access/plan db physical ids (= :explain mode))]''',
'''(let [{:keys [root tree] :as physical} (profile/timed :plan #(plan/plan db request))
                              leaves (profile/timed :branch-leaves #(branch/leaves tree root (:columns db)))
                              selected (profile/timed :access-plan #(access/plan db physical ids (= :explain mode)))]'''),
('''[:result (finish request count?
                                       #(reduce-groups db physical leaves selected %1 %2))]''',
'''[:result (profile/timed :aggregate
                                       (fn [] (finish request count?
                                                #(reduce-groups db physical leaves selected %1 %2))))]'''),
('''(store/with-query-fields database attrs #(vector :fallback %) run)''', '''(profile/timed :query-fields (fn [] (store/with-query-fields database attrs #(vector :fallback %) run)))''')
])
p = driver / 'unified_search.cljc'
s=p.read_text().replace('#?(:jank [javelin.query.group-access :as access])))','#?(:jank [javelin.query.group-access :as access])\n            [javelin.m33-profile :as profile]))')
s = s.replace('''(let [[got duration] (measure #(actual db query))]
          (check want got [phase name i])''',
'''(let [samples (volatile! {})
              [got duration] (if (#{:group :filtered-group} (:result item))
                               (binding [profile/*samples* samples] (measure #(actual db query)))
                               (measure #(actual db query)))]
          (when (seq @samples)
            (emit {:phase :profile :source phase :shape name :iteration i :ns duration :stages @samples}))
          (check want got [phase name i])''')
p.write_text(s)
