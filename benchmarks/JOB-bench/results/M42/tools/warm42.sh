#!/bin/sh
# Separate per-shape prime then two reversed fresh-process comparisons.
set -eu
if [ "$#" -lt 5 ] || [ "$#" -gt 6 ]; then
  echo "usage: warm42.sh OUTPUT DB INPUT M41_BUILD M42_BUILD [skip-glob]" >&2
  exit 2
fi
out=$1; db=$2; input=$3; m41=$4; m42=$5; skip=${6:-}
test -z "$skip" || test "$skip" = skip-glob
tools=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
run() {
  action=$1; folder=$2; shift 2
  python3 -B "$tools/query42.py" "$action" "$out/$folder" \
    --m41 "$m41" --m42 "$m42" --database "$db" --input "$input" "$@"
}
for shape in numeric-selective numeric-broad string-selective string-broad \
    cluster-selective-count shuffle-selective-count cluster-broad-count shuffle-broad-count shuffle-broad-min; do
  if [ "$skip" = skip-glob ] && [ "$shape" = string-broad ]; then continue; fi
  case "$shape" in
    numeric-broad|string-broad|shuffle-selective-count|shuffle-broad-count)
      run query-one prime --revision m42 --shapes "$shape"
      run query-one prime --revision m41 --shapes "$shape"
      run query pairs --reverse --rounds 2 --shapes "$shape"
      ;;
    *)
      run query-one prime --revision m41 --shapes "$shape"
      run query-one prime --revision m42 --shapes "$shape"
      run query pairs --rounds 2 --shapes "$shape"
      ;;
  esac
done
