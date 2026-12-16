"""Build a diagnostic replica driver from disposable copies. Never instrument src in place."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
PHASES = ("lock", "append", "flush", "commit", "publish", "refresh", "export")

# Both the synchronous writer and the follower stay on their calling threads.
# Charge nested work (e.g. lock acquisition inside export) to the innermost
# active phase. Read/reset counters outside the service latency measurements.
PROBE = """
#include <chrono>
namespace javelin_trace {
struct counters {
  long long ns[7]{}, calls[7]{}, last{};
  int stack[16]{}, depth{};
  void tick() {
    auto t = std::chrono::duration_cast<std::chrono::nanoseconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count();
    if (depth) ns[stack[depth-1]] += t - last;
    last = t;
  }
};
inline thread_local counters sample{};
inline void reset() { sample = {}; }
inline void enter(int k) {
  if (sample.depth == 16) std::abort();
  sample.tick();
  sample.calls[k]++;
  sample.stack[sample.depth++] = k;
}
inline void leave() {
  if (!sample.depth) std::abort();
  sample.tick();
  sample.depth--;
}
inline long long value(int k) {
  if (sample.depth) std::abort();
  return k < 7 ? sample.ns[k] : sample.calls[k-7];
}
}
"""


def edit(path, old, new, count=1):
    text = path.read_text()
    if text.count(old) != count:
        raise ValueError(f"Unexpected source in {path} at {old}")
    path.write_text(text.replace(old, new))


def instrument(src, bench):
    lmdb = src / "lmdb.jank"
    stats = " ".join(f"(long (cpp/javelin_trace.value {i}))" for i in range(2 * len(PHASES)))
    helpers = f"""(cpp/raw {json.dumps(PROBE)})
(defn trace-reset [] (cpp/javelin_trace.reset))
(defn trace-enter [k] (cpp/javelin_trace.enter (cpp/int k)))
(defn trace-leave [] (cpp/javelin_trace.leave))
(defn trace-stats [] [{stats}])
"""
    edit(lmdb, "(defn lifecycle-owner?", helpers + "(defn lifecycle-owner?")
    if "(.lock mutex#)" in lmdb.read_text():  # M5
        edit(lmdb, "(.lock mutex#)", "(when outer# (trace-enter 0)) (.lock mutex#) (when outer# (trace-leave))")
    else:
        edit(lmdb, "(.lock mutex)", "(trace-enter 0) (.lock mutex) (trace-leave)")

    def wrap(file, phase, form, count=1):
        prefix = "" if file == "lmdb" else "lmdb/"
        edit(src / f"{file}.jank", form,
             f"(do ({prefix}trace-enter {PHASES.index(phase)}) "
             f"(try {form} (finally ({prefix}trace-leave))))", count)

    wrap("lmdb", "commit", "(check :commit (cpp/mdb_txn_commit txn))")
    wrap("wal", "append", "(file/append-bytes! fd ptr size)")
    wrap("wal", "append", "(append-suffix! fd mapping offset end)")
    wrap("wal", "flush", "(file/flush! fd)", 3)
    wrap("store", "publish", "(publish! store after id)", 3)
    wrap("store", "publish", "(reset! published next-root)")
    wrap("store", "publish", "(reset! conn (view conn snapshot))")
    wrap("store", "refresh", "(replica-root handle prior receipt)")
    edit(src / "replica.jank", "(:require", "(:require [javelin.lmdb :as lmdb]")
    wrap("replica", "export", "(segment/export-replica! primary handle base path limits)")

    writer = bench / "writes.cljc"
    driver = bench / "replication_driver.jank"
    for file in (writer, driver):
        edit(file, "(:require", "(:require [javelin.lmdb :as lmdb]")
    edit(writer, "start (nanos)", "_ (lmdb/trace-reset) start (nanos)")
    edit(writer, "[start end]))", "(into [start end] (lmdb/trace-stats))))")
    edit(writer, '(doseq [[start end] samples] (emit! "write" start end))',
         '(doseq [sample samples] (apply emit! "write" sample))')
    edit(driver, "(let [a (w/nanos)", "(let [_ (lmdb/trace-reset) a (w/nanos)")
    edit(driver, "b (w/nanos)", "b (w/nanos) counters (lmdb/trace-stats)")
    edit(driver, "(:scanned-commits result -1))", "(:scanned-commits result -1)) true (into counters)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    target = args.output.resolve()
    src, bench = target / "src", target / "driver"
    bench.mkdir(parents=True)
    shutil.copytree(args.source, src)
    for name in ("replication_bench.jank", "replication_driver.jank", "writes.cljc"):
        shutil.copy(HERE / name, bench)
    instrument(src / "javelin", bench)
    subprocess.run([HERE.parents[1] / "script/build-jank-benchmark", "replication", src, target],
                   env=dict(os.environ, JAVELIN_REPLICATION_BENCH=str(bench)), check=True)


if __name__ == "__main__":
    main()
