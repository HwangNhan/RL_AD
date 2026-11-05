"""Measurement-only probe of the goal-aware reachability filter during grounded-v2 Q-learning (pilot v1).

`instrumented()` swaps `grounded_q_trainer_v2.TrainView` for `ProbeTrainView` for the duration of a `with` block (the module
file is not edited). ProbeTrainView returns exactly what TrainView returns and draws no random number, so the trained Q-table
is bit-identical (tests/test_grounded_pilot_v2.py). It records, at the trainer's DECISION calls (the trainer also calls
legal_actions on every next state; those calls are timed but not counted as decisions):
* decision_calls, distinct_states (decision keys), legal_before / legal_after (summed over decision calls; legal_before is the
  unfiltered legal count, looked up once per decision key and cached), kept_one_calls (the filter offered exactly one action);
* episodes, episodes_with_kept_one (an episode met at least one decision state where exactly one action was offered);
* filter_seconds: wall time inside the filtered legal_actions calls (decision and next-state calls; includes the base
  legality check the filter starts from).
"""
from __future__ import annotations

from contextlib import contextmanager
from time import perf_counter

from rladpath.training import grounded_q_trainer_v2 as gq

BaseView = gq.TrainView


class ProbeTrainView(BaseView):
    def __init__(self, env, filtered):
        super().__init__(env, filtered)
        self.probe = {'decision_calls': 0, 'next_state_calls': 0, 'distinct_states': 0, 'legal_before': 0, 'legal_after': 0,
                      'kept_one_calls': 0, 'episodes': 0, 'episodes_with_kept_one': 0, 'filter_seconds': 0.0}
        self._before = {}
        self._next_is_prime = False
        self._episode_kept_one = False

    def _close_episode(self):
        if self.probe['episodes'] and self._episode_kept_one:
            self.probe['episodes_with_kept_one'] += 1
        self._episode_kept_one = False

    def initial_state(self):
        self._close_episode()
        self.probe['episodes'] += 1
        self._next_is_prime = False
        return self._env.initial_state()

    def legal_actions(self, state):
        started = perf_counter()
        offered = super().legal_actions(state)
        self.probe['filter_seconds'] += perf_counter() - started
        if self._next_is_prime:
            self._next_is_prime = False
            self.probe['next_state_calls'] += 1
            return offered
        key = self._env.decision_key(state)
        before = self._before.get(key)
        if before is None:
            before = self._before[key] = len(self._env.legal_actions(state))
        self.probe['decision_calls'] += 1
        self.probe['legal_before'] += before
        self.probe['legal_after'] += len(offered)
        if len(offered) == 1:
            self.probe['kept_one_calls'] += 1
            self._episode_kept_one = True
        return offered

    def sampled_transition(self, state, action_id, rng):
        result = super().sampled_transition(state, action_id, rng)
        self._next_is_prime = True
        return result

    def finish(self):
        self._close_episode()
        self._episode_kept_one = False
        p = dict(self.probe)
        p['distinct_states'] = len(self._before)
        p['removed_fraction'] = 1.0 - p['legal_after'] / p['legal_before'] if p['legal_before'] else 0.0
        p['p_episode_with_kept_one'] = p['episodes_with_kept_one'] / p['episodes'] if p['episodes'] else 0.0
        return p


@contextmanager
def instrumented():
    """Within the block, grounded_q_trainer_v2.train builds a ProbeTrainView; the yielded list receives each view."""
    views = []

    class Recording(ProbeTrainView):
        def __init__(self, env, filtered):
            super().__init__(env, filtered)
            views.append(self)

    original = gq.TrainView
    gq.TrainView = Recording
    try:
        yield views
    finally:
        gq.TrainView = original
