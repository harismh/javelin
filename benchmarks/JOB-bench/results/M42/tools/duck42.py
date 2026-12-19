#!/usr/bin/env python3
"""Equivalent stored-table DuckDB controls using the official pinned ARM64 CLI."""
import argparse
import csv
import gzip
import json
from pathlib import Path
import re
import subprocess
import sys
import time
from statistics import median
from collections import defaultdict

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"M41/tools"))
sys.path.insert(0,str(HERE.parents[1]/"M40/tools"))
from oracle import answers
from query42 import expected_answer
from sample import INTERVAL, prepare_library, sample, validate_memory

N=152000000
MULTIPLIER=104729
FIELDS=32


def create_sql(side,n):
    base = "i + 1" if side=="source" else f"i + {n+1}"
    cols = [f"({base})::UINTEGER AS id", "i::BIGINT AS rank_value"]
    if side=="source":
        cols += [
            "CASE WHEN (i + 1) % 17 = 0 THEN NULL ELSE -(i + 1) END::BIGINT AS val",
            f"({n+1} + (i // 4) * 4 + i % 2)::UINTEGER AS clustered",
            f"({n+1} + (((i * {MULTIPLIER}) % {n}) // 4) * 4 + ((i * {MULTIPLIER}) % {n}) % 2)::UINTEGER AS shuffled",
        ]
    cols += [f"'{side[0]}' || lpad(i::VARCHAR, 15, '0') AS label"]
    cols += [f"((i + {17*j}) % 1024)::BIGINT AS p{j}" for j in range(FIELDS)]
    return f"CREATE TABLE {side}_data AS\nSELECT\n    "+",\n    ".join(cols)+f"\nFROM range({n}) AS roots(i);\n"


def queries(n):
    lo=n//3+123
    hi=lo+min(1_000_003,n//7)-1
    low=n//2+101
    high=low+min(1001,n//10)-1
    half=n//2
    label=min(n-1,half+123)
    dst="target_data"
    src="source_data"
    def join(col,condition,projection="COUNT(*)"):
        return f"SELECT {projection} FROM {src} s JOIN {dst} t ON s.{col}=t.id WHERE s.val IS NOT NULL AND {condition};\n"
    def payload(alias):
        return " AND\n    ".join(f"{alias}.p{i} <> 0" for i in range(FIELDS))
    return {
        "numeric-selective":f"SELECT COUNT(*) FROM {dst} WHERE rank_value BETWEEN {low} AND {high};\n",
        "numeric-broad":f"SELECT COUNT(*) FROM {dst} WHERE rank_value < {half};\n",
        "string-selective":f"SELECT MIN(rank_value) FROM {dst} WHERE label='t{label:015d}';\n",
        "string-broad":f"SELECT MIN(rank_value) FROM {dst} WHERE label LIKE '%0';\n",
        "cluster-selective-count":join("clustered",f"t.rank_value BETWEEN {lo} AND {hi}"),
        "shuffle-selective-count":join("shuffled",f"t.rank_value BETWEEN {lo} AND {hi}"),
        "cluster-broad-count":join("clustered",f"t.rank_value < {half}"),
        "shuffle-broad-count":join("shuffled",f"t.rank_value < {half}"),
        "shuffle-broad-min":join("shuffled",f"t.rank_value < {half}","MIN(s.val), MIN(t.rank_value)"),
        "payload-source-broad":f"SELECT COUNT(*) FROM {src} s WHERE\n    {payload('s')};\n",
        "payload-target-broad":f"SELECT COUNT(*) FROM {dst} t WHERE\n    {payload('t')};\n",
        "out-of-core-join":f"SELECT COUNT(*) FROM {src} s JOIN {dst} t ON s.clustered=t.id WHERE\n    {payload('s')} AND\n    {payload('t')};\n",
        "wide-prefix-join":f"SELECT COUNT(*) FROM {src} s JOIN {dst} t ON s.clustered=t.id WHERE t.rank_value < {n//8} AND\n    {payload('s')} AND\n    {payload('t')};\n",
    }


def settings(threads,temp,compression=None):
    safe=str(temp.resolve()).replace("'","''")
    lines=[f"SET threads={threads};","SET memory_limit='16GiB';",
           f"SET temp_directory='{safe}';","SET max_temp_directory_size='32GiB';",
           "SET preserve_insertion_order=true;","SET autoload_known_extensions=false;","SET autoinstall_known_extensions=false;",
           "SET enable_external_access=false;"]
    if compression:
        lines.append(f"SET force_compression='{compression}';")
    return "\n".join(lines)+"\n"


def spill_size(directory):
    total=0
    for p in directory.rglob("*"):
        try:
            if p.is_file():
                total+=p.stat().st_size
        except FileNotFoundError:
            pass
    return total


def execution(prefix,command,temp):
    """Identical 100ms Darwin counters plus sampled local spill-file lengths."""
    prepare_library()
    rows=[]
    started=time.monotonic()
    with prefix.with_suffix(".ednl").open("x") as output, prefix.with_suffix(".stderr").open("x") as errors:
        with subprocess.Popen([str(x) for x in command],stdout=output,stderr=errors) as proc:
            while proc.poll() is None:
                usage=sample(proc.pid)
                if usage and min(usage[:2])>0:
                    rows.append((time.monotonic()-started,*usage,spill_size(temp)))
                time.sleep(INTERVAL if rows else 0.005)
            code=proc.wait()
    assert rows and code==0,(prefix,code)
    with gzip.open(prefix.with_suffix(".memory.csv.gz"),"wt") as f:
        writer=csv.writer(f,lineterminator="\n")
        writer.writerow(("elapsed_seconds","resident_bytes","physical_footprint_bytes","pageins","disk_read_bytes","temp_file_bytes"))
        writer.writerows((f"{t:.6f}",*values) for t,*values in rows)
    summary={"elapsed_seconds":time.monotonic()-started,"sample_interval_seconds":INTERVAL,
             "samples":len(rows),"peak_resident_bytes":max(r[1] for r in rows),
             "peak_physical_footprint_bytes":max(r[2] for r in rows),"last_sample_pageins":rows[-1][3],
             "last_sample_disk_read_bytes":rows[-1][4],"peak_temp_file_bytes":max(r[5] for r in rows),
             "exit_code":code}
    prefix.with_suffix(".memory.json").write_text(json.dumps(summary,indent=2)+"\n")
    return summary


def cli(args,script,readonly):
    command=[args.cli,"-no-agent","-no-init","-batch","-bail","-csv","-noheader"]
    if readonly: command.append("-readonly")
    return command+[args.database,"-f",script]


def capture(args,name,sql,meta,readonly=True,validate=True):
    output=args.output
    output.mkdir(parents=True,exist_ok=True)
    args.scratch.mkdir(parents=True,exist_ok=True)
    prefix=output/name
    temp=args.scratch/(name+".tmp")
    temp.mkdir()
    script=args.scratch/(name+".sql")
    script.write_text(settings(args.threads,temp,args.compression if meta["mode"]=="load" else None)+sql)
    print(name,flush=True)
    mem=execution(prefix,cli(args,script,readonly),temp)
    meta.update({"threads":args.threads,"memory_limit":"16GiB","max_temp_directory_size":"32GiB","n":args.n,
                 "compression":args.compression})
    if validate: verify(prefix,meta)
    prefix.with_suffix(".run.json").write_text(json.dumps(meta,indent=2)+"\n")
    print(prefix.with_suffix(".ednl").read_text()[:500].rstrip(),flush=True)
    print(f"disk reads {mem['last_sample_disk_read_bytes']} B, spill peak {mem['peak_temp_file_bytes']} B",flush=True)


def verify(prefix,meta):
    lines=prefix.with_suffix(".ednl").read_text().splitlines()
    timer=re.compile(r"^Run Time \(s\): real (\d+(?:\.\d+)?) user \d+(?:\.\d+)? sys \d+(?:\.\d+)?$")
    clocks=[float(timer.match(x)[1]) for x in lines if timer.match(x)]
    mode=meta["mode"]
    if mode=="query":
        expected=expected_answer(meta["n"],meta["shape"])
        result=expected[0] if isinstance(expected,list) else [expected]
        assert len(clocks)==1,(prefix,lines)
        data=[x for x in lines if not timer.match(x)]
        assert len(data)==1 and list(map(int,next(csv.reader([data[0]]))))==result,(prefix,lines,expected)
    elif mode=="load":
        assert len(clocks)==2 and lines[-1]=="complete",(prefix,lines)
    elif mode=="layout":
        n=meta["n"]
        side=meta["side"]
        expected=[n, n-n//17,1,n,0,n-1] if side=="source" else [n,n+1,2*n,0,n-1]
        assert list(map(int,next(csv.reader([lines[0]]))))==expected,(prefix,lines[0])
        # Row sample checks are emitted by SQL using exact formula comparisons.
        assert lines[1]=="4,0", (prefix,lines[1])
        segments=list(csv.reader(lines[2:]))
        for i in range(FIELDS):
            attr=f"p{i}"
            values=[row for row in segments if row[0]==attr and row[1]=="BIGINT"]
            assert sum(int(row[3]) for row in values)==n,(prefix,attr)
            if meta["compression"]=="uncompressed":
                assert all(row[2]=="Uncompressed" for row in values),(prefix,attr,values)
    return sum(clocks) if clocks else None


def layout_sql(side,n):
    name=f"{side}_data"
    vals="COUNT(val), " if side=="source" else ""
    ids=[1,17,n//2,n] if side=="source" else [n+1,n+17,n+n//2,2*n]
    base="id - 1" if side=="source" else f"id - {n+1}"
    fields=[f"rank_value <> ({base})",f"label <> '{side[0]}' || lpad(({base})::VARCHAR,15,'0')"]
    fields += [f"p{i} <> (({base}) + {17*i}) % 1024" for i in range(FIELDS)]
    if side=="source":
        fields += [f"val IS DISTINCT FROM CASE WHEN id % 17 = 0 THEN NULL ELSE -id::BIGINT END",
                   f"clustered <> {n+1} + (({base}) // 4)*4 + (({base}) % 2)",
                   f"shuffled <> {n+1} + (((({base})::BIGINT * {MULTIPLIER}) % {n}) // 4)*4 + ((({base})::BIGINT * {MULTIPLIER}) % {n}) % 2"]
    return (f"SELECT COUNT(*), {vals}MIN(id), MAX(id), MIN(rank_value), MAX(rank_value) FROM {name};\n"
            f"SELECT COUNT(*), COUNT_IF("
            +" OR ".join(fields)+f") FROM {name} WHERE id IN ({','.join(map(str,ids))});\n"
            f"SELECT column_name, segment_type, compression, SUM(count), COUNT(*) FROM pragma_storage_info('{name}') "
            "GROUP BY ALL ORDER BY column_name, segment_type, compression;\n")


def collect(args):
    if args.action=="load":
        assert not args.database.exists(),"expected fresh database"
        for side in ("source","target"):
            sql=create_sql(side,args.n)
            (args.output/"sql").mkdir(parents=True,exist_ok=True)
            (args.output/"sql"/f"{side}-create.sql").write_text(sql)
            capture(args,f"load-{side}",".timer on\n"+sql+"CHECKPOINT;\n.timer off\nSELECT 'complete';\n",
                    {"mode":"load","side":side},readonly=False)
        stat=args.database.stat()
        (args.output/"database.json").write_text(json.dumps({"file_bytes":stat.st_size,"allocated_bytes":stat.st_blocks*512,
                  "compression":args.compression,"rows_per_side":args.n,"mtime_ns":stat.st_mtime_ns},indent=2)+"\n")
        for side in ("source","target"):
            sql=layout_sql(side,args.n)
            (args.output/"sql"/f"{side}-verify.sql").write_text(sql)
            capture(args,f"layout-{side}",sql,{"mode":"layout","side":side})
    elif args.action=="query":
        sqls=queries(args.n)
        for shape in args.shapes or sqls:
            sql=sqls[shape]
            (args.output/"sql").mkdir(parents=True,exist_ok=True)
            (args.output/"sql"/f"{shape}.sql").write_text(sql)
            for i in range(args.rounds):
                capture(args,f"{shape}-{i}",".timer on\n"+sql+".timer off\n",{"mode":"query","shape":shape})


def summarize(directory,quiet=False):
    result=[]
    for p in sorted(directory.rglob("*.run.json")):
        prefix=p.with_name(p.name.removesuffix(".run.json"))
        meta=json.loads(p.read_text())
        seconds=verify(prefix,meta)
        mem=validate_memory(prefix)
        with gzip.open(prefix.with_suffix(".memory.csv.gz"),"rt") as f:
            spill=max(int(row["temp_file_bytes"]) for row in csv.DictReader(f))
        assert spill==mem["peak_temp_file_bytes"]
        result.append({**meta,"label":str(prefix.relative_to(directory)),"native_seconds":seconds,
                       "sampled_physical_bytes":mem["peak_physical_footprint_bytes"],
                       "sampled_resident_bytes":mem["peak_resident_bytes"],
                       "sampled_disk_read_bytes":mem["last_sample_disk_read_bytes"],
                       "sampled_pageins":mem["last_sample_pageins"],
                       "sampled_temp_file_bytes":spill})
    if not quiet: print(json.dumps(result,indent=2))
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("load","query","summarize"))
    parser.add_argument("output",type=Path)
    for opt in ("cli","database","scratch"):
        parser.add_argument("--"+opt,type=Path)
    parser.add_argument("--n",type=int,default=N)
    parser.add_argument("--threads",type=int,default=1)
    parser.add_argument("--compression",choices=("auto","uncompressed"),default="auto")
    parser.add_argument("--shapes",nargs="+")
    parser.add_argument("--rounds",type=int,default=1)
    args=parser.parse_args()
    if args.action=="summarize": summarize(args.output)
    else: collect(args)
