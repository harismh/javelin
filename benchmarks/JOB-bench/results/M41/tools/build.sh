#!/bin/sh
# Build both engines from explicitly named isolated source trees and caches.
set -eu
if [ "$#" -ne 4 ]; then
  echo "usage: build.sh SOURCE_ROOT BUILD_DIR m40|m41 CACHE_SEED_OR_EMPTY" >&2
  exit 2
fi
root=$PWD
source=$(CDPATH='' cd -- "$1" && pwd)
mkdir -p "$2"
build=$(CDPATH='' cd -- "$2" && pwd)
test ! -e "$build/quick"
if [ -n "$4" ]; then
  cp -cR "$4/quick" "$build/quick"
  cp -cR "$4/cache" "$build/cache"
fi
export XDG_CACHE_HOME="$build/cache"
modules="$root/benchmarks/JOB-bench/results/M41/tools:$root/benchmarks/JOB-bench/jank:$root/benchmarks/JOB-bench/results/M39/tools"
j() {
  "${JANK:-jank}" -O 3 --module-path "$source:$modules" --target-dir "$build" \
    --build-dir "$build/quick" -I "$root/target/jank/dlmdb/libraries/liblmdb" \
    -L "$root/target/jank" -l dlmdb -l z "$@"
}
# Driver cache entries are deliberately refreshed. Their paths are unique
# within the module list and this does not alter any retained cache.
if [ -d "$build/quick" ]; then
  find "$build/quick" \( -name scale41.o -o -name trace41.o -o -name concurrent41.o -o -name job_bench.o -o -name admit_job.o -o -name dump_job.o \) -delete
fi
j --name scale41 compile scale41
if [ "$3" = m41 ]; then
  j --name trace41 compile trace41
  j --name concurrent41 compile concurrent41
  j --name admit-job compile admit-job
  j --name dump-job compile dump-job
fi
j --name job-bench compile job-bench
