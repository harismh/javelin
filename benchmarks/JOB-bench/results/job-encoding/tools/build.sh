#!/bin/sh
set -eu
root=$(CDPATH='' cd -- "$(dirname -- "$0")/../../../../.." && pwd)
source=$(CDPATH='' cd -- "$1" && pwd)
mkdir -p "$2"
build=$(CDPATH='' cd -- "$2" && pwd)
shift 2
export XDG_CACHE_HOME="$build/cache"
modules="$root/benchmarks/JOB-bench/results/job-encoding/tools:$root/benchmarks/JOB-bench/results/M44/tools:$root/benchmarks/JOB-bench/results/M43/tools:$root/benchmarks/JOB-bench/results/M42/tools:$root/benchmarks/JOB-bench/results/M41/tools:$root/benchmarks/JOB-bench/results/M39/tools:$root/benchmarks/JOB-bench/jank:$root/benchmarks/stats-ceb"
for module in "$@"; do
  "${JANK:-jank}" -O 3 --module-path "$source:$modules" --target-dir "$build" --build-dir "$build/quick" \
    -I "$root/target/jank/dlmdb/libraries/liblmdb" -L "$root/target/jank" -l dlmdb -l z \
    --name "$module" compile "$module"
done
