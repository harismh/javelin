#!/usr/bin/env python3
"""Generate deterministic multi-tenant facts, independently filtered stores and SQL answers."""

import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
import struct


ATTRIBUTES = {
    "access/group": "l",
    "tenant/key": "l",
    "person/key": "l",
    "person/weight": "l",
    "person/private": "l",
    "item/key": "l",
    "item/amount": "l",
    "item/private": "l",
    "item/owner": "r",
    "item/reviewer": "r",
}
REFERENCES = {attr for attr, kind in ATTRIBUTES.items() if kind == "r"}
PUBLIC = set(ATTRIBUTES) - {"person/private", "item/private"}
ROLES = {
    "full": (set(ATTRIBUTES), None),
    "attributes": (PUBLIC, None),
    "narrow": (set(ATTRIBUTES), {1}),
    "wide": (set(ATTRIBUTES), set(range(1, 129))),
    "next": (set(ATTRIBUTES), {2}),
}


def fixture(people):
    def person_id(tenant, local):
        return 1 + local * 4 + tenant

    def item_id(tenant, local):
        return 1 + people * 4 + local * 4 + tenant

    rows = {}
    for local in range(people):
        for tenant in range(4):
            rows[person_id(tenant, local)] = {
                "access/group": tenant * 64 + local % 64 + 1,
                "tenant/key": tenant + 1,
                "person/key": local,
                "person/weight": (local * 19 + tenant * 17) % 101,
                "person/private": 10_000_000 + tenant * 100_000 + local,
            }
    for local in range(people * 4):
        owner = local // 4
        for tenant in range(4):
            alternative = (owner + 64) % people
            if local % 4 == 1:
                alternative = (owner + 1) % people
            reviewer_tenant = (tenant + 1) % 4 if local % 4 == 2 else tenant
            rows[item_id(tenant, local)] = {
                "access/group": tenant * 64 + owner % 64 + 1,
                "tenant/key": tenant + 1,
                "item/key": local,
                "item/amount": (local * 73 + tenant * 31) % 2048 - 1024,
                "item/private": 20_000_000 + tenant * 100_000 + local,
                "item/owner": person_id(tenant, owner),
                "item/reviewer": person_id(reviewer_tenant, alternative),
            }
    edits = [
        (item_id(0, 0), "item/amount", 9001),
        (item_id(2, 0), "item/amount", -9002),
    ]
    move = [(person_id(0, 0), "access/group", 129)]
    return rows, edits, move, item_id(0, 0), item_id(2, 0), item_id(0, 2)


def filtered(rows, role):
    attrs, groups = ROLES[role]
    owners = {
        eid for eid, values in rows.items()
        if groups is None or values["access/group"] in groups
    }
    # Read visibility is based on the complete independent source rows. Suppress
    # incoming references when a target is absent even if its owner is allowed.
    return {
        eid: {
            key: value for key, value in row.items()
            if key in attrs and (key not in REFERENCES or value in owners)
        }
        for eid, row in rows.items() if eid in owners
    }


def edn(value):
    if value is None:
        return "nil"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        return json.dumps(value)
    if isinstance(value, (tuple, list)):
        return "[" + " ".join(edn(x) for x in value) + "]"
    if isinstance(value, set):
        return "#{" + " ".join(edn(x) for x in sorted(value)) + "}"
    if isinstance(value, dict):
        return "{" + " ".join(":" + k + " " + edn(v) for k, v in value.items()) + "}"
    raise TypeError(value)


def write_store(path, rows):
    path.mkdir()
    slots = {attr: i for i, attr in enumerate(ATTRIBUTES)}
    count = 0
    digest = hashlib.sha256()
    with (path / "facts.bin").open("xb") as raw, (path / "rows.ednl").open("x") as text:
        for eid, row in sorted(rows.items()):
            if not row:
                continue
            text.write(edn({"db/id": eid, **row}) + "\n")
            for attr, value in row.items():
                fact = struct.pack(">qBq", eid, slots[attr], value)
                raw.write(fact)
                digest.update(fact)
                count += 1
    (path / "schema.tsv").write_text("".join(f":{a}\t{t}\n" for a, t in ATTRIBUTES.items()))
    return {"facts": count, "entities": len(rows), "facts-sha256": digest.hexdigest()}


def queries(allowed_item, other_item, cross_item):
    # SQL is executed against the actual independently filtered fact relation,
    # with SQL NULL representing missing datoms for the point controls.
    return [
        ("point-key", "[:find ?e ?v :in $ ?k :where [?e :item/key ?k] [?e :item/amount ?v]]",
         [0], "rows", "SELECT e, v FROM item WHERE k = ?", [0]),
        ("point-allowed", "[:find ?v . :in $ ?e :where [?e :item/amount ?v]]",
         [allowed_item], "point", "SELECT v FROM item WHERE e = ?", [allowed_item]),
        ("point-other", "[:find ?v . :in $ ?e :where [?e :item/amount ?v]]",
         [other_item], "point", "SELECT v FROM item WHERE e = ?", [other_item]),
        ("owner-ref", "[:find ?p . :in $ ?e :where [?e :item/owner ?p]]",
         [allowed_item], "point", "SELECT owner FROM item WHERE e = ?", [allowed_item]),
        ("cross-ref", "[:find ?p . :in $ ?e :where [?e :item/reviewer ?p]]",
         [cross_item], "point", "SELECT reviewer FROM item WHERE e = ?", [cross_item]),
        ("count", "[:find (count ?e) . :where [?e :item/key _]]",
         [], "count", "SELECT count(*) FROM item", []),
        ("range-count", "[:find (count ?e) . :where [?e :item/amount ?v] [(>= ?v 800)]]",
         [], "count", "SELECT count(*) FROM item WHERE v >= 800", []),
        ("sum", "[:find (sum ?v) . :with ?e :where [?e :item/amount ?v]]",
         [], "point", "SELECT sum(v) FROM item", []),
        ("private-count", "[:find (count ?e) . :where [?e :item/private _]]",
         [], "count", "SELECT count(secret) FROM item", []),
        ("owner-join", "[:find (count ?e) . :where [?e :item/owner ?p] [?p :person/weight ?w] [(>= ?w 0)]]",
         [], "count", "SELECT count(*) FROM item JOIN person ON owner = person.e WHERE w >= 0", []),
        ("branch", "[:find (count ?e) . :where [?e :item/key _] (or-join [?e] (and [?e :item/owner ?p] [?p :person/weight ?w] [(>= ?w 90)]) (and [?e :item/reviewer ?p] [?p :person/weight ?w] [(>= ?w 90)]))]",
         [], "count", "SELECT count(*) FROM item WHERE EXISTS (SELECT 1 FROM person WHERE e = owner AND w >= 90) OR EXISTS (SELECT 1 FROM person WHERE e = reviewer AND w >= 90)", []),
        ("no-private", "[:find (count ?e) . :where [?e :item/key _] (not [?e :item/private _])]",
         [], "count", "SELECT count(*) FROM item WHERE secret IS NULL", []),
    ]


def sql_answers(rows, workload):
    with sqlite3.connect(":memory:") as sql:
        sql.executescript("""
            CREATE TABLE person(e INTEGER PRIMARY KEY, w INTEGER);
            CREATE TABLE item(e INTEGER PRIMARY KEY, k INTEGER, v INTEGER,
                              secret INTEGER, owner INTEGER, reviewer INTEGER);
        """)
        sql.executemany("INSERT INTO person VALUES (?,?)", (
            (eid, row.get("person/weight"))
            for eid, row in rows.items() if "person/key" in row))
        sql.executemany("INSERT INTO item VALUES (?,?,?,?,?,?)", (
            (eid, row.get("item/key"), row.get("item/amount"), row.get("item/private"),
             row.get("item/owner"), row.get("item/reviewer"))
            for eid, row in rows.items() if "item/key" in row))
        result = {}
        for label, _, _, shape, statement, params in workload:
            found = sql.execute(statement, params).fetchall()
            result[label] = set(found) if shape == "rows" else found[0][0] if found else None
    return result


def apply_edits(rows, edits):
    copied = {eid: dict(row) for eid, row in rows.items()}
    for eid, attr, value in edits:
        copied[eid][attr] = value
    return copied


def transaction_text(edits):
    return "[" + " ".join(f"[:db/add {eid} :{attr} {value}]" for eid, attr, value in edits) + "]"


def generate(output, people, cross_store):
    output.mkdir(parents=True, exist_ok=False)
    rows, edits, move, allowed_item, other_item, cross_item = fixture(people)
    workload = queries(allowed_item, other_item, cross_item)
    visible_edit, hidden_edit = [edits[0]], [edits[1]]
    hidden = apply_edits(rows, hidden_edit)
    variant = apply_edits(hidden, visible_edit)
    moved = apply_edits(variant, move)
    phases = {"initial": rows, "hidden": hidden, "edited": variant, "moved": moved}
    for role in ("narrow", "wide"):
        assert filtered(hidden, role) == filtered(rows, role)
    if cross_store:
        # A distinct store reuses every internal entity ID. Swap live scope
        # membership and change a checked point value to expose cross-store
        # materialization or prepared-cache contamination.
        alternate = {eid: dict(row) for eid, row in rows.items()}
        for row in alternate.values():
            if row["access/group"] in (1, 2):
                row["access/group"] = 3 - row["access/group"]
        alternate[allowed_item + 16]["item/amount"] = 17777
        phases["alternate"] = alternate
    answers = {}
    stores = {}
    for phase, source in phases.items():
        answers[phase] = {}
        for role in ROLES:
            visible = filtered(source, role)
            answers[phase][role] = sql_answers(visible, workload)
            if ((phase == "initial" and role in {"full", "attributes", "narrow", "wide"})
                    or (phase == "edited" and role in {"narrow", "wide"})
                    or (phase == "moved" and role in {"narrow", "wide", "next"})
                    or (phase == "alternate" and role in {"full", "narrow"})):
                name = f"{phase}-{role}"
                stores[name] = write_store(output / name, visible)
    attrs = {a: "{:db/valueType :db.type/" + ("ref" if t == "r" else "long") + "}"
             for a, t in ATTRIBUTES.items()}
    schema = "{" + " ".join(":" + a + " " + v for a, v in attrs.items()) + "}"
    (output / "schema.edn").write_text(schema + "\n")
    (output / "roles.edn").write_text(
        "{:full {:all? true} "
        + " ".join(":" + role + " {:attributes " + "#{" + " ".join(":" + a for a in sorted(allowed)) + "}"
                   + (" :scope {:attribute :access/group :values " + edn(groups) + "}" if groups else "") + "}"
                   for role, (allowed, groups) in ROLES.items() if role != "full") + "}\n")
    forms = [
        "{:id :" + label + " :form " + form + " :args " + edn(args) + " :shape :" + shape + "}"
        for label, form, args, shape, _, _ in workload
    ]
    (output / "queries.edn").write_text("[\n" + "\n".join(forms) + "\n]\n")
    (output / "answers.edn").write_text(edn(answers) + "\n")
    (output / "updates.edn").write_text("{:hidden " + transaction_text(hidden_edit)
                                         + " :edited " + transaction_text(visible_edit)
                                         + " :moved " + transaction_text(move) + "}\n")
    manifest = {"people-per-tenant": people, "tenants": 4, "stores": stores}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (output / "manifest.edn").write_text(edn(manifest) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--people-per-tenant", type=int, default=4096)
    parser.add_argument("--cross-store", action="store_true")
    args = parser.parse_args()
    if args.people_per_tenant < 128 or args.people_per_tenant % 64:
        parser.error("people per tenant must be a multiple of 64 and at least 128")
    generate(args.output, args.people_per_tenant, args.cross_store)
