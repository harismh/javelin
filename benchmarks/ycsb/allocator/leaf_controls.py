"""Build scratch source trees differing only in how the ten-field tuple leaf is allocated."""
import argparse
from pathlib import Path
import shutil

SUITE = Path(__file__).resolve().parents[1]

# The collector scans the active worker stack, so the head and every linked
# object remain visible even when a thread is stopped during a collection.
# TLS just locates the slot. The scope ends before the worker returns.
POOL = """
inline thread_local void **slot = nullptr;
inline jank::runtime::object_ref with_pool(jank::runtime::object_ref f) {
  void *head = nullptr;
  struct reset { ~reset() { slot = nullptr; } } cleanup;
  slot = &head;
  auto result = f.call();
  GC_reachable_here(head);
  return result;
}
inline void *next_leaf(size_t bytes) {
  if (!slot) throw std::logic_error(\\"missing worker pool\\");
  void *p = *slot ? *slot : GC_malloc_many(bytes);
  if (!p) throw std::bad_alloc{};
  *slot = GC_NEXT(p);
  GC_NEXT(p) = nullptr;
  return p;
}
"""

LEAF = """auto *tail = [] {
      if constexpr (width == 10) {
        auto bytes = tree::node_t::sizeof_leaf_n(width);
        void *p = ALLOCATE;
        if (!p) throw std::bad_alloc{};
        return tree::node_t::make_leaf_n_into(p, bytes, width);
      } else {
        return tree::node_t::make_leaf_n(width);
      }
    }();"""


def replace(code, old, new):
    if code.count(old) != 1:
        raise ValueError(f"Unexpected source for {old!r}")
    return code.replace(old, new)


def prepare(src, out):
    for name, alloc in [("global", "GC_malloc_kind_global(bytes, GC_I_NORMAL)"),
                        ("local", "next_leaf(bytes)")]:
        tree = out / name / "src"
        shutil.copytree(src, tree)
        module = tree / "javelin/query/projection.jank"
        code = replace(module.read_text(), '(:include "memory"', '(:include "gc/gc_inline.h" "memory"')
        code = replace(code, "auto *tail = tree::node_t::make_leaf_n(width);",
                       LEAF.replace("ALLOCATE", alloc))
        if name == "local":
            code = replace(code, "namespace javelin_projection {", "namespace javelin_projection {" + POOL)
            code += "\n(defn with-pool [f] (cpp/javelin_projection.with_pool f))\n"
            # Keep both driver modules in a separate directory to avoid
            # resolving the ordinary snapshot driver instead of this one.
            driver = tree.parent / "bench"
            driver.mkdir()
            shutil.copy2(SUITE / "ycsb_bench.cljc", driver)
            bench = (SUITE / "snapshot_bench.cljc").read_text()
            bench = replace(bench, "(:require [clojure.string",
                            "(:require [javelin.query.projection :as p]\n            [clojure.string")
            call = "(read-loop query acquire trace width id passes)"
            (driver / "snapshot_bench.cljc").write_text(
                replace(bench, call, f"(p/with-pool (fn [] {call}))"))
        module.write_text(code)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("src", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    prepare(args.src, args.out)
