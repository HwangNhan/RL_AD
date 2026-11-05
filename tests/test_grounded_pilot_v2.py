"""Grounded-v2 pilot v1: locked aggregation (seed -> task -> group per manifest -> manifests -> unweighted groups) and decision
rule; the filter probe does not change training; the goal-aware filter reads no probability; runner refusals."""
import ast
import inspect
import pickle

import pytest

import reward_grounded_v2_pilot as pilot
from rladpath.env import grounded_fixture_v2 as fx
from rladpath.env import grounded_transition_v2 as gt2
from rladpath.env.reward_reference_fast_eval import FastGoalFilter
from rladpath.experiment_v2 import grounded_pilot_summary_v2 as summary
from rladpath.training import grounded_filter_probe_v2 as probe
from rladpath.training import grounded_q_trainer_v2 as gq

HP = {'alpha': 0.5, 'alpha_schedule': 'visit', 'gamma': 1.0, 'epsilon_start': 1.0, 'epsilon_min': 0.4,
      'epsilon_decay': 0.999, 'reverse_episode_replay': True, 'reverse_replay_passes': 1, 'exploration': 'count_based'}
PLAN = {'groups': {1: ['a', 'b'], 2: ['c']}, 'manifest_seeds': [1, 2], 'training_seeds': [1, 2],
        'decision': {'tolerance': 1e-9, 'min_group_wins': 2, 'planned_primary_runs': 12}}


def metrics(ret, p_goal=0.5, p_det=0.1, actions=3.0):
    return {'return': ret, 'p_goal': p_goal, 'p_detected': p_det, 'expected_actions': actions}


def rows(q_return, stop_return, q_extra=None, drop=None, violate=False):
    q, base = [], []
    for m in PLAN['manifest_seeds']:
        for t in ('a', 'b', 'c'):
            for s in PLAN['training_seeds']:
                if drop == (m, t, s):
                    continue
                q.append({'kind': 'q', 'variant': 'q_goal_aware_filtered', 'manifest_seed': m, 'entry': t, 'seed': s,
                          'status': 'complete', **metrics(q_return[t], **(q_extra or {})), 'train_seconds': 10.0,
                          'cold_latency_seconds': 0.01, 'serving_peak_bytes': 1000,
                          'invariants': {'identity': True, 'not_above_dp': not violate}})
            base.append({'kind': 'base', 'manifest_seed': m, 'entry': t, 'status': 'complete', 'invariants': {'ok': True},
                         'dp': metrics(100.0), 'dijkstra_fallback': metrics(stop_return[t] - 1),
                         'dijkstra_stop': {**metrics(stop_return[t]), 'cold_latency_seconds': 0.5, 'serving_peak_bytes': 5000},
                         'greedy': {**metrics(stop_return[t] - 2), 'cold_latency_seconds': 0.1, 'serving_peak_bytes': 2000}})
    return q, base


def test_groups_are_weighted_equally_not_by_their_number_of_tasks():
    q, base = rows({'a': 60.0, 'b': 60.0, 'c': 38.0}, {'a': 50.0, 'b': 50.0, 'c': 50.0})
    out = summary.decide(q, base, PLAN)
    # plain mean over tasks: (10 + 10 - 12) / 3 > 0, but over groups: (10 - 12) / 2 = -1
    assert out['overall_return_difference'] == pytest.approx(-1.0)
    assert out['decision'] == 'NO_OVERALL_RETURN_WIN' and out['group_wins'] == 1


def test_win_needs_a_positive_overall_difference_and_enough_group_wins():
    q, base = rows({'a': 55.0, 'b': 55.0, 'c': 51.0}, {'a': 50.0, 'b': 50.0, 'c': 50.0})
    out = summary.decide(q, base, PLAN)
    assert out['decision'] == 'Q_WINS_OVERALL_RETURN' and out['group_wins'] == 2 and out['secondary_sentences'] == []


def test_an_exact_tie_is_not_a_group_win():
    q, base = rows({'a': 55.0, 'b': 55.0, 'c': 50.0}, {'a': 50.0, 'b': 50.0, 'c': 50.0})
    out = summary.decide(q, base, PLAN)
    assert out['group_wins'] == 1 and out['group_ties'] == 1 and out['decision'] == 'NO_OVERALL_RETURN_WIN'


def test_a_missing_run_makes_it_inconclusive():
    q, base = rows({'a': 55.0, 'b': 55.0, 'c': 51.0}, {'a': 50.0, 'b': 50.0, 'c': 50.0}, drop=(2, 'c', 2))
    out = summary.decide(q, base, PLAN)
    assert out['decision'] == 'INCONCLUSIVE' and out['valid_primary_runs'] == 11


def test_a_dp_timeout_makes_it_inconclusive():
    q, base = rows({'a': 55.0, 'b': 55.0, 'c': 51.0}, {'a': 50.0, 'b': 50.0, 'c': 50.0})
    base[0]['status'] = 'inconclusive'
    assert summary.decide(q, base, PLAN)['decision'] == 'INCONCLUSIVE'


def test_an_invariant_violation_stops_everything():
    q, base = rows({'a': 55.0, 'b': 55.0, 'c': 51.0}, {'a': 50.0, 'b': 50.0, 'c': 50.0}, violate=True)
    assert summary.decide(q, base, PLAN)['decision'] == 'STOPPED_INVARIANT_VIOLATION'


def test_a_secondary_win_without_the_primary_win_uses_the_fixed_sentence():
    q, base = rows({'a': 40.0, 'b': 40.0, 'c': 40.0}, {'a': 50.0, 'b': 50.0, 'c': 50.0}, q_extra={'p_goal': 0.9})
    out = summary.decide(q, base, PLAN)
    assert out['decision'] == 'NO_OVERALL_RETURN_WIN'
    assert 'Q thắng ở metric p_goal nhưng không thắng expected return.' in out['secondary_sentences']
    assert 'Q thắng ở metric inference_latency nhưng không thắng expected return.' in out['secondary_sentences']


def test_win_counts_against_greedy_and_fallback():
    q, base = rows({'a': 49.5, 'b': 49.5, 'c': 49.5}, {'a': 50.0, 'b': 50.0, 'c': 50.0})
    out = summary.decide(q, base, PLAN)
    assert out['tasks_q_wins_return'] == {'greedy': 3, 'dijkstra_fallback': 3, 'dijkstra_stop': 0}
    assert out['groups_q_wins_return'] == {'greedy': 2, 'dijkstra_fallback': 2, 'dijkstra_stop': 0}


# ---- filter probe ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize('filtered', [True, False])
def test_probe_does_not_change_the_trained_q_table(filtered):
    plain = gq.train(fx.make_env(horizon=3), 1, HP, 400, filtered=filtered)[0]
    with probe.instrumented() as views:
        probed, tel = gq.train(fx.make_env(horizon=3), 1, HP, 400, filtered=filtered)
    assert pickle.dumps(plain, protocol=4) == pickle.dumps(probed, protocol=4)
    report = views[-1].finish()
    assert report['episodes'] == 400 and report['decision_calls'] >= tel['environment_steps']
    assert report['legal_after'] <= report['legal_before'] and 0.0 <= report['p_episode_with_kept_one'] <= 1.0
    assert gq.TrainView is probe.BaseView


def test_probe_counts_a_state_where_the_filter_keeps_one_action():
    with probe.instrumented() as views:
        gq.train(fx.make_env(horizon=2), 1, HP, 200, filtered=True)
    report = views[-1].finish()
    assert report['kept_one_calls'] > 0 and report['episodes_with_kept_one'] > 0


def reachable_states(env):
    seen, frontier = [], [env.initial_state()]
    while frontier:
        state = frontier.pop()
        seen.append(state)
        for a in env.legal_actions(state):
            for _, kind in env.outcome_distribution(state, a):
                nxt, _, done, _ = env.outcome(state, a, kind)
                if not done:
                    frontier.append(nxt)
    return seen


def test_goal_aware_filter_offers_the_same_actions_under_different_probabilities():
    other = gt2.explicit_manifest(fx.actions(), {'a1': (0.0, 0.2), 'a2': (0.2, 0.0), 'a3': (0.1, 0.1)})
    env_a, env_b = fx.make_env(horizon=3), fx.make_env(horizon=3, manifest=other)
    filt_a, filt_b = FastGoalFilter(env_a), FastGoalFilter(env_b)
    states = reachable_states(env_a)
    assert len(states) > 3
    assert all(filt_a.legal_actions(s) == filt_b.legal_actions(s) for s in states)


def test_goal_aware_filter_source_reads_no_probability_dp_or_baseline():
    names = {n.attr if isinstance(n, ast.Attribute) else n.id for n in ast.walk(ast.parse(inspect.getsource(FastGoalFilter)))
             if isinstance(n, (ast.Attribute, ast.Name))}
    forbidden = {'get_action_params', 'success_probability', 'failure_probability', 'detection_probability',
                 'outcome_distribution', 'manifest_sha256', 'solve', 'plan_static_path', 'greedy_chooser'}
    assert not names & forbidden
    assert {'get_available_actions', 'is_goal', 'remaining_steps', 'legal_actions'} <= names


# ---- runner refusals ------------------------------------------------------------------------------------------------------
RUN_PLAN = {'manifest_seeds': [20261104, 20261105, 20261106], 'groups': pilot.GROUPS, 'training_seeds': [1, 2, 3, 4, 5],
            'ablation': {'manifest_seed': 20261104, 'seed': 1}}


def test_runner_constants_match_the_brief():
    assert pilot.MANIFEST_SEEDS == [20261104, 20261105, 20261106] and pilot.TRAINING_SEEDS == [1, 2, 3, 4, 5]
    assert len(pilot.all_tails()) == 15 and len(pilot.GROUPS) == 8
    assert pilot.ABLATION == {'manifest_seed': 20261104, 'seed': 1}


@pytest.mark.parametrize('phase,mseed,tail,seeds,match', [
    ('q', 20261104, '1026', [101], 'seeds 101-105'),
    ('q', 20261104, '1026', [6], 'seed outside'),
    ('q', 20261104, '9999', [1], 'entry outside'),
    ('q', 20261107, '1026', [1], 'manifest seed outside'),
    ('ablation', 20261105, '1026', [1], 'registered manifest'),
    ('ablation', 20261104, '1026', [2], 'seed outside'),
    ('tune', 20261104, '1026', [1], 'unknown phase')])
def test_runner_refuses_jobs_outside_the_plan(phase, mseed, tail, seeds, match):
    with pytest.raises(SystemExit, match=match):
        pilot.check_job(RUN_PLAN, phase, mseed, tail, seeds)
