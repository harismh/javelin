#!/bin/sh
set -eu
# Common companion module paths and optional production-object seeding.
repo=$(CDPATH='' cd -- "$(dirname -- "$0")/../../../.." && pwd)
stage=$1
source=$2
output=$3
shift 3
extra="$repo/benchmarks/subscriptions/M70/tools:$repo/benchmarks/subscriptions/M72/tools"
number=73
while [ "$number" -le "$stage" ]; do
  extra="$extra:$repo/benchmarks/subscriptions/M$number/tools"
  number=$((number+1))
done
if [ "$#" -eq 2 ]; then
  python3 -B "$repo/benchmarks/authorization/M51/tools/seed.py" "$1" "$source" "$2" "$output"
fi
exec sh "$repo/benchmarks/subscriptions/M69/tools/build.sh" "$source" "$output" "m$stage-bench" "$extra"
