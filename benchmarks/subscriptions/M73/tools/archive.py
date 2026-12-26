#!/usr/bin/env python3
"""Preserve cumulative frozen source and verified numeric evidence across M73–M79."""
import argparse
import difflib
import gzip
import json
from pathlib import Path
import platform
import subprocess
import tarfile

from score import ROOT,m53,m67

BASE='960455b6813303e7afaf59c14492751a14d57c9d'


def sha_records(root,paths):
    return {str(p.relative_to(root)):m53.sha(p) for p in sorted(paths)}


def manifest(path,records):
    path.write_text(''.join(f'{h}  {p}\n' for p,h in sorted(records.items())))


def patch(old,new,dest):
    paths=sorted({p.relative_to(old) for p in old.rglob('*.jank')}|{p.relative_to(new) for p in new.rglob('*.jank')})
    changes=[]
    for rel in paths:
        a,b=old/rel,new/rel
        if a.exists() and b.exists() and a.read_bytes()==b.read_bytes():continue
        changes.extend(difflib.unified_diff(a.read_text().splitlines(keepends=True) if a.exists() else [],
                       b.read_text().splitlines(keepends=True) if b.exists() else [],
                       fromfile='a/src/'+str(rel) if a.exists() else '/dev/null',tofile='b/src/'+str(rel) if b.exists() else '/dev/null'))
    dest.write_bytes(gzip.compress(''.join(changes).encode(),mtime=0))


def build_record(label,binary,source,evidence):
    build=binary.parent
    seed=json.loads((build/'seed.json').read_text())
    quick=next((build/'quick').iterdir())
    objects=sha_records(quick,quick.rglob('*.o'))
    for module,v in seed['reused'].items():
        assert objects[module.replace('.','/').replace('-','_')+'.o']==v['object-sha256'],module
        module_path=source/(module.replace('.','/').replace('-','_')+'.jank')
        assert m53.sha(module_path)==v['source-sha256'],module_path
    (evidence/f'objects-{label}.json').write_text(json.dumps(objects,indent=2,sort_keys=True)+'\n')
    (evidence/f'seed-{label}.json').write_text(json.dumps(seed,indent=2,sort_keys=True)+'\n')
    manifest(evidence/f'source-{label}.sha256',sha_records(source,source.rglob('*.jank')))
    return {'binary-sha256':m53.sha(binary),'seeded-objects':len(seed['reused']),'changed':seed['changed'],
            'source-manifest-sha256':m53.sha(evidence/f'source-{label}.sha256')}


def clean(member):
    member.uid=member.gid=member.mtime=0;member.uname=member.gname='';return member


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage',type=int);p.add_argument('scratch',type=Path);p.add_argument('evidence',type=Path)
    p.add_argument('--base-source',type=Path,required=True);p.add_argument('--build',nargs=3,action='append',metavar=('LABEL','BINARY','SOURCE'),required=True)
    p.add_argument('--studies',nargs='+',required=True);a=p.parse_args()
    evidence=a.evidence;evidence.mkdir(parents=True,exist_ok=True)
    m67.m64.verify_source(a.base_source,ROOT/'benchmarks/subscriptions/M72/evidence/source-m72.sha256')
    builds={label:build_record(label,Path(binary),Path(source),evidence) for label,binary,source in a.build}
    candidate=next(Path(source) for label,_,source in a.build if label==f'm{a.stage}')
    patch(a.base_source,candidate,evidence/f'm{a.stage}-source.patch.gz')
    tools=[]
    for number in range(73,a.stage+1):
        tools.extend(p for p in (ROOT/f'benchmarks/subscriptions/M{number}/tools').rglob('*') if p.is_file() and p.suffix in ('.py','.jank','.sh'))
    tools.extend(ROOT/l.split(maxsplit=1)[1] for l in (ROOT/'benchmarks/subscriptions/M72/evidence/tools.sha256').read_text().splitlines())
    manifest(evidence/'tools.sha256',sha_records(ROOT,set(tools)))
    meta=dict(base_commit=BASE,platform=platform.platform(),hardware='Apple M4 Pro, 14 cores, 24 GiB memory',optimization='-O 3',
              jank=subprocess.check_output(['jank','print-binary-version'],text=True).strip(),dlmdb_sha256=m53.sha(ROOT/'target/jank/libdlmdb.dylib'),
              builds=builds,tools_sha256=m53.sha(evidence/'tools.sha256'))
    (evidence/'build.json').write_text(json.dumps(meta,indent=2,sort_keys=True)+'\n')
    with tarfile.open(evidence/'raw.tar.gz','w:gz',format=tarfile.USTAR_FORMAT) as out:
        for name in a.studies:
            directory=a.scratch/name;raw=(directory/'summary.json').read_bytes();data=json.loads(raw)
            assert data['runs']
            for label,h in data['binaries'].items():assert builds[label]['binary-sha256']==h,(name,label)
            (evidence/f'{name}.json.gz').write_bytes(gzip.compress(raw,mtime=0))
            for f in sorted(directory.iterdir()):
                if f.is_file() and f.stat().st_size and (f.suffix=='.ednl' or f.name.endswith(('.memory.json','.memory.csv.gz'))):
                    out.add(f,arcname=f.relative_to(a.scratch).as_posix(),recursive=False,filter=clean)
    print('Archived',len(a.studies),'studies')


if __name__=='__main__':main()
