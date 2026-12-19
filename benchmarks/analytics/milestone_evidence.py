#!/usr/bin/env python3
"""Archive normalized raw trials and verify a serial benchmark matrix."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SHAPES = {
    'doc-small', 'doc-broad', 'doc-small-forward', 'doc-broad-forward',
    'doc-small-group', 'doc-broad-group', 'text-control', 'vector-control',
    'text-forward', 'rank-incoming', 'text-doc-broad', 'text-doc-forward',
    'text-doc-incoming', 'text-doc-group', 'vector-doc-verify', 'vector-doc-group',
    'vector-doc-small', 'three-search-group', 'ranked-group',
}


def normalize(raw):
    raw = raw.replace(str(ROOT), '$REPO').replace(str(Path.home()), '$USER_HOME')
    return re.sub(r'(?:/private)?/var/folders/[^/]+/[^/]+/T(?=/)', '$TMP', raw).replace('/private/tmp/', '$TMP/')


def field(line, key):
    m = re.search(rf':{re.escape(key)} ([^, }}\]]+)', line)
    return m.group(1) if m else None


def copy_trials(source, target):
    for result in sorted(source.glob('*/result.json')):
        output = target / result.parent.name
        output.mkdir(parents=True, exist_ok=True)
        for file in ('raw.edn', 'result.json'):
            (output / file).write_text(normalize((result.parent / file).read_text()))


def verify(directory, arms, sizes, trials, iterations):
    count = 0
    expected = {f'{size}-{rep}-{arm}' for arm in arms for size in sizes for rep in range(1, trials + 1)}
    actual = {p.parent.name for p in directory.glob('*/result.json')}
    assert actual == expected, (expected - actual, actual - expected)
    for name in sorted(expected):
        path = directory / name
        result = json.loads((path / 'result.json').read_text())
        size, rep, arm = result['size'], result['trial'], result['arm']
        assert (f'{size}-{rep}-{arm}', result['iterations']) == (name, iterations)
        incompatible = {tuple(x) for x in result['incompatible']}
        assert arm == 'datalevin' or not incompatible
        observed = Counter((o['phase'], o['shape']) for o in result['observations'])
        for phase, required in [('sealed', iterations), ('updated', 1)]:
            for shape in SHAPES:
                assert observed[phase, shape] == (0 if (phase, shape) in incompatible else required)
        raw = (path / 'raw.edn').read_text()
        assert f'{{:phase :passed, :rows {size}}}' in raw
        credit_count = sum(1 + e % 4 for e in range(1, size + 1))
        fixture = [line for line in raw.splitlines() if field(line, 'phase') == ':fixture-check']
        assert len(fixture) == 1 and all(int(field(fixture[0], k)) == v for k, v in {
            'movies': size, 'studios': 16, 'credits': credit_count,
            'facts': 6 * size + 16 + 2 * credit_count,
        }.items())
        recorded = [(field(e,'phase')[1:], field(e,'shape')[1:], int(field(e,'ns')), int(field(e,'matches')))
                    for e in raw.splitlines() if field(e,'phase') in (':sealed', ':updated')
                    and (field(e,'phase')[1:],field(e,'shape')[1:]) not in incompatible]
        assert recorded == [(o['phase'], o['shape'], o['ns'], o['matches']) for o in result['observations']]
        assert all(row['ns'] > 0 for row in result['observations'])
        assert result['disk']['physical_bytes'] > 0 and result['disk']['logical_bytes'] > 0
        count += len(result['observations'])
    print(f'{len(actual)} verified processes, {count} timed observations')


def checksum(directory, write):
    manifest = directory / 'evidence.SHA256SUMS'
    files = [p for p in sorted(directory.rglob('*')) if p.is_file() and p != manifest]
    if write:
        manifest.write_text(''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(directory)}\n' for p in files))
    if manifest.exists():
        expected = {name: digest for digest, name in (line.split('  ', 1) for line in manifest.read_text().splitlines())}
        assert set(expected) == {str(p.relative_to(directory)) for p in files}
        for p in files:
            assert hashlib.sha256(p.read_bytes()).hexdigest() == expected[str(p.relative_to(directory))], p
        print(f'{len(files)} archived evidence checksums match')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, help='Copy normalized trials from this raw-output directory')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--arms', nargs='+', required=True)
    parser.add_argument('--sizes', nargs='+', type=int, default=[1000, 5000])
    parser.add_argument('--trials', type=int, default=2)
    parser.add_argument('--iterations', type=int, default=12)
    parser.add_argument('--write-checksums', action='store_true')
    args = parser.parse_args()
    if args.archive:
        copy_trials(args.archive, args.output)
    verify(args.output, args.arms, args.sizes, args.trials, args.iterations)
    checksum(args.output, args.write_checksums)


if __name__ == '__main__':
    main()
