"""Goal A against goal B on the registered research slice and on the synthetic upload. Reads only; trains nothing.

    python scripts/r3_probes/proposal_goal_audit.py

Writes outputs/review3/proposal_alignment_final_v1/goal_audit.json with:
  * d*_A and d*_B per registered entry: fewest-hop distance in the AD-STATE space (legal actions only, same successor as a
    success), searched up to CAP hops; the registered d*_B is compared with the one recomputed here;
  * whether the dependency slice is complete for goal A (the slice is built for OBJECT_CONTROL and drops KERBEROAST);
  * the fast goal-A predicate against the closure on every AD state met by the search;
  * the five ADD_MEMBER edges into Domain Admins of the synthetic upload, under goal A.
"""
import collections
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'scripts')]
OUT = ROOT / 'outputs/review3/proposal_alignment_final_v1'
CAP = 8


def depth(env, cap, check=None):
    """Fewest hops to the goal over AD states (BFS, legal actions, success successor). Returns (d or None, states seen)."""
    from rladpath.env.reward_reference_exact import successor_ad
    base = env.base_env
    start = env.initial_state().ad_state
    if base.is_goal(start):
        return 0, 1
    key = lambda ad: (ad.controlled_principals, ad.added_memberships, ad.obtained_tickets)  # noqa: E731
    seen, frontier = {key(start)}, [start]
    for d in range(1, cap + 1):
        nxt = []
        for ad in frontier:
            for a in base.get_available_actions(ad):
                succ = successor_ad(base, ad, a)
                if check is not None:
                    check(succ)
                if base.is_goal(succ):
                    return d, len(seen)
                k = key(succ)
                if k not in seen:
                    seen.add(k)
                    nxt.append(succ)
        frontier = nxt
    return None, len(seen)


def research():
    import reward_grounded_v2_pilot as P
    import yaml
    from r3_tuning import build
    from rladpath.env import goal_domain_admin_v1 as ga
    from rladpath.env import grounded_transition_v2 as gt2
    from rladpath.env import membership_index
    from rladpath.evaluation import choke_point_ground_truth as gt
    r3 = P.r3_plan()
    graph, actions = build(r3)
    target = r3['target']
    sliced = gt.dependency_slice(graph, actions, target, 'OBJECT_CONTROL')
    wide = gt.dependency_slice(graph, actions, target, 'PRIVILEGE_REACHED')   # same reverse slice, KERBEROAST kept
    extra = {a: v for a, v in wide.items() if a not in sliced}
    consumers = sorted({a['type'] for a in actions.values()} - {'KERBEROAST'})
    plan = yaml.safe_load((ROOT / 'outputs/review3/rl_final_completion_v1/plan.yaml').read_text(encoding='utf-8'))
    tails = [*plan['tasks']['entries'], '1026', '1119']
    entries = {t: next(e for e in [*r3['split']['report_entries'], *r3['split']['tuning_entries']] if e.endswith(t)) for t in tails}
    manifest = gt2.build_manifest(sliced, 20261111, scope={'audit': 'goal_a'})
    rows, mismatches, checked = [], [], [0]
    with membership_index.fast_membership():
        for tail, entry in entries.items():
            a_env = ga.make_env(graph, sliced, entry, target, CAP, manifest, ga.GOAL_MODE)
            b_env = gt2.GroundedEnv(graph, sliced, entry, target, CAP, manifest, 'OBJECT_CONTROL')

            def check(ad, env=a_env):
                checked[0] += 1
                if env.base_env.is_goal(ad) != bool(ga.admin_accounts(env.base_env, ad, target)):
                    mismatches.append(tail)
            t = time.perf_counter()
            d_a, n_a = depth(a_env, CAP, check)
            d_b, n_b = depth(b_env, CAP)
            rows.append({'entry': tail, 'sid': entry, 'entry_type': graph.nodes[entry].get('type'), 'd_star_a': d_a, 'd_star_b': d_b,
                         'd_star_b_registered': plan['tasks']['d_star'].get(tail), 'states_a': n_a, 'states_b': n_b, 'seconds': round(time.perf_counter() - t, 2),
                         'initial_goal_a': a_env.base_env.is_goal(a_env.initial_state().ad_state)})
            print(tail, d_a, d_b, rows[-1]['seconds'], flush=True)
    members = ga.static_admin_accounts(graph, target)
    return {'target': target, 'target_name': graph.nodes[target].get('name'), 'domain_sid': graph.nodes[target].get('domain_sid'), 'search_cap_hops': CAP,
            'admin_accounts_in_graph': len(members), 'admin_account_types': dict(collections.Counter(graph.nodes[m].get('type') for m in members)),
            'slice': {'object_control_slice_actions': len(sliced), 'wider_slice_actions': len(wide), 'only_in_wider': dict(collections.Counter(a['type'] for a in extra.values())),
                      'action_types_other_than_kerberoast': consumers,
                      'kerberoast_can_matter_for_goal_a': False,
                      'why': 'KERBEROAST only adds obtained_tickets; no other action type reads obtained_tickets (attack_path_env.get_available_actions), and goal A reads controlled_principals and memberships only.'},
            'predicate_states_checked': checked[0], 'predicate_mismatches': sorted(set(mismatches)), 'entries': rows}


def synthetic():
    from rladpath.env import goal_domain_admin_v1 as ga
    from rladpath.env import grounded_transition_v2 as gt2
    from rladpath.env.grounded_transition_v2 import GroundedState
    from rladpath.experiment_v2 import choke_semantics_v1 as cs
    from rladpath.experiment_v2 import grounded_analysis_v1 as app
    import rl_final_goal_audit as old
    _, graph, actions = app.load_graph(ROOT / f'configs/datasets/{old.DATASET}.yaml', ROOT)
    name = lambda n: graph.nodes[n].get('name', n) if n in graph else n  # noqa: E731
    manifest = gt2.build_manifest(actions, app.derive_seed('grounded-v2-manifest', old.ZIP_SHA), scope={'audit': 'goal_a'})
    out = {'dataset': old.DATASET, 'target': old.TARGET, 'members_of_target': sorted(name(s) for s, _, d in graph.in_edges(old.TARGET, data=True) if d.get('relation') == 'MemberOf')}
    for label, entry in old.ENTRIES.items():
        row = {}
        for horizon in (4, 8):
            for mode in ('OBJECT_CONTROL', ga.GOAL_MODE):
                env = ga.make_env(graph, actions, entry, old.TARGET, horizon, manifest, mode)
                r = cs.goal_reachability(env)
                row[f'{mode}_H{horizon}'] = {'status': r['status'], 'witness': [f"{actions[a]['type']}:{name(actions[a]['source'])}->{name(actions[a]['target'])}" for a in r['witness_actions'] or []]}
        env = ga.make_env(graph, actions, entry, old.TARGET, 8, manifest, ga.GOAL_MODE)
        seen, queue, legal_somewhere = set(), [env.initial_state().ad_state], set()
        while queue:
            ad = queue.pop()
            key = (ad.controlled_principals, ad.added_memberships, ad.obtained_tickets)
            if key in seen or ad.remaining_steps <= 0 or env.base_env.is_goal(ad):
                continue
            seen.add(key)
            for action in env.available(ad):
                legal_somewhere.add(action)
                queue.append(env.next_state(GroundedState(ad), action, 'success').ad_state)
        row['add_member_into_target'] = [{'action_id': a, 'actor': name(v.get('actor', v['source'])), 'permission_holder': name(v.get('permission_holder', v['source'])),
                                          'legal_in_some_state_within_8_before_goal_a': a in legal_somewhere,
                                          'goal_a_if_it_succeeded_with_actor_controlled': True}
                                         for a, v in sorted(actions.items()) if v['type'] == 'ADD_MEMBER' and v['target'] == old.TARGET]
        row['ad_states_within_8_before_goal_a'] = len(seen)
        out[label] = row
    return out


def main():
    started = time.perf_counter()
    report = {'research': research(), 'synthetic_upload': synthetic(), 'seconds': round(time.perf_counter() - started, 1)}
    (OUT / 'goal_audit.json').write_text(json.dumps(report, indent=1, ensure_ascii=False, default=str), encoding='utf-8')
    rows = report['research']['entries']
    print(json.dumps({k: v for k, v in report['research'].items() if k != 'entries'}, ensure_ascii=False, default=str)[:1500])
    print('d*_A distribution', dict(collections.Counter(r['d_star_a'] for r in rows)), 'd*_B', dict(collections.Counter(r['d_star_b'] for r in rows)))
    print('B recomputed == registered', all(r['d_star_b'] == r['d_star_b_registered'] for r in rows if r['d_star_b_registered'] is not None))


if __name__ == '__main__':
    main()
