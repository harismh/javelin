"""Verify field-coverage trace invariants and the post-M35 forward cutoff."""
from collections import Counter
from pathlib import Path
import re

BASE = Path(__file__).resolve().parent
for size in (1000, 5000):
    text = (BASE / f'field-coverage-{size}.edn').read_text()
    assert f'{{:phase :passed, :rows {size}}}' in text
    counts = Counter()
    for line in text.splitlines():
        if ':lease-ns' not in line:
            continue
        phase, shape, route = (re.search(rf':{key} :([\w-]+)', line)[1] for key in ('phase', 'shape', 'route'))
        counts[phase, shape, route] += 1
        number = size if phase == 'sealed' else size + 1
        if route == 'legacy':
            assert ':method :replacement-scan' in line and f':row-ids {number}' in line
        else:
            assert ':method :attribute-coverage' in line and ':row-ids 0' in line
            if phase == 'sealed':
                assert ':fixed-records 0' in line and ':patched-attributes #{}' in line
            elif shape == 'forward':
                assert ':fixed-records 1' in line and ':patched-attributes #{:movie/rating}' in line
            else:
                assert ':fixed-records 1' in line and ':patched-attributes #{:credit/movie}' in line
                assert ':credit/movie #{4}' in line and ':pages 1' in line
                assert f':value-bytes {size * 16 - 12}' in line
                assert f':bitmap-bytes {size // 2}' in line
        assert int(re.search(r':lease-ns (\d+)', line)[1]) > 0
        assert int(re.search(r':query-ns (\d+)', line)[1]) > 0
    assert len(counts) == 8 and set(counts.values()) == {12}, counts
    print(f'{size}: all 96 scoped/legacy lease and exact-query observations verified')
text = (BASE / 'forward-crossover.edn').read_text()
assert '{:phase :passed}' in text and text.count(':phase :sample') == 216
traces = [line for line in text.splitlines() if ':phase :trace' in line]
assert len(traces) == 18
for line in traces:
    size = re.search(r':size ([^, }]+)', line)[1]
    route = re.search(r':route :([\w-]+)', line)[1]
    dense = route == 'auto' and size not in ('128', '512')
    assert (':method :dense-forward' in line) == dense, line
assert 'JANK-ATTRIBUTE-COVERAGE-PASSED' in (BASE / 'legacy-v1-test.log').read_text()
print('216 crossover timings and all route traces, plus v1 migration regression verified')
