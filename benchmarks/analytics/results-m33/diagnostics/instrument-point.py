from pathlib import Path
import sys
src=Path(sys.argv[1])
p=src/'javelin/query/group_count.jank'
s=p.read_text()
old='''(store/with-group-probes database (constantly nil)
                    (fn [db read!] (point-count db read! request ids count?)))'''
new='''(profile/timed :point-query
                    (fn [] (store/with-group-probes database (constantly nil)
                             (fn [db read!] (profile/timed :point-count
                                              #(point-count db read! request ids count?))))))'''
assert old in s
s=s.replace(old,new,1)
old='''(try (plan/plan db request)'''
new='''(try (profile/timed :point-plan #(plan/plan db request))'''
assert old in s
s=s.replace(old,new,1)
old='''(finish request count?
               #(grouped/reduce-groups
                  (partial point-produce! read! shape index ids (:group-fields physical))
                  %1 %2))'''
new='''(profile/timed :point-aggregate
               (fn [] (finish request count?
                        #(grouped/reduce-groups
                           (partial point-produce! read! shape index ids (:group-fields physical))
                           %1 %2))))'''
assert old in s
s=s.replace(old,new,1)
p.write_text(s)
p=src/'javelin/columns/transactional.jank'
s=p.read_text()
old='''  (with-checked-base txn header
    (fn [{:keys [pool columns] :as db} clean?]
      (columns/with-read db'''
new='''  (let [t (profile/now)]
  (with-checked-base txn header
    (fn [{:keys [pool columns] :as db} clean?]
      (profile/record! :point-borrow-base t)
      (columns/with-read db'''
assert old in s
s=s.replace(old,new,1)
old='''(columns/cell-at pool col eid)))))))))))

(defn with-probes'''
new='''(columns/cell-at pool col eid))))))))))))

(defn with-probes'''
assert old in s
s=s.replace(old,new,1)
p.write_text(s)
