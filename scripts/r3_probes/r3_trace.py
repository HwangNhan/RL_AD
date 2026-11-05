import sys, json, collections
sys.path.insert(0, 'src'); sys.path.insert(0, 'scripts')
from r3_dataset_metrics import *
data, report = neo4j_jsonl.convert('datasets/ad_medium.jsonl', inherit_ou_aces=True)
g = build_multigraph(data, action_model_version='a3-capabilities-v2')
scaled_catalog.add_extended_edges(g, report['extended_aces'])
acts = scaled_catalog.build(g, extended=True)
name = lambda n: g.nodes[n].get('name') or n
am = [a for a in acts.values() if a['type'] == 'ADD_MEMBER']
print('ADD_MEMBER sample', am[0])
print('ADD_MEMBER by actor', collections.Counter(name(a.get('actor')) for a in am).most_common(8))
print('ADD_MEMBER by target group', collections.Counter(name(a['target']) for a in am).most_common(8))
# which groups (by name) have rights on which OU, ranked by member count
nodes = {}
ou_aces = collections.Counter()
for l in open('datasets/ad_medium.jsonl', encoding='utf-8'):
    d = json.loads(l)
    if d['type'] == 'node': nodes[d['id']] = d
    elif 'OU' in d['end']['labels'] and d['label'] not in ('Contains', 'GpLink'):
        ou_aces[(nodes[d['start']['id']]['properties']['name'], d['label'], nodes[d['end']['id']]['properties']['name'])] += 1
members = collections.Counter(v for u, v, d in g.edges(data=True) if d.get('relation') == 'MemberOf')
byname = {g.nodes[n].get('name'): n for n in g.nodes}
rows = sorted(ou_aces, key=lambda k: -members[byname.get(k[0])])[:12]
for r in rows: print(members[byname.get(r[0])], r)
print('---')
rd = [a for a in am if name(a['target']) == 'T2 Distribution R&D_CA@TESTLAB.LOCALE']
print('holders for R&D_CA', collections.Counter((name(a['permission_holder']), a['capability'], a['permission_mode']) for a in rd).most_common(5))
grp = byname['T2 Distribution R&D_CA@TESTLAB.LOCALE']
print('R&D_CA memberof ->', [name(v) for _, v, d in g.out_edges(grp, data=True) if d.get('relation') == 'MemberOf'])
print('R&D_CA node props', {k: v for k, v in g.nodes[grp].items() if k not in ('name',)})
for l in open('datasets/ad_medium.jsonl', encoding='utf-8'):
    d = json.loads(l)
    if d['type'] == 'node' and d['properties'].get('name') == 'T2 Distribution R&D_CA@TESTLAB.LOCALE': print('raw', d['labels'], d['properties']); break
print('===')
from rladpath.evaluation.choke_point_targets import privileged_closure
users = [n for n, d in g.nodes(data=True) if d.get('type') == 'User' and d.get('enabled') is True]
tsm = byname['T1 Server Management@TESTLAB.LOCALE']
inside = [u for u in users if tsm in privileged_closure(g, u)]
print('enabled users in closure of T1 Server Management', len(inside), '/', len(users))
u = next(x for x in inside if not task_scope._privileged_groups(g, x))
prev, q = {u: None}, deque([u])
while q:
    x = q.popleft()
    if x == tsm: break
    for _, y, d in g.out_edges(x, data=True):
        if d.get('relation') == 'MemberOf' and y not in prev: prev[y] = x; q.append(y)
path, x = [], tsm
while x is not None: path.append(name(x)); x = prev[x]
print('chain', ' -> '.join(reversed(path)))
sizes = sorted(((sum(1 for v in users if grp in privileged_closure(g, v)), name(grp)) for grp in [byname[n] for n in ('DOMAIN USERS@TESTLAB.LOCALE',) if n in byname]), reverse=True)
print('domain users closure', sizes)
print('###')
targets = {n for n, d in g.nodes(data=True) if target_eligibility(n, d).get('target_security_class') in scoped_universe.IDENTITY_TARGET_CLASSES}
from r3_dataset_metrics import _distances
dist = _distances(g, acts, targets)
reg = next(x for x in users if not task_scope._privileged_groups(g, x))
print('user', name(reg), 'dist', dist.get(reg))
for _, y, d in g.out_edges(reg, data=True):
    if d.get('relation') == 'MemberOf' and dist.get(y) == 1: print(' memberof', name(y))
for a in acts.values():
    if a.get('actor', a.get('source')) == reg and dist.get(a['target']) == 1: print(' action', a['type'], a['capability'], name(a['target']), name(a.get('permission_holder', '')), a.get('member') and name(a['member'])); break
hop = [a for a in acts.values() if a['type'] == 'ADD_MEMBER' and a.get('actor') == reg][:3]
for a in hop: print(' addm', name(a['target']), 'holder', name(a['permission_holder']), 'dist target', dist.get(a['target']))
