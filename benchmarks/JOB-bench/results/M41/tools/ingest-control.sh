#!/bin/sh
# Matched admission of one numeric and one string group, with fresh stores.
set -eu
if [ "$#" -ne 5 ]; then
  echo "usage: ingest-control.sh OUTPUT_DIR SCRATCH GENERATOR M40_BUILD M41_BUILD" >&2
  exit 2
fi
out=$1; scratch=$2; generator=$3; m40=$4; m41=$5
tools=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
mkdir -p "$scratch" "$out"
"$generator" "$scratch/input" 4000004 524287 > "$out/generation.log"
python3 -B "$tools/input_manifest.py" "$scratch/input" 4000004 "$out/input-manifest.json"
for field in source-payload-0 source-label; do
  for round in 0 1; do
    if [ "$round" = 0 ]; then revisions="m40 m41"; else revisions="m41 m40"; fi
    for rev in $revisions; do
      python3 -B "$tools/scale.py" one-admit "$out/$field/$round" \
        --revision "$rev" --m40 "$m40" --m41 "$m41" \
        --database "$scratch/$field-$round-$rev" --input "$scratch/input" \
        --n 4000004 --shape "$field"
    done
  done
done
