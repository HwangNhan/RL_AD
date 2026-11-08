"""Per-edge audit of the actions into the goal, and of what each goal mode means on a registered upload. Reads only.

    PYTHONPATH=src python scripts/r3_probes/rl_final_goal_audit.py > goal_audit.json
"""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

from rladpath.env import grounded_transition_v2 as gt2  # noqa: E402
from rladpath.env.grounded_transition_v2 import GroundedState  # noqa: E402
from rladpath.experiment_v2 import choke_semantics_v1 as cs  # noqa: E402
from rladpath.experiment_v2 import grounded_analysis_v1 as ga  # noqa: E402

DATASET = 'UP_3a49da3c51324d4a'
ZIP_SHA = '15adf94e6eb809e0f46e5571276fb4f8e5a39b3cf06f2b8aa2c69ade41012ddc'
ENTRIES = {'ALICE': 'S-1-5-21-4242424242-1111111111-2222222222-1101', 'WS01': 'S-1-5-21-4242424242-1111111111-2222222222-3101'}
TARGET = 'S-1-5-21-4242424242-1111111111-2222222222-512'


def main():
    _, graph, actions = ga.load_graph(ROOT / f'configs/datasets/{DATASET}.yaml', ROOT)
    name = lambda n: graph.nodes[n].get('name', n) if n in graph else n  # noqa: E731
    manifest = gt2.build_manifest(actions, ga.derive_seed('grounded-v2-manifest', ZIP_SHA), scope={'audit': 'goal'})
    report = {'dataset': DATASET, 'target': TARGET, 'target_node': {k: graph.nodes[TARGET].get(k) for k in ('name', 'type')}, 'edges_into_target_by_relation': {}}
    for src, _, data in graph.in_edges(TARGET, data=True):
        report['edges_into_target_by_relation'].setdefault(data.get('relation'), []).append(name(src))
    report['action_types'] = {}
    for action in actions.values():
        report['action_types'][action['type']] = report['action_types'].get(action['type'], 0) + 1
    report['members_of_target'] = sorted(name(s) for s, _, d in graph.in_edges(TARGET, data=True) if d.get('relation') == 'MemberOf')
    for label, entry in ENTRIES.items():
        row = {'start_controlled': name(entry), 'modes': {}, 'add_member_edges': []}
        for mode in ('OBJECT_CONTROL', 'PRIVILEGE_REACHED', 'MEMBERSHIP_REACHED', 'REPLICATION_REACHED', 'TGS_ACQUIRED'):
            try:
                env = gt2.GroundedEnv(graph, actions, entry, TARGET, 8, manifest, mode)
            except ValueError as error:
                row['modes'][mode] = {'status': 'unsupported', 'reason': str(error)[:140]}
                continue
            result = cs.goal_reachability(env)
            row['modes'][mode] = {'status': result['status'], 'witness': [f"{actions[a]['type']}:{name(actions[a]['source'])}->{name(actions[a]['target'])}" for a in result['witness_actions'] or []], 'initial_goal': result['already_goal'], 'explored': result['explored_state_count']}
        env = gt2.GroundedEnv(graph, actions, entry, TARGET, 8, manifest, 'OBJECT_CONTROL')
        seen, queue, available_in = {}, [env.initial_state().ad_state], {}
        while queue:
            ad = queue.pop()
            key = (ad.controlled_principals, ad.added_memberships, ad.obtained_tickets)
            if key in seen or ad.remaining_steps <= 0:
                continue
            seen[key] = ad
            for action in env.available(ad):
                queue.append(env.next_state(GroundedState(ad), action, 'success').ad_state)
                available_in.setdefault(action, ad)
        row['ad_states_within_8'] = len(seen)
        for action_id, action in sorted(actions.items()):
            if action['type'] != 'ADD_MEMBER' or action['target'] != TARGET:
                continue
            actor = action.get('actor', action['source'])
            info = {'action_id': action_id, 'edge_key': env.get_action_params(action_id).edge_key if action_id in env._params else None, 'source': name(action['source']), 'target': name(action['target']), 'capability': action.get('capability'),
                    'actor': name(actor), 'member_added': name(action.get('member', actor)), 'permission_holder': name(action.get('permission_holder', action['source'])), 'actor_type': graph.nodes[actor].get('type'),
                    'actor_enabled': graph.nodes[actor].get('enabled'), 'actor_controlled_at_start': actor == entry, 'legal_in_some_state_within_8': action_id in available_in}
            if action_id in available_in:
                before = available_in[action_id]
                after = env.next_state(GroundedState(before), action_id, 'success').ad_state
                info.update({'first_found_state_controlled': sorted(name(p) for p in before.controlled_principals), 'after_added_memberships': sorted(f'{name(a)} in {name(b)}' for a, b in after.added_memberships),
                             'object_control_goal_before': env.base_env.is_goal(before), 'object_control_goal_after': env.base_env.is_goal(after), 'target_in_effective_after': TARGET in env.base_env.get_effective_privileges(after), 'target_in_controlled_after': TARGET in after.controlled_principals})
            row['add_member_edges'].append(info)
        report[label] = row
    print(json.dumps(report, indent=1, ensure_ascii=False, default=str))


if __name__ == '__main__':
    main()
