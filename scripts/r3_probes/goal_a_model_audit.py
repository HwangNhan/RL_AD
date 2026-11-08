"""rl_goal_a_model_completion_v1: read-only measurements of the action model on the registered research graph (ADSynth ad_r3.jsonl).
Trains nothing, runs no episode, uses no probability, no DP, no baseline. Changes no source file: "what-if" actions are plain dicts built here.

    python scripts/r3_probes/goal_a_model_audit.py

Writes outputs/review3/rl_goal_a_model_completion_v1/action_space_measurements.json and ACTION_SPACE_ESTIMATE.csv.
"""
from collections import Counter, defaultdict, deque
import csv
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'scripts'), str(ROOT / 'scripts/r3_probes')]
OUT = ROOT / 'outputs/review3/rl_goal_a_model_completion_v1'
GROUP_WRITE = ('AddMember', 'AddSelf', 'GenericAll', 'GenericWrite', 'WriteDacl', 'WriteOwner', 'Owns', 'AllExtendedRights')
CLASS = {'AddMember': 'A', 'AddSelf': 'A', 'GenericAll': 'A', 'GenericWrite': 'A', 'WriteDacl': 'B', 'WriteOwner': 'B', 'Owns': 'B', 'AllExtendedRights': 'none'}


def main():
    t0 = time.time()
    import reward_grounded_v2_pilot as P
    from rladpath.actions import action_model
    from rladpath.data import neo4j_jsonl
    from rladpath.env import goal_domain_admin_v1 as ga
    from rladpath.env import grounded_transition_v2 as gt2
    from rladpath.env import membership_index
    from rladpath.evaluation import choke_point_ground_truth as gt
    from rladpath.env.reward_reference_exact import successor_ad
    from r3_tuning import build
    r3 = P.r3_plan()
    target = r3['target']
    _, report = neo4j_jsonl.convert(ROOT / r3['dataset']['path'], inherit_ou_aces=True)
    graph, actions = build(r3)
    sliced = gt.dependency_slice(graph, actions, target, r3['goal_mode'])
    types = {n: d.get('type') for n, d in graph.nodes(data=True)}
    enabled = {n for n, d in graph.nodes(data=True) if d.get('enabled') is True}
    out = {'dataset': r3['dataset']['path'], 'dataset_kind': 'ADSynth synthetic graph (Neo4j JSONL export), not a SharpHound collection', 'target': target,
           'nodes_by_type': dict(Counter(types.values())), 'converter': {k: report[k] for k in ('relationships', 'relationships_kept', 'unsupported_relationships', 'dangling_relationships')},
           'extended_aces_by_right_and_object_type': dict(Counter(f"{a['right']}->{a['object_type']}" for a in report['extended_aces'])),
           'ou_inheritance': {k: v for k, v in report['ou_inheritance'].items() if not isinstance(v, (list, dict)) or len(str(v)) < 2000}}

    # 1. graph relations and ACL rights by (right, source type, target type)
    rel = Counter()
    rights = Counter()
    group_write = defaultdict(list)          # right -> [(holder, group)]
    for u, v, d in graph.edges(data=True):
        rel[d.get('relation')] += 1
        if d.get('relation') == 'ACLCapability':
            for r in filter(None, d.get('rights', '').split(',')):
                rights[f'{r}|{types.get(u)}->{types.get(v)}'] += 1
                if types.get(v) == 'Group' and r in GROUP_WRITE and u != v:
                    group_write[r].append((u, v))
    out['graph_relations'] = dict(rel)
    out['acl_rights_by_types'] = dict(sorted(rights.items(), key=lambda kv: -kv[1]))
    # 2. actions of the full research catalogue and of the registered slice
    out['catalogue_actions_by_type'] = dict(Counter(f"{a['type']}|{a['capability']}" for a in actions.values()))
    out['slice_actions_by_type'] = dict(Counter(f"{a['type']}|{a['capability']}" for a in sliced.values()))
    out['catalogue_actions'], out['slice_actions'] = len(actions), len(sliced)

    # 3. Domain Admins neighbourhood: groups whose membership closure contains the target (a member of them is a member of DA)
    reverse = defaultdict(set)
    for u, v, d in graph.edges(data=True):
        if d.get('relation') == 'MemberOf':
            reverse[v].add(u)
    seen, queue = {target}, deque([target])
    while queue:
        for p in reverse[queue.popleft()]:
            if p not in seen:
                seen.add(p)
                queue.append(p)
    da_groups = {g for g in seen if types.get(g) == 'Group'}
    da_accounts = {p for p in seen if types.get(p) in ga.ACCOUNT_TYPES}
    out['domain_admins'] = {'groups_in_closure_including_target': len(da_groups), 'accounts_static_members': len(da_accounts),
                            'accounts_static_members_disabled': sorted(p for p in da_accounts if p not in enabled),
                            'computer_accounts_static_members': sorted(p for p in da_accounts if types[p] == 'Computer'),
                            'groups': sorted(da_groups)}
    out['group_write_rights'] = {}
    users_by_domain = defaultdict(list)
    comps_by_domain = defaultdict(list)
    for n, d in graph.nodes(data=True):
        if n in enabled and types[n] == 'User':
            users_by_domain[d.get('domain_sid')].append(n)
        if n in enabled and types[n] == 'Computer':
            comps_by_domain[d.get('domain_sid')].append(n)
    for r, pairs in sorted(group_write.items()):
        holders = Counter(types.get(u) for u, _ in pairs)
        into_da = [(u, g) for u, g in pairs if g in da_groups]
        naive = 0
        for u, g in pairs:
            dom = graph.nodes[g].get('domain_sid')
            if types.get(u) == 'Group':
                naive += len(users_by_domain[dom]) + len(comps_by_domain[dom])
            else:
                naive += 1
        out['group_write_rights'][r] = {'class': CLASS[r], 'edges': len(pairs), 'holder_types': dict(holders), 'distinct_target_groups': len({g for _, g in pairs}),
                                        'edges_into_domain_admins_closure': len(into_da), 'holders_into_da_closure_types': dict(Counter(types.get(u) for u, _ in into_da)),
                                        'naive_expansion_actions_users_and_computers': naive}

    # 4. Pruned expansion, the way scaled_catalog prunes AddMember: an actor can only use a group-held right if it can ever be in the holder's closure.
    #    "Ever" graph H = static MemberOf + every (holder -> group) edge that could add its own actor (classes A, optionally B).
    def pruned(classes):
        rev = defaultdict(set)
        for u, v, d in graph.edges(data=True):
            if d.get('relation') == 'MemberOf':
                rev[v].add(u)
        for r, pairs in group_write.items():
            if CLASS[r] in classes:
                for u, g in pairs:
                    rev[g].add(u)
        memo = {}

        def can_reach(holder):
            if holder not in memo:
                s, q = {holder}, deque([holder])
                while q:
                    for p in rev[q.popleft()]:
                        if p not in s:
                            s.add(p)
                            q.append(p)
                memo[holder] = s
            return memo[holder]
        acts, pairs_out = 0, set()
        for r, pairs in group_write.items():
            if CLASS[r] not in classes:
                continue
            for u, g in pairs:
                dom = graph.nodes[g].get('domain_sid')
                if types.get(u) == 'Group':
                    reach = can_reach(u)
                    for a in users_by_domain[dom] + comps_by_domain[dom]:
                        if a in reach:
                            acts += 1
                            pairs_out.add((a, g))
                else:
                    if u in enabled:
                        acts += 1
                        pairs_out.add((u, g))
        return acts, len(pairs_out), len(memo)
    t = time.time()
    a_only = pruned({'A'})
    ab = pruned({'A', 'B'})
    out['pruned_expansion'] = {'class_A': {'actions': a_only[0], 'distinct_actor_group_pairs': a_only[1]},
                               'class_A_and_B': {'actions': ab[0], 'distinct_actor_group_pairs': ab[1]}, 'seconds': round(time.time() - t, 1)}
    # Existing ADD_MEMBER: actions vs distinct (actor, group) successors (canonicalisation by successor, no probability)
    am = [a for a in actions.values() if a['type'] == 'ADD_MEMBER']
    out['existing_add_member'] = {'actions': len(am), 'distinct_actor_group_pairs': len({(a['actor'], a['target']) for a in am}),
                                  'by_permission_mode': dict(Counter(a.get('permission_mode') for a in am))}
    # Exact duplicates: same (type, source, target, capability) under different ids, and same AD successor from the same source
    dup = Counter((a['type'], a['source'], a['target'], a['capability']) for a in actions.values())
    succ = Counter((a['type'] == 'ADD_MEMBER', a.get('actor', a['source']), a['target'], a['type'] == 'KERBEROAST') for a in actions.values())
    out['catalogue_duplicates'] = {'exact_duplicate_actions': sum(c - 1 for c in dup.values() if c > 1),
                                   'actions_sharing_source_and_successor_effect': sum(c - 1 for c in succ.values() if c > 1),
                                   'note': 'Same source and same effect on the AD state but a different capability / permission holder: one canonical transition, several revocable dependencies.'}

    # 5. What-if on the 43 registered entries: d*_A and goal states within H_A = 3 with class-A self-add actions added as plain dicts.
    #    Only actions on groups in the Domain Admins closure are added (others cannot change goal A in one hop; this is a lower bound on the change).
    extra = {}
    for r, pairs in group_write.items():
        if CLASS[r] != 'A' or r == 'AddMember':
            continue
        for u, g in pairs:
            if g not in da_groups:
                continue
            dom = graph.nodes[g].get('domain_sid')
            actors = (users_by_domain[dom] + comps_by_domain[dom]) if types.get(u) == 'Group' else ([u] if u in enabled else [])
            for a in actors:
                aid = action_model.get_stable_action_id(a, g, 'ADD_MEMBER', r, extra=f'whatif-via:{u}')
                extra[aid] = {'id': aid, 'type': 'ADD_MEMBER', 'source': a, 'target': g, 'capability': r, 'actor': a, 'member': a, 'permission_holder': u,
                              'permission_mode': 'direct' if types.get(u) != 'Group' else 'via_group_membership'}
    out['whatif_extra_actions_into_da_closure'] = len(extra)
    import proposal_goal_audit as pga
    plan = __import__('yaml').safe_load((ROOT / 'outputs/review3/proposal_alignment_final_v1/plan.yaml').read_text(encoding='utf-8'))
    entries = [str(t) for ts in plan['tasks']['groups'].values() for t in ts]
    pool = [*r3['split']['report_entries'], *r3['split']['tuning_entries']]
    full = {e: next(x for x in pool if x.endswith(e)) for e in entries + ['1026', '1119']}
    assert len(full) == 43

    def legal_extra_within(env, hops):
        """Extra (what-if) actions legal in some AD state reachable in < hops successful steps; and goal states at exactly each depth."""
        base = env.base_env
        start = env.initial_state().ad_state
        key = lambda ad: (ad.controlled_principals, ad.added_memberships, ad.obtained_tickets)  # noqa: E731
        seen, frontier, used, goals = {key(start)}, [start], set(), []
        for depth_ in range(1, hops + 1):
            nxt, g = [], 0
            for ad in frontier:
                for a in base.get_available_actions(ad):
                    if a in extra:
                        used.add(a)
                    succ = successor_ad(base, ad, a)
                    if base.is_goal(succ):
                        g += 1
                        continue
                    k = key(succ)
                    if k not in seen:
                        seen.add(k)
                        nxt.append(succ)
            goals.append(g)
            frontier = nxt
        return len(used), goals, len(seen)
    rows = []
    with membership_index.fast_membership():
        for tail, entry in sorted(full.items()):
            res = {'entry': tail}
            for name, acts in (('current', sliced), ('whatif_class_A', {**sliced, **extra})):
                manifest = gt2.build_manifest(acts, 0)
                env = ga.make_env(graph, acts, entry, target, 3, manifest, ga.GOAL_MODE)
                d, states = pga.depth(env, 3)
                base = env.base_env
                start = env.initial_state().ad_state
                res[f'{name}_d_star'] = d
                res[f'{name}_initial_legal'] = len(base.get_available_actions(start))
                res[f'{name}_states_until_first_goal'] = states
                used, goals, seen_ = legal_extra_within(env, 2)
                res[f'{name}_goal_transitions_by_depth_1_2'] = goals
                res[f'{name}_states_within_2'] = seen_
                if name != 'current':
                    res['whatif_extra_actions_legal_within_2'] = used
            rows.append(res)
            print(res, flush=True)
    out['whatif_entries'] = rows
    out['seconds'] = round(time.time() - t0, 1)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'action_space_measurements.json').write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str), encoding='utf-8')
    print(json.dumps({k: v for k, v in out.items() if k not in ('acl_rights_by_types', 'whatif_entries', 'domain_admins')}, indent=1, default=str)[:6000])


if __name__ == '__main__':
    main()
