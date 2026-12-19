#!/bin/sh
# Build isolated native JOB and diagnostic binaries from an explicit src tree.
set -eu
if [ "$#" -ne 3 ]; then
  echo "usage: build.sh SOURCE_ROOT BUILD_DIR m39|m40" >&2
  exit 2
fi
root=$PWD
source=$(CDPATH='' cd -- "$1" && pwd)
mkdir -p "$2"
build=$(CDPATH='' cd -- "$2" && pwd)
mode=$3
test ! -e "$build/quick" || { echo "Expected fresh build directory" >&2; exit 1; }
old="$root/benchmarks/JOB-bench/results/M39/tools"
new="$root/benchmarks/JOB-bench/results/M40/tools"
case "$mode" in
  m39) modules="$old:$new" ;;
  m40) modules="$new:$old" ;;
  *) exit 2 ;;
esac
export XDG_CACHE_HOME="$build/cache"
j() {
  "${JANK:-jank}" -O 3 --module-path "$source:$root/benchmarks/JOB-bench/jank:$modules" \
    --target-dir "$build" --build-dir "$build/quick" \
    -I "$root/target/jank/dlmdb/libraries/liblmdb" -L "$root/target/jank" -l dlmdb -l z "$@"
}
for ns in job-bench phase-profile scale-check; do
  j --name "$ns" compile "$ns"
done
if [ "$mode" = m39 ]; then
  j --name job-focus compile job-focus
  j --name dump-job compile dump-job
  j --name admit-job compile admit-job
else
  j --name job-focus compile traversal-focus
fi
