#!/bin/sh
# Build an isolated benchmark executable from an explicit source tree.
# Run from the repository root after script/build-jank-dlmdb.
set -eu
if [ "$#" -ne 3 ]; then
  echo "usage: build.sh SOURCE_ROOT BUILD_DIR m38|m39" >&2
  exit 2
fi
root=$PWD
source=$(CDPATH='' cd -- "$1" && pwd)
mkdir -p "$2"
build=$(CDPATH='' cd -- "$2" && pwd)
mode=$3
if [ -e "$build/quick" ]; then
  echo "Expected a fresh build directory" >&2
  exit 1
fi
export XDG_CACHE_HOME="$build/cache"
j() {
  "${JANK:-jank}" -O 3 \
    --module-path "$source:$root/benchmarks/JOB-bench/jank:$root/benchmarks/JOB-bench/results/M39/tools" \
    --target-dir "$build" --build-dir "$build/quick" \
    -I "$root/target/jank/dlmdb/libraries/liblmdb" -L "$root/target/jank" -l dlmdb -l z "$@"
}
j --name job-bench compile job-bench
case "$mode" in
  m38) j --name dump-job compile dump-job ;;
  m39)
    j --name admit-job compile admit-job
    j --name scale-check compile scale-check
    j --name job-focus compile job-focus
    ;;
  *) echo "unknown build mode" >&2; exit 2 ;;
esac
