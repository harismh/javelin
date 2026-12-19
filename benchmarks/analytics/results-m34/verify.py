"""Validate the original driver contract for all archived M34 comparative processes."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

BASE = Path(__file__).resolve().parent
ARMS = ('m33', 'm34', 'datalevin')
SIZES = (1000, 5000)
SHAPES = {
    'doc-small', 'doc-broad', 'doc-small-forward', 'doc-broad-forward',
    'doc-small-group', 'doc-broad-group', 'text-control', 'vector-control',
    'text-forward', 'rank-incoming', 'text-doc-broad', 'text-doc-forward',
    'text-doc-incoming', 'text-doc-group', 'vector-doc-verify', 'vector-doc-group',
    'vector-doc-small', 'three-search-group', 'ranked-group',
}

def field(line, key):
    m = re.search(rf':{re.escape(key)} ([^, }}\]]+)', line)
    return m.group(1) if m else None

count = 0
for n in SIZES:
    for rep in (1, 2):
        for arm in ARMS:
            d = BASE / f'{n}-{rep}-{arm}'
            result = json.loads((d / 'result.json').read_text())
            assert (result['size'], result['trial'], result['arm'], result['iterations']) == (n, rep, arm, 12)
            observed = Counter((o['phase'], o['shape']) for o in result['observations'])
            incompatible = {tuple(x) for x in result['incompatible']}
            assert arm == 'datalevin' or not incompatible
            for phase, required in [('sealed', 12), ('updated', 1)]:
                for shape in SHAPES:
                    assert observed[phase, shape] == (0 if (phase, shape) in incompatible else required)
            count += len(result['observations'])
            raw = (d / 'raw.edn').read_text()
            assert f'{{:phase :passed, :rows {n}}}' in raw
            assert all(observation['ns'] > 0 for observation in result['observations'])
            assert all(result['disk'][key] > 0 for key in ['physical_bytes', 'logical_bytes'])
            if arm != 'datalevin':
                dense_or_baseline = [e for e in result['events'] if field(e,'phase') == ':trace'
                                      and field(e,'shape') == ':doc-broad-group']
                expected_method = ':fused-dense-block' if arm == 'm34' else ':block-scan'
                assert len(dense_or_baseline) == 2 and all(expected_method in e for e in dense_or_baseline)
            # Each scored timing has a corresponding normalized raw event.
            recorded = [(field(e,'phase')[1:], field(e,'shape')[1:], int(field(e,'ns')), int(field(e,'matches')))
                        for e in raw.splitlines() if field(e,'phase') in (':sealed', ':updated')
                        and (field(e,'phase')[1:],field(e,'shape')[1:]) not in incompatible]
            assert recorded == [(o['phase'],o['shape'],o['ns'],o['matches']) for o in result['observations']]
print(f'12 verified processes, {count} scored observations')
for size in SIZES:
    text = (BASE / 'diagnostics' / f'm34-{size}.edn').read_text()
    records = [e for e in text.splitlines() if field(e,'phase') == ':trace' and field(e,'shape') == ':doc-broad-forward']
    assert len(records) == 2 and all(':method :dense-forward' in e for e in records)
    assert f'{{:phase :passed, :rows {size}}}' in text
    assert (BASE / 'diagnostics' / f'm33-{size}.edn').read_text().count(':phase :profile') >= 8
print('Actual dense-forward trace and full diagnostic oracle passed at both sizes')
for arm in ('m33', 'm34'):
    for kind in ('overlap', 'idle'):
        text = (BASE / 'diagnostics' / f'crossover-{arm}-{kind}.edn').read_text()
        assert '{:phase :passed}' in text
        assert text.count(':phase :sample') == 7 * 3 * 8
        assert text.count(':phase :trace') == 7 * 3
for kind, sizes in [('overlap', 8), ('idle', 9), ('final', 9)]:
    text = (BASE / 'diagnostics' / f'forward-crossover-{kind}.edn').read_text()
    assert '{:phase :passed}' in text
    assert text.count(':phase :sample') == sizes * 2 * 12
    assert text.count(':phase :trace') == sizes * 2
    if kind == 'final':
        for line in text.splitlines():
            if field(line, 'phase') != ':trace':
                continue
            size = field(line, 'size')
            dense = field(line, 'route') == ':auto' and size in ('1280', '2048', '3200', '5000', ':small-fixture')
            assert (':method :dense-forward' in line) == dense, line
print('All cohort diagnostic inventories and the guarded cutoff trace match')
followup = 0
for arm in ('m33', 'm34'):
    for rep in (1, 2):
        trial = BASE / 'followup' / f'5000-{rep}-{arm}'
        r = json.loads((trial / 'result.json').read_text())
        assert (r['arm'], r['size'], r['trial'], r['iterations']) == (arm, 5000, rep, 12)
        assert not r['incompatible']
        observed = Counter((o['phase'], o['shape']) for o in r['observations'])
        for shape in SHAPES:
            assert observed['sealed',shape] == 12 and observed['updated',shape] == 1
        raw = (trial / 'raw.edn').read_text()
        assert '{:phase :passed, :rows 5000}' in raw
        followup += len(r['observations'])
assert followup == 988
print(f'4 verified follow-up processes, {followup} additional timed observations')
manifest = BASE / 'evidence.SHA256SUMS'
if manifest.exists():
    for line in manifest.read_text().splitlines():
        digest, name = line.split('  ', 1)
        assert hashlib.sha256((BASE / name).read_bytes()).hexdigest() == digest, name
    print('All archived evidence checksums match')
