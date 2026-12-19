#!/usr/bin/env python3
"""Reuse only native objects outside the changed source dependency closure."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def snapshot(source):
    return {str(path.relative_to(source)):digest(path) for path in sorted(source.rglob("*")) if path.is_file()}


def namespaces(source):
    result={}
    for path in sorted(source.rglob("*.jank")):
        text=path.read_text()
        name=re.search(r"\(ns\s+([^\s()]+)",text)[1]
        result[name]=(str(path.relative_to(source)),text)
    return result


def changed_dependents(before,after):
    old,new=snapshot(before),snapshot(after)
    changed={name for name in old.keys()|new.keys() if old.get(name)!=new.get(name)}
    old_ns,new_ns=namespaces(before),namespaces(after)
    modules=old_ns|new_ns
    if any(not path.endswith(".jank") for path in changed):
        return changed,set(modules)
    affected={name for name,(path,_) in modules.items() if path in changed}
    # Include transitive callers of changed namespaces, including qualified
    # macro expansions. A textual namespace mention is conservatively treated
    # as a dependency even when it appears in a comment or quoted form.
    deps={name:set(re.findall(r"\bjavelin\.[\w.-]+",text))&modules.keys()
          for name,(_,text) in modules.items()}
    while True:
        callers={name for name,references in deps.items() if references&affected}
        expanded=affected|callers
        if expanded==affected:
            return changed,affected
        affected=expanded


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old_source",type=Path)
    parser.add_argument("new_source",type=Path)
    parser.add_argument("old_build",type=Path)
    parser.add_argument("new_build",type=Path)
    args=parser.parse_args()
    changed,affected=changed_dependents(args.old_source,args.new_source)
    assert changed,"Expected a source change"
    args.new_build.mkdir(parents=True,exist_ok=False)
    for folder in ("cache","quick"):
        subprocess.run(["cp","-cR",str(args.old_build/folder),str(args.new_build/folder)],check=True)
    invalidate={name.replace(".","/").replace("-","_")+".o" for name in affected}
    removed,reused=[],{}
    quick=args.new_build/"quick"
    for path in sorted(quick.rglob("*.o")):
        relative=path.relative_to(quick)
        assert len(relative.parts)>=2,relative
        module=Path(*relative.parts[1:]).as_posix()
        engine_module=module.startswith("javelin/")
        core_module=module.startswith(("jank/","clojure/"))
        if module in invalidate or not (engine_module or core_module):
            removed.append(module)
            path.unlink()
        else:
            reused[module]=digest(path)
    evidence={"changed_source_files":sorted(changed),"invalidated_namespaces":sorted(affected),
              "removed_objects":removed,"retained_object_sha256":reused,
              "original_sources":snapshot(args.old_source),"corrected_sources":snapshot(args.new_source)}
    (args.new_build/"cache-refresh.json").write_text(json.dumps(evidence,indent=2)+"\n")
    print(f"{len(removed)} objects invalidated, {len(reused)} retained")
