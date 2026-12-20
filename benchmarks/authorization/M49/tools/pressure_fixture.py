#!/usr/bin/env python3
"""Independent exact fact relations for 34 unequal indexed group grants."""
import argparse
import importlib.util
from pathlib import Path
import sys

sys.dont_write_bytecode = True
m48_path = Path(__file__).resolve().parents[2]/'M48/tools/fixture.py'
spec=importlib.util.spec_from_file_location('m48_fixture',m48_path)
m48=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m48)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('--people-per-tenant',type=int,default=256)
    args=p.parse_args()
    rows,*_=m48.m47.fixture(args.people_per_tenant)
    for row in rows.values():
        if 'item/key' in row:
            row['item/tag']=(1,2,3)
    specs=[]
    for group in range(1,35):
        owners={e for e,row in rows.items() if row.get('access/group')==group}
        triples=[]
        for e in sorted(owners):
            for a,value in sorted(rows[e].items()):
                if a in m48.REFS and value not in owners:
                    continue
                for v in value if isinstance(value,tuple) else (value,):
                    triples.append(f'[{e} :{a} {v}]')
        eid=min(e for e in owners if 'item/amount' in rows[e])
        amount=rows[eid]['item/amount']
        specs.append(f'{{:group {group} :eid {eid} :amount {amount} :facts #{{'+ ' '.join(triples)+'}}')
    args.output.write_text('[\n'+'\n'.join(specs)+'\n]\n')
