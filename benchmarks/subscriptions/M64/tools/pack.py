#!/usr/bin/env python3
"""Archive paired M64 clocks, raw output and verified native source/build identity."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
M63 = ROOT / 'benchmarks/subscriptions/M63/evidence'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def records(root, paths):
    return {p.relative_to(root).as_posix(): sha(p) for p in sorted(paths)}


def manifest(path, values):
    path.write_text(''.join(f'{digest}  {name}\n' for name,digest in values.items()))


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True)+'\n')


def build_record(build, evidence, name):
    seed = json.loads((build/'seed.json').read_text())
    object_root = next((build/'quick').iterdir())
    objects = records(object_root, object_root.rglob('*.o'))
    unchanged = sum(objects.get(module.replace('.','/').replace('-','_')+'.o') == v['object-sha256']
                    for module,v in seed['reused'].items())
    assert unchanged == len(seed['reused']), (name, unchanged, len(seed['reused']))
    write_json(evidence/f'objects-{name}.json', objects)
    write_json(evidence/f'cache-seed-{name}.json', seed)
    return {'helper-sha256':sha(build/'m64-bench'),
            'primary-sha256':sha(build/'m63-bench') if (build/'m63-bench').is_file() else None,
            'seeded-objects':len(seed['reused']),
            'unchanged-seeded-objects':unchanged, 'changed-modules':seed['changed'], 'invalidated-modules':seed['invalidated']}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('scratch',type=Path);p.add_argument('evidence',type=Path);p.add_argument('m63',type=Path)
    p.add_argument('--final-source',type=Path)
    p.add_argument('--final-build',type=Path)
    a=p.parse_args()
    scratch,evidence=a.scratch,a.evidence
    evidence.mkdir(parents=True,exist_ok=True)
    baseline=scratch/'baseline-source/src'; first_cut=scratch/'candidate-source/src'
    candidate=a.final_source or scratch/'final-source/src'
    final_build=a.final_build or scratch/'final-build'
    prior=records(baseline,baseline.rglob('*.jank'))
    expected={line.split(maxsplit=1)[1]:line.split(maxsplit=1)[0] for line in (M63/'source-m63.sha256').read_text().splitlines()}
    assert prior==expected
    archived=json.loads((M63/'build.json').read_text())
    assert sha(a.m63)==archived['m63-binary-sha256']
    assert sha(ROOT/'target/jank/libdlmdb.dylib')==archived['dlmdb-sha256']
    assert sha(M63/'source-m63.sha256')==archived['m63-source-manifest-sha256']
    new=records(candidate,candidate.rglob('*.jank'))
    assert new==records(ROOT/'src',(ROOT/'src').rglob('*.jank')), 'M64 source changed after build snapshot'
    manifest(evidence/'source-m63.sha256',prior);manifest(evidence/'source-m64.sha256',new)
    manifest(evidence/'source-m64-first-cut.sha256',records(first_cut,first_cut.rglob('*.jank')))
    tools=[*HERE.glob('*.py'),*HERE.glob('*.jank'),*HERE.glob('*.sh'),*HERE.glob('*.clj')]
    tools += [ROOT/x for x in ('benchmarks/subscriptions/M63/tools/m63_bench.jank',
      'benchmarks/subscriptions/M63/tools/score.py','benchmarks/subscriptions/M62/tools/m62_bench.jank',
      'benchmarks/subscriptions/M62/tools/score.py','benchmarks/subscriptions/M62/tools/poll_datalevin.clj',
      'benchmarks/query-maintenance/M52/tools/maintenance_bench.jank','benchmarks/authorization/tools/authorization_fixture.jank',
      'benchmarks/authorization/M51/tools/seed.py','benchmarks/provenance/M53/tools/score.py',
      'benchmarks/JOB-bench/results/M40/tools/sample.py')]
    manifest(evidence/'tools.sha256',records(ROOT,tools))
    first_build=build_record(scratch/'build',evidence,'first-cut')
    candidate_build=build_record(final_build,evidence,'m64')
    helper_build=build_record(scratch/'baseline-helper-build',evidence,'baseline-helper')
    meta={'baseline-commit':'66d4f8d3b7b3341b83e283ea48ce7c6c3cb574d5',
          'platform':platform.platform(),'hardware':'Apple M4 Pro, 14 cores (10 performance / 4 efficiency), 24 GB memory',
          'optimization':'-O 3','jank':subprocess.check_output(['jank','print-binary-version'],text=True).strip(),
          'dlmdb-sha256':sha(ROOT/'target/jank/libdlmdb.dylib'),'m63-binary-sha256':sha(a.m63),
          'm63-source-manifest-sha256':sha(evidence/'source-m63.sha256'),'m64-source-manifest-sha256':sha(evidence/'source-m64.sha256'),
          'tools-manifest-sha256':sha(evidence/'tools.sha256'),'m64-build':candidate_build,
          'first-cut-build':first_build,'baseline-helper-build':helper_build,
          'first-cut-source-manifest-sha256':sha(evidence/'source-m64-first-cut.sha256')}
    write_json(evidence/'build.json',meta)
    expected_binaries={'m63':sha(a.m63),'m64':candidate_build['primary-sha256']}
    summary_dirs=[]
    for directory in sorted(scratch.iterdir()):
        if not (directory/'summary.json').is_file(): continue
        name=directory.name
        raw=(directory/'summary.json').read_bytes();summary=json.loads(raw)
        if name.startswith('datalevin'):
            assert summary['binary-sha256']==candidate_build['helper-sha256']
        elif summary['suite']=='lifecycle':
            assert summary['binaries']=={'m63':helper_build['helper-sha256'],'m64':candidate_build['helper-sha256']}
        elif name in ('pilot','timing'):
            assert summary['binaries']=={'m63':sha(a.m63),'m64':first_build['helper-sha256']}
        elif name=='diagnostic-memory-exact':
            assert summary['binaries']=={'m63':sha(a.m63),'m64':first_build['primary-sha256']}
        else:
            assert summary['binaries']==expected_binaries
        assert summary['runs']
        summary_dirs.append(directory)
        archive_name={'timing':'first-cut-timing','pilot':'first-cut-pilot','timing-final':'timing'}.get(name,name)
        (evidence/f'{archive_name}.json.gz').write_bytes(gzip.compress(raw,mtime=0))
        for metric in ('medians','footprint'):
            if (directory/f'{metric}.json').exists():
                (evidence/f'{archive_name}-{metric}.json.gz').write_bytes(gzip.compress((directory/f'{metric}.json').read_bytes(),mtime=0))
    diagnostics=scratch/'diagnostic-entrypoints/results-no-log.json'
    if diagnostics.exists():
        (evidence/'diagnostic-entrypoints.json.gz').write_bytes(gzip.compress(diagnostics.read_bytes(),mtime=0))
    sensitivity=scratch/'memory-small-sensitivity/summary.json'
    if sensitivity.exists():
        from score import memory_metrics
        runs=json.loads((scratch/'memory/summary.json').read_text())['runs']+json.loads(sensitivity.read_text())['runs']
        (evidence/'memory-combined.json.gz').write_bytes(gzip.compress(json.dumps(memory_metrics(runs),indent=2).encode(),mtime=0))
    mismatch=scratch/'datalevin-smoke.mismatch.json'
    if mismatch.exists():
        (evidence/'datalevin-driver-diagnostic.json').write_bytes(mismatch.read_bytes())
    raw_dirs=summary_dirs+[d for d in scratch.iterdir() if d.is_dir() and (d.name.startswith('datalevin-mixed') or d.name in {'dlv-smoke','dlv-smoke-fresh2','dlv-smoke-fresh-plans','dlv-smoke-corrected','baseline-diagnostics','dlv-old-control','diagnostic-entrypoints'})]
    raw_dirs=list(dict.fromkeys(raw_dirs))
    with tarfile.open(evidence/'raw.tar.gz','w:gz',format=tarfile.USTAR_FORMAT) as archive:
        for directory in raw_dirs:
            for path in sorted(directory.iterdir()):
                # JVM stderr and exception stacks can contain personal local
                # paths. Retain numeric captures and structured mismatch data.
                if path.is_file() and path.stat().st_size and path.name!='mismatch.ednl' and (path.suffix=='.ednl' or path.name.endswith(('.memory.csv.gz','.memory.json','.mismatch.json'))):
                    archive.add(path,arcname=path.relative_to(scratch).as_posix(),recursive=False)
        for path in sorted(scratch.iterdir()):
            if path.is_file() and path.stat().st_size and (path.suffix=='.ednl' or path.name.endswith('.mismatch.json')):
                archive.add(path,arcname=path.relative_to(scratch).as_posix(),recursive=False)
    print('Archived',len(summary_dirs),'verified M64 studies.')


if __name__ == '__main__': main()
