#!/usr/bin/env python3
"""Reuse native objects only for byte-identical source and unaffected dependent modules."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def modules(root):
    result = {}
    for path in root.rglob('*.jank'):
        source = path.read_text()
        name = re.search(r'\(ns\s+([^\s()]+)', source)[1]
        result[name] = (path, source)
    return result


def seed(old_source, new_source, old_build, new_build):
    a, b = modules(old_source), modules(new_source)
    changed = {name for name in a.keys() | b.keys() if name not in a or name not in b or a[name][1] != b[name][1]}
    affected = set(changed)
    while True:
        prior = set(affected)
        for name, (_, source) in b.items():
            # A conservative transitive closure of every referenced Javelin
            # namespace, including macro imports and qualified symbols.
            dependencies = {m.rstrip('.') for m in re.findall(r'\bjavelin\.[\w.-]+', source)}
            if prior & dependencies:
                affected.add(name)
        if affected == prior:
            break
    new_build.mkdir(parents=True)
    shutil.copytree(old_build / 'cache', new_build / 'cache')
    reuse = {}
    for obj in (old_build / 'quick').rglob('*.o'):
        relative = obj.relative_to(old_build / 'quick')
        name = '.'.join(relative.parts[1:])[:-2].replace('_', '-')
        if name not in a or name not in b or name in affected:
            continue
        assert sha(a[name][0]) == sha(b[name][0])
        destination = new_build / 'quick' / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(obj, destination)
        shutil.copymode(obj, destination)
        reuse[name] = {'source-sha256': sha(b[name][0]), 'object-sha256': sha(obj)}
    (new_build / 'seed.json').write_text(json.dumps({'changed': sorted(changed), 'invalidated': sorted(affected),
                                                     'reused': reuse}, indent=2) + '\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('old_source', 'new_source', 'old_build', 'new_build'):
        p.add_argument(name, type=Path)
    args = p.parse_args()
    seed(args.old_source, args.new_source, args.old_build, args.new_build)
