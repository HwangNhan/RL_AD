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
import math
import statistics

from rladpath.env.goal_a_v3 import adapter, exact
from rladpath.env.goal_a_v3.adapter import v3_edge_key
from rladpath.env.goal_a_v3.model import STOP_ACTION_ID
from rladpath.env.goal_a_v3.training import _RealEdgesOnly
from rladpath.env.reward_reference_fast_eval import FastGoalFilter
from rladpath.training import q_trainer as locked_trainer
from rladpath.training import q_trainer_hybrid as hybrid_trainer
from rladpath.training import q_trainer_staged as staged_trainer

FILTER_C5 = 'c5-fast-goal-filter'                        # reachability keyed by ad_state (the C5 / 615 behaviour)
FILTER_FAILED_AWARE = 'goal-a-v4-failed-aware-goal-filter-v1'
C5_CONTRACT = 'goal-a-v4-demo-q-policy-c5-v1'
DIAGNOSTICS_SCHEMA = 'goal-a-v4-q-diagnostics-v2'   # v2 adds coverage, decision margins, STOP share, checkpoint Q SHA / DP - Q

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

# ------------------------------------------------------------------ training contracts (rl_goal_a_v4_k1_demo_integration_v1)
# K1 is the candidate frozen by the locked development plan of the final technical closure: the C5 hyper-parameters with the
# visit-schedule coefficient 0.5 -> 0.1. The schedule stays 'visit', so the locked trainer's step at the n-th update of a
# (decision state, action) pair is 0.1 / sqrt(n). Inference (action set, untried actions, unseen-state fallback, STOP, ties)
# is the C5 inference unchanged; the reward, environment, probabilities, H = 8 and evaluator are untouched.
K1_CONTRACT = 'goal-a-v4-demo-q-policy-k1-v1'
CONTRACTS[K1_CONTRACT] = dict(_BASE)
REWARD_CONTRACT = 'C5 Frozen'
# configs/grounded_v2_c5_freeze.yaml `hyper_parameters` (tested equal); the only accepted input of resolve_hyperparameters.
C5_FROZEN_HYPERPARAMETERS = {'alpha': 0.5, 'alpha_schedule': 'visit', 'gamma': 1.0, 'epsilon_start': 1.0, 'epsilon_min': 0.4,
                             'epsilon_decay': 0.9999389158169231, 'exploration': 'count_based', 'reverse_episode_replay': True,
                             'reverse_replay_passes': 1}
K1_SOURCE_PLAN = 'outputs/review3/rl_goal_a_v4_final_technical_closure_v1/DEVELOPMENT_PLAN.json'
K1_SOURCE_PLAN_SHA256 = '1a57b4cad0cbeb0e676f7ed737beea77ca86baad1c1f8696ddca3d9f88835706'
_VISIT_COUNT = 'n = number of updates of the (decision state, action) pair so far, counted by the locked trainer'
_TRAINING = {
    C5_CONTRACT: {'policyContract': C5_CONTRACT, 'policyLabel': 'C5 legacy · 0.5/sqrt(n)', 'rewardContract': REWARD_CONTRACT,
                  'rewardLabel': 'C5 Frozen', 'alphaCoefficient': 0.5, 'alphaSchedule': 'visit',
                  'effectiveAlphaFormula': '0.5 / sqrt(visit_count)', 'learningRate': '0.5 / sqrt(visit count)',
                  'visitCount': _VISIT_COUNT, 'episodes': 50000, 'hyperParameterOverrides': {},
                  'validationStatus': 'C5_FROZEN_CONFIGURATION',
                  'validation': 'C5 frozen configuration (the configuration of the 615 registered research runs)'},
    K1_CONTRACT: {'policyContract': K1_CONTRACT, 'policyLabel': 'K1', 'rewardContract': REWARD_CONTRACT,
                  'rewardLabel': 'C5 Frozen', 'alphaCoefficient': 0.1, 'alphaSchedule': 'visit',
                  'effectiveAlphaFormula': '0.1 / sqrt(visit_count)', 'learningRate': '0.1 / sqrt(visit count)',
                  'visitCount': _VISIT_COUNT, 'episodes': 50000, 'hyperParameterOverrides': {'alpha': 0.1},
                  'validationStatus': 'DEVELOPMENT_ONLY_NO_CONFIRMATORY_HOLDOUT',
                  'validation': 'Development-frozen; no fresh confirmatory holdout',
                  'frozenCandidate': 'K1', 'sourcePlan': K1_SOURCE_PLAN, 'sourcePlanSha256': K1_SOURCE_PLAN_SHA256},
}

# K4 Hybrid candidates (rl_goal_a_v4_k4_hybrid_v1, PREREGISTERED_PLAN.json, locked before any run): the C5 hyper-parameters with
# the step-size schedule hybrid-c5-k1-v1, alpha_n = (0.1 + 0.4 / (1 + n / N0)) / sqrt(n) on the same shared update count. They
# are experimental development candidates (not a Demo policy); the inference is the C5 inference unchanged.
K4_SOURCE_PLAN = 'outputs/review3/rl_goal_a_v4_k4_hybrid_v1/PREREGISTERED_PLAN.json'
K4_SOURCE_PLAN_SHA256 = '8a24155a8155e930c9f333f44ba91e6d2626622ef57cfe0ed2c4d76bb7d2863d'
K4_FORMULA = '(0.1 + 0.4 / (1 + n / N0)) / sqrt(n)'
K4_EXPERIMENTAL = {'goal-a-v4-demo-q-policy-exp-k4-a': ('K4-A', 100), 'goal-a-v4-demo-q-policy-exp-k4-b': ('K4-B', 500),
                   'goal-a-v4-demo-q-policy-exp-k4-c': ('K4-C', 2000)}


def _k4_training(contract, candidate, n0, *, label, validation, extra=None):
    return {'policyContract': contract, 'policyLabel': label, 'rewardContract': REWARD_CONTRACT, 'rewardLabel': 'C5 Frozen',
            'alphaSchedule': hybrid_trainer.SCHEDULE, 'transitionN0': n0, 'effectiveAlphaFormula': K4_FORMULA,
            'learningRate': f'(0.1 + 0.4 / (1 + n / N0)) / sqrt(n), N0 = {n0}', 'visitCount': _VISIT_COUNT, 'episodes': 50000,
            'hyperParameterOverrides': {'alpha_schedule': hybrid_trainer.SCHEDULE, 'transition_n0': n0}, 'hyperParameterRemoved': ['alpha'],
            'validationStatus': 'DEVELOPMENT_ONLY_NO_CONFIRMATORY_HOLDOUT', 'validation': validation, 'candidate': candidate,
            'sourcePlan': K4_SOURCE_PLAN, 'sourcePlanSha256': K4_SOURCE_PLAN_SHA256, **(extra or {})}


for _c, (_cand, _n0) in K4_EXPERIMENTAL.items():
    CONTRACTS[_c] = dict(_BASE)
    _TRAINING[_c] = _k4_training(_c, _cand, _n0, label=f'{_cand} Hybrid (experimental)',
                                 validation='Experimental development candidate; not a Demo policy')


# T2 Staged C5 -> K1 (rl_goal_a_v4_t2_staged_v1, PREREGISTERED_PLAN.json): one Q-table for 200,000 episodes, coefficient 0.5 for
# episodes 1-50,000 and 0.1 for 50,001-200,000 on the same shared update count (rladpath.training.q_trainer_staged). An
# experimental development candidate (not a Demo policy); the inference is the C5 inference unchanged.
T2_EXPERIMENTAL = 'goal-a-v4-demo-q-policy-exp-t2-staged'
T2_SOURCE_PLAN = 'outputs/review3/rl_goal_a_v4_t2_staged_v1/PREREGISTERED_PLAN.json'
T2_FORMULA = 'c(e) / sqrt(n); c = 0.5 for episodes 1-50,000, 0.1 for episodes 50,001-200,000'


def _t2_training(contract, *, label, validation, extra=None):
    return {'policyContract': contract, 'policyLabel': label, 'rewardContract': REWARD_CONTRACT, 'rewardLabel': 'C5 Frozen',
            'algorithm': 'tabular Q-learning', 'alphaSchedule': staged_trainer.SCHEDULE,
            'phaseBoundary': staged_trainer.PHASE_BOUNDARY, 'phase1Episodes': staged_trainer.PHASE_BOUNDARY,
            'phase1AlphaCoefficient': staged_trainer.PHASE1_COEFFICIENT, 'phase1Alpha': '0.5/sqrt(n)',
            'phase2Episodes': staged_trainer.TOTAL_EPISODES - staged_trainer.PHASE_BOUNDARY,
            'phase2AlphaCoefficient': staged_trainer.PHASE2_COEFFICIENT, 'phase2Alpha': '0.1/sqrt(n)',
            'totalEpisodes': staged_trainer.TOTAL_EPISODES, 'episodes': staged_trainer.TOTAL_EPISODES,
            'effectiveAlphaFormula': T2_FORMULA,
            'learningRate': 'Phase 1: 0.5 / sqrt(n), episodes 1-50,000; Phase 2: 0.1 / sqrt(n), episodes 50,001-200,000',
            'visitCount': _VISIT_COUNT, 'hyperParameterOverrides': {'alpha_schedule': staged_trainer.SCHEDULE},
            'hyperParameterRemoved': ['alpha'], 'validationStatus': 'DEVELOPMENT_ONLY_NO_CONFIRMATORY_HOLDOUT',
            'validation': validation, 'candidate': 'T2', 'sourcePlan': T2_SOURCE_PLAN, **(extra or {})}


CONTRACTS[T2_EXPERIMENTAL] = dict(_BASE)
_TRAINING[T2_EXPERIMENTAL] = _t2_training(T2_EXPERIMENTAL, label='T2 Staged (experimental)',
                                          validation='Experimental development candidate; not a Demo policy')

# T2 production contract for new Demo jobs (rl_goal_a_v4_t2_engineering_release_v1/RELEASE_DECISION.json): the same frozen T2
# as the experimental contract, released by an engineering decision taken after the results were known. It does not replace
# the pre-registered outcomes (development NO_STAGED_PROMOTION, validation not passed, Demo readiness failed on fallback), it
# is not fresh confirmatory evidence, and it publishes its limitation. The 615 registered runs stay C5.
T2_PRODUCTION_CONTRACT = 'goal-a-v4-demo-q-policy-t2-staged-v1'
T2_RELEASE_RECORD = 'outputs/review3/rl_goal_a_v4_t2_engineering_release_v1/RELEASE_DECISION.json'
CONTRACTS[T2_PRODUCTION_CONTRACT] = dict(_BASE)
_TRAINING[T2_PRODUCTION_CONTRACT] = _t2_training(
    T2_PRODUCTION_CONTRACT, label='T2 Staged', validation='development-frozen, no fresh confirmatory holdout',
    extra={'releaseDecision': 'T2_DEMO_ENGINEERING_RELEASE_WITH_LIMITATION',
           'releaseNote': 'Engineering release decided post-hoc, after the development, validation and Demo results were known; '
                          'not fresh confirmatory evidence; the pre-registered outcomes stand unchanged',
           'knownLimitation': 'Published limitation: on one known Demo dataset the policy falls back on unseen states in 10.7% of '
                              'its decisions (6/56; C5: 3/42 = 7.1%); see ' + T2_RELEASE_RECORD,
           'decisionRecord': T2_RELEASE_RECORD})


def training_contract(contract):
    """A deep copy of the training contract of `contract` (KeyError for a contract without one)."""
    import copy
    return copy.deepcopy(_TRAINING[contract])


def resolve_hyperparameters(contract, frozen):
    """Trainer hyper-parameters of `contract`, as a new dict. `frozen` must be exactly the frozen C5 hyper-parameters (same
    keys, values and types); the input is never mutated. C5 returns a copy; K1 overrides only `alpha` (the visit-schedule
    coefficient) and keeps alpha_schedule 'visit' and every other value."""
    training = _TRAINING[contract]
    if (set(frozen) != set(C5_FROZEN_HYPERPARAMETERS)
            or any(repr(frozen[k]) != repr(v) for k, v in C5_FROZEN_HYPERPARAMETERS.items())):
        raise ValueError('input is not the frozen C5 hyper-parameters')
    resolved = {k: v for k, v in frozen.items() if k not in training.get('hyperParameterRemoved', ())}
    resolved.update(training['hyperParameterOverrides'])
    if training['alphaSchedule'] == hybrid_trainer.SCHEDULE:
        if resolved['alpha_schedule'] != hybrid_trainer.SCHEDULE or resolved['transition_n0'] != training['transitionN0'] or 'alpha' in resolved:
            raise ValueError('resolved hyper-parameters do not match the training contract')
    elif training['alphaSchedule'] == staged_trainer.SCHEDULE:
        if resolved['alpha_schedule'] != staged_trainer.SCHEDULE or 'alpha' in resolved or 'transition_n0' in resolved:
            raise ValueError('resolved hyper-parameters do not match the training contract')
    elif resolved['alpha_schedule'] != 'visit' or resolved['alpha'] != training['alphaCoefficient']:
        raise ValueError('resolved hyper-parameters do not match the training contract')
    return resolved


def effective_alpha(contract, n, *, episode=None):
    """Step size at the n-th update of a (state, action) pair under `contract`. The staged schedule (T2) also needs the
    1-based episode of the update."""
    if n < 1:
        raise ValueError('visit count starts at 1')
    training = _TRAINING[contract]
    if training['alphaSchedule'] == staged_trainer.SCHEDULE:
        if episode is None:
            raise ValueError('the staged schedule needs the episode of the update')
        return staged_trainer.alpha_coefficient_for_episode(episode) / math.sqrt(n)
    if training['alphaSchedule'] == hybrid_trainer.SCHEDULE:
        return hybrid_trainer.hybrid_alpha(n, training['transitionN0'])
    return training['alphaCoefficient'] / math.sqrt(n)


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

    def __init__(self, env, filter_mode=FILTER_C5, on_episode=None):
        adapter.install()
        self._env = env
        self._filter = _filter(env, filter_mode)
        self.filter_mode = _ALIASES.get(filter_mode, filter_mode)
        self.state_visits = collections.Counter()
        self.action_trials = collections.Counter()
        self.ends = collections.Counter()
        self._open = False
        self._last = None
        # progress only (job_progress): every trainer starts each episode with exactly one initial_state() call
        self.episodes_started = 0
        self._on_episode = on_episode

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
        self.episodes_started += 1
        if self._on_episode is not None:
            self._on_episode(self.episodes_started)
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


def train(env, seed, hp, episodes, *, filter_mode=FILTER_C5, checkpoints=(), episode_progress=None):
    """The locked trainer (`training.q_trainer.train_q_learning`, split-v1 streams) on the Demo training view. With
    filter_mode c5 its table is bit-identical to `goal_a_v3.training.train` (C5). Returns (q_table, telemetry).
    episode_progress(n), if given, is called as episode n starts (progress display only; no effect on training)."""
    view = DemoTrainView(env, filter_mode, on_episode=episode_progress)
    snapshots = {}

    def observer(episode, table, info):
        snapshots[episode] = table
    if hp['alpha_schedule'] == staged_trainer.SCHEDULE:     # T2: the staged trainer (one loop, coefficient by episode)
        infos = {}

        def staged_observer(episode, table, info):
            snapshots[episode] = table
            infos[episode] = {**info, 'episodeEnds': dict(view.ends)}   # measurement only: training ends so far
        table, trace = staged_trainer.train_staged(
            view, seed, episodes=episodes, gamma=hp['gamma'], epsilon_start=hp['epsilon_start'], epsilon_min=hp['epsilon_min'],
            epsilon_decay=hp['epsilon_decay'], exploration=hp['exploration'], reverse_episode_replay=hp['reverse_episode_replay'],
            reverse_replay_passes=hp['reverse_replay_passes'], state_representation='decision-v3',
            checkpoint_episodes=sorted(set(checkpoints)), checkpoint_observer=staged_observer if checkpoints else None)
        staged = {k: trace[k] for k in ('trainer_version', 'schedule', 'episodes', 'phases', 'phase_updates', 'online_q_updates',
                                        'replay_q_updates', 'total_q_updates', 'final_epsilon', 'alpha', 'training_seconds')}
        staged['checkpointInfo'] = infos
        return table, {'seed': seed, 'episodes': episodes, 'filterMode': view.filter_mode, 'episodeEnds': view.finish(),
                       'stateVisits': view.state_visits, 'actionTrials': view.action_trials, 'checkpoints': snapshots,
                       'stagedTelemetry': staged}
    if hp['alpha_schedule'] == hybrid_trainer.SCHEDULE:     # K4: the hybrid trainer (the locked trainer has no such schedule)
        table, trace = hybrid_trainer.train_hybrid(
            view, seed, episodes=episodes, alpha=None, gamma=hp['gamma'], epsilon_start=hp['epsilon_start'],
            epsilon_min=hp['epsilon_min'], epsilon_decay=hp['epsilon_decay'], alpha_schedule=hp['alpha_schedule'],
            transition_n0=hp['transition_n0'], exploration=hp['exploration'], reverse_episode_replay=hp['reverse_episode_replay'],
            reverse_replay_passes=hp['reverse_replay_passes'], state_representation='decision-v3',
            checkpoint_episodes=sorted(set(checkpoints)), checkpoint_observer=observer if checkpoints else None)
        return table, {'seed': seed, 'episodes': episodes, 'filterMode': view.filter_mode, 'episodeEnds': view.finish(),
                       'stateVisits': view.state_visits, 'actionTrials': view.action_trials, 'checkpoints': snapshots,
                       'alphaTelemetry': trace['alpha']}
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


def _coverage(env, contract, visits, trials, max_states=200_000):
    """Exact reachable decision states of the task under the training view (every outcome branch, any action), the valid
    state-action pairs there, and how much of that training visited. `exact` is False when the state cap is hit."""
    flt = _filter(env, CONTRACTS[contract]['trainingFilter'])
    seen, stack, valid, exact_ok = {}, [env.initial_state()], 0, True
    while stack:
        s = stack.pop()
        k = env.decision_key(s)
        if k in seen:
            continue
        legal = flt.legal_actions(s) + ([STOP_ACTION_ID] if env.can_stop(s) else [])
        if not legal:
            continue
        if len(seen) >= max_states:
            exact_ok = False
            break
        seen[k] = legal
        valid += len(legal)
        for a in legal:
            if a == STOP_ACTION_ID:
                continue
            for p, kind in env.outcome_distribution(s, a):
                if p:
                    n, _, done, _ = env.outcome(s, a, kind)
                    if not done:
                        stack.append(n)
    visited = [k for k in visits if k in seen]
    pairs = sum(1 for k, legal in seen.items() for a in legal if trials.get((k, a), 0) > 0)
    counts = sorted(visits[k] for k in visited)
    return {'exact': exact_ok, 'reachableDecisionStates': len(seen), 'visitedStates': len(visited),
            'stateCoverage': (len(visited) / len(seen)) if seen else 0.0, 'validStateActionPairs': valid,
            'visitedValidPairs': pairs, 'unvisitedValidPairs': valid - pairs,
            'stateActionCoverage': (pairs / valid) if valid else 0.0,
            'visitsPerState': {'min': counts[0] if counts else 0, 'median': statistics.median(counts) if counts else 0,
                               'max': counts[-1] if counts else 0}}


def diagnostics(env, table, telemetry, choose, *, contract, decision_limit=12, dp_value=None):
    """Compact, measured diagnostics of one trained policy (numbers only, no verdict). `choose` has been evaluated once by
    the caller; its counters are read here, before this function walks the policy itself. Schema DIAGNOSTICS_SCHEMA."""
    from rladpath.training.grounded_telemetry_v2 import q_sha256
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
    margins, ties = [], 0
    for key, (state, prob, action) in reach.items():
        row = table.get(key)
        if row is None:
            unseen_mass += prob
        legal = [a for a in (row or {})]
        if row is not None and len(legal) >= 2:
            top = sorted(row.values(), reverse=True)
            margins.append(top[0] - top[1])
            ties += top[0] == top[1]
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
        checkpoints[str(episode)] = {**m, 'fallbackUnseenState': c.stats['fallback_unseen_state'], 'decisions': c.stats['decisions'],
                                     'fallbackRate': (c.stats['fallback_unseen_state'] / c.stats['decisions']) if c.stats['decisions'] else 0.0,
                                     'qSha256': q_sha256(snap),
                                     'dp_minus_q': None if dp_value is None else dp_value - m['return']}
    ends = telemetry.get('episodeEnds') or {}
    total = stats.get('decisions', 0)
    unseen = stats.get('fallback_unseen_state', 0)
    return {'schema': DIAGNOSTICS_SCHEMA, 'status': 'complete', 'policyContract': contract,
            'coverage': _coverage(env, contract, visits, trials),
            'decisions': {'total': total, 'seenState': total - unseen, 'unseenState': unseen, 'qTies': ties,
                          'marginMin': min(margins) if margins else None,
                          'marginMedian': statistics.median(margins) if margins else None,
                          'note': 'Q margin = best minus runner-up learned Q at policy-reached seen states with >= 2 actions'},
            'stopEpisodeShare': (ends.get('stop', 0) / sum(ends.values())) if ends and sum(ends.values()) else 0.0,
            'dpValue': dp_value, 'filterContract': CONTRACTS[contract]['filter'],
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
