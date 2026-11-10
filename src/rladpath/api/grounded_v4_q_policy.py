"""Demo Q-learning policy layer: one canonical Q policy function per explicit contract, a goal-aware filter that respects
failed_actions, a training wrapper and compact diagnostics.

Reward C5 Frozen, the transition probabilities, the trainers (`training.q_trainer`, `q_trainer_counted`), the evaluator and
the locked research code are used unchanged; nothing here edits, scales or shapes a reward.

C5 freeze text (configs/grounded_v2_c5_freeze.yaml) states the inference as "pilot_v22.q_chooser (greedy Q, smallest-id ties,
smallest legal id for an unknown state), unfiltered GroundedEnv". The code that produced the 615 runs and the Demo
(`env.goal_a_v4.analysis._analyze_task`, the Demo analysis) instead chooses over the *training view*: goal-filtered real
actions plus STOP, with `row.get(a, 0.0)`. Both describe the same greedy rule but a different action set; the 615 runs are not
changed. This module names the code's behaviour `goal-a-v4-demo-q-policy-c5-v1` and reproduces it exactly; any other
behaviour has its own contract name.

The C5 goal filter (`reward_reference_fast_eval.FastGoalFilter`) memoises reachability by `ad_state` only: a successor
counts as goal-reachable even when every path from it needs an edge that already failed (failed edges are never legal
again). `FailedAwareGoalFilter` keys reachability by `(ad_state, failed_actions)` and drops such dead branches.
"""
from __future__ import annotations

import collections
import statistics

from rladpath.env.goal_a_v3 import adapter, exact
from rladpath.env.goal_a_v3.adapter import v3_edge_key
from rladpath.env.goal_a_v3.model import STOP_ACTION_ID
from rladpath.env.goal_a_v3.training import _RealEdgesOnly
from rladpath.env.reward_reference_fast_eval import FastGoalFilter
from rladpath.training import q_trainer as locked_trainer

FILTER_C5 = 'c5-fast-goal-filter'                        # reachability keyed by ad_state (the C5 / 615 behaviour)
FILTER_FAILED_AWARE = 'goal-a-v4-failed-aware-goal-filter-v1'
C5_CONTRACT = 'goal-a-v4-demo-q-policy-c5-v1'

_BASE = {'trainingFilter': FILTER_C5, 'filter': FILTER_C5,
         'actionSource': 'training view: goal-filtered real legal actions (never a failed edge) + STOP when the env allows it',
         'untriedActions': 'zero_default: a legal action without an update has Q = 0.0 (row default)',
         'unseenStateFallback': 'smallest_action_id over the same action set',
         'tieBreak': 'smallest action id', 'stop': 'STOP is a candidate; Q(STOP) is its row value (0.0 if absent)'}
CONTRACTS = {
    C5_CONTRACT: dict(_BASE),
    # experimental contracts evaluated on the locked development set (no reward change; same trainer, same evaluator)
    'goal-a-v4-demo-q-policy-exp-faf': {**_BASE, 'trainingFilter': FILTER_FAILED_AWARE, 'filter': FILTER_FAILED_AWARE},
    'goal-a-v4-demo-q-policy-exp-tried': {**_BASE, 'untriedActions': 'tried_only: only actions sampled at least once in that state'},
    'goal-a-v4-demo-q-policy-exp-faf-tried': {**_BASE, 'trainingFilter': FILTER_FAILED_AWARE, 'filter': FILTER_FAILED_AWARE,
                                              'untriedActions': 'tried_only: only actions sampled at least once in that state'},
    'goal-a-v4-demo-q-policy-exp-stop-fallback': {**_BASE, 'unseenStateFallback': 'stop: STOP when the env allows it, else smallest id'},
    'goal-a-v4-demo-q-policy-exp-myopic-fallback': {**_BASE, 'unseenStateFallback':
        'myopic: highest one-step expected immediate reward over the same action set (no future value, no oracle)'},
}


def _mode(contract, field):
    text = CONTRACTS[contract][field]
    return text.split(':')[0].strip() if field != 'filter' and field != 'trainingFilter' else text


class FailedAwareGoalFilter:
    """Same contract as FastGoalFilter.legal_actions (kept actions, or every real legal action when none is kept), but a
    successor counts as goal-reachable only through edges that have not failed. Memo keyed by (ad_state, failed_actions);
    bounded: cleared when it grows past `max_memo` entries (semantics unchanged, only recomputation)."""

    def __init__(self, env, max_memo=200_000):
        self._env = env
        self._base = env.base_env
        self._reach = {}
        self._max = max_memo

    def can_reach(self, ad_state, failed):
        base = self._base
        if ad_state.remaining_steps <= 0:
            return base.is_goal(ad_state)
        key = (ad_state, failed)
        hit = self._reach.get(key)
        if hit is not None:
            return hit
        if base.is_goal(ad_state):
            result = True
        else:
            result = any(self.can_reach(base.successor(ad_state, a), failed)
                         for a in base.get_available_actions(ad_state) if a not in failed)
        if len(self._reach) >= self._max:
            self._reach.clear()
        self._reach[key] = result
        return result

    def legal_actions(self, state):
        adapter.install()
        legal = self._env.real_legal_actions(state)
        base = self._base
        if state.ad_state.remaining_steps <= 0 or base.is_goal(state.ad_state):
            return legal
        failed = frozenset(state.failed_actions)
        kept = [a for a in legal if self.can_reach(base.successor(state.ad_state, a), failed)]
        return kept if kept else legal


_ALIASES = {'c5': FILTER_C5, 'failed_aware': FILTER_FAILED_AWARE}


def _filter(env, mode):
    mode = _ALIASES.get(mode, mode)
    if mode == FILTER_C5:
        return FastGoalFilter(_RealEdgesOnly(env))
    if mode == FILTER_FAILED_AWARE:
        return FailedAwareGoalFilter(env)
    raise ValueError(mode)


class DemoTrainView:
    """Training view: filtered real actions + STOP (as C5's TrainView), plus measurement-only counters (no effect on the
    trainer): state visits, action trials and how every episode ended (detection separated from other failures)."""

    def __init__(self, env, filter_mode=FILTER_C5):
        adapter.install()
        self._env = env
        self._filter = _filter(env, filter_mode)
        self.filter_mode = _ALIASES.get(filter_mode, filter_mode)
        self.state_visits = collections.Counter()
        self.action_trials = collections.Counter()
        self.ends = collections.Counter()
        self._open = False
        self._last = None

    def __getattr__(self, name):
        return getattr(self._env, name)

    def legal_actions(self, state):
        real = self._filter.legal_actions(state)
        return real + ([STOP_ACTION_ID] if self._env.can_stop(state) else [])

    def _close_open_episode(self):
        if self._open:   # the trainer stopped without a terminal transition: no legal action left, or the step budget
            self.ends['dead_end' if self._last is not None and not self.legal_actions(self._last) else 'horizon'] += 1
        self._open = False

    def initial_state(self):
        self._close_open_episode()
        self._open = True
        self._last = self._env.initial_state()
        return self._last

    def sampled_transition(self, state, action_id, rng):
        key = self._env.decision_key(state)
        self.state_visits[key] += 1
        self.action_trials[(key, action_id)] += 1
        nxt, reward, done, info = self._env.sampled_transition(state, action_id, rng)
        self._last = nxt
        if done:
            self._open = False
            outcome, reason = info.get('outcome'), info.get('terminal_reason')
            self.ends['stop' if outcome == 'voluntary_stop' else 'goal' if info.get('is_goal') else
                      'detected' if info.get('detected') or outcome == 'detected' else
                      reason if reason in ('horizon', 'dead_end') else 'failure_other'] += 1
        return nxt, reward, done, info

    def finish(self):
        self._close_open_episode()
        return {k: self.ends.get(k, 0) for k in ('goal', 'detected', 'failure_other', 'horizon', 'dead_end', 'stop')}


def train(env, seed, hp, episodes, *, filter_mode=FILTER_C5, checkpoints=()):
    """The locked trainer (`training.q_trainer.train_q_learning`, split-v1 streams) on the Demo training view. With
    filter_mode c5 its table is bit-identical to `goal_a_v3.training.train` (C5). Returns (q_table, telemetry)."""
    view = DemoTrainView(env, filter_mode)
    snapshots = {}

    def observer(episode, table, info):
        snapshots[episode] = table
    table, trace = locked_trainer.train_q_learning(
        view, [seed], episodes_per_seed=episodes, alpha=hp['alpha'], gamma=hp['gamma'], epsilon_start=hp['epsilon_start'],
        epsilon_min=hp['epsilon_min'], epsilon_decay=hp['epsilon_decay'], rng_protocol='split-v1',
        alpha_schedule=hp['alpha_schedule'], state_representation='decision-v3', exploration=hp['exploration'],
        reverse_episode_replay=hp['reverse_episode_replay'], reverse_replay_passes=hp['reverse_replay_passes'],
        checkpoint_episodes=sorted(set(checkpoints)) or None, checkpoint_observer=observer if checkpoints else None)
    return table, {'seed': seed, 'episodes': episodes, 'filterMode': view.filter_mode, 'episodeEnds': view.finish(),
                   'stateVisits': view.state_visits, 'actionTrials': view.action_trials, 'checkpoints': snapshots}


class _Chooser:
    def __init__(self, fn, stats):
        self._fn, self.stats = fn, stats

    def __call__(self, state):
        return self._fn(state)


def _myopic_value(env, state, action):
    total = 0.0
    for probability, kind in env.outcome_distribution(state, action):
        if probability:
            _, reward, _, _ = env.outcome(state, action, kind)
            total += probability * reward
    return total


def make_policy(env, table, contract, *, trials=None):
    """The canonical Q policy of `contract`, used for evaluation, graph, hotspot occupancy, remediation, exports and history.
    `trials` (state key, action) -> sampled count is required for tried_only contracts."""
    c = CONTRACTS[contract]
    flt = _filter(env, c['filter'])
    untried = _mode(contract, 'untriedActions')
    fallback = _mode(contract, 'unseenStateFallback')
    if untried == 'tried_only' and trials is None:
        raise ValueError('tried_only contracts need the action trials of training')
    ident = {}
    stats = collections.Counter(decisions=0, fallback_unseen_state=0, fallback_untried_only=0)

    def edge_key(a):
        if a not in ident:
            ident[a] = a
        return ident[a]

    def choose(state):
        legal = flt.legal_actions(state) + ([STOP_ACTION_ID] if env.can_stop(state) else [])
        if not legal:
            return None
        stats['decisions'] += 1
        key = env.decision_key(state)
        row = table.get(key)
        candidates = legal
        if row is not None and untried == 'tried_only':
            candidates = [a for a in legal if a == STOP_ACTION_ID or trials.get((key, a), 0) > 0]
            if not [a for a in candidates if a != STOP_ACTION_ID]:
                stats['fallback_untried_only'] += 1
                row = None
        if row is None:
            stats['fallback_unseen_state'] += 1
            if fallback == 'stop' and STOP_ACTION_ID in legal:
                return STOP_ACTION_ID
            if fallback == 'myopic':
                real = [a for a in legal if a != STOP_ACTION_ID]
                if real:
                    return min(real, key=lambda a: (-_myopic_value(env, state, a), v3_edge_key(a, env.actions_dict[a])))
            return min(legal)
        return min(candidates, key=lambda a: (-row.get(a, 0.0), edge_key(a)))
    return _Chooser(choose, stats)


def _metrics(env, choose):
    m = exact.evaluate(env, choose)
    return {k: m[k] for k in ('return', 'p_goal', 'p_detected', 'expected_real_actions') if k in m}


def diagnostics(env, table, telemetry, choose, *, contract, decision_limit=12):
    """Compact, measured diagnostics of one trained policy (numbers only, no verdict). `choose` has been evaluated once by
    the caller; its counters are read here, before this function walks the policy itself."""
    stats = dict(choose.stats) if hasattr(choose, 'stats') else {}
    trials = telemetry.get('actionTrials') or {}
    visits = telemetry.get('stateVisits') or {}
    q_states = len(table)
    q_pairs = sum(len(r) for r in table.values())
    tried_pairs = sum(1 for (k, a), n in trials.items() if n > 0)
    untried_in_rows = sum(1 for k, r in table.items() for a in r if trials.get((k, a), 0) == 0)
    # decision points reached by the policy (exact reach probability), with Q values and trial counts
    reach, layer = {}, {env.decision_key(env.initial_state()): (env.initial_state(), 1.0)}
    residuals = []
    while layer:
        nxt = {}
        for key, (state, prob) in layer.items():
            action = choose(state)
            reach[key] = (state, reach.get(key, (state, 0.0))[1] + prob, action)
            if action is None or action == STOP_ACTION_ID:
                continue
            row = table.get(key)
            target = 0.0
            for p, kind in env.outcome_distribution(state, action):
                if p == 0.0:
                    continue
                n, r, done, _ = env.outcome(state, action, kind)
                nrow = table.get(env.decision_key(n)) or {}
                target += p * (r if done or not nrow else r + max(nrow.values()))
                if not done:
                    k = env.decision_key(n)
                    prev = nxt.get(k)
                    nxt[k] = (n, (prev[1] if prev else 0.0) + prob * p)
            if row is not None and action in row:
                residuals.append(abs(row[action] - target))
        layer = nxt
    points = []
    unseen_mass = 0.0
    for key, (state, prob, action) in reach.items():
        row = table.get(key)
        if row is None:
            unseen_mass += prob
        legal = [a for a in (row or {})]
        if row is not None and len(legal) >= 2:
            ranked = sorted(row.items(), key=lambda kv: -kv[1])[:4]
            points.append({'reachProbability': prob, 'remainingSteps': state.ad_state.remaining_steps,
                           'failedEdges': len(state.failed_actions), 'chosen': action,
                           'chosenTrials': trials.get((key, action), 0),
                           'topQ': [{'action': a, 'q': q, 'trials': trials.get((key, a), 0)} for a, q in ranked]})
    points.sort(key=lambda p: -p['reachProbability'])
    checkpoints = {}
    for episode, snap in sorted((telemetry.get('checkpoints') or {}).items()):
        c = make_policy(env, snap, contract, trials=trials if _mode(contract, 'untriedActions') == 'tried_only' else None)
        m = _metrics(env, c)
        # str key: the result is digested before and after a JSON round trip (worker vs supervisor); an int key would
        # come back as str and re-sort, so the digest of every new job would never match
        checkpoints[str(episode)] = {**m,'fallbackUnseenState': c.stats['fallback_unseen_state'], 'decisions': c.stats['decisions']}
    return {'policyContract': contract, 'filterContract': CONTRACTS[contract]['filter'],
            'trainingFilterContract': CONTRACTS[contract]['trainingFilter'], 'seed': telemetry.get('seed'),
            'episodes': telemetry.get('episodes'), 'episodeEnds': telemetry.get('episodeEnds'), 'checkpoints': checkpoints,
            'stateVisits': {'distinctStates': len(visits), 'total': sum(visits.values()),
                            'median': statistics.median(visits.values()) if visits else 0},
            'actionTrials': {'distinctPairs': tried_pairs, 'total': sum(trials.values()), 'qTableStates': q_states,
                             'qTablePairs': q_pairs, 'untriedPairsInQRows': untried_in_rows},
            'fallback': {**stats, 'rate': (stats.get('fallback_unseen_state', 0) / stats['decisions']) if stats.get('decisions') else 0.0},
            'unseenStateRate': unseen_mass,
            'decisionPoints': points[:decision_limit],
            'tdErrorSummary': {'note': 'Bellman residual |Q(s,a) - E[r + max Q(s_next)]| of the chosen action at policy-reached '
                                       'states, exact outcome model after training (diagnostics only)',
                               'states': len(residuals), 'mean': statistics.fmean(residuals) if residuals else 0.0,
                               'max': max(residuals) if residuals else 0.0}}
