"""Measure the dense leaf scan and final grouping separately in an isolated source copy."""
from pathlib import Path
import sys

p = Path(sys.argv[1]) / 'javelin/query/dense_group.jank'
s = p.read_text().replace('(:require ', '(:require [javelin.m33-profile :as profile]\n            ', 1)
for old, new in [
    ('(scan-leaf! db physical root weights)', '(profile/timed :dense-leaf-scan #(scan-leaf! db physical root weights))'),
    ('(project! db group-fields mode physical root weights emit!)',
     '(profile/timed :dense-group-projection #(project! db group-fields mode physical root weights emit!))')]:
    assert old in s
    # The aggregate call is inside an existing shorthand function. Use
    # an explicit fn to avoid nested shorthand syntax.
    s = s.replace(old, new.replace('#(', '(fn [] (') + ')', 1)
p.write_text(s)
