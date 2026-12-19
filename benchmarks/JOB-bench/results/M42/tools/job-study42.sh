#!/bin/sh
# Recreate both JOB layouts from the fixed archive and compare each file.
set -eu
if [ "$#" -ne 7 ]; then
  echo "usage: job-study.sh OUTPUT SCRATCH ARCHIVE M41_BUILD M42_BUILD DUMP_JOB REPACK" >&2
  exit 2
fi
out=$1; scratch=$2; archive=$3; m41=$4; m42=$5; dump=$6; repack=$7
tools=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
mkdir -p "$out/preparation" "$scratch/private" "$scratch/dump"
"$m41/job-bench" --prepare "$archive" "$scratch/private" > "$out/preparation/legacy-prepare.log" 2>&1
if grep -q '^#error' "$out/preparation/legacy-prepare.log"; then exit 1; fi
"$dump" "$scratch/private" "$scratch/dump" > "$out/preparation/dump.log" 2>&1
if grep -q '^#error' "$out/preparation/dump.log"; then exit 1; fi
test -f "$scratch/dump/schema.edn"
test "$(find "$scratch/dump" -mindepth 1 -maxdepth 1 -type d | wc -l | tr -d ' ')" = 21
"$repack" "$scratch/dump" "$scratch/segmented-input" 1048573 > "$out/preparation/repack.log"
python3 -B "$tools/../../M40/tools/sample.py" "$out/preparation/segmented-admission" \
  "$m41/admit-job" "$scratch/segmented-input" "$scratch/segmented"
# Fixed-file prime and two reversed pairs for each layout.
for layout in private segmented; do
  python3 -B "$tools/job42.py" "$out/job-$layout" --archive "$archive" \
    --store "$scratch/$layout" --m41 "$m41/job-bench" --m42 "$m42/job-bench" \
    --scratch "$scratch/$layout-queries"
done
