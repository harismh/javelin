#!/bin/sh
# Matched read suite on a fully admitted immutable fixture.
set -eu
if [ "$#" -ne 5 ]; then
  echo "usage: study.sh OUTPUT_DIR DB_DIR INPUT_DIR M40_BUILD M41_BUILD" >&2
  exit 2
fi
r=$1; db=$2; input=$3; m40=$4; m41=$5
t=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
mkdir -p "$r"
run() {
  action=$1; output=$2; shift 2
  python3 -B "$t/scale.py" "$action" "$r/$output" --m40 "$m40" \
    --m41 "$m41" --database "$db" --input "$input" "$@"
}
if [ ! -f "$r/input-manifest.json" ]; then
  python3 -B "$t/input_manifest.py" "$input" 152000000 "$r/input-manifest.json"
fi
python3 - "$db/data.mdb" "$r/storage.json" <<'PY'
import hashlib,json,sys
from pathlib import Path
db=Path(sys.argv[1]); p=Path(sys.argv[2])
st=db.stat()
with db.open("rb") as stream: digest=hashlib.file_digest(stream,"sha256").hexdigest()
p.write_text(json.dumps({"file_bytes":st.st_size,"allocated_bytes":st.st_blocks*512,
                        "sha256_before_read_suite":digest},indent=2)+"\n")
PY
run sample admission
run query matched --shapes numeric-selective numeric-broad string-selective string-broad cluster-selective-count shuffle-selective-count --rounds 2
run query matched --shapes cluster-broad-count shuffle-broad-count shuffle-broad-min --rounds 2
run query matched --shapes payload-source-broad --rounds 1
run query matched --shapes payload-target-broad --rounds 1 --reverse
run query-one out-of-core --revision m41 --shapes out-of-core-join
run trace diagnostics --revision m40 --shapes cluster-selective-count shuffle-selective-count
run trace41 diagnostics --shapes numeric-selective numeric-broad string-selective string-broad cluster-selective-count shuffle-selective-count cluster-broad-count shuffle-broad-count shuffle-broad-min
python3 - "$db/data.mdb" "$r/storage.json" <<'PY'
import hashlib,json,sys
from pathlib import Path
db=Path(sys.argv[1]); p=Path(sys.argv[2]); meta=json.loads(p.read_text())
with db.open("rb") as stream: digest=hashlib.file_digest(stream,"sha256").hexdigest()
assert meta["sha256_before_read_suite"]==digest
meta["sha256_after_read_suite"]=digest
p.write_text(json.dumps(meta,indent=2)+"\n")
PY
