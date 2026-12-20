#!/bin/sh
# Frozen source and isolated build/cache directory for each native executable.
set -eu
root=$(CDPATH='' cd -- "$(dirname -- "$0")/../../../.." && pwd)
source=$(CDPATH='' cd -- "$1" && pwd)
mkdir -p "$2"
build=$(CDPATH='' cd -- "$2" && pwd)
shift 2
export XDG_CACHE_HOME="$build/cache"
for module in "$@"; do
  "${JANK:-jank}" -O 3 --module-path "$source:$root/benchmarks/authorization/M48/tools:$root/benchmarks/authorization/tools" \
    --target-dir "$build" --build-dir "$build/quick" \
    -I "$root/target/jank/dlmdb/libraries/liblmdb" -L "$root/target/jank" -l dlmdb -l z \
    --name "$module" compile "$module"
done
