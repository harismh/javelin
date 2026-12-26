#!/usr/bin/env python3
"""Run exact direct multiplicity diagnostics without scored clocks."""
import argparse
import json
import re
from pathlib import Path
import score


def main():
    p=argparse.ArgumentParser()
    for name in ('baseline','candidate','output'):p.add_argument(name,type=Path)
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    binaries={'m75-support':a.baseline,'m76-support':a.candidate};runs=[]
    for engine,binary in binaries.items():
        prefix=a.output/engine
        score.common.m53.run_native(prefix,[binary.resolve(),300],timeout=120)
        rows=[]
        for line in prefix.with_suffix('.ednl').read_text().splitlines():
            if ':stage :support' in line:
                row=score.common.m53.parse(line)
                support=re.search(r':support \{([^}]*)\}',line)
                assert support,line
                row['support']={int(k):int(v) for k,v in re.findall(r'\[(\d+)\] (\d+)',support[1])}
                rows.append(row)
        assert [r['support'] for r in rows]==[{1:90000,2:1},{1:90300,2:1},{1:90000,2:1},{2:1},{1:90000,2:1}],rows
        runs.append(dict(engine=engine,degree=300,support=rows))
    (a.output/'summary.json').write_text(json.dumps(dict(suite='support',binaries={k:score.common.m53.sha(v) for k,v in binaries.items()},runs=runs),indent=2)+'\n')

if __name__=='__main__':main()
