#!/bin/sh
# Fresh-process matched primary study on the identical revision 15 file.
set -eu
if [ "$#" -ne 6 ]; then
  echo "usage: study42.sh OUTPUT DB INPUT M41_BUILD M42_BUILD SCRATCH" >&2
  exit 2
fi
out=$1; db=$2; input=$3; m41=$4; m42=$5; scratch=$6
tools=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
run() {
  action=$1; folder=$2; shift 2
  python3 -B "$tools/query42.py" "$action" "$out/$folder" \
    --m41 "$m41" --m42 "$m42" --database "$db" --input "$input" "$@"
}
# Combined shape is the first paired observation, with M42 first.
run query combined --reverse --shapes out-of-core-join
run query scans --shapes payload-source-broad
run query scans --reverse --shapes payload-target-broad
run query wide-range --shapes wide-prefix-join
for shape in numeric-selective string-selective cluster-selective-count cluster-broad-count shuffle-broad-min; do
  run query matched --rounds 2 --shapes "$shape"
done
for shape in numeric-broad string-broad shuffle-selective-count shuffle-broad-count; do
  run query matched --rounds 2 --reverse --shapes "$shape"
done
python3 -B "$tools/point42.py" "$out/points" --m41 "$m41" --m42 "$m42" --database "$db"
run access-trace diagnostics/final-access --shapes numeric-selective numeric-broad string-selective string-broad \
  cluster-selective-count cluster-broad-count shuffle-selective-count shuffle-broad-count shuffle-broad-min wide-prefix-join
python3 - "$db/data.mdb" "$out/storage.json" <<'PY'
import hashlib,json,sys
from pathlib import Path
db=Path(sys.argv[1]); meta=Path(sys.argv[2]); values=json.loads(meta.read_text())
with db.open("rb") as stream: sha=hashlib.file_digest(stream,"sha256").hexdigest()
assert sha==values["sha256_before_read_suite"]
values["sha256_after_read_suite"]=sha
meta.write_text(json.dumps(values,indent=2)+"\n")
print("Unchanged primary read-store SHA",sha)
PY
python3 -B "$tools/mixed42.py" "$out/mixed" --m41 "$m41" --m42 "$m42" --database "$db" --scratch "$scratch/mixed-clones"
