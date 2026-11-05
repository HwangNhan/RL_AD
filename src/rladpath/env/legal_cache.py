"""Memoised `SecurityAwareEnv.legal_actions` for the exact DP and training (R3).

`SecurityAwareEnv.legal_actions` (protected, unchanged) rebuilds the list on every call: it asks the base environment for the
available actions and looks up every one's parameters to drop non-retryable failures. The DP's `outcome` calls it once per outcome
of every action of every state; measured on an ad_r3 task (H = 3, 4 164 decision states) this was 83% of DP time (558 016 calls,
240 million parameter look-ups).

Its result depends only on `state.ad_state` and on which NON-retryable actions are in `state.failed_actions` (a retryable failure
never removes an action). `fast_legal_actions()` caches the result per environment under exactly that key, for the duration of a
`with` block. Same lists as the protected method (tests/test_legal_cache.py). An environment's action set and parameters are fixed
after construction, so the cache cannot go stale.
"""
from __future__ import annotations

from contextlib import contextmanager

from rladpath.env.security_aware_env import SecurityAwareEnv

MAX_ENTRIES = 500_000


def _blocking(env, failed):
    return frozenset(a for a in failed if not env.get_action_params(a).retryable)


def legal_actions(self, state):
    cache = self.__dict__.setdefault('_r3_legal_cache', {})
    key = (state.ad_state, _blocking(self, state.failed_actions))
    cached = cache.get(key)
    if cached is None:
        cached = tuple(ORIGINAL['legal_actions'](self, state))
        if len(cache) < MAX_ENTRIES:
            cache[key] = cached
    return list(cached)


ORIGINAL = {}


@contextmanager
def fast_legal_actions():
    ORIGINAL['legal_actions'] = SecurityAwareEnv.__dict__['legal_actions']
    SecurityAwareEnv.legal_actions = legal_actions
    try:
        yield
    finally:
        SecurityAwareEnv.legal_actions = ORIGINAL.pop('legal_actions')
