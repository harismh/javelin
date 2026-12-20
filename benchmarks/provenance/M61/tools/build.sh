#!/bin/sh
set -eu
root=$(CDPATH='' cd -- "$(dirname -- "$0")/../../../.." && pwd)
source=$(CDPATH='' cd -- "$1" && pwd)
mkdir -p "$2"
build=$(CDPATH='' cd -- "$2" && pwd)
export XDG_CACHE_HOME="$build/cache"
version=${3:?pass m59, m60 or m61}
adapter=$version
if [ "$version" = m61 ]; then adapter=m60; fi
module=m61-bench
exec "${JANK:-jank}" -O 3 --module-path "$source:$root/benchmarks/provenance/M61/tools:$root/benchmarks/provenance/M60/tools/$adapter:$root/benchmarks/provenance/M60/tools:$root/benchmarks/provenance/M59/tools:$root/benchmarks/provenance/M58/tools:$root/benchmarks/provenance/M57/tools:$root/benchmarks/provenance/M56/tools:$root/benchmarks/provenance/M55/tools:$root/benchmarks/JOB-bench/jank:$root/benchmarks/provenance/M54/tools:$root/benchmarks/provenance/M53/tools:$root/benchmarks/query-maintenance/M52/tools:$root/benchmarks/authorization/tools:$root/benchmarks/stats-ceb" \
  --target-dir "$build" --build-dir "$build/quick" \
  -I "$root/target/jank/dlmdb/libraries/liblmdb" -L "$root/target/jank" -l dlmdb -l z -l proc \
  --name "$module" compile "$module"
