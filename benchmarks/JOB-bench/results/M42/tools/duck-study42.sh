#!/bin/sh
# Materialize and query equivalent physical SQL tables, serially.
set -eu
if [ "$#" -ne 3 ]; then
  echo "usage: duck-study42.sh OUTPUT SCRATCH DUCKDB_CLI" >&2
  exit 2
fi
out=$1; scratch=$2; cli=$3
tools=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
mkdir -p "$out" "$scratch"
for compression in auto uncompressed; do
  db="$scratch/$compression.db"
  python3 -B "$tools/duck42.py" load "$out/$compression/load" --cli "$cli" --database "$db" \
    --scratch "$scratch/$compression-load" --compression "$compression" --threads 14
  # Both single-thread and default-core-count controls use the same memory cap.
  if [ "$compression" = auto ]; then
    python3 -B "$tools/duck42.py" query "$out/$compression/threads-1" --cli "$cli" --database "$db" \
      --scratch "$scratch/$compression-query-1" --compression "$compression" --threads 1 \
      --shapes out-of-core-join payload-source-broad payload-target-broad wide-prefix-join numeric-selective numeric-broad \
      string-selective string-broad cluster-selective-count shuffle-selective-count cluster-broad-count shuffle-broad-count shuffle-broad-min
  else
    python3 -B "$tools/duck42.py" query "$out/$compression/threads-1" --cli "$cli" --database "$db" \
      --scratch "$scratch/$compression-query-1" --compression "$compression" --threads 1 \
      --shapes out-of-core-join payload-source-broad payload-target-broad wide-prefix-join numeric-selective cluster-selective-count
  fi
  python3 -B "$tools/duck42.py" query "$out/$compression/threads-14" --cli "$cli" --database "$db" \
    --scratch "$scratch/$compression-query-14" --compression "$compression" --threads 14 \
    --shapes out-of-core-join payload-source-broad payload-target-broad wide-prefix-join numeric-selective cluster-selective-count
  python3 - "$db" "$out/$compression/load/database.json" <<'PY2'
from pathlib import Path
import json,sys
db=Path(sys.argv[1]); p=Path(sys.argv[2]); value=json.loads(p.read_text())
st=db.stat()
assert (st.st_size,st.st_mtime_ns)==(value["file_bytes"],value["mtime_ns"])
value["unchanged_size_and_mtime_after_readonly_queries"]=True
p.write_text(json.dumps(value,indent=2)+"\n")
PY2
done
