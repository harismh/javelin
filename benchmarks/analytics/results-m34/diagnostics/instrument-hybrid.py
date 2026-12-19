"""Add stage timers to copied hybrid sources; the scored source stays unchanged."""
from pathlib import Path
import sys

src = Path(sys.argv[1])
driver = Path(sys.argv[2])
arm = sys.argv[3]
p = src / 'javelin/query/hybrid.jank'
s = p.read_text().replace('(:require ', '(:require [javelin.m33-profile :as profile]\n            ', 1)

def replace(old, new):
    global s
    if old not in s:
        raise ValueError(f'Missing stage boundary in {p}: {old}')
    s = s.replace(old, new, 1)

replace('(match-steps steps indexes probe rows)', '(profile/timed :hybrid-match #(match-steps steps indexes probe rows))')
replace('finish #(query/execute-candidates prepared remaining % count?)',
        'finish (fn [matched] (profile/timed :hybrid-finish #(query/execute-candidates prepared remaining matched count?)))')
if arm == 'm33':
    replace('rows (when-not explain? (candidates plan))',
            'rows (when-not explain? (profile/timed :hybrid-candidates #(candidates plan)))')
else:
    # Instrument the actual selection path and preserve the driver oracle.
    replace('(dense-join database plan)', '(profile/timed :hybrid-dense #(dense-join database plan))')
    replace('(query/execute-candidates prepared [] (second dense) count?)',
            '(profile/timed :hybrid-finish #(query/execute-candidates prepared [] (second dense) count?))')
    replace('(candidate-ids plan)', '(profile/timed :hybrid-candidates #(candidate-ids plan))')
    replace('(candidates plan)))\n        finish', '(profile/timed :hybrid-candidates #(candidates plan))))\n        finish')
    replace('(store/with-query-fields database attrs (constantly nil)',
            '(profile/timed :hybrid-field-lease (fn [] (store/with-query-fields database attrs (constantly nil)')
    replace('(selection/select! db node (:lo domain) (:hi domain) ids',
            '(profile/timed :hybrid-select-rows (fn [] (selection/select! db node (:lo domain) (:hi domain) ids')
    replace('[:rows result])))))))\n            [:ids ids]',
            '[:rows result])))))))))))\n            [:ids ids]')
    p2 = driver / 'unified_search.cljc'
    driver_text = p2.read_text().replace('[javelin.m33-profile :as profile]))','[javelin.m33-profile :as profile]\n            [javelin.query.hybrid :as hybrid]))')
    driver_text = driver_text.replace('group-access (volatile! nil)', 'group-access (volatile! nil) selection-access (volatile! nil)')
    driver_text = driver_text.replace('access/*trace* group-access]', 'access/*trace* group-access hybrid/*selection-trace* selection-access]')
    driver_text = driver_text.replace(':root-access (:root-access @group-access)', ':selection-access @selection-access :root-access (:root-access @group-access)')
    p2.write_text(driver_text)
replace('(store/with-query-probes database', '(profile/timed :hybrid-probe-lease (fn [] (store/with-query-probes database')
replace('[:rows matched] [:fallback :hybrid-fanout-limit]))))]', '[:rows matched] [:fallback :hybrid-fanout-limit]))))))]')
p.write_text(s)
