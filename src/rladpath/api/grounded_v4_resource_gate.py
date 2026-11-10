"""Resource feasibility gate for Demo jobs (contract goal-a-v4-resource-gate-v1).

The worker builds the registered task with `env.goal_a_v4.mdp.build_research_task`: goal slice -> FULL_PROFILE -> shortest
witness -> full witness replay -> `universe(probe, 8)` (hard cap 2,000,000 states) -> manifest, then exact DP, Q training,
exact evaluation and verification. A pair whose witness is short can still have a FULL_PROFILE universe of millions of
states (job 63931dc: 2,000,007 states, ~100 s, 2.1 GB before training started). The old API preflight only checked the slice
witness, so it accepted such pairs.

This gate runs the SAME calls as `build_research_task` up to `universe`, on the same facts, entry, target, H = 8 and
FULL_PROFILE, but with the versioned operational budget below. A pass means the worker's own universe call stays under the
budget (the computation is identical; only the cap is lower). It never trains, evaluates, solves, reads a reward, a Q table
or an outcome, and never creates a job.

The budget is an operational limit of the interactive Demo (one exact four-method comparison must finish in minutes on a
laptop); it is not a scientific limit and does not change the model, H or any locked research code.
"""
from __future__ import annotations

import hashlib
import json
import time

import psutil

from rladpath.env.goal_a_v3.model import MAX_UNIVERSE_STATES, SpaceExplosion, universe
from rladpath.env.goal_a_v4.mdp import shortest_witness
from rladpath.env.goal_a_v4.slice import build_goal_slice, replay_full_witness
from rladpath.env.goal_a_v4.task_profiles import FULL_PROFILE, apply_profile

RESOURCE_GATE_CONTRACT = 'goal-a-v4-resource-gate-v1'
HORIZON = 8
OK, EXCEEDED, UNKNOWN, NOT_TRAINABLE = 'RESOURCE_OK', 'RESOURCE_LIMIT_EXCEEDED', 'RESOURCE_UNKNOWN', 'RESOURCE_NOT_TRAINABLE'
# Calibration (outputs/review3/rl_goal_a_v4_selector_qpolicy_fix_v1/logs/calibration_*.jsonl): the 41 registered ADSynth
# entries have FULL_PROFILE universes of 5-1,340 states (exact DP <= ~10 s); computer-entry pairs of a large upload exceed
# 100,000 states within 5-7 s; job 63931dc reached 2,000,007 states.
BUDGET = {
    'budgetVersion': 'demo-operational-budget-v1',
    'maxUniverseStates': 2_000,
    'maxUniverseActions': 200,
    'timeLimitSeconds': 20.0,
    'memoryLimitBytes': 512 * 2**20,
    'hardCapStates': MAX_UNIVERSE_STATES,
    'meaning': ('operational limit of the interactive Demo: one exact four-method comparison job must finish in minutes on a '
                'laptop; not a scientific limit — the model, H = 8 and the locked research code are unchanged'),
}
_CHECK_EVERY = 64


class _Stop(Exception):
    def __init__(self, stage, status):
        super().__init__(stage)
        self.stage, self.status = stage, status


class _Guard:
    """Proxy of the profiled base handed to `universe`: identical answers, plus time / cancel / memory checks."""

    def __init__(self, base, *, deadline, clock, cancel, rss, rss0, memory_limit):
        self._base, self._deadline, self._clock, self._cancel = base, deadline, clock, cancel
        self._rss, self._rss0, self._memory_limit = rss, rss0, memory_limit
        self.calls = 0
        self.rss_peak_delta = 0

    def __getattr__(self, name):
        return getattr(self._base, name)

    def get_available_actions(self, state):
        self.calls += 1
        if self.calls % _CHECK_EVERY == 1:
            if self._cancel is not None and self._cancel.is_set():
                raise _Stop('cancelled', UNKNOWN)
            if self._clock() > self._deadline:
                raise _Stop('time_limit', EXCEEDED)
            delta = self._rss() - self._rss0
            self.rss_peak_delta = max(self.rss_peak_delta, delta)
            if delta > self._memory_limit:
                raise _Stop('memory_limit', EXCEEDED)
        return self._base.get_available_actions(state)


def _process_rss():
    return psutil.Process().memory_info().rss


def check_task(facts, entry, target, *, budget=None, cancel=None, clock=time.monotonic, rss=_process_rss):
    """Run the worker's task build up to the FULL_PROFILE universe under the operational budget."""
    budget = budget or BUDGET
    started = clock()
    rss0 = rss()
    out = {'resourceGateContract': RESOURCE_GATE_CONTRACT, 'budgetVersion': budget['budgetVersion'], 'horizon': HORIZON,
           'profile': FULL_PROFILE, 'stateLimit': budget['maxUniverseStates'], 'actionLimit': budget['maxUniverseActions'],
           'timeLimitSeconds': budget['timeLimitSeconds'], 'memoryLimitBytes': budget['memoryLimitBytes'],
           'observedStates': None, 'observedStatesLowerBound': None, 'observedActions': None, 'dStar': None, 'exact': False}

    def done(status, stage, **extra):
        return {**out, **extra, 'status': status, 'stage': stage, 'trainable': status == OK,
                'seconds': round(max(0.0, clock() - started), 3)}
    try:
        sliced, _ = build_goal_slice(facts, entry, target, HORIZON)
        probe = apply_profile(sliced, FULL_PROFILE)
        witness, _ = shortest_witness(probe, HORIZON)
    except SpaceExplosion:
        return done(EXCEEDED, 'full_profile_witness')
    except (RuntimeError, ValueError):
        return done(NOT_TRAINABLE, 'goal_slice')
    if witness is None or len(witness) == 0:
        return done(NOT_TRAINABLE, 'full_profile_witness', dStar=None if witness is None else 0)
    replay_full_witness(facts, entry, target, HORIZON, witness)
    guard = _Guard(probe, deadline=started + budget['timeLimitSeconds'], clock=clock, cancel=cancel, rss=rss, rss0=rss0,
                   memory_limit=budget['memoryLimitBytes'])
    try:
        actions, states = universe(guard, HORIZON, max_states=budget['maxUniverseStates'], max_actions=budget['maxUniverseActions'])
    except SpaceExplosion as error:
        observed = [int(x) for x in str(error).replace(',', ' ').split() if x.isdigit()]
        return done(EXCEEDED, 'full_profile_universe', dStar=len(witness), rssDeltaBytes=guard.rss_peak_delta,
                    observedStatesLowerBound=observed[0] if observed else None,
                    observedActions=observed[1] if len(observed) > 1 else None)
    except _Stop as stop:
        return done(stop.status, stop.stage, dStar=len(witness), rssDeltaBytes=guard.rss_peak_delta)
    return done(OK, 'full_profile_universe', dStar=len(witness), observedStates=states, observedStatesLowerBound=states,
                observedActions=len(actions), exact=True, rssDeltaBytes=guard.rss_peak_delta)


def structured_error(gate):
    """HTTP 409 detail of a refused task: limits and observations only — no traceback, no path."""
    keys = ('stage', 'observedStatesLowerBound', 'observedActions', 'stateLimit', 'actionLimit', 'timeLimitSeconds',
            'memoryLimitBytes', 'resourceGateContract', 'budgetVersion', 'status', 'dStar')
    return {'code': 'RESOURCE_LIMIT_EXCEEDED', 'trainable': False, 'trainingStarted': False,
            'message': 'This task exceeds the exact-comparison resource budget of the Demo; it was not started.',
            **{k: gate.get(k) for k in keys}}


def gate_cache_key(*, dataset_sha256, entry, target, task_identity, horizon, profile, model_digest, selector_contract,
                   gate_contract, budget_version):
    body = {'dataset_sha256': dataset_sha256, 'entry': entry, 'target': target, 'task_identity': task_identity,
            'horizon': horizon, 'profile': profile, 'model_digest': model_digest, 'selector_contract': selector_contract,
            'gate_contract': gate_contract, 'budget_version': budget_version}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(',', ':')).encode('utf8')).hexdigest()
