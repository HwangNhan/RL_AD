"""C5 wrapper preserving the v3 STOP option through goal filtering."""

from rladpath.env.reward_reference_fast_eval import FastGoalFilter
from rladpath.training import q_trainer_counted

from . import adapter
from .model import STOP_ACTION_ID


class _RealEdgesOnly:
    def __init__(self, env):
        self._env = env

    def __getattr__(self, name):
        return getattr(self._env, name)

    def legal_actions(self, state):
        return self._env.real_legal_actions(state)


class TrainView:
    def __init__(self, env, filtered=True):
        self._env = env
        adapter.install()
        self._filter = FastGoalFilter(_RealEdgesOnly(env)) if filtered else None
        self.outcomes = {'success': 0, 'failure': 0, 'detected': 0, 'voluntary_stop': 0}

    def __getattr__(self, name):
        return getattr(self._env, name)

    def legal_actions(self, state):
        real = self._filter.legal_actions(state) if self._filter else self._env.real_legal_actions(state)
        return real + ([STOP_ACTION_ID] if self._env.can_stop(state) else [])

    def sampled_transition(self, state, action_id, rng):
        result = self._env.sampled_transition(state, action_id, rng)
        self.outcomes[result[3]['outcome']] += 1
        return result


def train(env, seed, hp, episodes, filtered=True):
    view = TrainView(env, filtered)
    table, telemetry = q_trainer_counted.train(view, seed, hp, episodes, counter_mode='c5_shared')
    telemetry['sampled_outcomes'] = dict(view.outcomes)
    return table, telemetry
