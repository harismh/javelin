#!/usr/bin/env python3
"""Add a redundant, general join to the frozen M48 policy fixture.

Every granted fact is already admitted by the original granular tag2 rule.
All data inputs, physical references and workload queries stay identical.
"""
import argparse
from pathlib import Path
import shutil


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('destination',type=Path)
    args=p.parse_args()
    shutil.copytree(args.source,args.destination)
    path=args.destination/'policy-schema.edn'
    schema=path.read_text().rstrip()
    assert schema.endswith('}}') and ':granular-overlap' in schema
    redundant = (' :fallback-owner-tag {:read [?e :item/tag 2] :in [$ ?principal] '
                 ':where [[?principal :user/mode "granular"] [?principal :user/groups ?group] '
                 '[?e :access/group ?group] [?e :item/owner ?owner] [?owner :access/group ?group]]}')
    path.write_text(schema[:-2]+redundant+'}}\n')
