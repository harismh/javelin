#!/usr/bin/env python3
"""Archive verified M62 clocks, lifecycle samples and exact build fingerprints."""
import argparse
import difflib
import gzip
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent

def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def records(root, files):
    return {str(p.relative_to(root)): sha(p) for p in sorted(files)}


def manifest(path, values):
    path.write_text(''.join(f'{digest}  {name}\n' for name,digest in values.items()))


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True)+'\n')


def pack(scratch, evidence):
    evidence.mkdir(parents=True,exist_ok=True)
    src, binary = scratch/'source/src', scratch/'build/m62-bench'
    source = records(src, src.rglob('*.jank'))
    assert source == records(ROOT/'src', (ROOT/'src').rglob('*.jank'))
    manifest(evidence/'source.sha256', source)
    deps = [ROOT/p for p in ('benchmarks/query-maintenance/M52/tools/maintenance_bench.jank',
                           'benchmarks/authorization/tools/authorization_fixture.jank',
                           'benchmarks/authorization/M51/tools/seed.py',
                           'benchmarks/provenance/M53/tools/score.py',
                           'benchmarks/JOB-bench/results/M40/tools/sample.py')]
    manifest(evidence/'tools.sha256', records(ROOT, list(HERE.glob('*.py')) + list(HERE.glob('*.jank')) +
                                                 list(HERE.glob('*.sh')) + list(HERE.glob('*.clj')) + deps))
    target = next((scratch/'build/quick').iterdir())
    objects = records(target, target.rglob('*.o'))
    write_json(evidence/'objects.json', objects)
    seed = json.loads((scratch/'build/seed.json').read_text())
    write_json(evidence/'cache-seed.json', seed)
    benchmark_sha = sha(binary)
    unchanged = sum(objects.get(name.replace('.', '/').replace('-', '_') + '.o') == r['object-sha256']
                    for name,r in seed['reused'].items())
    meta = {'baseline-commit':'9fee4213924b90f49373322887fbcf5e37f0cced','platform':platform.platform(),
            'hardware':'Apple M4 Pro, 14 cores (10 performance / 4 efficiency), 24 GB memory',
            'optimization':'-O 3','jank':subprocess.check_output(['jank','print-binary-version'],text=True).strip(),
            'dlmdb-sha256':sha(ROOT/'target/jank/libdlmdb.dylib'), 'binary-sha256':benchmark_sha,
            'source-manifest-sha256':sha(evidence/'source.sha256'),'tools-manifest-sha256':sha(evidence/'tools.sha256'),
            'seeded-objects':len(seed['reused']), 'unchanged-seeded-objects':unchanged}
    write_json(evidence/'build.json',meta)
    cases = ('timing','memory','datalevin')
    data = {}
    for folder in cases:
        path = scratch/folder
        if folder == 'datalevin' and not path.exists(): continue
        raw = (path/'summary.json').read_bytes(); parsed=json.loads(raw)
        assert (parsed['binary-sha256'] if folder=='datalevin' else parsed['binary'])==benchmark_sha
        assert len(parsed['runs']) == {'timing':54,'memory':18,'datalevin':3}[folder]
        data[folder] = parsed
        (evidence/f'{folder}.json.gz').write_bytes(gzip.compress(raw,mtime=0))
        for name in ('medians','amortization'):
            if (path/f'{name}.json').exists():
                (evidence/f'{folder}-{name}.json.gz').write_bytes(gzip.compress((path/f'{name}.json').read_bytes(),mtime=0))
    if 'datalevin' in data:
        native = next(r for r in data['timing']['runs'] if r['storage'] == 'disk' and r['mode'] == 'direct')
        for run in data['datalevin']['runs']:
            assert [(w['i'],w['ordinal'],w['facts']) for w in run['writes']] == [(w['step'],w['ordinal'],w['facts']) for w in native['writes']]
            assert [(p['i'],p['phase']) for p in run['polls']] == [(p['step'],p['phase']) for p in native['polls']]
    with tarfile.open(evidence/'raw.tar.gz','w:gz',format=tarfile.USTAR_FORMAT) as archive:
        for folder in cases:
            for path in sorted((scratch/folder).glob('*')):
                # JVM warnings contain the local checkout's absolute path.
                if folder == 'datalevin' and path.suffix == '.stderr':
                    continue
                if path.is_file() and (path.suffix in ('.ednl','.stderr') or path.name.endswith(('.memory.csv.gz','.memory.json'))):
                    archive.add(path,arcname=str(path.relative_to(scratch)),recursive=False)
    legacy = scratch/'timing/legacy-full'
    if legacy.exists():
        prior = scratch/'full-diff-source/src'
        prior_binary = scratch/'full-diff-build/m62-bench'
        prior_sources = records(prior, prior.rglob('*.jank'))
        assert set(prior_sources) == set(source)
        manifest(evidence/'source-full-diff.sha256', prior_sources)
        patch = ''.join(''.join(difflib.unified_diff((src/name).read_text().splitlines(keepends=True),
                            (prior/name).read_text().splitlines(keepends=True),
                            fromfile=f'a/src/{name}', tofile=f'b/src/{name}', n=0))
                        for name in prior_sources if prior_sources[name] != source[name])
        (evidence/'restore-full-diff.patch.gz').write_bytes(gzip.compress(patch.encode(),mtime=0))
        raw = (legacy/'summary.json').read_bytes()
        parsed = json.loads(raw)
        assert parsed['binary'] == sha(prior_binary) and len(parsed['runs']) == 3
        prior_target = next((scratch/'full-diff-build/quick').iterdir())
        prior_objects = records(prior_target, prior_target.rglob('*.o'))
        write_json(evidence/'objects-full-diff.json',prior_objects)
        prior_seed = json.loads((scratch/'full-diff-build/seed.json').read_text())
        write_json(evidence/'cache-seed-full-diff.json',prior_seed)
        write_json(evidence/'build-full-diff.json', {'binary-sha256':sha(prior_binary),
            'source-manifest-sha256':sha(evidence/'source-full-diff.sha256'),
            'objects-manifest-sha256':sha(evidence/'objects-full-diff.json')})
        (evidence/'legacy-full.json.gz').write_bytes(gzip.compress(raw,mtime=0))
        (evidence/'legacy-full-medians.json.gz').write_bytes(gzip.compress((legacy/'medians.json').read_bytes(),mtime=0))
        with tarfile.open(evidence/'legacy-full-raw.tar.gz','w:gz',format=tarfile.USTAR_FORMAT) as archive:
            for path in sorted(legacy.iterdir()):
                if path.suffix in ('.ednl','.stderr'):
                    archive.add(path,arcname=path.name,recursive=False)
    print('Archived M62 timing, memory and optional Datalevin measurements.')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('scratch',type=Path);ap.add_argument('evidence',type=Path)
    args=ap.parse_args();pack(args.scratch,args.evidence)
