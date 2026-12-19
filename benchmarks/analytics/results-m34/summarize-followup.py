from pathlib import Path
from collections import defaultdict
import json,statistics
base=Path(__file__).parent
samples=defaultdict(list)
for stage in ('scores','followup'):
 for p in (base if stage == 'scores' else base / 'followup').glob('5000-*/result.json'):
  r=json.loads(p.read_text())
  if r['arm']=='datalevin': continue
  for o in r['observations']:
   if o['phase']=='sealed': samples[stage,r['arm'],r['trial'],o['shape']].append(o['ns']/1e6)
shapes=sorted({key[3] for key in samples})
print('| Shape | Main M33 ms | Main M34 ms | Follow-up M33 ms | Follow-up M34 ms | Follow-up M33/M34 |')
print('|---|---:|---:|---:|---:|---:|')
for s in shapes:
 vals=[statistics.median(samples[stage,a,1,s]+samples[stage,a,2,s]) for stage in ['scores','followup'] for a in ['m33','m34']]
 print('| ' + ' | '.join([s,*[f'{v:.3f}' for v in vals],f'{vals[2]/vals[3]:.2f}×'])+' |')
print('\nPer-trial medians ms in the follow-up run:')
for s in shapes:
 print(s,*[(a,r,round(statistics.median(samples['followup',a,r,s]),3)) for a in ['m33','m34'] for r in [1,2]])
