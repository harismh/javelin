#!/usr/bin/env python3
"""Freeze M49 and seed only verified, unchanged, non-dependent M48 objects.

The M48 source copy preserves timestamps for unchanged files, which lets jank
reuse their isolated objects. Benchmark drivers and their shared loader are
always compiled afresh. A clean build is also supported without this helper.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def files(root):
    return {str(p.relative_to(root)).removesuffix('.jank'):p for p in root.rglob('*.jank')}


def namespace(key):
    return key.replace('/', '.').replace('_','-')


def prepare(args):
    old = files(args.baseline_source)
    current = files(args.current_source)
    changed = {key for key in set(old)|set(current)
               if key not in old or key not in current or sha(old[key])!=sha(current[key])}
    affected = set(changed)
    # Conservative transitive scan: comments or prefix matches may add modules.
    while True:
        names = [namespace(k) for k in affected]
        expanded = affected | {key for key,p in current.items() if any(n in p.read_text() for n in names)}
        if expanded==affected:
            break
        affected=expanded
    shutil.copytree(args.baseline_source,args.output_source,copy_function=shutil.copy2)
    for key in changed:
        destination=args.output_source/(key+'.jank')
        if key in current:
            destination.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(current[key],destination)
        else:
            destination.unlink()
    frozen=files(args.output_source)
    assert set(frozen)==set(current) and all(sha(frozen[k])==sha(current[k]) for k in frozen)
    args.output_build.mkdir(parents=True)
    shutil.copytree(args.baseline_build/'cache',args.output_build/'cache',copy_function=shutil.copy2)
    previous=json.loads(args.baseline_metadata.read_text())['m48-object-manifest']
    audit={'changed':sorted(changed),'invalidated':sorted(affected),'reused':{}}
    for cache in (args.baseline_build/'quick').iterdir():
        if not cache.is_dir():
            continue
        destination=args.output_build/'quick'/cache.name
        destination.mkdir(parents=True)
        for object_name,digest in previous.items():
            key=object_name.removesuffix('.o')
            if key!='clojure/set' and (key not in frozen or key in affected):
                continue
            if key!='clojure/set':
                assert key in old and sha(old[key])==sha(frozen[key])
            source=cache/object_name
            assert source.is_file() and sha(source)==digest, object_name
            target=destination/object_name
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(source,target)
            audit['reused'][object_name]={'object-sha256':digest,
                                           'source-sha256':sha(frozen[key]) if key in frozen else 'compiler builtin'}
    print(json.dumps(audit,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('baseline_source','current_source','baseline_build','output_source','output_build','baseline_metadata'):
        p.add_argument(name,type=Path)
    prepare(p.parse_args())
