#!/bin/sh
# Fresh native benchmark build. Always select a separate cache for a frozen source.
set -eu
root=$(CDPATH='' cd -- "$(dirname -- "$0")/../../../../.." && pwd)
if [ "$#" -lt 3 ]; then
  echo 'usage: build.sh FROZEN_SRC BUILD_DIR MODULE [MODULE ...]' >&2
  exit 2
fi
source=$(CDPATH='' cd -- "$1" && pwd)
mkdir -p "$2"
build=$(CDPATH='' cd -- "$2" && pwd)
shift 2
export XDG_CACHE_HOME="$build/cache"
modules="$root/benchmarks/JOB-bench/results/M43/tools:$root/benchmarks/JOB-bench/results/M44/tools:$root/benchmarks/JOB-bench/results/M45/tools:$root/benchmarks/JOB-bench/results/M42/tools:$root/benchmarks/JOB-bench/results/M41/tools:$root/benchmarks/JOB-bench/jank:$root/benchmarks/JOB-bench/results/M39/tools:$root/benchmarks/stats-ceb:$root/benchmarks/replication:$root/benchmarks/replication/results/M46/tools"
for module in "$@"; do
  "${JANK:-jank}" -O 3 --module-path "$source:$modules" --target-dir "$build" --build-dir "$build/quick" \
    -I "$root/target/jank/dlmdb/libraries/liblmdb" -L "$root/target/jank" -l dlmdb -l z \
    --name "$module" compile "$module"
done
