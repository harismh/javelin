"""Verify the extracted M36 focused regression evidence."""
from pathlib import Path
import re
base = Path(__file__).resolve().parent
markers = {
    "candidate_relation": ":candidate-relation-passed",
    "forward_gather": ":forward-gather-passed",
    "dense_forward": ":dense-forward-passed",
    "dense_group": "JANK-DENSE-GROUP-PASSED",
    "group_count": "JANK-GROUP-COUNT-PASSED",
    "group_access": "JANK-GROUP-ACCESS-PASSED",
    "unified_search": "JANK-UNIFIED-SEARCH-PASSED",
    "search_hybrid": "JANK-SEARCH-HYBRID-PASSED",
    "project_rows": ":jank-project-rows-passed",
    "fused_rows": ":jank-fused-rows-passed",
    "query_planner": ":jank-query-planner-passed",
    "compiler_plans": "compiler plans and execution passed",
    "compiler_properties": "compiler properties passed",
}
for name, marker in markers.items():
    log = (base / "logs" / (name + ".log")).read_text()
    assert marker in log, name
    assert not any(e in log for e in ("#error {", "Traceback (most recent", "Assert failed")), name
props = (base / "logs/compiler_properties.log").read_text()
assert ":jit? true" in props and ":cases 6" in props
assert len(re.search(r":families #\{([^}]*)\}", props).group(1).split()) == 37
print("13 focused suites passed, including 6 all-disk cases across 37 families")
