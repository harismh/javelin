#!/usr/bin/env python3
"""Compare all four example group maps with SQL on the pre-import facts."""
import argparse
from collections import defaultdict
from itertools import groupby
from pathlib import Path
import sqlite3
import struct
import subprocess

ROOT = Path(__file__).resolve().parents[2]
# References in facts.bin already use Javelin entity IDs. Use eid for the
# target of each join. Preaggregate query 58 to avoid enumerating 17.8B rows.
QUERIES = {
    1: """SELECT u.eid, count(*) FROM users u JOIN badges b ON b.UserId = u.eid
          WHERE u.UpVotes >= 0 GROUP BY u.eid""",
    2: """SELECT c.UserId, count(*) FROM comments c JOIN badges b USING (UserId)
          WHERE c.Score = 0 AND b.Date <= 1410445986 GROUP BY c.UserId""",
    58: """WITH links AS (
              SELECT p.OwnerUserId AS k, count(*) n FROM posts p
              JOIN postLinks l ON p.eid = l.RelatedPostId
              WHERE p.CommentCount BETWEEN 0 AND 13 GROUP BY p.OwnerUserId),
            hist AS (
              SELECT UserId AS k, count(*) n FROM postHistory
              WHERE PostHistoryTypeId = 5 AND CreationDate <= 1407921610 GROUP BY UserId),
            v AS (SELECT UserId AS k, count(*) n FROM votes
                  WHERE CreationDate >= 1279497600 GROUP BY UserId),
            b AS (SELECT UserId AS k, count(*) n FROM badges
                  WHERE Date <= 1410258275 GROUP BY UserId)
           SELECT u.eid, links.n * hist.n * v.n * b.n FROM users u
           JOIN links ON u.eid = links.k JOIN hist USING (k) JOIN v USING (k) JOIN b USING (k)
           WHERE u.Views >= 0 AND u.DownVotes >= 0 AND u.CreationDate BETWEEN 1280941193 AND 1406042122""",
    146: """SELECT p.eid, count(*) FROM posts p JOIN users u ON p.OwnerUserId = u.eid
            JOIN votes v ON p.eid = v.PostId JOIN comments c ON c.PostId = p.eid
            JOIN postLinks pl ON pl.PostId = p.eid JOIN postHistory ph ON ph.PostId = p.eid
            WHERE c.CreationDate >= 1280173023 AND p.Score >= -2 AND p.CommentCount <= 18
              AND p.CreationDate BETWEEN 1279720208 AND 1410396790
              AND pl.CreationDate <= 1407263271 AND ph.CreationDate >= 1290829125
              AND u.DownVotes >= 0 AND u.UpVotes >= 0 GROUP BY p.eid""",
}


def load_facts(db, data):
    tables = defaultdict(list)
    fields = (data / "schema.tsv").read_text().splitlines()
    names = [line.split()[0].removeprefix(":").split("/") for line in fields]
    for index, (table, column) in enumerate(names):
        if not (table.isidentifier() and column.isidentifier()):
            raise ValueError(f"Invalid field {table}/{column}")
        tables[table].append((index, column))
    for table, fields in tables.items():
        schema = ", ".join(f'"{column}" INTEGER' for _, column in fields)
        db.execute(f'CREATE TABLE "{table}" (eid INTEGER PRIMARY KEY, {schema})')

    def rows():
        # prepare.py writes consecutive facts per entity, with absent fields omitted.
        stream = struct.iter_unpack(">QBq", (data / "facts.bin").read_bytes())
        for entity, facts in groupby(stream, key=lambda fact: fact[0]):
            values = {attr: value for _, attr, value in facts}
            table = names[next(iter(values))][0]
            yield table, [entity] + [values.get(i) for i, _ in tables[table]]

    for table, chunk in groupby(rows(), key=lambda item: item[0]):
        slots = ", ".join(["?"] * (len(tables[table]) + 1))
        db.executemany(f'INSERT INTO "{table}" VALUES ({slots})', (row for _, row in chunk))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "target/jank/stats-ceb")
    data = parser.parse_args().data.resolve()
    driver = Path(__file__).with_name("grouped_counts.jank")
    rows = subprocess.check_output([ROOT / "script/jank", "run", driver, "--", data, "--rows"],
                                   cwd=ROOT, text=True)
    actual = defaultdict(dict)
    for line in rows.splitlines():
        query, key, count = map(int, line.split())
        if query not in QUERIES or key in actual[query]:
            raise ValueError(f"Unexpected group {query}/{key}")
        actual[query][key] = count

    with sqlite3.connect(":memory:") as db:
        load_facts(db, data)
        for query, sql in QUERIES.items():
            expected = dict(db.execute(sql))
            if expected != actual[query]:
                raise ValueError(f"Group keys or counts differ for query {query}")
            print(f"Query {query} matched all {len(expected):,} groups")


if __name__ == "__main__":
    main()
