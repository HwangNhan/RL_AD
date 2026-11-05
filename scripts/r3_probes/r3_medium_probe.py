import sys, json, collections
sys.path.insert(0, 'src'); sys.path.insert(0, 'scripts')
from rladpath.data import neo4j_jsonl as nj
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions import scaled_catalog as sc
from rladpath.experiment_v2 import task_scope, scoped_universe
from rladpath.evaluation.choke_point_targets import privileged_closure
data, rep = nj.convert('datasets/ad_medium.jsonl')
g = build_multigraph(data, action_model_version='a3-capabilities-v2')
sc.add_extended_edges(g, rep['extended_aces'])
acts = sc.build(g, extended=True)
name = lambda n: g.nodes[n].get('name') or n
# 1. why the marked entries are privileged: path of MemberOf to the privileged group
def chain(src, goal):
    prev, stack = {src: None}, [src]
    while stack:
        u = stack.pop()
        if u == goal: break
        for _, v, d in g.out_edges(u, data=True):
            if d.get('relation') == 'MemberOf' and v not in prev:
                prev[v] = u; stack.append(v)
    out, x = [], goal
    while x is not None: out.append(name(x)); x = prev.get(x)
    return out[::-1]
for h in rep['entry_hints']:
    pg = task_scope._privileged_groups(g, h['objectid'])
    print('ENTRY', h['name'], 'privileged_groups=', [name(p) for p in pg], 'outgoing_actions=', sum(1 for a in acts.values() if a['source']==h['objectid']))
    for p in pg[:2]: print('   chain:', ' -> '.join(chain(h['objectid'], p)))
# 2. privilege census
users = [n for n, d in g.nodes(data=True) if d.get('type') == 'User']
enabled = [u for u in users if g.nodes[u].get('enabled') is True]
priv = [u for u in enabled if task_scope._privileged_groups(g, u)]
cnt = collections.Counter(name(p).split('@')[0] for u in priv for p in task_scope._privileged_groups(g, u))
sources = task_scope._action_sources(acts)
elig = [u for u in enabled if scoped_universe.membership_aware_entry(g, acts, u, sources=sources)['eligible']]
print(json.dumps({'users': len(users), 'enabled': len(enabled), 'privileged': len(priv), 'by_group': dict(cnt.most_common()), 'eligible_entries': len(elig)}, ensure_ascii=False))
# 3. over-approximate reach: from each non-privileged enabled user, layer-by-layer search over action source->target plus MemberOf, count those reaching a tier0 / high-priv group
import networkx as nx
adj = collections.defaultdict(set)
for a in acts.values():
    s, t = a.get('actor', a.get('source')), a.get('target')
    if s and t: adj[s].add(t)
for u, v, d in g.edges(data=True):
    if d.get('relation') == 'MemberOf': adj[u].add(v)
tier = set(p for u in priv for p in task_scope._privileged_groups(g, u))
rev = collections.defaultdict(set)
for s, ts in adj.items():
    for t in ts: rev[t].add(s)
dist = {t: 0 for t in tier}; q = collections.deque(tier)
while q:
    x = q.popleft()
    for y in rev[x]:
        if y not in dist: dist[y] = dist[x] + 1; q.append(y)
privset = set(priv); nonpriv = [u for u in enabled if u not in privset]
reach = [dist[u] for u in nonpriv if u in dist]
print(json.dumps({'nonpriv_enabled': len(nonpriv), 'reach_privileged_group_overapprox': len(reach), 'hist': dict(sorted(collections.Counter(reach).items()))}))
