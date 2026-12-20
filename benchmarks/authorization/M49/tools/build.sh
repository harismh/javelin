#!/bin/sh
# M49 lifecycle driver uses the same compiler settings as the frozen M48 driver.
set -eu
root=$(CDPATH='' cd -- "$(dirname -- "$0")/../../../.." && pwd)
source=$(CDPATH='' cd -- "$1" && pwd)
mkdir -p "$2"
build=$(CDPATH='' cd -- "$2" && pwd)
shift 2
export XDG_CACHE_HOME="$build/cache"
for module in "$@"; do
  "${JANK:-jank}" -O 3 --module-path "$source:$root/benchmarks/authorization/M49/tools:$root/benchmarks/authorization/M48/tools:$root/benchmarks/authorization/tools" \
    --target-dir "$build" --build-dir "$build/quick" \
    -I "$root/target/jank/dlmdb/libraries/liblmdb" -L "$root/target/jank" -l dlmdb -l z \
    --name "$module" compile "$module"
done
