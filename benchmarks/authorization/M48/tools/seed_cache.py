#!/usr/bin/env python3
"""Seed a private AOT build from byte-identical module sources only.

Conservatively invalidate every module containing an affected namespace,
including transitive references. Native compiler flag cache keys must agree.
A clean build of the same frozen source is also supported without seeding.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sources(path):
    return {str(f.relative_to(path)).removesuffix('.jank'): f for f in path.rglob('*.jank')}


def namespace(path):
    return path.replace('/', '.').replace('_', '-')


def seed(old_src, new_src, old_cache, new_cache, invalidate=False):
    old, new = sources(old_src), sources(new_src)
    affected = {key for key in set(old) | set(new)
                if key not in old or key not in new or digest(old[key]) != digest(new[key])}
    while True:
        names = sorted(namespace(key) for key in affected)
        expanded = affected | {key for key, src in new.items() if any(name in src.read_text() for name in names)}
        if expanded == affected:
            break
        affected = expanded
    result = {'invalidated': sorted(affected), 'seeded': {}}
    for cache in old_cache.iterdir():
        if not cache.is_dir():
            continue
        destination = new_cache / cache.name
        if not destination.is_dir():
            continue
        if invalidate:
            for key in affected:
                (destination / (key + '.o')).unlink(missing_ok=True)
        for key in sorted(new.keys() - affected):
            obj = cache / (key + '.o')
            dst = destination / (key + '.o')
            if obj.is_file() and not dst.exists():
                assert digest(old[key]) == digest(new[key])
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(obj, dst)
                # Ensure the cache file is newer than the identical source.
                dst.touch()
                result['seeded'][key] = {'source-sha256': digest(new[key]), 'object-sha256': digest(dst)}
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('old_src','new_src','old_cache','new_cache'):
        p.add_argument(name, type=Path)
    p.add_argument('--invalidate', action='store_true')
    args = p.parse_args()
    seed(**vars(args))
