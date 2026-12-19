#!/bin/sh
# Separate primed short-shape control, preserving the primary observations.
set -eu
if [ "$#" -ne 5 ]; then
  echo "usage: warm.sh OUTPUT_DIR DB_DIR INPUT_DIR M40_BUILD M41_BUILD" >&2
  exit 2
fi
output=$1; db=$2; input=$3; m40=$4; m41=$5
tools=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
run() {
  action=$1; path=$2; shift 2
  python3 -B "$tools/scale.py" "$action" "$output/$path" --m40 "$m40" \
    --m41 "$m41" --database "$db" --input "$input" "$@"
}
for shape in numeric-selective numeric-broad string-selective string-broad; do
  run query-one prime --revision m40 --shapes "$shape"
  run query-one prime --revision m41 --shapes "$shape"
  run query pairs --rounds 2 --shapes "$shape"
done
