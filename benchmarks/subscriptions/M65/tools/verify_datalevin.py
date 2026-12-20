#!/usr/bin/env python3
"""Verify and reuse original Datalevin controls from M64 for identical disk traces."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import tarfile
from score import ROOT, M64, BASELINE_COMMIT, m53, m63

COMMIT='cf77b26ea5c80812fe46612b1606043a3749dd71'


def read_gzip(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def committed_file(path):
    relative=path.relative_to(ROOT).as_posix()
    recorded=subprocess.check_output(['git','rev-parse',f'{BASELINE_COMMIT}:{relative}'],cwd=ROOT,text=True).strip()
    actual=subprocess.check_output(['git','hash-object',str(path)],cwd=ROOT,text=True).strip()
    assert recorded==actual, relative
    return actual


def validate_jvm(run, native):
    polls=run['polls'];writes=run['writes'];steps=run['steps'];n=native['done']['readers']
    assert run['done']['steps']==native['done']['steps']==len(steps)
    assert run['done']['readers']==n and len(polls)==n*len(steps)
    assert run['done']['writes']==len(writes)==len(native['writes'])
    assert [(p['i'],p['reader'],p['kind'],p['phase'],p['changed?'],p['added-count'],p['removed-count']) for p in polls]==[
        (p['step'],p['reader'],p['kind'],p['phase'],p['changed?'],p['added-count'],p['removed-count']) for p in native['polls']]
    assert [(w['i'],w['ordinal'],w['facts']) for w in writes]==[(w['step'],w['ordinal'],w['facts']) for w in native['writes']]
    for step in steps:
        ps=[p for p in polls if p['i']==step['i']]
        ws=[w for w in writes if w['i']==step['i']]
        assert len(ps)==n and step['writes']==len(ws)
        assert step['phase']==native['steps'][step['i']]['phase']
        assert step['write-ns']==sum(w['write-ns'] for w in ws)
        assert step['read-ns']==sum(p['poll-ns'] for p in ps)
        assert step['report-ns']==sum(p['report-ns'] for p in ps)
        assert step['service-ns']==step['write-ns']+step['read-ns']
        assert step['report-service-ns']==step['service-ns']+step['report-ns']


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('disk_summary',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    archived_path=M64/'datalevin.json.gz'
    archived_inputs=[archived_path,M64/'disk.json.gz',M64/'raw.tar.gz',M64/'build.json',
                     ROOT/'benchmarks/subscriptions/M64/tools/poll_datalevin.clj']
    committed={p.relative_to(ROOT).as_posix():committed_file(p) for p in archived_inputs}
    archived=read_gzip(archived_path)
    old_disk=read_gzip(M64/'disk.json.gz')
    native=json.loads(a.disk_summary.read_text())
    build=json.loads((M64/'build.json').read_text())
    assert archived['commit']==COMMIT
    assert archived['binary-sha256']==build['m64-build']['helper-sha256']
    assert archived['driver-sha256']==m53.sha(ROOT/'benchmarks/subscriptions/M64/tools/poll_datalevin.clj')
    assert old_disk['binaries']['m64']==build['m64-build']['primary-sha256']
    assert native['binaries']['m64']==build['m64-build']['primary-sha256']
    expected_cases={(r['posts'],r['kind']) for r in native['runs']}
    assert expected_cases=={(r['posts'],r['kind']) for r in archived['runs']}
    old=[r for r in old_disk['runs'] if r['engine']=='m64']
    m63.check_matched(old+native['runs'])
    verified=[]
    with tarfile.open(M64/'raw.tar.gz','r:gz') as archive:
        for record in archived['runs']:
            n,k=record['posts'],record['kind']
            path=f'datalevin/replay-{n}-{k}.ednl'
            data=archive.extractfile(path).read()
            expected=archived['replay-sha256'][str((n,k))]
            assert hashlib.sha256(data).hexdigest()==expected
            matched=[r for r in native['runs'] if (r['posts'],r['kind'])==(n,k)]
            assert {r['engine'] for r in matched}=={'m64','m65'}
            for candidate in matched:
                validate_jvm(record,candidate)
            verified.append(dict(posts=n,kind=k,steps=len(record['steps']),polls=len(record['polls']),
                                 writes=len(record['writes']),replay_sha256=expected))
    result={'reused_from':'benchmarks/subscriptions/M64/evidence/datalevin.json.gz',
            'archived_commit':BASELINE_COMMIT,'verified_git_blobs':committed,
            'archived_sha256':m53.sha(archived_path),'archived_native_disk_sha256':m53.sha(M64/'disk.json.gz'),
            'new_native_disk_sha256':m53.sha(a.disk_summary),'verification':verified,'recording':archived}
    a.output.mkdir(parents=True,exist_ok=True)
    (a.output/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print('Verified archived Datalevin controls against both M65 study arms',verified,flush=True)


if __name__=='__main__': main()
