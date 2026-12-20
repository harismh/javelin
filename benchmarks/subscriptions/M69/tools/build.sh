#!/bin/sh
set -eu
root=$(CDPATH='' cd -- "$(dirname -- "$0")/../../../.." && pwd)
source=$(CDPATH='' cd -- "$1" && pwd)
mkdir -p "$2"
build=$(CDPATH='' cd -- "$2" && pwd)
module=${3:-m69-bench}
extra=${4:-}
export XDG_CACHE_HOME="$build/cache"
exec "${JANK:-jank}" -O 3 --module-path "$source:$root/benchmarks/subscriptions/M69/tools:$root/benchmarks/subscriptions/M67/tools/production:$root/benchmarks/subscriptions/M67/tools:$root/benchmarks/subscriptions/M66/tools:$root/benchmarks/subscriptions/M64/tools:$root/benchmarks/subscriptions/M63/tools:$root/benchmarks/subscriptions/M62/tools:$root/benchmarks/query-maintenance/M52/tools:$root/benchmarks/authorization/tools${extra:+:$extra}" \
  --target-dir "$build" --build-dir "$build/quick" \
  -I "$root/target/jank/dlmdb/libraries/liblmdb" -L "$root/target/jank" -l dlmdb -l z -l proc \
  --name "$module" compile "$module"
