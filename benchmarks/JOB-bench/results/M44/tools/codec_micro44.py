#!/usr/bin/env python3
"""Compile baseline and private codec candidate into one native Jank AOT TU."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
from statistics import median
import subprocess

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]


def native_source(path,label):
    source=path.read_text()
    prefix='(def ^:private native-source "'
    start=source.index(prefix)+len(prefix)
    end=source.index('\n")',start)
    native=source[start:end].replace(r'\"','"')
    return native.replace('javelin_integer_codec','javelin_integer_codec_'+label).replace(
        'JAVELIN_INTEGER_CODEC_NATIVE','JAVELIN_INTEGER_CODEC_NATIVE_'+label.upper())


def sha(path):
    with path.open("rb") as stream:return hashlib.file_digest(stream,"sha256").hexdigest()


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--baseline",type=Path,required=True)
    parser.add_argument("--candidate",type=Path,required=True)
    parser.add_argument("--rows",type=int,default=4000000)
    parser.add_argument("--repeats",type=int,default=4)
    parser.add_argument("--cache-seed",type=Path)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    code=native_source(args.baseline,"baseline")+"\n"+native_source(args.candidate,"candidate")+"\n"+(HERE/"codec_micro44.cpp").read_text()
    driver=args.output/"codec_micro44.jank"
    driver.write_text('(ns codec-micro44 (:include "cstdint" "cstddef" "cstring" "vector" "unordered_map" "limits" "algorithm" "bit" "stdexcept" "cstdio" "time.h"))\n'
                      +'(cpp/raw '+json.dumps(code)+')\n'
                      +'(defn -main [rows repeats] (cpp/codec_micro.run (cpp/size_t (parse-long rows)) (cpp/uint32_t (parse-long repeats))) (identity nil))\n')
    command=["jank","-O","3","--module-path",str(args.output.resolve()),"--target-dir",str(args.output.resolve()),
             "--build-dir",str(args.output.resolve()/"build"),"-I",str(ROOT/"target/jank/dlmdb/libraries/liblmdb"),
             "-L",str(ROOT/"target/jank"),"-l","dlmdb","-l","z","--name","codec-micro44","compile","codec-micro44"]
    cache=args.output.resolve()/"cache"
    if args.cache_seed:
        subprocess.run(["cp","-cR",str(args.cache_seed.resolve()),str(cache)],check=True)
    env={**os.environ,"XDG_CACHE_HOME":str(cache)}
    subprocess.run(command,check=True,env=env)
    output=subprocess.check_output([str(args.output/"codec-micro44"),str(args.rows),str(args.repeats)],text=True)
    (args.output/"observations.csv").write_text(output)
    rows=list(csv.DictReader(output.splitlines())); assert len(rows)==36
    summary={"baseline_source_sha256":sha(args.baseline),"candidate_source_sha256":sha(args.candidate),
             "jank_binary_version":subprocess.check_output(["jank","print-binary-version"],text=True).strip(),"shapes":{}}
    for shape in sorted({row["shape"] for row in rows}):
        observations=[row for row in rows if row["shape"]==shape]
        assert len({(row["sum"],row["count"]) for row in observations})==1
        per_arm={arm:{key:median(int(row[key])/(int(row["rows"])*int(row["repeats"])) for row in observations if row["arm"]==arm)
                      for key in ("wall_ns","cpu_ns")} for arm in ("baseline","candidate")}
        summary["shapes"][shape]={"median_ns_per_value":per_arm,
                                  "wall_speedup":per_arm["baseline"]["wall_ns"]/per_arm["candidate"]["wall_ns"]}
    (args.output/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(json.dumps(summary,indent=2))
