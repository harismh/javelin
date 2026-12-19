#!/bin/sh
# Independent physical verification and full immutable read-store fingerprint.
set -eu
if [ "$#" -ne 4 ]; then
  echo "usage: check-fixture42.sh OUTPUT DB INPUT M41_BUILD" >&2
  exit 2
fi
out=$1; db=$2; input=$3; m41=$4
repo=$PWD
old="$repo/benchmarks/JOB-bench/results/M41"
mkdir -p "$out"
if [ ! -f "$out/input-manifest.json" ]; then
  python3 -B "$old/tools/input_manifest.py" "$input" 152000000 "$out/input-manifest.json"
fi
python3 -B - "$old/input-manifest.json" "$out/input-manifest.json" <<'PY'
from pathlib import Path
import json,sys
a,b=[json.loads(Path(p).read_text()) for p in sys.argv[1:]]
assert len(a)==len(b)==15
for x,y in zip(a,b):
    assert (x['group'],x['facts'],x['segments'])==(y['group'],y['facts'],y['segments'])
    assert len(x['files'])==len(y['files'])
    for p,q in zip(x['files'],y['files']):
        assert (p['file'],p['bytes'],p['sha256'])==(q['file'],q['bytes'],q['sha256'])
print('All deterministic input catalog and blob hashes match M41')
PY
python3 -B "$old/tools/verify_bounds.py" "$out" --extract "$db"
python3 -B "$old/tools/scale.py" sample "$out/admission" --m41 "$m41" --database "$db" --input "$input"
python3 -B - "$db/data.mdb" "$out/storage.json" <<'PY'
import hashlib,json,sys
from pathlib import Path
db=Path(sys.argv[1]); p=Path(sys.argv[2]); stat=db.stat()
with db.open('rb') as stream: sha=hashlib.file_digest(stream,'sha256').hexdigest()
p.write_text(json.dumps({'file_bytes':stat.st_size,'allocated_bytes':stat.st_blocks*512,
                         'sha256_before_read_suite':sha},indent=2)+'\n')
print('Before-read SHA256',sha)
PY
