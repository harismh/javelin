#!/usr/bin/env python3
"""Write deterministic comparable facts and independent relational answers."""
import argparse
from heapq import nsmallest
import json
from pathlib import Path
import struct

SCHEMA = [
    (":group/label", "s", ":db.type/string"),
    (":person/group", "r", ":db.type/ref"),
    (":person/key", "s", ":db.type/string"),
    (":person/region", "s", ":db.type/string"),
    (":reading/owner", "r", ":db.type/ref"),
    (":reading/rank", "l", ":db.type/long"),
    (":reading/tag", "s", ":db.type/string"),
    (":reading/units", "l", ":db.type/long"),
]
REGIONS = ["north", "east", "south", "west"]
PEOPLE = 128


def edn(value):
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, tuple) or isinstance(value, list):
        return "[" + " ".join(map(edn, value)) + "]"
    raise ValueError(value)


def write_dataset(out, size):
    groups = {500 + i: REGIONS[i] + "-group" for i in range(4)}
    people = {
        eid: (f"person-{eid}", REGIONS[(eid * 7) % 4], 500 + ((eid * 13) % 4))
        for eid in range(1, PEOPLE + 1)
    }
    def readings():
        for i in range(size):
            yield (1001 + i, (73 * i) % PEOPLE + 1, (37 * i) % 103,
                   f"tag-{(i * 53) % 19}", None if i % 13 == 0 else (11 * i) % 61)

    streams = [
        groups.items(),
        ((eid, g) for eid, (_, _, g) in people.items()),
        ((eid, key) for eid, (key, _, _) in people.items()),
        ((eid, region) for eid, (_, region, _) in people.items()),
        ((r, person) for r, person, _, _, _ in readings()),
        ((r, rank) for r, _, rank, _, _ in readings()),
        ((r, tag) for r, _, _, tag, _ in readings()),
        ((r, units) for r, _, _, _, units in readings() if units is not None),
    ]
    facts = 0
    out.mkdir(parents=True)
    (out / "readings.txt").write_text(f"{size}\n")
    with (out / "facts.bin").open("wb") as f:
        for attr, ((_, kind, _), rows) in enumerate(zip(SCHEMA, streams, strict=True)):
            for eid, value in rows:
                facts += 1
                f.write(struct.pack(">QB", eid, attr))
                if kind == "s":
                    text = value.encode("utf-8")
                    f.write(struct.pack(">I", len(text)))
                    f.write(text)
                else:
                    f.write(struct.pack(">q", value))
    (out / "schema.tsv").write_text(
        "".join(f"{name}\t{kind}\n" for name, kind, _ in SCHEMA))
    bindings = [
        f"{attr} {{:db/valueType {value_type}"
        f"{' :db/unique :db.unique/identity' if attr == ':person/key' else ''}}}"
        for attr, _, value_type in SCHEMA
    ]
    (out / "manifest.edn").write_text(
        "{:facts " + str(facts) + " :attrs ["
        + " ".join(attr for attr, _, _ in SCHEMA) + "] :schema {" + " ".join(bindings) + "}}\n"
    )
    window = nsmallest(
        169, ((r, rank, people[p][1]) for r, p, rank, _, _ in readings() if 15 <= rank <= 80),
        key=lambda row: (-row[1], row[0]),
    )
    expected = {
        "projection": ((r, rank) for r, _, rank, _, _ in readings() if 17 <= rank <= 81),
        "duplicates": sorted({(tag,) for _, _, rank, tag, _ in readings() if 17 <= rank <= 81}),
        "filtered-join": (
            (r, people[p][1], units)
            for r, p, rank, _, units in readings()
            if rank >= 38 and people[p][1] == "west" and units is not None
        ),
        "join-window": window[41:169],
        "heldout-chain": (
            (groups[people[p][2]], r, units)
            for r, p, _, _, units in readings()
            if units is not None and 9 < units < 40
        ),
        "negation-control": (
            (r, rank) for r, _, rank, _, units in readings() if rank >= 9 and units is None
        ),
    }
    for name, rows in expected.items():
        with (out / f"{name}.edn").open("w") as f:
            f.write("[")
            for i, row in enumerate(rows):
                if i:
                    f.write(" ")
                f.write(edn(row))
            f.write("]\n")
    (out / "indexed-point.edn").write_text(edn((people[19][1], people[19][0])) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--rows", type=int, default=32768)
    args = parser.parse_args()
    if args.rows <= 0:
        parser.error("--rows must be positive")
    write_dataset(args.directory, args.rows)


if __name__ == "__main__":
    main()
