"""Normalize selected TPC-H and SNB inputs once for both engines and SQLite."""
import argparse
import hashlib
import json
import sqlite3
import struct
from decimal import Decimal
from pathlib import Path


def records(path, header=False):
    with path.open(encoding="utf-8") as stream:
        if header:
            next(stream)
        for line in stream:
            yield line.rstrip("\n").split("|")


def day(value):
    return int(value.replace("-", ""))


def cents(value):
    return int(Decimal(value) * 100)


def fact_writer(out):
    attributes = {}
    count = 0
    raw = (out / "facts.bin").open("xb")

    def fact(eid, name, code, value):
        nonlocal count
        slot, kind = attributes.setdefault(name, (len(attributes), code))
        assert kind == code
        raw.write(struct.pack(">qB", eid, slot))
        if code == "s":
            data = value.encode()
            raw.write(struct.pack(">I", len(data)) + data)
        else:
            raw.write(struct.pack(">q", value))
        count += 1

    def finish(patch, person, answers, inputs=None):
        raw.close()
        types = {"s": "string", "l": "long", "r": "ref", "r+": "ref"}
        schema = []
        with (out / "schema.tsv").open("w") as tsv:
            for attr, (_, code) in attributes.items():
                print(f":{attr}\t{code}", file=tsv)
                many = " :db/cardinality :db.cardinality/many" if code.endswith("+") else ""
                schema.append(f":{attr} {{:db/valueType :db.type/{types[code]}{many}}}")
        meta = (f"{{:facts {count} :patch {patch} :person {person}\n"
                + (":inputs {" + " ".join(f":{k} {json.dumps(v)}" for k, v in inputs.items())
                   + "}\n" if inputs else "")
                + ":attrs [" + " ".join(":" + k for k in attributes) + "]\n"
                + ":schema {" + "\n".join(schema) + "}\n"
                + ":answers {" + "\n".join(f":{k} {json.dumps(v, ensure_ascii=False)}"
                                             for k, v in answers.items()) + "}}\n")
        (out / "manifest.edn").write_text(meta, encoding="utf-8")
        for path in sorted(out.iterdir()):
            print(hashlib.sha256(path.read_bytes()).hexdigest(), path.name)
        print(count + 1, "facts including the edit")

    return fact, finish


def prepare(tbl, snb, out):
    out.mkdir(parents=True)
    sql = sqlite3.connect(":memory:")
    sql.executescript("""
        CREATE TABLE orders(id INTEGER PRIMARY KEY, day INT, priority TEXT, customer INT, price INT);
        CREATE TABLE lines(id INTEGER PRIMARY KEY, ord INT, quantity INT, price INT,
                           discount INT, ship INT, committed INT, receipt INT);
        CREATE INDEX lines_by_order ON lines(ord);
        CREATE TABLE people(eid INTEGER PRIMARY KEY, id INT UNIQUE, first TEXT, last TEXT,
                            gender TEXT, birthday INT, created INT, ip TEXT, browser TEXT, city INT);
        CREATE TABLE knows(a INT, b INT, since INT, PRIMARY KEY (a,b)) WITHOUT ROWID;
    """)
    fact, finish = fact_writer(out)
    for row in records(tbl / "customer.tbl"):
        fact(int(row[0]), "customer/id", "l", int(row[0]))
    order_base = max(int(r[0]) for r in records(tbl / "customer.tbl"))
    for r in records(tbl / "orders.tbl"):
        e = order_base + int(r[0])
        values = (day(r[4]), r[5], int(r[1]), cents(r[3]))
        sql.execute("INSERT INTO orders VALUES (?,?,?,?,?)", (e, *values))
        for field, code, v in zip(("day", "priority", "customer", "price"), "lsrl", values):
            fact(e, "order/" + field, code, v)
    line_base, = sql.execute("SELECT max(id) FROM orders").fetchone()
    for e, r in enumerate(records(tbl / "lineitem.tbl"), line_base + 1):
        values = (order_base + int(r[0]), int(r[4]), cents(r[5]), cents(r[6]),
                  day(r[10]), day(r[11]), day(r[12]))
        sql.execute("INSERT INTO lines VALUES (?,?,?,?,?,?,?,?)", (e, *values))
        fields = ("order", "quantity", "price", "discount", "ship", "commit", "receipt")
        for name, code, val in zip(fields, "rllllll", values):
            # Install this one real cell by transaction to exercise paged minima.
            if e == line_base + 1 and name == "price":
                patch = f"[:db/add {e} :line/price {val}]"
            else:
                fact(e, "line/" + name, code, val)

    person_base, = sql.execute("SELECT max(id) FROM lines").fetchone()
    people = {}
    for e, r in enumerate(sorted(records(snb / "person_0_0.csv", True), key=lambda x: int(x[0])),
                          person_base + 1):
        values = (int(r[0]), r[1], r[2], r[3], int(r[4]), int(r[5]), r[6], r[7], int(r[8]))
        sql.execute("INSERT INTO people VALUES (?,?,?,?,?,?,?,?,?,?)", (e, *values))
        people[values[0]] = e
        fields = ("id", "first", "last", "gender", "birthday", "created", "ip", "browser", "city")
        for name, code, val in zip(fields, "lsssllssl", values):
            fact(e, "person/" + name, code, val)
    # Interactive v1 stores each undirected friendship once.
    e = max(people.values())
    for a, b, date in records(snb / "person_knows_person_0_0.csv", True):
        for src, dst in ((people[int(a)], people[int(b)]), (people[int(b)], people[int(a)])):
            sql.execute("INSERT INTO knows VALUES (?,?,?)", (src, dst, int(date)))
            fact(src, "person/knows", "r+", dst)
            e += 1
            fact(e, "friend/from", "r", src)
            fact(e, "friend/to", "r", dst)
            fact(e, "friend/since", "l", int(date))

    def lookup(statement, args=()):
        return [list(r) for r in sql.execute(statement, args)]

    # Choose a deterministic nonempty person close to median positive degree.
    ids = lookup("""SELECT p.id FROM knows k JOIN people p ON p.eid=k.a
                    GROUP BY k.a ORDER BY count(*), p.id""")
    person = ids[len(ids) // 2][0]
    answers = {
        "q4": lookup("""SELECT priority, count(*) FROM orders o
           WHERE day >= 19930701 AND day < 19931001
           AND EXISTS (SELECT 1 FROM lines l WHERE l.ord=o.id AND l.committed < l.receipt)
           GROUP BY priority ORDER BY priority"""),
        "q6": lookup("""SELECT sum(price*discount) FROM lines WHERE ship>=19940101
           AND ship<19950101 AND discount BETWEEN 5 AND 7 AND quantity<24"""),
        "minimum": lookup("SELECT min(price) FROM lines WHERE quantity >= 30"),
        "orders": lookup("""SELECT customer,count(*) FROM orders GROUP BY customer
                             ORDER BY count(*) DESC,customer LIMIT 10"""),
        "is1": lookup("""SELECT first,last,birthday,ip,browser,city,gender,created
                           FROM people WHERE id=?""", (person,)),
        "is3": lookup("""SELECT f.id,f.first,f.last,k.since FROM people p
                          JOIN knows k ON p.eid=k.a JOIN people f ON k.b=f.eid
                          WHERE p.id=? ORDER BY k.since DESC,f.id""", (person,)),
        "degree": lookup("SELECT a,count(*) FROM knows GROUP BY a ORDER BY count(*) DESC,a LIMIT 10"),
        "triangles": lookup("""SELECT x.a,count(*) FROM knows x
            JOIN knows y ON x.b=y.a JOIN knows z ON y.b=z.a AND z.b=x.a
            WHERE x.a<x.b AND x.b<y.b GROUP BY x.a ORDER BY count(*) DESC,x.a LIMIT 10"""),
    }
    assert all(answers.values())
    finish(patch, person, answers)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("tbl", "snb", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    prepare(args.tbl, args.snb, args.out)
