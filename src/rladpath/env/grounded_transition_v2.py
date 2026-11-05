"""Transition model of reward_profile_rigaki_goel_v1: per-edge failure / detection probabilities, sampled ONCE per experiment.

For every stable edge e of the experiment instance (the target-derived action slice):
    pf(e) ~ Uniform(0.0, 0.2),  pd(e) ~ Uniform(0.0, 0.2) (independent),  ps(e) = 1 - pf(e) - pd(e).
The draw is a pure function of (seed, component, stable edge identity): SHA-256 of a namespaced string, 53 bits -> [0, 1).
Python's `hash()` is never used (salted per process). The table is written to a manifest (canonical JSON, sha256) that every
policy reads through the same `GroundedEnv`; nothing is re-drawn per episode or per transition.

One execution of an action has exactly one of three outcomes: success (ps), failure (pf), detection (pd).
* success: the AD successor state (same semantics as reward_reference_exact.successor_ad), reward -1, or +99 at the goal;
* failure: AD state unchanged, one step used, the edge becomes Failed and is masked for the rest of the episode (no retry
  for ANY edge), reward -1, not terminal by itself;
* detection: reward -51, terminal at once.
The episode also ends at the goal, when no step is left (horizon) or when no legal action is left (dead end); those add
nothing beyond the reward of the action that led there. The horizon H = d* + 1 belongs to the experiment protocol (runner).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Dict, NamedTuple

from rladpath.domain.state import ADState
from rladpath.env import reward_grounded_v2 as rw
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.env.reward_reference_exact import successor_ad

NAMESPACE = 'reward_profile_rigaki_goel_v1/edge-probabilities'
RNG = 'sha256-uniform53-v1'
IDENTITY_FIELDS = ('id', 'type', 'capability', 'source', 'target', 'actor', 'member', 'permission_holder', 'permission_mode')
LOW, HIGH = 0.0, 0.2
SUM_TOLERANCE = 1e-12
OUTCOMES = ('success', 'failure', 'detected')


# ---- manifest ---------------------------------------------------------------------------------------------------------------
def edge_identity(action_id, action):
    """Canonical string of the fields that make an edge unique (parallel edges differ in type / capability / id)."""
    fields = {name: action.get(name) for name in IDENTITY_FIELDS}
    fields['id'] = action_id
    return json.dumps(fields, sort_keys=True, separators=(',', ':'))


def edge_key(action_id, action):
    return hashlib.sha256(edge_identity(action_id, action).encode('utf-8')).hexdigest()


def uniform01(seed, component, key):
    """Deterministic U[0, 1) with 53 bits from SHA-256(namespace | seed | component | edge key)."""
    digest = hashlib.sha256(f'{NAMESPACE}|seed={int(seed)}|{component}|{key}'.encode('utf-8')).digest()
    return (int.from_bytes(digest[:8], 'big') >> 11) * (2.0 ** -53)


def check_edge(pf, pd, ps):
    if not (LOW <= pf <= HIGH and LOW <= pd <= HIGH):
        raise ValueError(f'pf/pd outside [{LOW}, {HIGH}]: {pf}, {pd}')
    if not 0.6 <= ps <= 1.0:
        raise ValueError(f'ps outside [0.6, 1.0]: {ps}')
    if abs(ps + pf + pd - 1.0) > SUM_TOLERANCE:
        raise ValueError(f'ps + pf + pd != 1: {ps + pf + pd}')


def _finish(header, edges):
    keys = [e['edge_key'] for e in edges.values()]
    if len(set(keys)) != len(keys):
        raise ValueError('two edges share one stable identity')
    for e in edges.values():
        check_edge(e['pf'], e['pd'], e['ps'])
    body = {**header, 'edge_count': len(edges), 'edges': edges}
    data = json.dumps(body, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return {'manifest': body, 'bytes': data, 'sha256': hashlib.sha256(data).hexdigest()}


def build_manifest(actions, seed, scope=None):
    """Sample pf/pd once per edge for this experiment instance. Returns {'manifest', 'bytes', 'sha256'}."""
    edges = {}
    for action_id in sorted(actions):
        key = edge_key(action_id, actions[action_id])
        pf = LOW + (HIGH - LOW) * uniform01(seed, 'pf', key)
        pd = LOW + (HIGH - LOW) * uniform01(seed, 'pd', key)
        edges[action_id] = {'edge_key': key, 'pf': pf, 'pd': pd, 'ps': 1.0 - pf - pd}
    header = {'profile': rw.PROFILE['name'], 'namespace': NAMESPACE, 'rng': RNG, 'seed': int(seed),
              'distribution': {'pf': [LOW, HIGH], 'pd': [LOW, HIGH], 'ps': '1 - pf - pd'},
              'identity_fields': list(IDENTITY_FIELDS), 'scope': scope or {}}
    return _finish(header, edges)


def explicit_manifest(actions, table, scope=None):
    """Hand-set probabilities {action_id: (pf, pd)}: fixtures with hand-computed values only (rng 'explicit')."""
    edges = {}
    for action_id in sorted(actions):
        pf, pd = table[action_id]
        edges[action_id] = {'edge_key': edge_key(action_id, actions[action_id]), 'pf': pf, 'pd': pd, 'ps': 1.0 - pf - pd}
    header = {'profile': rw.PROFILE['name'], 'namespace': NAMESPACE, 'rng': 'explicit', 'seed': None,
              'distribution': 'explicit fixture values', 'identity_fields': list(IDENTITY_FIELDS), 'scope': scope or {}}
    return _finish(header, edges)


def load_manifest(data, expected_sha256=None):
    sha = hashlib.sha256(data).hexdigest()
    if expected_sha256 is not None and sha != expected_sha256:
        raise ValueError(f'manifest sha256 {sha} != expected {expected_sha256}')
    body = json.loads(data.decode('utf-8'))
    return _finish({k: v for k, v in body.items() if k not in ('edges', 'edge_count')}, body['edges'])


# ---- environment ------------------------------------------------------------------------------------------------------------
class EdgeProbabilities(NamedTuple):
    success_probability: float
    failure_probability: float
    detection_probability: float
    edge_key: str


@dataclass(frozen=True)
class GroundedState:
    ad_state: ADState
    failed_actions: frozenset = field(default_factory=frozenset)
    detected: bool = False


class GroundedEnv:
    """The MDP of reward_profile_rigaki_goel_v1 on one task. `is_v3` lets state_keys 'decision-v3' use `decision_key`."""
    is_v3 = True
    reward_profile = rw.PROFILE['name']

    def __init__(self, graph, actions, entry, target, horizon, manifest, goal_mode='OBJECT_CONTROL'):
        self.base_env = AttackPathEnv(graph, actions, entry, target, horizon, goal_mode,
                                      action_model_version='a3-capabilities-v2')
        self.actions_dict = actions
        self.max_steps = horizon
        self.entry_node, self.target_node, self.goal_mode = entry, target, goal_mode
        self.manifest_sha256 = manifest['sha256']
        edges = manifest['manifest']['edges']
        missing = set(actions) - set(edges)
        if missing:
            raise ValueError(f'{len(missing)} actions have no manifest entry')
        self._params: Dict[str, EdgeProbabilities] = {}
        for action_id in actions:
            e = edges[action_id]
            if e['edge_key'] != edge_key(action_id, actions[action_id]):
                raise ValueError(f'manifest edge identity mismatch for {action_id}')
            check_edge(e['pf'], e['pd'], e['ps'])
            self._params[action_id] = EdgeProbabilities(e['ps'], e['pf'], e['pd'], e['edge_key'])
        self._available = {}

    def get_action_params(self, action_id) -> EdgeProbabilities:
        return self._params[action_id]

    def initial_state(self):
        return GroundedState(ad_state=self.base_env.initial_state())

    def is_goal(self, state):
        return self.base_env.is_goal(state.ad_state)

    def available(self, ad):
        """Graph-available actions; independent of remaining_steps, so cached without it."""
        key = (ad.controlled_principals, ad.added_memberships, ad.obtained_tickets)
        cached = self._available.get(key)
        if cached is None:
            cached = tuple(sorted(self.base_env.get_available_actions(ad)))
            if len(self._available) < 200_000:
                self._available[key] = cached
        return cached

    def legal_actions(self, state):
        if state.detected or state.ad_state.remaining_steps <= 0:
            return []
        failed = state.failed_actions
        return [a for a in self.available(state.ad_state) if a not in failed]

    def decision_key(self, state):
        return (state.ad_state.canonical_sort_key(), tuple(sorted(state.failed_actions)), state.detected)

    def outcome_distribution(self, state, action_id):
        p = self._params[action_id]
        return [(p.success_probability, 'success'), (p.failure_probability, 'failure'), (p.detection_probability, 'detected')]

    def next_state(self, state, action_id, kind):
        ad = state.ad_state
        if kind == 'success':
            return GroundedState(successor_ad(self.base_env, ad, action_id), state.failed_actions)
        moved = ADState(controlled_principals=ad.controlled_principals, added_memberships=ad.added_memberships,
                        obtained_tickets=ad.obtained_tickets, remaining_steps=max(0, ad.remaining_steps - 1))
        if kind == 'failure':
            return GroundedState(moved, state.failed_actions | {action_id})
        if kind == 'detected':
            return GroundedState(moved, state.failed_actions, detected=True)
        raise ValueError(kind)

    def outcome(self, state, action_id, kind):
        """(next_state, reward, done, info) of one realised outcome of a legal action."""
        nxt = self.next_state(state, action_id, kind)
        detected = kind == 'detected'
        is_goal = kind == 'success' and self.base_env.is_goal(nxt.ad_state)
        horizon = not detected and not is_goal and nxt.ad_state.remaining_steps <= 0
        dead_end = not detected and not is_goal and not horizon and not self.legal_actions(nxt)
        breakdown = rw.transition_reward(True, reached_goal=is_goal, detected=detected, dead_end=dead_end,
                                         horizon_exhausted=horizon)
        reason = ('detected' if detected else 'goal' if is_goal else 'horizon' if horizon else 'dead_end' if dead_end else None)
        return nxt, breakdown['total'], reason is not None, {
            'outcome': kind, 'is_goal': is_goal, 'success': kind == 'success', 'detected': detected, 'dead_end': dead_end,
            'terminal_reason': reason, 'reward_breakdown': breakdown}

    def sampled_transition(self, state, action_id, rng):
        """One uniform draw: success if u < ps, failure if u < ps + pf, otherwise detection."""
        if action_id not in self._params or action_id not in self.legal_actions(state):
            raise ValueError(f'illegal action {action_id!r}: it is masked, the caller must not choose it')
        p = self._params[action_id]
        u = rng.random()
        kind = 'success' if u < p.success_probability else (
            'failure' if u < p.success_probability + p.failure_probability else 'detected')
        return self.outcome(state, action_id, kind)

    def abandon(self, state):
        """No action taken (no legal action, or a policy that stops): no reward."""
        return rw.transition_reward(False)['total'], True
