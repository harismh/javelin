#!/bin/sh
# Serial fresh-process observations against one immutable revision-15 store.
set -eu
if [ "$#" -ne 6 ]; then
  echo 'usage: study43.sh OUTPUT DATABASE INPUT M42_BUILD M43_BUILD JOB_PRIVATE' >&2
  exit 2
fi
out=$1; db=$2; input=$3; m42=$4; m43=$5; job=$6
tools=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
root=$(CDPATH='' cd -- "$tools/../../../../.." && pwd)
pair() {
  folder=$1; shift
  python3 -B "$tools/adaptive43.py" "$out/$folder" --database "$db" --input "$input" \
    --build m42 "$m42" --build m43 "$m43" "$@"
}
pair full --shapes payload-source-broad out-of-core-join
pair full --reverse --shapes payload-target-broad wide-prefix-join
pair heldout --rounds 2 --shapes source-dense13 target-prefix32 source-sparse7 source-mixed9 source-dense-min5 source-fused-min
pair controls --label prime --shapes numeric-selective numeric-broad string-selective cluster-selective-count \
  shuffle-selective-count cluster-broad-count shuffle-broad-count shuffle-broad-min
pair controls --label score --rounds 2 --reverse --shapes numeric-selective numeric-broad string-selective \
  cluster-selective-count shuffle-selective-count cluster-broad-count shuffle-broad-count shuffle-broad-min
python3 -B "$tools/regression43.py" "$out/relational" \
  --archive "$root/target/jank/job-rev-21" --job "$job" --stats "$root/target/jank/stats-ceb" \
  --build m42 "$m42" --build m43 "$m43"
pair diagnostics --mode diagnostic --shapes source-dense13 source-sparse7 target-prefix32 source-fused-min
