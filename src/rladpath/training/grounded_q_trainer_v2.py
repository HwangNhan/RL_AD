"""Q-learning on reward_profile_rigaki_goel_v1: the counted-v1 trainer (`q_trainer_counted`, c5_shared, unchanged) on GroundedEnv.

The trainer only sees `TrainView`: initial_state, max_steps, is_goal, legal_actions, decision_key and sampled_transition of
the GroundedEnv. Outcomes are SAMPLED from the shared manifest (one draw per action execution). The decision key holds
remaining_steps (in the AD state key) and the full set of failed edges. Nothing here imports the DP / evaluators or reads a
Dijkstra path, a DP value or an optimal action.

filtered=True: legal actions pass the goal-reachability filter (FastGoalFilter, the same filter as C5's FastTrainEnv): an
action is offered only if the goal stays reachable by graph edges within the remaining steps (structural, ignores
probabilities and failures; all legal actions if none passes). filtered=False offers every legal action.
"""
from __future__ import annotations

from rladpath.env.grounded_transition_v2 import GroundedEnv
from rladpath.env.reward_reference_fast_eval import FastGoalFilter
from rladpath.training import q_trainer_counted as qc


class TrainView:
    def __init__(self, env, filtered):
        self._env = env
        self._filter = FastGoalFilter(env) if filtered else None
        self.filtered = filtered
        self.outcomes = {'success': 0, 'failure': 0, 'detected': 0}

    def __getattr__(self, name):
        return getattr(self._env, name)

    def legal_actions(self, state):
        return self._filter.legal_actions(state) if self._filter is not None else self._env.legal_actions(state)

    def sampled_transition(self, state, action_id, rng):
        result = self._env.sampled_transition(state, action_id, rng)
        self.outcomes[result[3]['outcome']] += 1
        return result


def train(env, seed, hp, episodes, filtered=True, expected_manifest_sha256=None):
    """(q_table, compact telemetry). Detections end an episode with the trainer's end reason 'terminal_failure'."""
    if not isinstance(env, GroundedEnv):
        raise TypeError('grounded_q_trainer_v2 trains on GroundedEnv only')
    if expected_manifest_sha256 is not None and env.manifest_sha256 != expected_manifest_sha256:
        raise ValueError('env manifest does not match the expected manifest')
    view = TrainView(env, filtered)
    q, tel = qc.train(view, seed, hp, episodes, counter_mode='c5_shared')
    compact = {k: v for k, v in tel.items() if not isinstance(v, (dict, list)) and not hasattr(v, 'items')}
    compact['episode_end_reasons'] = dict(tel['episode_end_reasons'])
    compact['sampled_outcomes'] = dict(view.outcomes)
    compact['filtered'] = filtered
    compact['manifest_sha256'] = env.manifest_sha256
    return q, compact
