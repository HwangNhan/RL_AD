"""Telemetry replay v1 of q_goal_aware_filtered (grounded-v2). Measurement only; the trainers are unchanged.

Training paths (both on grounded_q_trainer_v2.TrainView(env, filtered=True), the pilot's training view):
* `train_recorded`  - q_trainer_counted.train (counter_mode c5_shared), exactly what grounded_q_trainer_v2.train runs in the
                      pilot, but keeping the trainer's full telemetry (state_visits, action_trials, lr_counts) that the pilot
                      discarded, through `RecordingView`, which only counts calls and returns the parent's results unchanged;
* `train_checkpointed` - the original locked q_trainer.train_q_learning with its own checkpoint_observer (deep copies of the
                      Q-table at the given episodes, kept in memory only). Same algorithm and RNG streams (split-v1); the
                      runner asserts its final Q-table has the same SHA-256 as `train_recorded`.
Nothing here imports or calls a DP / baseline; diagnosis functions take DP values as callables AFTER training.

Diagnosis (exact, no sampling):
* `policy_states`    - decision states reached by a deterministic policy with their reach probability;
* `hit_probability`  - P(an evaluation episode meets at least one state satisfying `flag`);
* performance-difference identity: V*(s0) - V^pi(s0) = sum_s d^pi(s) * (V*(s) - Q*(s, pi(s))) over decision states,
  checked by the runner against the exact returns.
"""
from __future__ import annotations

import copy
import pickle

from rladpath.training import grounded_q_trainer_v2 as gq
from rladpath.training import q_trainer as locked_trainer
from rladpath.training import q_trainer_counted as qc

CHECKPOINTS = (1000, 5000, 10000, 25000, 50000)


class RecordingView(gq.TrainView):
    """TrainView that also counts distinct decision states / state-action pairs up to each checkpoint episode."""

    def __init__(self, env, filtered=True, checkpoints=CHECKPOINTS):
        super().__init__(env, filtered)
        self.checkpoints = set(checkpoints)
        self.episodes = 0
        self.states, self.pairs = set(), set()
        self.snapshots = {}

    def _snapshot(self):
        if self.episodes in self.checkpoints:
            self.snapshots[self.episodes] = {'decision_states_seen': len(self.states), 'state_actions_tried': len(self.pairs)}

    def initial_state(self):
        self._snapshot()
        self.episodes += 1
        return self._env.initial_state()

    def sampled_transition(self, state, action_id, rng):
        key = self._env.decision_key(state)
        self.states.add(key)
        self.pairs.add((key, action_id))
        return super().sampled_transition(state, action_id, rng)

    def finish(self):
        self._snapshot()
        return self.snapshots


def q_sha256(q_table):
    import hashlib
    return hashlib.sha256(pickle.dumps(q_table, protocol=4)).hexdigest()


def train_recorded(env, seed, hp, episodes, checkpoints=CHECKPOINTS):
    """(q_table, full counted-v1 telemetry, checkpoint state/pair counts, sampled outcome counts)."""
    view = RecordingView(env, True, checkpoints)
    q, tel = qc.train(view, seed, hp, episodes, counter_mode='c5_shared')
    return q, tel, view.finish(), dict(view.outcomes)


def train_checkpointed(env, seed, hp, episodes, checkpoints=CHECKPOINTS):
    """Locked q_trainer.train_q_learning with deep copies of the Q-table at `checkpoints` (memory only)."""
    copies = {}

    def observer(episode, table, info):
        if episode in checkpoints:
            copies[episode] = table

    view = gq.TrainView(env, True)
    q, trace = locked_trainer.train_q_learning(
        view, [seed], episodes_per_seed=episodes, alpha=hp['alpha'], gamma=hp['gamma'], epsilon_start=hp['epsilon_start'],
        epsilon_min=hp['epsilon_min'], epsilon_decay=hp['epsilon_decay'], rng_protocol='split-v1',
        alpha_schedule=hp['alpha_schedule'], state_representation='decision-v3', exploration=hp['exploration'],
        reverse_episode_replay=hp['reverse_episode_replay'], reverse_replay_passes=hp['reverse_replay_passes'],
        checkpoint_episodes=list(checkpoints), checkpoint_observer=observer)
    return q, copies, trace


def episode_outcomes(returns, horizon):
    """Classify episode returns: goal in [100-H, 99], detected in [-(H+50), -51], otherwise neither (|return| <= H)."""
    goal = sum(1 for r in returns if r >= 100 - horizon)
    detected = sum(1 for r in returns if r <= -51)
    return goal, detected


def policy_states(env, choose):
    """{decision key: (state, reach probability)} for every state a deterministic policy reaches with a legal action."""
    out, layer = {}, {env.decision_key(env.initial_state()): (env.initial_state(), 1.0)}
    while layer:
        nxt_layer = {}
        for key, (state, prob) in layer.items():
            if not env.legal_actions(state):
                continue
            out[key] = (state, out.get(key, (state, 0.0))[1] + prob)
            action = choose(state)
            if action is None or action not in env.legal_actions(state):
                continue
            for p, kind in env.outcome_distribution(state, action):
                if p == 0.0:
                    continue
                nxt, _, done, _ = env.outcome(state, action, kind)
                if not done:
                    k = env.decision_key(nxt)
                    prev = nxt_layer.get(k)
                    nxt_layer[k] = (nxt, (prev[1] if prev else 0.0) + prob * p)
        layer = nxt_layer
    return out


def hit_probability(env, choose, flag):
    """P(the policy's episode reaches at least one decision state with flag(state) True)."""
    memo = {}

    def hit(state):
        key = env.decision_key(state)
        if key in memo:
            return memo[key]
        legal = env.legal_actions(state)
        if not legal:
            memo[key] = 0.0
            return 0.0
        if flag(state):
            memo[key] = 1.0
            return 1.0
        action = choose(state)
        total = 0.0
        if action is not None and action in legal:
            for p, kind in env.outcome_distribution(state, action):
                if p == 0.0:
                    continue
                nxt, _, done, _ = env.outcome(state, action, kind)
                if not done:
                    total += p * hit(nxt)
        memo[key] = total
        return total

    return hit(env.initial_state())


def copy_rows(q_table, keys):
    return {k: copy.deepcopy(q_table[k]) for k in keys if k in q_table}
