#!/usr/bin/env python3
"""Write deterministic comparable facts and independent relational answers."""
import argparse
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
    readings = [
        (1001 + i, (73 * i) % PEOPLE + 1, (37 * i) % 103, f"tag-{(i * 53) % 19}",
         None if i % 13 == 0 else (11 * i) % 61)
        for i in range(size)
    ]
    streams = [
        [(eid, v) for eid, v in groups.items()],
        [(eid, g) for eid, (_, _, g) in people.items()],
        [(eid, key) for eid, (key, _, _) in people.items()],
        [(eid, region) for eid, (_, region, _) in people.items()],
        [(r, p) for r, p, _, _, _ in readings],
        [(r, rank) for r, _, rank, _, _ in readings],
        [(r, tag) for r, _, _, tag, _ in readings],
        [(r, units) for r, _, _, _, units in readings if units is not None],
    ]
    out.mkdir(parents=True)
    with (out / "facts.bin").open("wb") as f:
        for attr, ((_, kind, _), rows) in enumerate(zip(SCHEMA, streams, strict=True)):
            for eid, value in rows:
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
        "{:facts " + str(sum(map(len, streams))) + " :attrs ["
        + " ".join(attr for attr, _, _ in SCHEMA) + "] :schema {" + " ".join(bindings) + "}}\n"
    )
    ordered = sorted(
        [(r, rank, people[p][1]) for r, p, rank, _, _ in readings if 15 <= rank <= 80],
        key=lambda row: (-row[1], row[0]),
    )
    expected = {
        "projection": [(r, rank) for r, _, rank, _, _ in readings if 17 <= rank <= 81],
        "duplicates": sorted({(tag,) for _, _, rank, tag, _ in readings if 17 <= rank <= 81}),
        "filtered-join": [
            (r, people[p][1], units)
            for r, p, rank, _, units in readings
            if rank >= 38 and people[p][1] == "west" and units is not None
        ],
        "join-window": ordered[41:169],
        "heldout-chain": [
            (groups[people[p][2]], r, units)
            for r, p, _, _, units in readings
            if units is not None and 9 < units < 40
        ],
        "indexed-point": (people[19][1], people[19][0]),
        "negation-control": [
            (r, rank) for r, _, rank, _, units in readings if rank >= 9 and units is None
        ],
    }
    for name, value in expected.items():
        (out / f"{name}.edn").write_text(edn(value) + "\n")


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
