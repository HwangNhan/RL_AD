"""Run-time adapter so the REGISTERED shared code (exact DP / evaluator, Dijkstra, Greedy, fast goal filter, choke occupancy) runs
unchanged on a v3 environment. No v2 file is edited.

Those modules call `reward_reference_exact.successor_ad(base, ad, action_id)` (some through a name imported at module load).
`install()` replaces that name, in each of those modules, by a dispatcher:
    base has `successor` (V3Base)  -> base.successor(ad, action_id)
    anything else (v2)             -> the original successor_ad, called with the same arguments
So a v2 environment computes exactly what it computed before (tested: a registered v2 run gives the same Q SHA with the adapter on).
"""
from __future__ import annotations

import importlib


def require_real_action_id(action_id):
    from .model import STOP_ACTION_ID
    if action_id == STOP_ACTION_ID:
        raise ValueError('STOP is not an AD edge')
    return action_id


def validate_no_stop(actions):
    for action_id, record in actions.items():
        require_real_action_id(action_id)
        if isinstance(record, dict) and 'id' in record:
            require_real_action_id(record['id'])


def v3_edge_key(action_id, action):
    require_real_action_id(action_id)
    validate_no_stop({action_id: action})
    from rladpath.env.grounded_transition_v2 import edge_key
    return edge_key(action_id, action)


def build_v3_manifest(actions, seed, scope=None):
    validate_no_stop(actions)
    from rladpath.env.grounded_transition_v2 import build_manifest
    return build_manifest(actions, seed, scope)


def explicit_v3_manifest(actions, table, scope=None):
    validate_no_stop(actions)
    validate_no_stop(table)
    from rladpath.env.grounded_transition_v2 import explicit_manifest
    return explicit_manifest(actions, table, scope)

MODULES = ('rladpath.env.reward_reference_exact', 'rladpath.env.grounded_exact_eval_v2', 'rladpath.experiment_v2.traditional_baselines_v1',
           'rladpath.env.grounded_transition_v2')
_original = None


def dispatch(base, ad, action_id):
    successor = getattr(base, 'successor', None)
    if successor is not None:
        return successor(ad, action_id)
    return _original(base, ad, action_id)


def install():
    global _original
    rx = importlib.import_module('rladpath.env.reward_reference_exact')
    if _original is None:
        _original = rx.successor_ad
    for name in MODULES:
        module = importlib.import_module(name)
        if hasattr(module, 'successor_ad'):
            module.successor_ad = dispatch
    return dispatch


def installed():
    return all(getattr(importlib.import_module(n), 'successor_ad', dispatch) is dispatch for n in MODULES)
