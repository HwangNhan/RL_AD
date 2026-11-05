"""Independent replay of a route found by a bounded search, and the evidence-level / coverage vocabulary around it.

A bounded search proves nothing about minimality or completeness. What it can give is a *witness*: an action
sequence. `replay_route` re-executes that sequence step by step in the real `AttackPathEnv` (every action must exist,
be legal in the current state, and the last transition must reach the goal). Only a route that passes is ever
exposed as `verified`; it is always marked `minimality_proven=False` because the minimal-path set was not enumerated.

Nothing here reads a learned quantity, and nothing here decides reachability negatively.
"""
from __future__ import annotations

EVIDENCE_EXACT = 'exact'
EVIDENCE_VERIFIED_PARTIAL = 'verified_path_partial'
EVIDENCE_SCALABLE_SUMMARY = 'scalable_summary'
EVIDENCE_LEVELS = (EVIDENCE_EXACT, EVIDENCE_VERIFIED_PARTIAL, EVIDENCE_SCALABLE_SUMMARY)


def _fail(reason, index=None, action_id=None):
    return {'verified': False, 'failure': {'reason': reason, 'step': index, 'action_id': action_id},
            'steps': [], 'hops': 0, 'minimality_proven': False,
            'replay': {'valid': False, 'steps_checked': index or 0, 'goal_reached': False}}


def replay_route(graph, env, action_ids):
    """Replay `action_ids` from the env's initial state. Returns a dict whose `verified` is True only on success."""
    ids = list(action_ids or [])
    if not ids:
        return _fail('empty_route')
    state = env.initial_state()
    if env.is_goal(state):
        return _fail('goal_already_reached', 0)
    name = lambda n: graph.nodes[n].get('name', n) if n in graph else n  # noqa: E731
    steps = []
    for index, action_id in enumerate(ids):
        action = env.actions_dict.get(action_id)
        if action is None:
            return _fail('unknown_action', index, action_id)
        if action_id not in env.get_available_actions(state):
            return _fail('not_available', index, action_id)
        try:
            state, _, terminated, truncated, info = env.transition(state, action_id, index)
        except ValueError:
            return _fail('transition_rejected', index, action_id)
        if not info.get('valid_action'):
            return _fail('invalid_action', index, action_id)
        source = action.get('actor', action['source']) if action.get('type') == 'ADD_MEMBER' else action.get('source')
        steps.append({'action_id': action_id, 'type': action.get('type'), 'capability': action.get('capability'),
                      'source_id': source, 'target_id': action.get('target'),
                      'source_name': name(source), 'target_name': name(action.get('target'))})
        if info.get('reached_target'):
            if index != len(ids) - 1:
                return _fail('goal_before_end', index, action_id)
            return {'verified': True, 'failure': None, 'steps': steps, 'hops': len(steps),
                    'minimality_proven': False,
                    'replay': {'valid': True, 'steps_checked': len(steps), 'goal_reached': True}}
        if terminated or truncated:
            return _fail('terminated_before_goal', index, action_id)
    return _fail('goal_not_reached', len(ids), ids[-1])


def verified_route_record(candidate, replayed, *, enumeration_status):
    """The persisted `verified_route`/`verified_witness`: a replayed route plus what it is and is not."""
    return {'method': 'bounded_witness_replay', 'witness_source': 'prescreen_bounded_search',
            'evidence_level': EVIDENCE_VERIFIED_PARTIAL, 'minimality_proven': False,
            'hops': replayed['hops'], 'steps': replayed['steps'], 'replay': replayed['replay'],
            'enumeration_status': enumeration_status,
            'entry': candidate['entry'], 'entry_name': candidate.get('entry_name'),
            'target': candidate['target'], 'target_name': candidate.get('target_name'),
            'goal_mode': candidate['goal_mode'], 'horizon': candidate['horizon'],
            'note': 'Một đường đã được replay thành công; chưa liệt kê hết nên chưa chứng minh là tối thiểu.'}
