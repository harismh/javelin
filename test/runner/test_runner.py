"""Fast orchestration checks, runnable without a jank compiler or DLMDB."""
import argparse
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import runner
from manifest import CASES, QUICK, Case


class RunnerTests(unittest.TestCase):
    def test_inventory(self):
        names = {case.name for case in CASES}
        self.assertEqual(len(CASES), len(names))
        scripts = {path.stem for path in (runner.ROOT / "test/jank").glob("*.jank")}
        self.assertEqual(scripts - names, {"pressure_recovery", "recovery_driver"})
        self.assertEqual(names - scripts, {"sales"})
        for case in CASES:
            self.assertTrue((runner.ROOT / case.script).is_file(), case.name)

    def test_modes_and_isolation(self):
        quick = runner.parse_args(["--quick"])
        self.assertEqual({c.name for c in runner.select(quick)}, QUICK)
        watch = runner.parse_args(["--watch"])
        self.assertTrue(watch.quick)
        self.assertEqual(runner.select(watch), runner.select(quick))
        self.assertTrue(runner.parse_args(["--changed", "--watch"]).changed)
        full = runner.parse_args(["--full"])
        cases = runner.select(full)
        self.assertEqual(cases, list(CASES))
        units = runner.groups(cases, full)
        self.assertEqual({c.name for u in units for c in u.cases}, {c.name for c in cases})
        self.assertEqual(sum(len(u.cases) for u in units), len(cases))
        for unit in units:
            if len(unit.cases) > 1:
                self.assertTrue(all(runner.eligible_for_batch(c) for c in unit.cases))
                self.assertLessEqual(len(unit.cases), runner.BATCH_SIZE)
        for name in ("compiler_plans", "compiler_properties", "projection", "range_concurrency", "remote", "count_kernel"):
            self.assertEqual(len(next(u.cases for u in units if name in [c.name for c in u.cases])), 1)
        stress = runner.parse_args(["--stress", "--focus", "compiler_properties"])
        self.assertEqual([c.name for c in runner.select(stress)], ["compiler_properties"])
        isolated = runner.parse_args(["--quick", "--isolated"])
        self.assertTrue(all(u.mode not in {"batch", "compiled", "scenario-aot"}
                            for u in runner.groups(runner.select(isolated), isolated)))
        generated = runner.Runner(stress, Path("scratch"))
        property_args, marker = generated.generated_args(runner.BY_NAME["compiler_properties"], Path("scratch"), [Path("scratch/store")])
        self.assertEqual(property_args[1:4], ["all-disk", 1701, 100])
        self.assertEqual(marker, runner.BY_NAME["compiler_properties"].marker)

    def test_changed_transitive_and_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src/javelin").mkdir(parents=True)
            (root / "src/javelin/base.jank").write_text("(ns javelin.base)")
            (root / "src/javelin/parent.jank").write_text("(ns javelin.parent (:require [javelin.base]))")
            for c in CASES:
                path = root / c.script
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("(ns sample)")
            (root / "test/jank/kv_codec.jank").write_text("(ns sample (:require [javelin.parent]))")
            selected = runner.affected({"src/javelin/base.jank"}, root)
            self.assertIn("kv_codec", selected)
            self.assertTrue(runner.SENTINELS <= selected)
            self.assertNotIn("journal_archives", selected)
            self.assertEqual(runner.affected({"src/javelin/deleted.jank"}, root), set(runner.BY_NAME))
            self.assertEqual(runner.affected({"test/reference/unknown.edn"}, root), set(runner.BY_NAME))
        selected = runner.affected({"test/jank/vector_generation.jank"})
        self.assertIn("vector_generation", selected)
        self.assertTrue(runner.SENTINELS <= selected)
        selected = runner.affected({"test/reference/compiler-plans/scenarios.edn"})
        self.assertTrue({"compiler_scenarios", "incremental_witnesses", "provenance_witnesses"} <= selected)
        selected = runner.affected({"test/reference/job/witness-answers.edn"})
        self.assertTrue({"job", "job_store", "provenance_job"} <= selected)

    def test_real_batch_markers_and_status(self):
        cases = [Case("first", "batch", ":first-passed"), Case("second", "batch", ":second-passed")]
        first = "M50-BEGIN first\n:first-passed\nM50-END first\n"
        second = "M50-BEGIN second\n:second-passed\nM50-END second\n"
        self.assertEqual(runner.verify_batch(first + second, cases, 0), [True, True])
        self.assertEqual(runner.verify_batch(first, cases, 0), [True, False])
        self.assertEqual(runner.verify_batch(first + second, cases, 1), [True, False])
        self.assertEqual(runner.verify_batch(second + first, cases, 0), [True, False])
        self.assertEqual(runner.verify_batch(first.replace(":first-passed", ":wrong") + second, cases, 0), [False, True])
        self.assertFalse(runner.marker_found("warn :first-passed", ":first-passed"))

    def test_cache_key_macro_test_module_and_compiler_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src/javelin").mkdir(parents=True)
            macro = root / "src/javelin/macros.jank"
            macro.write_text("(ns javelin.macros) (defmacro m [] 1)")
            (root / "test/jank/javelin/test").mkdir(parents=True)
            helper = root / "test/jank/javelin/test/helper.jank"
            helper.write_text("(ns javelin.test.helper) (def helper 1)")
            (root / "test/jank/javelin/test/compiler_scenarios.jank").write_text(
                "(ns javelin.test.compiler-scenarios (:require [javelin.test.helper]))")
            scenario = root / "test/jank/compiler_scenarios.jank"
            scenario.write_text("(require 'javelin.test.compiler-scenarios)")
            transaction = root / "test/jank/transaction.jank"
            transaction.write_text("(ns transaction)")
            compiler = root / "compiler"
            compiler.write_text("#!/bin/sh\necho test-version\n")
            compiler.chmod(0o755)
            include = root / "include"
            include.mkdir()
            header = include / "dlmdb.h"
            header.write_text("header1")
            library = root / "libdlmdb.dylib"
            library.write_bytes(b"library")
            env = dict(os.environ, JANK=str(compiler))
            case = runner.BY_NAME["compiler_scenarios"]
            memory = runner.BY_NAME["transaction"]
            with patch.object(runner, "ROOT", root), patch.object(runner, "native_paths", return_value=(include, library)):
                def key(c=case):
                    return runner.aot_key([c], env, ["-O", "0", "compiled"])
                initial = key()
                unchanged_memory = key(memory)
                self.assertEqual(initial, key())
                helper.write_text("(ns javelin.test.helper) (def helper 2)")
                self.assertNotEqual(initial, key())
                self.assertEqual(unchanged_memory, key(memory))
                previous = key()
                macro.write_text("(ns javelin.macros) (defmacro m [] 2)")
                self.assertNotEqual(previous, key())
                self.assertNotEqual(unchanged_memory, key(memory))
                previous = key()
                header.write_text("header2")
                self.assertNotEqual(previous, key())
                previous = key()
                scenario.write_text("(require 'javelin.test.compiler-scenarios) ;; edit")
                self.assertNotEqual(previous, key())

    def test_cache_hits_execute_and_changed_inputs_not_published(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "work"
            work.mkdir()
            args = argparse.Namespace(build_root=root)
            unit = runner.Unit("aot", [runner.BY_NAME["signed_bounds"]])
            instance = runner.Runner(args, root)
            calls = []
            def execute(command, log, env):
                calls.append(command)
                if "compile" in command:
                    target = Path(command[command.index("--target-dir") + 1])
                    (target / "tests").write_bytes(b"executable")
                    return 0, ""
                return 0, ":aot-signed-bounds-passed\n"
            with patch.object(runner, "aot_key", return_value="cache-key"), patch.object(instance, "execute", side_effect=execute):
                self.assertEqual(instance.compiled(unit, work, {}), [True])
                self.assertEqual(instance.compiled(unit, work, {}), [True])
            self.assertEqual(len(calls), 3)
            self.assertEqual(sum("compile" in call for call in calls), 1)
            with patch.object(runner, "aot_key", side_effect=["changed-key", "new-key"]), patch.object(instance, "execute", side_effect=execute):
                self.assertEqual(instance.compiled(unit, work, {}), [False])
            self.assertFalse((root / "aot/changed-key/tests").exists())
            # A real runtime failure is never published as a hit, but its
            # successfully compiled candidate can be rerun without linking again.
            failed_once = False
            def fail_then_pass(command, log, env):
                nonlocal failed_once
                if "compile" not in command and not failed_once:
                    failed_once = True
                    calls.append(command)
                    return 0, "missing marker"
                return execute(command, log, env)
            calls.clear()
            with patch.object(runner, "aot_key", return_value="runtime-key"), patch.object(instance, "execute", side_effect=fail_then_pass):
                self.assertEqual(instance.compiled(unit, work, {}), [False])
                self.assertFalse((root / "aot/runtime-key/tests").exists())
                self.assertEqual(instance.compiled(unit, work, {}), [True])
            self.assertEqual(sum("compile" in command for command in calls), 1)

    def test_batch_runs_unstarted_checks_separately(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            instance = runner.Runner(argparse.Namespace(), work)
            first = runner.BY_NAME["transaction"]
            second = runner.BY_NAME["index_build"]
            output = f"M50-BEGIN {first.name}\ncompiler failure\n"
            with patch.object(instance, "execute", side_effect=[(0, output), (0, second.marker + "\n")]) as execute:
                self.assertEqual(instance.run_check(runner.Unit("batch", [first, second]), work, {}), [False, True])
            self.assertEqual(execute.call_count, 2)
            self.assertIn(second.script, execute.call_args.args[0])

    def test_success_cleans_all_store_siblings_but_retains_logs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run = root / "run"
            run.mkdir()
            instance = runner.Runner(argparse.Namespace(build_root=root), run)
            unit = runner.Unit("path", [runner.BY_NAME["idoc_index"]])
            def check(_, work, env):
                (work / "store-memory").mkdir()
                (work / "store-replica").mkdir()
                (work / "run.log").write_text("PASS")
                return [True]
            with patch.object(instance, "run_check", side_effect=check):
                _, result, _, work = instance.run_unit(unit, 0)
            self.assertEqual(result, [True])
            self.assertEqual([path.name for path in work.iterdir()], ["run.log"])

    def test_compiled_marker_contract(self):
        unit = runner.Unit("compiled", [Case("first", "batch", ":first-passed")])
        self.assertEqual(runner.Runner.verify_compiled(unit, 0, ":first-passed\nM50-COMPILED-COMPLETE\n"), [True])
        self.assertEqual(runner.Runner.verify_compiled(unit, 0, ":first-passed\n"), [False])
        self.assertEqual(runner.Runner.verify_compiled(unit, 0, "M50-COMPILED-COMPLETE\n"), [False])
        self.assertEqual(runner.Runner.verify_compiled(unit, 1, ":first-passed\nM50-COMPILED-COMPLETE\n"), [False])


if __name__ == "__main__":
    unittest.main()
