"""Jank regression scheduling, process contracts and content-addressed AOT builds."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import fcntl
import hashlib
import os
from pathlib import Path
from queue import Empty, Queue
import re
import shutil
import subprocess
import sys
import tempfile
from threading import Event
import time

from manifest import CASES, QUICK, Case

ROOT = Path(__file__).resolve().parents[2]
BY_NAME = {case.name: case for case in CASES}
RECOVERY = Case("recovery", "python", r"Verified \d+ abrupt exits, damaged segments and repeated restores")
SENTINELS = QUICK | {"signed_bounds", "count_kernel", "compiler_plans", "compiler_properties",
                     "compiler_scenarios", "project_rows", "branch_liveness", "costed_access",
                     "segmented_query", "filtered_views"}
STRESS = SENTINELS | {"recovery_workloads"}
SCENARIO_MODULE = "test/jank/javelin/test/compiler_scenarios.jank"
AOT_SAFE = frozenset({"transaction", "index_build", "query", "semijoin"})
# Use bounded batches; a fault leaves at most this many tests unexecuted.
BATCH_SIZE = 8
MODULE = re.compile(r"\bjavelin\.[A-Za-z0-9_.-]+")
UNSAFE_BATCH = re.compile(r"\b(with-redefs|future|thread|promise|pmap|agent|shutdown-agents|locking)\b"
                          r"|cpp/raw|set! \*|alter-var-root|\*command-line-args\*")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).split("\0")


def changed_paths(base):
    return set(filter(None, git("diff", "--name-only", "--no-renames", "-z", base, "--") +
                      git("ls-files", "--others", "--exclude-standard", "-z")))


def names_in(path):
    return set(MODULE.findall(path.read_text()))


def affected(paths, root=ROOT):
    """Over-approximate dependencies through namespace references, including macros.

    Non-module inputs, removed files, unknown fixtures and runner changes select
    the whole inventory. Python/remote and example cases can depend indirectly
    on any engine namespace and are always selected for engine changes.
    """
    selected = set(SENTINELS)
    source_changes = set()
    for path in paths:
        if path.startswith("src/"):
            if not path.endswith(".jank") or not (root / path).is_file():
                return set(BY_NAME)
            module = path.removeprefix("src/").removesuffix(".jank").replace("/", ".").replace("_", "-")
            if not module.startswith("javelin."):
                return set(BY_NAME)
            source_changes.add(module)
        elif path == "test/reference/compiler-plans/scenarios.edn":
            selected.update({"compiler_scenarios", "incremental_witnesses", "provenance_witnesses"})
        elif path.startswith("test/reference/compiler-plans/"):
            selected.add("compiler_plans")
        elif path.startswith("test/reference/compiler-scenarios/"):
            selected.add("compiler_scenarios")
        elif path.startswith("test/reference/job/"):
            selected.update({"job", "job_store", "provenance_job"})
        elif path.startswith("test/reference/columns/"):
            selected.add("columns")
        elif path.startswith("examples/jank/sales"):
            selected.add("sales")
        elif path == SCENARIO_MODULE:
            selected.add("compiler_scenarios")
        elif path.startswith("test/jank/"):
            names = {case.name for case in CASES if path == case.script}
            if path == "test/jank/remote.jank":
                names.add("remote")
            if path == "test/jank/columns.jank":
                names.add("columns")
            if not names or not (root / path).is_file():
                return set(BY_NAME)
            selected.update(names)
        elif path.startswith(("script/", "test/")) or path in {"deps.edn", "Makefile"}:
            return set(BY_NAME)
        elif not (path.endswith(".md") or path.startswith("benchmarks/")):
            return set(BY_NAME)
    if source_changes:
        refs = {}
        for path in (root / "src/javelin").rglob("*.jank"):
            module = path.relative_to(root / "src").with_suffix("").as_posix().replace("/", ".").replace("_", "-")
            refs[module] = names_in(path)
        if not source_changes <= refs.keys():
            return set(BY_NAME)
        impacted = set(source_changes)
        while True:
            downstream = {module for module, dependencies in refs.items() if dependencies & impacted}
            if downstream <= impacted:
                break
            impacted.update(downstream)
        for case in CASES:
            if case.mode in {"python", "sales", "corpus", "job-store"} or names_in(root / case.script) & impacted:
                selected.add(case.name)
    return selected


def eligible_for_batch(case, root=ROOT):
    if case.mode != "batch":
        return False
    source = (root / case.script).read_text()
    return source.startswith("(ns ") and not UNSAFE_BATCH.search(source)


def groups(cases, args):
    pending = []
    output = []
    use_aot = not (args.jit or args.isolated or args.stress) and (args.quick or bool(args.focus))
    if use_aot:
        compiled = [case for case in cases if case.name in AOT_SAFE
                    and not UNSAFE_BATCH.search((ROOT / case.script).read_text())]
        if compiled:
            output.append(Unit("compiled", compiled))
        scenarios = [case for case in cases if case.mode == "scenarios"]
        if scenarios:
            output.append(Unit("scenario-aot", scenarios))
        cases = [case for case in cases if case not in compiled + scenarios]
    for case in cases:
        if eligible_for_batch(case) and not args.isolated:
            pending.append(case)
        else:
            output.append(Unit("jit" if case.mode == "batch" else case.mode, [case]))
    output.extend(Unit("batch", pending[i:i+BATCH_SIZE]) for i in range(0, len(pending), BATCH_SIZE))
    # Common memory checks first, expensive standalone tests next.
    return sorted(output, key=lambda unit: unit.mode not in {"batch", "compiled", "scenario-aot"})


@dataclass
class Unit:
    mode: str
    cases: list

    @property
    def name(self):
        return "+".join(case.name for case in self.cases)


def marker_found(output, pattern):
    return any(re.fullmatch(pattern, line.strip()) for line in output.splitlines())


def verify_batch(output, cases, code):
    """Require a begin, authentic test marker and end in the correct interval."""
    results = []
    cursor = 0
    lines = output.splitlines()
    for case in cases:
        begin = f"M50-BEGIN {case.name}"
        end = f"M50-END {case.name}"
        try:
            start = lines.index(begin, cursor)
            stop = lines.index(end, start + 1)
        except ValueError:
            results.append(False)
            continue
        results.append(marker_found("\n".join(lines[start+1:stop]), case.marker))
        cursor = stop + 1
    if code and all(results):
        results[-1] = False
    return results


def jank_command(script, *args):
    return [str(ROOT / "script/jank"), "run", str(script), *(["--", *map(str, args)] if args else [])]


def aot_command(target, module_path, module, binary, *options):
    return [os.environ.get("JANK", "jank"), *options, "--module-path", str(module_path),
            "--target-dir", str(target), "--name", binary, "compile", module]


def file_hash(digest, path):
    digest.update(str(path).encode() + b"\0")
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    digest.update(b"\0")


def aot_key(cases, env, options, generated=None):
    """Hash source contents, compile inputs, generator and compiler identity.

    A macro edit must invalidate every compiled caller with jank 0.1-alpha.
    Never reuse cached object directories across keys.
    """
    digest = hashlib.sha256(repr((options, cases)).encode())
    digest.update(str(ROOT).encode())
    compiler = shutil.which(env.get("JANK", "jank"))
    if not compiler:
        raise FileNotFoundError("jank compiler not found; set JANK")
    file_hash(digest, Path(compiler).resolve())
    version = subprocess.check_output([compiler, "print-binary-version"], env=env, cwd=ROOT)
    digest.update(version)
    for path in sorted((ROOT / "src").rglob("*")):
        if path.is_file():
            file_hash(digest, path)
    dependencies = set()
    for case in cases:
        path = ROOT / case.script
        file_hash(digest, path)
        dependencies.update(names_in(path))
    # Follow transitive test-only namespace references, keeping unrelated
    # test modules (for example the JOB oracle and scenarios) independently keyed.
    support = {path.relative_to(ROOT / "test/jank").with_suffix("").as_posix().replace("/", ".").replace("_", "-"): path
               for path in (ROOT / "test/jank/javelin").rglob("*.jank")}
    visited = set()
    while dependencies - visited:
        remaining = dependencies - visited
        visited.update(remaining)
        for name in sorted(remaining & support.keys()):
            file_hash(digest, support[name])
            dependencies.update(names_in(support[name]))
    for name, source in sorted((generated or {}).items()):
        digest.update(name.encode() + b"\0" + source.encode() + b"\0")
    if options[-1] != "signed_bounds":
        # The compiled memory suite links the same native library as script/jank.
        include, lib = native_paths()
        for path in sorted(p for p in include.rglob("*") if p.suffix in {".h", ".hpp"}):
            file_hash(digest, path)
        file_hash(digest, lib)
    for key in ("SDKROOT", "MACOSX_DEPLOYMENT_TARGET", "CXX", "CPATH", "CPLUS_INCLUDE_PATH", "LIBRARY_PATH"):
        digest.update(f"{key}={env.get(key, '')}\0".encode())
    return digest.hexdigest()


def generated_group(cases):
    sources = {}
    dependencies = []
    for case in cases:
        source = (ROOT / case.script).read_text()
        namespace = re.match(r"\(ns\s+([^\s()]+)", source)
        name = namespace[1] if namespace else f"m50-{case.name.replace('_', '-')}"
        if not namespace:
            source = f"(ns {name})\n" + source
        sources[name.replace("-", "_") + ".jank"] = source
        dependencies.append(f"[{name}]")
    sources["m50_test_group.jank"] = (
        f"(ns m50-test-group (:require {' '.join(dependencies)}))\n"
        '(defn -main [] (println "M50-COMPILED-COMPLETE"))\n')
    return sources


def native_paths():
    build = ROOT / "target/jank"
    extension = "dylib" if sys.platform == "darwin" else "so"
    include = Path(os.environ.get("DLMDB_INCLUDE_DIR", build / "dlmdb/libraries/liblmdb")).resolve()
    lib = Path(os.environ.get("DLMDB_LIBRARY", build / f"libdlmdb.{extension}")).resolve()
    return include, lib


class Runner:
    def __init__(self, args, run_root):
        self.args = args
        self.run_root = run_root

    def execute(self, command, log, env):
        with log.open("wb") as stream:
            result = subprocess.run(command, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT, env=env)
        return result.returncode, log.read_text(errors="replace")

    def verify(self, command, log, env, pattern):
        code, output = self.execute(command, log, env)
        return code == 0 and marker_found(output, pattern)

    def compiled(self, unit, work, env, runtime_args=()):
        signed = unit.mode == "aot"
        scenario = unit.mode == "scenario-aot"
        include, lib = native_paths()
        if not signed and not (lib.name.startswith("lib") and lib.suffix in {".so", ".dylib"}):
            raise ValueError("AOT requires DLMDB_LIBRARY named lib*.so or lib*.dylib; use --jit")
        options = ["-O", "3"] if signed else ["-O", "0", "-I", str(include),
                                              "-L", str(lib.parent), "-l", lib.stem[3:], "-l", "z"]
        generated = generated_group(unit.cases) if not signed and not scenario else {}
        key = aot_key(unit.cases, env, options + [unit.mode if not signed else "signed_bounds"], generated)
        cache = self.args.build_root / "aot" / key
        cache.mkdir(parents=True, exist_ok=True)
        binary = cache / "tests"
        # Lock per executable and publish it only after the runtime check passes.
        with (cache / "lock").open("a") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            if not binary.exists():
                if signed or scenario:
                    modules = f"{ROOT}/src:{ROOT}/test/jank"
                    module = "signed-bounds" if signed else "javelin.test.compiler-scenarios"
                else:
                    module_root = cache / "modules"
                    module_root.mkdir(exist_ok=True)
                    for name, source in generated.items():
                        (module_root / name).write_text(source)
                    module = "m50-test-group"
                    modules = f"{ROOT}/src:{module_root}:{ROOT}/test/jank"
                build = cache / "build"
                candidate = build / "tests"
                complete = build / "compiled"
                # A failed runtime check may be replaying an actual bug. Keep
                # the compiled candidate for another execution, without marking
                # it as a successful cached executable.
                if not (candidate.is_file() and complete.is_file()):
                    if build.exists():
                        shutil.rmtree(build)
                    build.mkdir()
                    code, _ = self.execute(aot_command(build, modules, module, "tests", *options),
                                           work / "compile.log", env)
                    if code or not candidate.is_file() or not self.cache_unchanged(unit, work, env, options, generated, key):
                        shutil.rmtree(build)
                        return [False] * len(unit.cases)
                    complete.touch()
                code, output = self.execute([str(candidate), *map(str, runtime_args)], work / "run.log", env)
                result = self.verify_compiled(unit, code, output)
                if not self.cache_unchanged(unit, work, env, options, generated, key):
                    shutil.rmtree(build)
                    return [False] * len(unit.cases)
                if all(result):
                    os.replace(candidate, binary)
                    shutil.rmtree(build)
                return result
            code, output = self.execute([str(binary), *map(str, runtime_args)], work / "run.log", env)
            result = self.verify_compiled(unit, code, output)
            if not self.cache_unchanged(unit, work, env, options, generated, key):
                return [False] * len(unit.cases)
            return result

    @staticmethod
    def cache_unchanged(unit, work, env, options, generated, key):
        mode = "signed_bounds" if unit.mode == "aot" else unit.mode
        current = aot_key(unit.cases, env, options + [mode], generated)
        if current == key:
            return True
        (work / "runner.log").write_text("Build inputs changed during execution; rerun after edits finish.\n")
        return False

    @staticmethod
    def verify_compiled(unit, code, output):
        if unit.mode == "aot":
            return [code == 0 and output.strip() == unit.cases[0].marker]
        complete = unit.mode == "scenario-aot" or marker_found(output, "M50-COMPILED-COMPLETE")
        return [code == 0 and complete and marker_found(output, case.marker) for case in unit.cases]

    def run_unit(self, unit, slot):
        start = time.monotonic()
        work = self.run_root / unit.name
        work.mkdir()
        slot_root = self.args.build_root / f"worker-{slot}"
        slot_root.mkdir(parents=True, exist_ok=True)
        env = dict(os.environ, JANK_MODULE_PATH=str(ROOT / "test/jank"),
                   JANK_TARGET_DIR=str(slot_root / "jit"), JANK_CACHE_HOME=str(slot_root / "cache"),
                   XDG_CACHE_HOME=str(slot_root / "cache"))
        try:
            # Multiple invocations may share a build root. Exclude concurrent
            # compiler writes even when both invocations request one worker.
            with (slot_root / "lock").open("a") as lock:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
                results = self.run_check(unit, work, env)
        except (OSError, subprocess.SubprocessError, ValueError) as error:
            (work / "runner.log").write_text(str(error) + "\n")
            results = [False] * len(unit.cases)
        if all(results):
            # Some disk checks append suffixes to the supplied path. Remove
            # the entire successful unit's scratch contents except its logs.
            for path in work.iterdir():
                if path.is_file() and path.suffix == ".log":
                    continue
                if path.is_dir():
                    shutil.rmtree(path)
                else:
                    path.unlink()
        elapsed = time.monotonic() - start
        return unit, results, elapsed, work

    def run_check(self, unit, work, env):
        if unit.mode in {"aot", "compiled"}:
            return self.compiled(unit, work, env)
        if unit.mode == "scenario-aot":
            data = work / "store"
            data.mkdir()
            args, _ = self.generated_args(unit.cases[0], work, [data])
            return self.compiled(unit, work, env, args)
        if unit.mode == "batch" and len(unit.cases) > 1:
            script = work / "batch.jank"
            script.write_text("\n".join(f';; {case.script}\n(println "M50-BEGIN {case.name}")\n'
                                         + (ROOT / case.script).read_text()
                                         + f'\n(println "M50-END {case.name}")\n' for case in unit.cases))
            code, output = self.execute(jank_command(script), work / "run.log", env)
            checks = verify_batch(output, unit.cases, code)
            # A failed load may prevent later forms from executing. Run those
            # checks separately so one failure does not erase their coverage.
            if not all(checks):
                failed = next(index for index, value in enumerate(checks) if not value)
                for index, case in enumerate(unit.cases):
                    if f"M50-BEGIN {case.name}" not in output.splitlines():
                        isolated = work / f"isolated-{case.name}"
                        isolated.mkdir()
                        checks[index] = self.run_check(Unit(case.mode, [case]), isolated, env)[0]
                if all(checks):
                    checks[failed] = False  # Batch failure still fails the suite.
            return checks
        case = unit.cases[0]
        data = work / "store"
        marker = case.marker
        args = []
        if case.mode in {"directory", "properties", "scenarios"}:
            data.mkdir()
            args = [data]
            if case.mode in {"properties", "scenarios"}:
                args, marker = self.generated_args(case, work, args)
        elif case.mode == "path":
            args = [data]
        elif case.mode == "corpus":
            args = [self.args.job_corpus]
        elif case.mode == "job-store":
            args = [self.args.job_corpus, data]
        elif case.mode == "python":
            command = [sys.executable, str(ROOT / case.script)]
            if case == RECOVERY:
                command += ["--binary", str(self.args.recovery_binary)]
            return [self.verify(command, work / "run.log", env, marker)]
        elif case.mode == "sales":
            # Seed and reopen the store in two independent processes, as before.
            code, _ = self.execute(jank_command(case.script, "seed", data), work / "seed.log", env)
            if code:
                return [False]
            args = ["check", data, ROOT / "examples/jank/sales17.edn"]
        code, output = self.execute(jank_command(case.script, *args), work / "run.log", env)
        passed = code == 0 and marker_found(output, marker)
        if case.name == "job":
            passed = passed and marker_found(output, r"JANK-JOB-WITNESSES-PASSED [1-9]\d*")
        return [passed]

    def generated_args(self, case, work, args):
        if self.args.replay:
            marker = "replayed case passed" if case.mode == "properties" else case.marker
            return args + ["replay", self.args.replay], marker
        count = self.args.cases or ((100 if self.args.stress else 6) if case.mode == "properties"
                                   else (10 if self.args.stress else 2))
        if case.mode == "properties":
            if self.args.stress:
                args.append("all-disk")
            args.extend([self.args.seed, count, work / "failure.edn"])
        else:
            args.extend([self.args.seed, count])
        return args, case.marker


def report(result):
    unit, checks, elapsed, work = result
    for case, passed in zip(unit.cases, checks):
        print(f"{'PASS' if passed else 'FAIL'} {case.name} [{unit.mode}; {elapsed:.2f}s group]", flush=True)
    if not all(checks):
        print(f"  Logs and replay artifacts: {work}", flush=True)
        for path in sorted(work.rglob("*.log")):
            lines = path.read_text(errors="replace").splitlines()
            excerpt = lines if len(lines) <= 24 else [*lines[:12], "...", *lines[-12:]]
            print(f"  {path.relative_to(work)}:\n" + "\n".join(excerpt), flush=True)
    return sum(checks)


def run_suite(cases, args):
    start = time.monotonic()
    units = groups(cases, args)
    args.build_root.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="run-", dir=args.build_root))
    runner = Runner(args, root)
    print(f"Running {len(cases)} checks in {len(units)} groups; logs {root}", flush=True)
    # Each worker owns its compiler scratch and PCH, and pulls the next
    # available group instead of waiting on a slower worker's test.
    pending = Queue()
    stop = Event()
    for unit in units:
        pending.put(unit)

    def execute_slot(slot):
        passed = 0
        while not stop.is_set():
            try:
                unit = pending.get_nowait()
            except Empty:
                break
            print(f"START {unit.name} [{unit.mode}]", flush=True)
            passed += report(runner.run_unit(unit, slot))
        return passed

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = [pool.submit(execute_slot, slot) for slot in range(args.jobs)]
        try:
            passed = sum(f.result() for f in futures)
        except KeyboardInterrupt:
            stop.set()
            raise
    print(f"{passed}/{len(cases)} passed in {time.monotonic()-start:.2f}s; logs {root}", flush=True)
    return passed == len(cases)


def select(args):
    if args.focus:
        names = set(args.focus)
    elif args.quick:
        names = set(QUICK)
    elif args.changed:
        names = affected(changed_paths(args.base))
    elif args.stress:
        names = set(STRESS)
    else:
        names = set(BY_NAME)
    if args.recovery_binary and (not args.focus or "recovery" in args.focus):
        names.add("recovery")
    return [case for case in [*CASES, RECOVERY] if case.name in names]


def snapshot():
    files = []
    for directory in ("src", "test/jank", "test/reference", "test/runner", "script", "examples/jank"):
        for path in sorted((ROOT / directory).rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                try:
                    stat = path.stat()
                except FileNotFoundError:
                    continue  # Editors may replace a file while we scan.
                files.append((str(path), stat.st_mtime_ns, stat.st_size))
    return tuple(files)


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--quick", action="store_true", help="Cached semantic and scenario checks; use --jit for JIT parity")
    mode.add_argument("--changed", action="store_true", help="Changed dependencies and mandatory compiler sentinels")
    mode.add_argument("--full", action="store_true", help="All regression checks (default)")
    mode.add_argument("--stress", action="store_true", help="100 or more disk compiler properties and recovery checks")
    parser.add_argument("--focus", action="append", choices=[*BY_NAME, "recovery"], help="Select a check by name; repeat to select several")
    parser.add_argument("--jobs", type=int, default=1, help="Maximum concurrent test groups (default: 1)")
    parser.add_argument("--base", default="HEAD", help="Git revision for --changed (default: HEAD)")
    parser.add_argument("--list", action="store_true", help="List selected checks and groups without running them")
    parser.add_argument("--jit", action="store_true", help="Use original JIT tests even for cached AOT-eligible checks")
    parser.add_argument("--isolated", action="store_true", help="Run every JIT check in its own process")
    parser.add_argument("--watch", action="store_true", help="Repeat selection when files change (quick if no selection is given)")
    parser.add_argument("--seed", type=int, default=1701, help="Starting compiler property/scenario seed")
    parser.add_argument("--cases", type=int, help="Generated case count; stress requires at least 100")
    parser.add_argument("--replay", type=Path, help="Replay a saved failure with --focus compiler_properties or compiler_scenarios")
    parser.add_argument("--job-corpus", type=Path, default=ROOT / "test/reference/job/expected.edn")
    parser.add_argument("--recovery-binary", type=Path, help="Also exercise abrupt process exits with a compiled recovery-driver")
    parser.add_argument("--build-root", type=Path, default=ROOT / "target/jank/testing", help="Compiler caches, temporary stores and logs")
    args = parser.parse_args(argv)
    if args.watch and not (args.focus or args.quick or args.changed or args.full or args.stress):
        args.quick = True
    if args.focus and (args.quick or args.changed or args.full):
        parser.error("--focus is its own selection; combine only with --stress to increase generated cases")
    if not 1 <= args.jobs <= 16:
        parser.error("--jobs must be between 1 and 16")
    if args.cases is not None and args.cases < (100 if args.stress else 1):
        parser.error("--cases must be positive, and at least 100 in stress mode")
    if args.replay and (args.focus not in [["compiler_properties"], ["compiler_scenarios"]] or args.stress):
        parser.error("--replay requires one generated check selected with --focus")
    if args.focus and "recovery" in args.focus and not args.recovery_binary:
        parser.error("--focus recovery requires --recovery-binary")
    for field in ("build_root", "job_corpus", "recovery_binary", "replay"):
        path = getattr(args, field)
        if path is not None:
            setattr(args, field, path.resolve())
    return args


def main(argv=None):
    args = parse_args(argv)
    if args.list:
        for unit in groups(select(args), args):
            print(f"{unit.mode}: {' '.join(case.name for case in unit.cases)}")
        return 0
    if not args.watch:
        return 0 if run_suite(select(args), args) else 1
    previous = snapshot()
    while True:
        run_suite(select(args), args)
        print("Watching for source and test edits (Ctrl-C to stop)", flush=True)
        while snapshot() == previous:
            time.sleep(1)
        previous = snapshot()
