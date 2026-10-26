import copy
import statistics
import json
import pytest
from rladpath.training.security_model import encode_model, decode_model
from rladpath.training.state_keys import decision_key
from dataclasses import replace
import random
from rladpath.training.verified_experiment import canonical_benchmark
from rladpath.actions.action_model import build_action_candidates
from rladpath.review2 import evaluate_candidates
from rladpath.planning import plan

from rladpath.benchmark.security_aware_benchmark import create_security_aware_benchmark_graph
from rladpath.env.security_aware_env import SecurityAwareEnv
from rladpath.policies.baseline_policies import TrainedQLearningPolicy, evaluate_policy_stochastic, replay_stochastic_trace
from rladpath.training.q_trainer import train_q_learning


def environment():
    graph, actions, params, meta = create_security_aware_benchmark_graph()
    return SecurityAwareEnv(graph, actions, meta['entry_node'], meta['target_node'],
                            max_steps=6, action_security_params=params)


def test_separate_rng_trace_replay_and_readonly():
    env = environment()
    policy = TrainedQLearningPolicy({}, fallback='random')
    before = copy.deepcopy(policy.q_table)
    result = evaluate_policy_stochastic(env, policy, [700, 701], rng_protocol='split-v1')
    assert result['median_return'] == statistics.median(result['returns'])
    assert result['fallback_rate'] == 1
    assert result['learned_action_count'] == 0
    assert policy.q_table == before
    for trace in result['traces']:
        replay = replay_stochastic_trace(env, trace)
        assert replay['trace_valid']
        assert replay['goal_achieved'] == trace['goal_achieved']
        altered = copy.deepcopy(trace)
        altered['steps'][0]['base_reward'] += .01
        assert not replay_stochastic_trace(env, altered)['trace_valid']
        altered = copy.deepcopy(trace)
        altered['steps'][0]['termination_reason'] = 'invented'
        assert not replay_stochastic_trace(env, altered)['trace_valid']


def test_seen_row_without_legal_values_is_fallback():
    env = environment()
    policy = TrainedQLearningPolicy({env.initial_state().canonical_sort_key(): {'invalid': 1e9}}, fallback='random')
    result = evaluate_policy_stochastic(env, policy, [700], rng_protocol='split-v1')
    assert result['traces'][0]['steps'][0]['selection_source'] == 'fallback_random'


def test_split_training_is_reproducible_and_records_independent_run():
    env = environment()
    kwargs = dict(seeds=[41], episodes_per_seed=12, rng_protocol='split-v1', alpha_schedule='visit')
    q, trace = train_q_learning(env, **kwargs)
    again, other = train_q_learning(env, **kwargs)
    assert q == again
    assert trace['episode_returns'] == other['episode_returns']
    assert trace['independent_model_count'] == 1
    assert trace['training_interactions'] > 0
    assert trace['hyperparameters']['alpha_schedule'] == 'visit'


def test_model_roundtrip_precision_context_and_checksum():
    env = environment()
    q = {env.initial_state().canonical_sort_key(): {'ACT_A1_NOISY': .12345678901234567}}
    context = {'task': 'synthetic', 'reward': env.reward_contract_metadata['fingerprint']}
    saved = json.loads(json.dumps(encode_model(q, context)))
    loaded = decode_model(saved, context)
    assert loaded == q
    before = copy.deepcopy(loaded)
    original = evaluate_policy_stochastic(env, TrainedQLearningPolicy(q), [800], rng_protocol='split-v1')
    restored = evaluate_policy_stochastic(env, TrainedQLearningPolicy(loaded), [800], rng_protocol='split-v1')
    assert original['traces'] == restored['traces']
    assert loaded == before
    for trace in json.loads(json.dumps(original['traces'])):
        assert replay_stochastic_trace(env, trace)['trace_valid']
    with pytest.raises(ValueError, match='context'):
        decode_model(saved, {'task': 'other'})
    saved['q_table'][0]['values']['ACT_A1_NOISY'] += .00000001
    with pytest.raises(ValueError, match='checksum'):
        decode_model(saved, context)


def test_decision_key_drops_only_future_irrelevant_history():
    env = environment()
    state = env.initial_state()
    retryable = next(a for a in env.legal_actions(state) if env.get_action_params(a).retryable)
    altered = replace(state, alert_level=8, observed_outcomes=frozenset({('detected',retryable)}), failed_actions=frozenset({retryable}))
    assert decision_key(state,env,'decision-v1') == decision_key(altered,env,'decision-v1')
    assert env.legal_actions(state) == env.legal_actions(altered)
    for action in env.legal_actions(state):
        for seed in range(10):
            a, reward_a, done_a, info_a = env.sampled_transition(state,action,random.Random(seed))
            b, reward_b, done_b, info_b = env.sampled_transition(altered,action,random.Random(seed))
            assert (reward_a,done_a,info_a) == (reward_b,done_b,info_b)
            assert decision_key(a,env,'decision-v1') == decision_key(b,env,'decision-v1')
    failed = next(a for a in env.legal_actions(state) if not env.get_action_params(a).retryable)
    assert decision_key(state,env,'decision-v1') != decision_key(replace(state,failed_actions=frozenset({failed})),env,'decision-v1')
    assert decision_key(state,env,'decision-v1') != decision_key(replace(state,remaining_risk_budget=1),env,'decision-v1')


def test_canonical_benchmark_uses_production_permission_remediation():
    graph, actions, parameters, meta = canonical_benchmark()
    assert actions == build_action_candidates(graph)

    env = SecurityAwareEnv(graph,actions,meta['entry_node'],meta['target_node'],max_steps=6,action_security_params=parameters)
    before = plan(env.base_env)
    assert before['reachable']
    rows = evaluate_candidates(env.base_env,[before['path']],limit=3)
    assert rows
    assert all(row['candidate']['kind'] != 'node' for row in rows)
    assert all(row['after']['reachable'] is True for row in rows)
    assert all(row['old_paths_survived'] == 0 for row in rows)
    assert actions == build_action_candidates(graph)


def test_v3_transition_keeps_raw_precision():
    graph, actions, params, meta = canonical_benchmark()
    first = next(iter(actions))
    params[first] = replace(params[first], effort_cost=1.234567891, success_probability=1, detection_probability=0)
    env = SecurityAwareEnv(graph, actions, actions[first]['source'], meta['target_node'],
        action_security_params=params, semantics_version='security-mdp-v3')
    state, reward, _, info = env.sampled_transition(env.initial_state(),first,random.Random(1))
    assert reward == -2.234567891
    assert state.remaining_risk_budget == 8.765432109
    assert info['reward_breakdown']['total'] == reward
