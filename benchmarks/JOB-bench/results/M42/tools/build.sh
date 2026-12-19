#!/bin/sh
set -eu
if [ "$#" -lt 2 ] || [ "$#" -gt 3 ]; then
  echo "usage: build.sh SRC BUILD [VERIFIED_SEED]" >&2
  exit 2
fi
root=$PWD
source=$(CDPATH='' cd -- "$1" && pwd)
mkdir -p "$2"
build=$(CDPATH='' cd -- "$2" && pwd)
if [ "$#" -eq 3 ]; then
  test ! -e "$build/quick"
  cp -cR "$3/quick" "$build/quick"
  cp -cR "$3/cache" "$build/cache"
  find "$build/quick" \( -name scale41.o -o -name readahead42.o -o -name wide42.o -o -name point42.o -o -name concurrent41.o -o -name job_bench.o -o -name trace41.o -o -name access_trace42.o -o -name ablation42.o -o -name slice42.o -o -name dump_job.o -o -name admit_job.o \) -delete
fi
export XDG_CACHE_HOME="$build/cache"
modules="$root/benchmarks/JOB-bench/results/M42/tools:$root/benchmarks/JOB-bench/results/M41/tools:$root/benchmarks/JOB-bench/jank:$root/benchmarks/JOB-bench/results/M39/tools"
j() {
  "${JANK:-jank}" -O 3 --module-path "$source:$modules" --target-dir "$build" --build-dir "$build/quick" \
    -I "$root/target/jank/dlmdb/libraries/liblmdb" -L "$root/target/jank" -l dlmdb -l z "$@"
}
j --name scale41 compile scale41
j --name readahead42 compile readahead42
j --name point42 compile point42
j --name wide42 compile wide42
j --name concurrent41 compile concurrent41
j --name job-bench compile job-bench
j --name trace41 compile trace41
if [ -f "$source/javelin/query/scan_access.jank" ]; then
  j --name access-trace42 compile access-trace42
  j --name ablation42 compile ablation42
  j --name slice42 compile slice42
fi
j --name dump-job compile dump-job
j --name admit-job compile admit-job
