#!/usr/bin/env python3
"""Generate policy input and independent physical stores. No runtime policy evaluator."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
import fixture as m47

BASE = dict(m47.ATTRIBUTES)
BASE['item/tag'] = 'many'
REFS = m47.REFERENCES
SCHEMA = {a: '{:db/valueType :db.type/' + ('ref' if t == 'r' else 'long') +
          (' :db/cardinality :db.cardinality/many' if t == 'many' else '') + '}'
          for a, t in BASE.items()}
SCHEMA.update({'user/id': '{:db/valueType :db.type/string :db/unique :db.unique/identity}',
               'user/groups': '{:db/valueType :db.type/long :db/cardinality :db.cardinality/many}',
               'user/mode': '{:db/valueType :db.type/string :db/cardinality :db.cardinality/many}',
               'user/clearance': '{:db/valueType :db.type/long}'})
STANDARD = set(BASE)
GRANULAR = STANDARD - {'item/private', 'person/private'}
GROUPS = {'narrow': {1}, 'wide': set(range(1, 129)), 'granular': {1}, 'next': {2}, 'empty': set()}


def policy_schema():
    policy = {}
    for mode, attrs in [('standard', STANDARD), ('granular', GRANULAR)]:
        for attr in sorted(attrs):
            guards = ['[?principal :user/mode "' + mode + '"]',
                      '[?principal :user/groups ?group]', '[?e :access/group ?group]']
            head_value = '_'
            if mode == 'granular' and attr == 'item/tag':
                head_value = '?v'
                guards += ['[?e :item/tag ?v]', '[?principal :user/clearance ?clearance]', '[(<= ?v ?clearance)]']
            name = mode + '-' + attr.replace('/', '-')
            policy[name] = ('{:read [?e :' + attr + ' ' + head_value + '] :in [$ ?principal] :where ['
                            + ' '.join(guards) + ']}')
    # Overlap on tag 2. The independent oracle includes this value once, even
    # though two policy rules may prove its visibility.
    policy['granular-overlap'] = ('{:read [?e :item/tag 2] :in [$ ?principal] :where '
                                  '[[?principal :user/mode "tag-extra"] [?principal :user/groups ?group] '
                                  '[?e :access/group ?group]]}')
    return '{' + ' '.join(':' + a + ' ' + s for a, s in SCHEMA.items()) + ' :db/policies {' + \
        ' '.join(':' + a + ' ' + rule for a, rule in policy.items()) + '}}\n'


def independent(rows, role):
    if role == 'full':
        return rows
    groups = GROUPS[role]
    allowed = GRANULAR if role == 'granular' else STANDARD
    owners = {e for e, r in rows.items() if r.get('access/group') in groups}
    result = {}
    for e in owners:
        result[e] = {a: (tuple(v for v in value if v <= 2) if role == 'granular' and a == 'item/tag' else value)
                     for a, value in rows[e].items() if a in allowed and (a not in REFS or value in owners)}
    return result


def write_store(path, rows):
    path.mkdir()
    digest = hashlib.sha256()
    facts = 0
    with (path / 'rows.ednl').open('x') as out:
        for e, r in sorted(rows.items()):
            line = m47.edn({'db/id': e, **r}) + '\n'
            out.write(line)
            digest.update(line.encode())
            facts += sum(len(v) if isinstance(v, tuple) else 1 for v in r.values())
    return {'facts': facts, 'entities': len(rows), 'rows-sha256': digest.hexdigest()}


def probe(rows, workload, allowed):
    values = m47.sql_answers(rows, workload)
    tags = rows.get(allowed, {}).get('item/tag', ())
    values['tag-values'] = {(v,) for v in tags}
    values['tag-count'] = sum(1 for r in rows.values() if 3 in r.get('item/tag', ()))
    return values


def generate(out, people):
    out.mkdir(parents=True)
    rows, edits, move, allowed, other, cross = m47.fixture(people)
    for r in rows.values():
        if 'item/key' in r:
            r['item/tag'] = (1,2,3)
    start = max(rows) + 1
    user = {'narrow': start, 'narrow2': start + 1, 'wide': start + 2,
            'wide2': start + 3, 'granular': start + 4, 'granular2': start + 5}
    for role, e in user.items():
        scope = role.removesuffix('2')
        rows[e] = {'user/id': role, 'user/groups': tuple(sorted(GROUPS[scope])),
                   'user/mode': ('granular', 'tag-extra') if scope == 'granular' else ('standard',),
                   'user/clearance': 2}
    hidden = m47.apply_edits(rows, [edits[1]])
    edited = m47.apply_edits(hidden, [edits[0]])
    moved = m47.apply_edits(edited, move)
    workload = m47.queries(allowed, other, cross)
    extra = [('tag-values', '[:find ?v :in $ ?e :where [?e :item/tag ?v]]', [allowed], 'rows'),
             ('tag-count', '[:find (count ?e) . :where [?e :item/tag 3]]', [], 'count')]
    stores, answers = {}, {}
    # The same initial-full facts are loaded separately with plain and policy
    # schema. All oracle copies use the plain schema and explicit facts only.
    for phase, source in [('initial', rows), ('edited', edited), ('moved', moved)]:
        answers[phase] = {}
        roles = ['narrow', 'wide', 'granular']
        if phase == 'initial':
            roles += ['full', 'empty']
        if phase == 'moved':
            roles += ['next']
        for role in roles:
            reference = independent(source, role)
            if phase == 'initial' and role != 'full':
                assert independent(hidden, role) == reference
            stores[phase + '-' + role] = write_store(out / (phase + '-' + role), reference)
            answers[phase][role] = probe(reference, workload, allowed)
    (out / 'schema.edn').write_text('{' + ' '.join(':' + a + ' ' + s for a, s in SCHEMA.items()) + '}\n')
    (out / 'policy-schema.edn').write_text(policy_schema())
    (out / 'queries.edn').write_text('[\n' + '\n'.join('{:id :' + label + ' :form ' + form +
        ' :args ' + m47.edn(args) + ' :shape :' + kind + '}' for label, form, args, kind, *_ in workload + extra) + '\n]\n')
    (out / 'answers.edn').write_text(m47.edn(answers) + '\n')
    (out / 'roles.edn').write_text('{:full {:all? true} ' + ' '.join(':' + role + ' {:attributes #{' +
        ' '.join(':' + a for a in sorted(STANDARD)) + '} :scope {:attribute :access/group :values ' +
        m47.edn(groups) + '}}' for role, groups in GROUPS.items() if role in {'narrow','wide','next'}) + '}\n')
    (out / 'updates.edn').write_text('{:hidden ' + m47.transaction_text([edits[1]]) +
        ' :edited ' + m47.transaction_text([edits[0]]) + ' :moved ' + m47.transaction_text(move) +
        ' :user ' + m47.edn(user) + '}\n')
    manifest = {'people-per-tenant': people, 'stores': stores, 'user': user}
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    (out / 'manifest.edn').write_text(m47.edn(manifest) + '\n')

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('destination', type=Path)
    p.add_argument('--people-per-tenant', type=int, default=256)
    args = p.parse_args()
    assert args.people_per_tenant >= 128 and args.people_per_tenant % 64 == 0
    generate(args.destination, args.people_per_tenant)
