#!/bin/sh
set -eu
root=$(CDPATH='' cd -- "$(dirname -- "$0")/../../../.." && pwd)
source=$(CDPATH='' cd -- "$1" && pwd)
mkdir -p "$2"
build=$(CDPATH='' cd -- "$2" && pwd)
export XDG_CACHE_HOME="$build/cache"
version=${3:?pass m59 or m60}
module=m60-bench
exec "${JANK:-jank}" -O 3 --module-path "$source:$root/benchmarks/provenance/M60/tools/$version:$root/benchmarks/provenance/M60/tools:$root/benchmarks/provenance/M59/tools:$root/benchmarks/provenance/M58/tools:$root/benchmarks/provenance/M57/tools:$root/benchmarks/provenance/M56/tools:$root/benchmarks/provenance/M55/tools:$root/benchmarks/JOB-bench/jank:$root/benchmarks/provenance/M54/tools:$root/benchmarks/provenance/M53/tools:$root/benchmarks/query-maintenance/M52/tools:$root/benchmarks/authorization/tools:$root/benchmarks/stats-ceb" \
  --target-dir "$build" --build-dir "$build/quick" \
  -I "$root/target/jank/dlmdb/libraries/liblmdb" -L "$root/target/jank" -l dlmdb -l z \
  --name "$module" compile "$module"
