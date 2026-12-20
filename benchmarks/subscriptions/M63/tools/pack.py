#!/usr/bin/env python3
"""Archive M63 and paired M62 traces with verified source/build identity."""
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
M62 = ROOT/'benchmarks/subscriptions/M62'

def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def records(root, files):
    return {str(p.relative_to(root)): sha(p) for p in sorted(files)}


def manifest(path, values):
    path.write_text(''.join(f'{digest}  {name}\n' for name,digest in values.items()))


def write_json(path, value):
    path.write_text(json.dumps(value,indent=2,sort_keys=True)+'\n')


def pack(scratch, evidence, previous_binary):
    evidence.mkdir(parents=True,exist_ok=True)
    previous_source = scratch/'m62-source/src'
    src = scratch/'source/src'
    prior = records(previous_source, previous_source.rglob('*.jank'))
    old_manifest = {line.split(maxsplit=1)[1]:line.split(maxsplit=1)[0] for line in (M62/'evidence/source.sha256').read_text().splitlines()}
    assert prior == old_manifest
    previous_build = json.loads((M62/'evidence/build.json').read_text())
    prior_sha = sha(previous_binary)
    assert prior_sha == previous_build['binary-sha256']
    manifest(evidence/'source-m62.sha256',prior)
    source = records(src,src.rglob('*.jank'))
    assert source == records(ROOT/'src',(ROOT/'src').rglob('*.jank'))
    manifest(evidence/'source-m63.sha256',source)
    tool_paths = [*HERE.glob('*.py'),*HERE.glob('*.jank'),*HERE.glob('*.sh'), *HERE.glob('*.clj')]
    tool_paths += [M62/'tools'/x for x in ('m62_bench.jank','score.py','build.sh','poll_datalevin.clj')]
    tool_paths += [ROOT/p for p in ('benchmarks/query-maintenance/M52/tools/maintenance_bench.jank',
        'benchmarks/authorization/tools/authorization_fixture.jank','benchmarks/authorization/M51/tools/seed.py',
        'benchmarks/provenance/M53/tools/score.py','benchmarks/JOB-bench/results/M40/tools/sample.py')]
    manifest(evidence/'tools.sha256',records(ROOT,tool_paths))
    binary = scratch/'build/m63-bench'
    candidate_sha = sha(binary)
    obj_root = next((scratch/'build/quick').iterdir())
    objects = records(obj_root,obj_root.rglob('*.o'))
    write_json(evidence/'objects-m63.json',objects)
    seed = json.loads((scratch/'build/seed.json').read_text())
    write_json(evidence/'cache-seed-m63.json',seed)
    unchanged = sum(objects.get(name.replace('.','/').replace('-','_')+'.o')==value['object-sha256']
                    for name,value in seed['reused'].items())
    meta={'m62-commit':'92b988fc0e6279c69b57927a338328dad4b65d66',
          'platform':platform.platform(),'hardware':'Apple M4 Pro, 14 cores (10 performance / 4 efficiency), 24 GB memory',
          'optimization':'-O 3','jank':subprocess.check_output(['jank','print-binary-version'],text=True).strip(),
          'dlmdb-sha256':sha(ROOT/'target/jank/libdlmdb.dylib'),
          'm62-binary-sha256':prior_sha,'m63-binary-sha256':candidate_sha,
          'm62-source-manifest-sha256':sha(evidence/'source-m62.sha256'),
          'm63-source-manifest-sha256':sha(evidence/'source-m63.sha256'),
          'tools-manifest-sha256':sha(evidence/'tools.sha256'),'seeded-objects':len(seed['reused']),
          'unchanged-seeded-objects':unchanged}
    write_json(evidence/'build.json',meta)
    folders=('timing','memory','sharing','datalevin')
    data={}
    for folder in folders:
        directory=scratch/folder
        if folder=='datalevin' and not directory.exists():continue
        raw=(directory/'summary.json').read_bytes();parsed=json.loads(raw)
        if folder=='datalevin':assert parsed['binary-sha256']==candidate_sha
        else:assert parsed['binaries']=={'m62':prior_sha,'m63':candidate_sha}
        assert len(parsed['runs'])=={'timing':48,'memory':24,'sharing':2,'datalevin':3}[folder]
        data[folder]=parsed
        (evidence/f'{folder}.json.gz').write_bytes(gzip.compress(raw,mtime=0))
        for name in ('medians','amortization'):
            if (directory/f'{name}.json').exists():
                (evidence/f'{folder}-{name}.json.gz').write_bytes(gzip.compress((directory/f'{name}.json').read_bytes(),mtime=0))
    if 'datalevin' in data:
        native=next(r for r in data['timing']['runs'] if r['storage']=='disk' and r['mode']=='direct')
        for run in data['datalevin']['runs']:
            assert [(w['i'],w['ordinal'],w['facts']) for w in run['writes']]==[(w['step'],w['ordinal'],w['facts']) for w in native['writes']]
            assert [(p['i'],p['phase']) for p in run['polls']]==[(p['step'],p['phase']) for p in native['polls']]
    with tarfile.open(evidence/'raw.tar.gz','w:gz',format=tarfile.USTAR_FORMAT) as archive:
        for folder in folders:
            for path in sorted((scratch/folder).glob('*')):
                if folder=='datalevin' and path.suffix=='.stderr':continue
                if path.is_file() and (path.suffix in ('.ednl','.stderr') or path.name.endswith(('.memory.csv.gz','.memory.json'))):
                    archive.add(path,arcname=str(path.relative_to(scratch)),recursive=False)
    print('Archived M63 paired timings, memory and sharing diagnostics.')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('scratch',type=Path);ap.add_argument('evidence',type=Path);ap.add_argument('m62',type=Path)
    a=ap.parse_args();pack(a.scratch,a.evidence,a.m62)
