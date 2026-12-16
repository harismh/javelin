"""Relink a disposable replication benchmark copy to an instrumented DLMDB."""
import argparse
from pathlib import Path
import os
import shutil
import subprocess
import sys

PIN = "32c59dd6e8eae08a7dd17ed8c2f0fa0a022bbec5"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]

WRAPPER = """if (!trace_rows || !txn || txn->mt_parent ||
        (txn->mt_flags & MDB_TXN_RDONLY))
        return _mdb_txn_commit(txn);
    struct trace_sample sample = {
        .txnid = txn->mt_txnid,
        .flags = txn->mt_flags | txn->mt_env->me_flags
    };
    if (pthread_threadid_np(NULL, &sample.thread)) abort();
    trace_active = &sample;
    struct trace_time start = trace_clock();
    sample.start = start.wall;
    sample.rc = _mdb_txn_commit(txn);
    sample.total = trace_elapsed(start);
    int saved = errno;
    trace_active = NULL;
    trace_record(&sample);
    errno = saved;
    return sample.rc;"""


def replace(text, old, new, count=1):
    if text.count(old) != count:
        raise ValueError(f"Unexpected DLMDB source at {old!r}")
    return text.replace(old, new)


def instrument(path):
    text = path.read_text()
    # mdb.c sets feature macros before its system includes.
    text = replace(text, '#include "midl.h"', '#include "midl.h"\n#include "commit_trace.h"')
    text = replace(text, 'return _mdb_txn_commit(txn);', WRAPPER)
    for original, stage in (
        ("mdb_page_flush(txn, 0)", "TRACE_FLUSH"),
        ("mdb_env_sync0(env, 0, txn->mt_next_pgno)", "TRACE_SYNC"),
        ("mdb_env_write_meta(txn)", "TRACE_META"),
        ("MDB_FDATASYNC(env->me_fd)", "TRACE_FSYNC"),
        ("pwrite(mfd, ptr, len, off)", "TRACE_META_PWRITE"),
    ):
        text = replace(text, original, f"TRACE_CALL({stage}, {original})",
                       2 if stage == "TRACE_FSYNC" else 1)
    # Include the DLMDB optional fsync branch reached under MDB_FSYNCONLY.
    text = replace(text, "if (fsync(env->me_fd))",
                   "if (TRACE_CALL(TRACE_FSYNC, fsync(env->me_fd)))")
    path.write_text(text)


def command(*args):
    return subprocess.check_output(args, text=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path, help="Clean M6 replication-bench")
    parser.add_argument("output", type=Path, help="New disposable build directory")
    parser.add_argument("--dlmdb", type=Path, default=ROOT / "target/jank/dlmdb")
    args = parser.parse_args()
    if sys.platform != "darwin":
        parser.error("This diagnostic uses Darwin's linker and clocks")
    if command("git", "-C", args.dlmdb, "rev-parse", "HEAD").strip() != PIN:
        parser.error(f"Expected DLMDB {PIN}")
    deps = command("otool", "-L", args.binary).splitlines()[1:]
    [dlmdb] = [line.strip().split(" (", 1)[0] for line in deps if "libdlmdb.dylib " in line]
    args.output.mkdir(parents=True)
    source = args.output / "source"
    source.mkdir()
    for name in ("mdb.c", "midl.c", "dlmdb.h", "midl.h"):
        # Read the pinned tree even if the local checkout has working changes.
        (source / name).write_bytes(subprocess.check_output(
            ["git", "-C", args.dlmdb, "show", f"{PIN}:libraries/liblmdb/{name}"]))
    shutil.copy2(HERE / "commit_trace.h", source)
    instrument(source / "mdb.c")
    dylib = args.output / "libdlmdb.dylib"
    binary = args.output / "replication-bench"
    install_name = "@loader_path/libdlmdb.dylib"
    subprocess.run([os.environ.get("CC", "cc"), "-O2", "-fPIC", "-pthread", "-dynamiclib",
                    "-install_name", install_name, source / "mdb.c", source / "midl.c",
                    "-o", dylib], check=True)
    shutil.copy2(args.binary, binary)
    subprocess.run(["install_name_tool", "-change", dlmdb, install_name, binary], check=True)
    subprocess.run(["codesign", "--force", "--sign", "-", binary], check=True)
    if install_name not in command("otool", "-L", binary):
        raise RuntimeError("Private dylib was not selected")
    print(binary.resolve())


if __name__ == "__main__":
    main()
