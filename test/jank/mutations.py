"""Run focused negative controls against disposable copies of Javelin."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "target/jank"


class Fault(NamedTuple):
    test: str
    source: str
    before: str
    after: str
    diagnostic: str


# Each edit must still have exactly one target. Check the specific failing
# assertion too, so a compile error or an unrelated failure cannot pass.
FAULTS = {
    "inclusive-end": Fault(
        "query", "query/expression", "'< (ordering neg?)",
        "'< (ordering #(not (pos? %)))", "query/q form graph"),
    "inverted-negation": Fault(
        "query", "query", "(empty? (solve ctx shared (first branches)))",
        "(seq (solve ctx shared (first branches)))", "(not [?e :edge _])"),
    "duplicate-top-k": Fault(
        "top_k", "query/top_k", "(and distinct? (contains? retained row))",
        "false", "(= (count heap) (count retained))"),
    "lost-with": Fault(
        "compiler_scenarios", "core", "(prepare-q database form {})",
        "(prepare-q database (dissoc (query/sections form) :with) {})",
        ":phase :initial"),
    "stale-prepared": Fault(
        "compiler_scenarios", "core", "([view inputs] (execute view inputs))",
        "([view inputs] (execute database inputs))", ":phase :simulated"),
}

SUCCESS = {"query": "JANK-QUERY-PASSED", "top_k": ":jank-top-k-passed",
           "compiler_scenarios": ":compiler-scenarios-passed"}


def check(scratch, test, fault=None):
    scratch.mkdir()
    src = scratch / "src"
    shutil.copytree(ROOT / "src", src)
    if fault:
        path = src / "javelin" / (fault.source + ".jank")
        original = path.read_text()
        if original.count(fault.before) != 1:
            raise SystemExit(f"Expected exactly one mutation target in {path}")
        path.write_text(original.replace(fault.before, fault.after))
    ext = "dylib" if sys.platform == "darwin" else "so"
    command = [os.getenv("JANK", "jank"), "--module-path", f"{src}:{ROOT}/test/jank",
               "--target-dir", scratch / "build",
               "-I", os.getenv("DLMDB_INCLUDE_DIR", BUILD / "dlmdb/libraries/liblmdb"),
               "-l", os.getenv("DLMDB_LIBRARY", BUILD / f"libdlmdb.{ext}"),
               "run", ROOT / "test/jank" / (test + ".jank")]
    if test == "compiler_scenarios":
        command.extend(["--", scratch])
    result = subprocess.run(command, cwd=ROOT, text=True, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT,
                            env=dict(os.environ, XDG_CACHE_HOME=str(scratch / "cache")))
    passed = SUCCESS[test] in result.stdout.splitlines()
    if not fault:
        if result.returncode or not passed:
            raise SystemExit(f"{test} failed before mutation\n{result.stdout}")
        return
    message = ("Multivalue with scenario failed" if test == "compiler_scenarios"
               else "assertion failed")
    if (result.returncode != 1 or passed or message not in result.stdout
            or fault.diagnostic not in result.stdout):
        raise SystemExit(f"{scratch.name} did not produce the expected failure\n{result.stdout}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=FAULTS, action="append", help="Limit the run to one or more faults")
    args = parser.parse_args()
    checked = set()
    BUILD.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="mutations-", dir=BUILD) as directory:
        for name in args.only or FAULTS:
            fault = FAULTS[name]
            if fault.test not in checked:
                check(Path(directory) / fault.test, fault.test)
                print("Passed unchanged", fault.test, flush=True)
                checked.add(fault.test)
            check(Path(directory) / name, fault.test, fault)
            print("Detected", name, flush=True)


if __name__ == "__main__":
    main()
