from pathlib import Path
import sys
driver = Path(sys.argv[1])
p = driver / 'unified_search.cljc'
s=p.read_text().replace('#?(:jank [javelin.query.group-access :as access])))','#?(:jank [javelin.query.group-access :as access])\n            [javelin.m33-profile :as profile]))')
s = s.replace('''(let [[got duration] (measure #(actual db query))]
          (check want got [phase name i])''',
'''(let [samples (volatile! {})
              [got duration] (binding [profile/*samples* samples] (measure #(actual db query)))]
          (when (seq @samples)
            (emit {:phase :profile :source phase :shape name :iteration i :ns duration :stages @samples}))
          (check want got [phase name i])''')
p.write_text(s)
