"""Build the composition workload from raw tables and check it independently in SQLite."""
import argparse
import json
from pathlib import Path
import sqlite3

from prepare import cents, day, fact_writer, records


def prepare(tbl, snb, out):
    out.mkdir(parents=True)
    fact, finish = fact_writer(out)
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE customers(id INTEGER PRIMARY KEY, segment TEXT);
        CREATE TABLE orders(id INTEGER PRIMARY KEY, customer INT, placed INT, priority INT);
        CREATE TABLE lines(ord INT, qty INT, price INT, discount INT, tax INT,
                           flag TEXT, status TEXT, shipped INT);
        CREATE TABLE people(id INTEGER PRIMARY KEY, birthday INT, city INT);
        CREATE TABLE knows(src INT, dst INT, PRIMARY KEY(src,dst)) WITHOUT ROWID;
    """)
    for r in records(tbl / "customer.tbl"):
        db.execute("INSERT INTO customers VALUES (?,?)", (int(r[0]), r[6]))
        fact(int(r[0]), "customer/segment", "s", r[6])

    # Store SQL keys as values and use separate, collision-free entity ID ranges.
    order_base, = db.execute("SELECT max(id) FROM customers").fetchone()
    for r in records(tbl / "orders.tbl"):
        row = int(r[0]), int(r[1]), day(r[4]), int(r[7])
        db.execute("INSERT INTO orders VALUES (?,?,?,?)", row)
        for attr, code, v in zip(("key", "customer", "day", "ship-priority"), "lrll", row):
            fact(order_base + row[0], "order/" + attr, code, v)

    last_key, = db.execute("SELECT max(id) FROM orders").fetchone()
    first_line = order_base + last_key + 1
    fields = ("order", "quantity", "price", "discount", "tax", "return", "status", "ship")
    for eid, r in enumerate(records(tbl / "lineitem.tbl"), first_line):
        row = (int(r[0]), int(r[4]), cents(r[5]), cents(r[6]), cents(r[7]), r[8], r[9], day(r[10]))
        db.execute("INSERT INTO lines VALUES (?,?,?,?,?,?,?,?)", row)
        for attr, code, v in zip(fields, "rllllssl", row):
            if eid == first_line and attr == "price":
                patch = f"[:db/add {eid} :line/price {v}]"
            else:
                fact(eid, "line/" + attr, code, v + order_base if attr == "order" else v)

    people = {}
    for r in sorted(records(snb / "person_0_0.csv", True), key=lambda r: int(r[0])):
        eid += 1
        row = int(r[0]), int(r[4]), int(r[8])
        db.execute("INSERT INTO people VALUES (?,?,?)", row)
        people[row[0]] = eid
        for attr, v in zip(("id", "birthday", "city"), row):
            fact(eid, "person/" + attr, "l", v)

    for a, b, _ in records(snb / "person_knows_person_0_0.csv", True):
        for u, v in ((int(a), int(b)), (int(b), int(a))):
            db.execute("INSERT INTO knows VALUES (?,?)", (u, v))
            fact(people[u], "person/knows", "r+", people[v])

    def lookup(sql, *args):
        return [list(row) for row in db.execute(sql, args)]

    ids = lookup("SELECT src,count(*) FROM knows GROUP BY src ORDER BY count(*),src")
    median, hub = ids[len(ids) // 2], ids[-1]
    print("Median and largest positive degrees", median, hub)
    # The window sees every group before LIMIT. Strip its count from the
    # answer so only the reporting script sees the input cardinality.
    two = """SELECT sum(count(*)) OVER (),y.dst,count(*) FROM knows x JOIN knows y ON y.src=x.dst
             WHERE x.src=? AND y.dst<>x.src
             GROUP BY y.dst ORDER BY count(*) DESC,y.dst LIMIT 10"""
    answers = {
        "q1": lookup("""SELECT sum(count(*)) OVER (),flag,status,sum(qty),sum(price),sum(price*(100-discount)),
                        sum(price*(100-discount)*(100+tax)),avg(qty),avg(price),
                        avg(discount),count(*)
                        FROM lines WHERE shipped<=19980902
                        GROUP BY flag,status ORDER BY flag,status"""),
        "q3": lookup("""SELECT sum(count(*)) OVER (),o.id,sum(l.price*(100-l.discount)) AS revenue,o.placed,o.priority
                        FROM lines l JOIN orders o ON o.id=l.ord JOIN customers c ON c.id=o.customer
                        WHERE c.segment='BUILDING' AND o.placed<19950315 AND l.shipped>19950315
                        GROUP BY o.id,o.placed,o.priority ORDER BY revenue DESC,o.placed,o.id LIMIT 10"""),
        "two": lookup(two, median[0]),
        "hub": lookup(two, hub[0]),
        "three": lookup("""SELECT sum(count(*)) OVER (),p.city,count(*) FROM knows x
                           JOIN people a ON a.id=x.dst JOIN knows y ON y.src=a.id
                           JOIN people b ON b.id=y.dst JOIN knows z ON z.src=b.id
                           JOIN people p ON p.id=z.dst
                           WHERE x.src=? AND a.birthday>=473385600000 AND b.birthday>=473385600000
                             AND b.id<>x.src AND p.id<>a.id AND p.id<>x.src
                           GROUP BY p.city ORDER BY count(*) DESC,p.city LIMIT 10""", median[0]),
    }
    if not all(answers.values()):
        raise ValueError(f"Empty results: {[k for k, v in answers.items() if not v]}")
    input_rows = {name: rows[0][0] for name, rows in answers.items()}
    answers = {name: [row[1:] for row in rows] for name, rows in answers.items()}
    (out / "input-rows.json").write_text(json.dumps(input_rows, indent=2) + "\n")
    finish(patch, median[0], answers, {"two": [median[0]], "hub": [hub[0]], "three": [median[0]]})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("tbl", "snb", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    prepare(args.tbl, args.snb, args.out)
