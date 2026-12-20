#!/bin/sh
set -eu
root=$(CDPATH='' cd -- "$(dirname -- "$0")/../../../.." && pwd)
source=$(CDPATH='' cd -- "$1" && pwd)
mkdir -p "$2" "$2/adapter"
build=$(CDPATH='' cd -- "$2" && pwd)
cp "$root/benchmarks/authorization/M51/tools/history_$3.jank" "$build/adapter/history_adapter.jank"
export XDG_CACHE_HOME="$build/cache"
exec "${JANK:-jank}" -O 3 --module-path "$source:$build/adapter:$root/benchmarks/authorization/M51/tools:$root/benchmarks/authorization/tools" \
   --target-dir "$build" --build-dir "$build/quick" \
   -I "$root/target/jank/dlmdb/libraries/liblmdb" -L "$root/target/jank" -l dlmdb -l z \
   --name revision-gap-bench compile revision-gap-bench
