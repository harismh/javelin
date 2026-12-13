#!/bin/sh
set -eu
repo=$(CDPATH='' cd -- "$(dirname -- "$0")/../../.." && pwd)
iterations=${ALLOCATOR_ITERATIONS:-250000}
repeats=${ALLOCATOR_REPEATS:-3}
scratch=${JANK_CACHE_HOME:-"$repo/target/jank/alloc-luna/cache"}
export JANK_CACHE_HOME=$scratch
export JANK_MODULE_PATH="$repo/benchmarks/ycsb"

for kind in thread-local global-free-list jank-objects; do
  for workers in 1 2 4 8; do
    round=0
    while [ "$round" -lt "$repeats" ]; do
      script="$repo/script/jank"
      "$script" run-main allocator.allocator-probe -- \
        "$kind" "$workers" "$iterations" "$round"
      round=$((round + 1))
    done
  done
done
