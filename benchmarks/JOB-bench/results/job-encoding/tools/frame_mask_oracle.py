#!/usr/bin/env python3
"""Compile the exact native codec and mask definitions with a guarded oracle."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent


def native(path, prefix):
    text = path.read_text()
    start = text.index(prefix) + len(prefix)
    end = re.search(r'(?<!\\)"\)',text[start:])
    assert end is not None
    return text[start:start+end.start()].replace(r'\"','"')


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    codec=args.source/"javelin/columns/integer_codec.jank"
    masks=args.source/"javelin/query/masks.jank"
    includes="\n".join(f"#include <{header}>" for header in ("cstdint","cstddef","cstring","vector","unordered_map","limits","algorithm","bit","stdexcept","array","cstdlib"))
    driver=args.output/"oracle.cpp"
    driver.write_text(includes+"\n"+native(codec,'(def ^:private native-source "')+"\n"+
                      native(masks,'(cpp/raw "')+"\n"+(HERE/"frame_mask_oracle.cpp").read_text())
    executable=args.output/"oracle"
    subprocess.run(["clang++","-O3","-std=c++20",driver,"-o",executable],check=True)
    result=subprocess.check_output([executable.resolve()],text=True).strip()
    (args.output/"summary.json").write_text(json.dumps({"result":result,
        "codec_sha256":hashlib.sha256(codec.read_bytes()).hexdigest(),
        "masks_sha256":hashlib.sha256(masks.read_bytes()).hexdigest()},indent=2)+"\n")
    print(result)
