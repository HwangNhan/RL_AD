"""rl_goal_a_model_completion_v1: which simulator conventions the goal-A paths of the 43 registered entries depend on. Read only.
No probability, no DP, no baseline, no training: breadth-first search over AD states with the registered successor, H = 3.

    python scripts/r3_probes/goal_a_path_sensitivity.py

For every successful action sequence of length <= H that reaches goal A, each step is classified:
  * chain_collapsed: CONTROL_OBJECT through WriteDacl / WriteOwner / Owns (real AD needs >= 2 operations: grant a right, then use it);
  * group_object_proxy: the action's source is a Group that is controlled as an OBJECT but is not in the membership closure of any controlled
    account (simulator convention "controlling a group object lets the agent act with that group's rights");
  * goal_via_disabled_account: the goal holds only through a controlled account whose `enabled` is not True.
Then d*_A is recomputed under "strict" legality that forbids the three (a sensitivity bound, not a proposed model).
Writes outputs/review3/rl_goal_a_model_completion_v1/goal_a_path_sensitivity.json.
"""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'scripts'), str(ROOT / 'scripts/r3_probes')]
OUT = ROOT / 'outputs/review3/rl_goal_a_model_completion_v1'
CHAIN = {'WriteDacl', 'WriteOwner', 'Owns'}
H = 3


def main():
    import reward_grounded_v2_pilot as P
    import yaml
    from r3_tuning import build
    from rladpath.env import goal_domain_admin_v1 as ga
    from rladpath.env import grounded_transition_v2 as gt2
    from rladpath.env import membership_index
    from rladpath.env.reward_reference_exact import successor_ad
    from rladpath.evaluation import choke_point_ground_truth as gt
    r3 = P.r3_plan()
    target = r3['target']
    graph, actions = build(r3)
    sliced = gt.dependency_slice(graph, actions, target, r3['goal_mode'])
    types = {n: d.get('type') for n, d in graph.nodes(data=True)}
    enabled = {n for n, d in graph.nodes(data=True) if d.get('enabled') is True}
    plan = yaml.safe_load((ROOT / 'outputs/review3/proposal_alignment_final_v1/plan.yaml').read_text(encoding='utf-8'))
    pool = [*r3['split']['report_entries'], *r3['split']['tuning_entries']]
    tails = [str(t) for ts in plan['tasks']['groups'].values() for t in ts] + ['1026', '1119']
    entries = {t: next(x for x in pool if x.endswith(t)) for t in tails}
    manifest = gt2.build_manifest(sliced, 0, scope={'audit': 'goal_a_path_sensitivity'})
    rows = []
    with membership_index.fast_membership():
        for tail, entry in entries.items():
            env = ga.make_env(graph, sliced, entry, target, H, manifest, ga.GOAL_MODE)
            base = env.base_env

            closure_cache, goal_cache, avail_cache = {}, {}, {}
            key = lambda ad: (ad.controlled_principals, ad.added_memberships, ad.obtained_tickets)  # noqa: E731

            def account_closure(ad):
                k = key(ad)
                if k not in closure_cache:
                    out = set()
                    for p in ad.controlled_principals:
                        if types.get(p) in ga.ACCOUNT_TYPES:
                            out |= base.get_actor_effective_privileges(p, ad)
                    closure_cache[k] = out
                return closure_cache[k]

            def flags(ad, aid):
                a = sliced[aid]
                f = set()
                if a['type'] == 'CONTROL_OBJECT' and a['capability'] in CHAIN:
                    f.add('chain_collapsed')
                if a['type'] != 'ADD_MEMBER' and types.get(a['source']) == 'Group' and a['source'] not in account_closure(ad):
                    f.add('group_object_proxy')
                return frozenset(f)

            def goal_kind(ad):
                k = key(ad)
                if k not in goal_cache:
                    accts = ga.admin_accounts(base, ad, target)
                    goal_cache[k] = None if not accts else ('enabled' if any(p in enabled for p in accts) else 'disabled_only')
                return goal_cache[k]

            start = env.initial_state().ad_state
            paths = Counter()
            strict_first = None
            frontier = {(key(start), frozenset()): (start, 1)}   # (AD state, flags so far) -> (state, number of sequences)
            for depth in range(1, H + 1):
                nxt = {}
                for (_, fl), (ad, mult) in frontier.items():
                    for aid in base.get_available_actions(ad):
                        f = fl | flags(ad, aid)
                        succ = successor_ad(base, ad, aid)
                        kind = goal_kind(succ)
                        if kind:
                            if kind == 'disabled_only':
                                f = f | {'goal_via_disabled_account'}
                            paths[(depth, tuple(sorted(f)) or ('strict',))] += mult
                            if not f and strict_first is None:
                                strict_first = depth
                            continue
                        if depth < H:
                            k2 = (key(succ), f)
                            prev = nxt.get(k2)
                            nxt[k2] = (succ, mult + (prev[1] if prev else 0))
                frontier = nxt
            by_flag = Counter()
            for (d, fl), n in paths.items():
                for x in fl:
                    by_flag[f'd{d}:{x}'] += n
            total = {d: sum(n for (dd, _), n in paths.items() if dd == d) for d in range(1, H + 1)}
            strict = {d: paths.get((d, ('strict',)), 0) for d in range(1, H + 1)}
            rows.append({'entry': tail, 'entry_type': types.get(entry), 'goal_sequences_by_depth': total, 'strict_goal_sequences_by_depth': strict,
                         'strict_d_star': strict_first, 'sequences_with_flag': dict(by_flag)})
            print(rows[-1], flush=True)
    agg = Counter()
    for r in rows:
        for k, v in r['sequences_with_flag'].items():
            agg[k] += v
    out = {'horizon': H, 'entries': len(rows), 'entries_with_strict_path_within_H': sum(1 for r in rows if r['strict_d_star'] is not None),
           'strict_d_star_distribution': dict(Counter(str(r['strict_d_star']) for r in rows)),
           'sequence_flags_total': dict(agg), 'rows': rows,
           'note': 'A sequence is counted once per distinct action order. "strict" = none of chain_collapsed, group_object_proxy, goal_via_disabled_account.'}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'goal_a_path_sensitivity.json').write_text(json.dumps(out, indent=1), encoding='utf-8')
    print(json.dumps({k: v for k, v in out.items() if k != 'rows'}, indent=1))


if __name__ == '__main__':
    main()
