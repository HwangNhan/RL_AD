"""Demo contract goal-a-v4-demo-h8-four-methods-v2: fixed H=8 for every method and exactly four methods
(Q-learning, Dijkstra, MyopicGreedyV1, DP). The historical topology baseline is neither called nor reported for a new
job; results of the earlier five-method contract stay readable and are labelled historical. Synthetic data only."""
import ast
import hashlib
import inspect
import json
import re
from pathlib import Path

import pytest
from fastapi import HTTPException

from rladpath.api import grounded_v4_api, grounded_v4_worker
from rladpath.api import goal_a_v4_verified_choke as vc
from rladpath.api import grounded_v4_demo_analysis as demo
from rladpath.env.goal_a_v3 import baselines, exact
from rladpath.env.goal_a_v3.model import STOP_ACTION_ID
from rladpath.env.goal_a_v4.analysis import analyze, analyze_research
from rladpath.env.goal_a_v4.mdp import build_research_task, make_env
from rladpath.env.goal_a_v4.task_profiles import FULL_PROFILE
from rladpath.experiment_v2 import traditional_baselines_v1
from goal_a_v4_demo_fixtures import E, T, branch, chain
from test_goal_a_v4_gpo import S, make_base

HP = {'alpha': 0.5, 'gamma': 1.0, 'alpha_schedule': 'visit', 'epsilon_start': 1.0, 'epsilon_min': 0.4,
      'epsilon_decay': 0.9999389158169231, 'exploration': 'count_based', 'reverse_episode_replay': True, 'reverse_replay_passes': 1}
METHODS = {'q', 'dijkstra', 'greedy', 'dp'}
CONTRACT = 'goal-a-v4-demo-h8-four-methods-v2'
PREVIOUS = 'goal-a-v4-demo-fixed-h8-myopic-v1'
TOPOLOGY_METHOD = re.compile(r'topology[ _-]?greedy', re.I)   # the method; 'witness topology' is not it
HISTORICAL_LABEL = 'Topology Greedy — historical method, not part of the current Demo contract.'


def run(facts, entry=E, target=T, episodes=30, **kw):
    return demo.analyze_demo(facts, entry, target, dataset_sha256='a' * 64, manifest_seed=7, q_seed=3, hp=HP, episodes=episodes, **kw)


# ------------------------------------------------------------------ 1-3: one fixed horizon, one environment
@pytest.mark.parametrize('d_star', [2, 3])
def test_demo_result_horizon_is_8_whatever_d_star(d_star):
    result = run(chain(d_star))
    assert result['status'] == 'complete' and result['d_star'] == d_star and result['horizon'] == 8
    assert result['demo_contract_version'] == demo.DEMO_CONTRACT_VERSION == CONTRACT
    assert result['profile'] == FULL_PROFILE and result['full_witness_replay'] is True
    # the adaptive research-free builder would have used d*+1: this is exactly what the demo no longer does
    assert analyze(chain(d_star), E, T, manifest_seed=7, q_seed=3, hp=HP, episodes=5)['horizon'] == d_star + 1


def test_survey_contract_horizon_equals_worker_result_horizon(tmp_path, monkeypatch):
    monkeypatch.setattr(grounded_v4_api, '_store_root', lambda: tmp_path)
    monkeypatch.setattr(grounded_v4_api, '_read_dataset', lambda dataset: {'loaded': {}})
    monkeypatch.setattr(grounded_v4_api, 'facts_from_sharphound', lambda loaded: make_base().gpo_facts)
    monkeypatch.setattr(grounded_v4_api, '_source_digest', lambda: 'b' * 64)
    contract = grounded_v4_api.task_survey('a' * 64)['contract']
    result = run(make_base().gpo_facts, S['entry'], S['target'])
    assert contract['horizon'] == result['horizon'] == demo.DEMO_HORIZON == 8
    assert contract['demoContractVersion'] == result['demo_contract_version']
    assert contract['greedyVersion'] == result['greedy_version'] == 'myopic-greedy-v1'
    assert contract['methods'] == result['methods'] == ['q', 'dijkstra', 'greedy', 'dp']
    assert not TOPOLOGY_METHOD.search(json.dumps(contract))


def test_worker_calls_the_fixed_h8_demo_analysis_not_the_adaptive_one(tmp_path, monkeypatch):
    source = Path(grounded_v4_worker.__file__).read_text(encoding='utf8')
    assert 'goal_a_v4.analysis import analyze' not in source and 'analyze_demo' in source
    seen = {}

    def fake(facts, entry, target, **kw):
        seen.update(kw, entry=entry, target=target)
        return {'status': 'complete', 'horizon': 8}
    monkeypatch.setattr(grounded_v4_worker, 'analyze_demo', fake)
    monkeypatch.setattr(grounded_v4_worker, '_facts', lambda loaded: (make_base().gpo_facts, []))
    monkeypatch.setattr(grounded_v4_worker, '_source_digest', lambda: 'b' * 64)
    data = {'datasetSha256': 'a' * 64, 'loaded': {}, 'loadedSha256': grounded_v4_api._object_digest({})}
    (tmp_path / 'd.json').write_text(json.dumps(data), encoding='utf8')
    grounded_v4_worker.execute({'dataset_path': str(tmp_path / 'd.json'), 'dataset_id': 'a' * 64, 'cache_key': 'k',
                                'entry': S['entry'], 'target': S['target']}, tmp_path)
    assert seen['dataset_sha256'] == 'a' * 64 and seen['manifest_seed'] == 20261104 and seen['q_seed'] == 1
    # the episode budget is the Q-policy contract's (T2 production: 200,000), not the C5 config's (t2_engineering_release_v1)
    assert 'cap' not in seen and seen['episodes'] == demo.demo_episodes() == 200000


def test_exactly_four_methods_are_evaluated_on_the_same_manifest_facts_and_h8(monkeypatch):
    calls = []
    real = exact.evaluate

    def spy(env, policy, **kw):
        calls.append((env.max_steps, env.manifest_sha256, env.entry_node, env.target_node, env.profile,
                      'q' if isinstance(policy, qp._Chooser) else id(policy)))
        return real(env, policy, **kw)
    monkeypatch.setattr(exact, 'evaluate', spy)
    from rladpath.api import grounded_v4_q_policy as qp
    result = run(branch())
    assert set(result['metrics']) == METHODS and set(result['remediation']) == METHODS
    assert result['methods'] == ['q', 'dijkstra', 'greedy', 'dp']
    # exactly three non-Q policies (dijkstra, myopic greedy, dp) — nothing else; every other evaluation is the canonical Q
    # policy (its metrics, the determinism re-check and the learning checkpoints of the diagnostics)
    others = {c[-1] for c in calls if c[-1] != 'q'}
    assert len(others) == 3 and sum(1 for c in calls if c[-1] != 'q') == 3
    assert {c[:-1] for c in calls} == {(8, result['manifest_sha256'], E, T, FULL_PROFILE)}
    assert result['method_environment'] == {'horizon': 8, 'manifest_sha256': result['manifest_sha256'], 'profile': FULL_PROFILE,
                                            'reward': 'C5 frozen (environment reward, not re-implemented)'}
    for m in METHODS:
        assert result['metrics'][m]['return'] <= result['metrics']['dp']['return'] + 1e-9


# ------------------------------------------------------------------ 4-9: MyopicGreedyV1 definition
class Stub:
    """Minimal environment: only the members MyopicGreedyV1 may touch. Anything else (topology, reachability, Q, DP,
    successor, base_env, ...) raises, so the test fails if the policy looks further than one step."""
    ALLOWED = {'real_legal_actions', 'outcome_distribution', 'outcome', 'actions_dict'}

    def __init__(self, probs, rewards, nxt='future-A'):
        object.__setattr__(self, '_probs', probs)
        object.__setattr__(self, '_rewards', rewards)
        object.__setattr__(self, '_nxt', nxt)
        object.__setattr__(self, 'actions_dict', {a: {'type': 'ADD_MEMBER', 'source': 's', 'target': a, 'capability': 'GenericAll'}
                                                  for a in probs})

    def __getattr__(self, name):
        raise AssertionError(f'MyopicGreedyV1 read env.{name}')

    def real_legal_actions(self, state):
        return [a for a in self._probs if a not in state]

    def outcome_distribution(self, state, action):
        return list(zip(self._probs[action], ('success', 'failure', 'detected')))

    def outcome(self, state, action, kind):
        reward = self._rewards[action][('success', 'failure', 'detected').index(kind)]
        return (self._nxt, action, kind), reward, kind == 'detected', {}


def test_myopic_value_is_the_one_step_expected_reward_only():
    env = Stub({'a': (.9, .05, .05), 'b': (.5, .3, .2)}, {'a': (-1, -1, -51), 'b': (99, -1, -51)})
    greedy = demo.MyopicGreedyV1(env)
    assert greedy.immediate_value(frozenset(), 'a') == pytest.approx(.9 * -1 + .05 * -1 + .05 * -51)
    assert greedy.immediate_value(frozenset(), 'b') == pytest.approx(.5 * 99 + .3 * -1 + .2 * -51)
    assert greedy(frozenset()) == 'b'


def test_changing_only_the_future_does_not_change_the_first_choice():
    probs, rewards = {'a': (.9, .05, .05), 'b': (.6, .3, .1)}, {'a': (-1, -1, -51), 'b': (-1, -1, -51)}
    first = demo.MyopicGreedyV1(Stub(probs, rewards, nxt='future-A'))(frozenset())
    second = demo.MyopicGreedyV1(Stub(probs, rewards, nxt='a completely different future topology'))(frozenset())
    assert first == second == 'a'


def test_changing_immediate_probabilities_or_rewards_can_change_the_choice():
    rewards = {'a': (-1, -1, -51), 'b': (-1, -1, -51)}
    assert demo.MyopicGreedyV1(Stub({'a': (.9, .05, .05), 'b': (.6, .3, .1)}, rewards))(frozenset()) == 'a'
    assert demo.MyopicGreedyV1(Stub({'a': (.6, .1, .3), 'b': (.6, .39, .01)}, rewards))(frozenset()) == 'b'
    assert demo.MyopicGreedyV1(Stub({'a': (.9, .05, .05), 'b': (.6, .3, .1)}, {'a': (-1, -1, -51), 'b': (99, -1, -51)}))(frozenset()) == 'b'


def test_ties_are_broken_by_stable_edge_identity_independent_of_order():
    probs = {'z-edge': (.8, .1, .1), 'a-edge': (.8, .1, .1), 'm-edge': (.8, .1, .1)}
    rewards = {k: (-1, -1, -51) for k in probs}
    env = Stub(probs, rewards)
    reverse = Stub(dict(reversed(list(probs.items()))), rewards)
    picks = {demo.MyopicGreedyV1(env)(frozenset()), demo.MyopicGreedyV1(reverse)(frozenset())}
    expected = min(probs, key=lambda a: demo.edge_identity(a, env.actions_dict[a]))
    assert picks == {expected}


def test_after_a_failure_it_rechooses_and_returns_none_when_no_real_action_is_left():
    env = Stub({'a': (.9, .05, .05), 'b': (.6, .3, .1)}, {'a': (-1, -1, -51), 'b': (-1, -1, -51)})
    greedy = demo.MyopicGreedyV1(env)
    assert greedy(frozenset()) == 'a'
    assert greedy(frozenset({'a'})) == 'b'          # 'a' failed: re-chosen among the remaining real actions
    assert greedy(frozenset({'a', 'b'})) is None    # no real action: the evaluator applies STOP, the policy never names it


def test_myopic_source_reads_no_q_dp_reachability_or_topology_distance():
    tree = ast.parse(inspect.getsource(demo.MyopicGreedyV1))
    names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    forbidden = {'base_env', 'successor', 'get_available_actions', 'shortest_path', 'fewest_hop_path', 'reach_within', 'solve',
                 'evaluate', 'table', 'decision_key', 'bounded_shortest_distance', 'legal_actions', 'is_goal', 'max_steps'}
    assert names.isdisjoint(forbidden), names & forbidden
    assert {'real_legal_actions', 'outcome_distribution', 'outcome'} <= names


def test_stop_never_appears_as_an_edge_in_the_demo_result():
    result = run(branch())
    text = json.dumps({k: result[k] for k in ('actions', 'remediation', 'witness', 'dijkstra_path')})
    assert STOP_ACTION_ID not in text and STOP_ACTION_ID not in result['actions']


# ------------------------------------------------------------------ 10: the topology baseline is never called
def _forbid_topology(monkeypatch):
    def boom(*a, **k):
        raise AssertionError('the historical topology baseline was called by a new demo job')
    monkeypatch.setattr(traditional_baselines_v1.TopologyGreedy, '__init__', boom)
    monkeypatch.setattr(traditional_baselines_v1.TopologyGreedy, '__call__', boom)
    monkeypatch.setattr(baselines.Greedy, '__init__', boom)
    monkeypatch.setattr(baselines.Greedy, '__call__', boom)
    monkeypatch.setattr(vc, 'deterministic_policies', boom)   # legacy helper that builds the topology baseline


def test_spy_a_new_job_never_constructs_or_calls_the_topology_baseline(monkeypatch):
    _forbid_topology(monkeypatch)
    result = run(branch())                                     # full pipeline incl. choke verification
    assert result['status'] == 'complete' and set(result['metrics']) == METHODS
    v = result['choke_verification']
    assert set(v['policyHotspotsByMethod']) == METHODS
    assert [r['method'] for r in v['remediationSets']] == ['q', 'dijkstra', 'greedy', 'dp']
    assert not TOPOLOGY_METHOD.search(json.dumps(result))


def test_spy_the_worker_runs_the_four_method_pipeline_without_the_topology_baseline(tmp_path, monkeypatch):
    _forbid_topology(monkeypatch)
    monkeypatch.setattr(grounded_v4_worker, '_facts', lambda loaded: (branch(), []))
    monkeypatch.setattr(grounded_v4_worker, '_source_digest', lambda: 'b' * 64)
    monkeypatch.setattr(grounded_v4_worker.yaml, 'safe_load', lambda text: {'hyper_parameters': HP, 'episodes': 30})
    data = {'datasetSha256': 'a' * 64, 'loaded': {}, 'loadedSha256': grounded_v4_api._object_digest({})}
    (tmp_path / 'd.json').write_text(json.dumps(data), encoding='utf8')
    result = grounded_v4_worker.execute({'dataset_path': str(tmp_path / 'd.json'), 'dataset_id': 'a' * 64, 'cache_key': 'k',
                                         'entry': E, 'target': T}, tmp_path)
    assert result['status'] == 'complete' and set(result['metrics']) == METHODS


def test_new_pipeline_source_does_not_import_or_name_the_topology_baseline():
    for module in (demo, grounded_v4_worker):
        tree = ast.parse(Path(module.__file__).read_text(encoding='utf8'))
        names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        imported = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
        strings = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
        assert not ({'Greedy', 'TopologyGreedy', 'TopologyGreedyLookahead', 'deterministic_policies', 'analyze_research',
                     '_analyze_task'} & (names | imported)), module.__name__
        assert not any('topology_greedy' in s or 'TopologyGreedy' in s for s in strings[1:]), module.__name__   # [0] = docstring


# ------------------------------------------------------------------ 11: Q / Dijkstra / Myopic / DP metrics unchanged
@pytest.mark.parametrize('facts_fn', [branch, lambda: chain(3)])
def test_q_dijkstra_dp_metrics_equal_the_locked_research_analysis_and_myopic_equals_its_previous_evaluation(facts_fn, monkeypatch):
    # equivalence with the locked research pipeline (the 615's trainer) is a property of the visit-schedule contracts: pin C5
    # (the T2 production default has no research counterpart; t2_engineering_release_v1)
    monkeypatch.setattr(demo, 'Q_POLICY_CONTRACT', demo.qp.C5_CONTRACT)
    facts = facts_fn()
    # the research analysis with the hyper-parameters of the Demo's Q-policy training contract (K1: alpha coefficient 0.1)
    from rladpath.api import grounded_v4_q_policy as qp
    q_hp = qp.resolve_hyperparameters(demo.Q_POLICY_CONTRACT, HP)
    research = analyze_research(facts, E, T, dataset_sha256='a' * 64, profile=FULL_PROFILE, manifest_seed=7, q_seed=3, hp=q_hp, episodes=30)
    result = run(facts, verify_chokes=False)
    for m in ('q', 'dijkstra', 'dp'):
        assert result['metrics'][m] == research['metrics'][m] and result['remediation'][m] == research['remediation'][m]
    assert result['q_sha256'] == research['q_sha256'] and result['termination_counts'] == research['termination_counts']
    for key in ('d_star', 'witness', 'dijkstra_path', 'manifest_sha256', 'actions', 'slice_certificate', 'model_sha256',
                'profile_sha256', 'horizon_sha256', 'dataset_sha256'):
        assert result[key] == research[key], key
    # previous contract: Myopic evaluated exactly on a separate build of the same task
    task = build_research_task(facts, E, T, dataset_sha256='a' * 64, profile=FULL_PROFILE, manifest_seed=7)
    env = make_env(facts, E, T, task)
    previous = {k: v for k, v in exact.evaluate(env, demo.MyopicGreedyV1(env)).items() if k not in ('choose', 'stats')}
    assert result['metrics']['greedy'] == previous


# ------------------------------------------------------------------ 12: cache identity pins the new contract
def _start_env(tmp_path, monkeypatch):
    monkeypatch.setattr(grounded_v4_api, '_store_root', lambda: tmp_path)
    monkeypatch.setattr(grounded_v4_api, '_read_dataset', lambda dataset: {'loaded': {}})
    monkeypatch.setattr(grounded_v4_api, 'facts_from_sharphound', lambda loaded: make_base().gpo_facts)
    monkeypatch.setattr(grounded_v4_api, '_source_digest', lambda: 'b' * 64)
    monkeypatch.setattr(grounded_v4_api, '_WORKERS', {})
    spawned = []
    monkeypatch.setattr(grounded_v4_api, '_spawn_worker', lambda directory: spawned.append(directory.name))
    from rladpath.paths import CODE_ROOT
    config_sha = hashlib.sha256((CODE_ROOT / 'configs/grounded_v2_c5_freeze.yaml').read_bytes()).hexdigest()
    return spawned, config_sha


def _write_cache(root, key, result):
    grounded_v4_api._write_json(root / 'cache' / key / 'result.json', result)
    grounded_v4_api._write_json(root / 'cache' / key / 'result.sha256.json', {'sha256': grounded_v4_api._object_digest(result)})


def _key(config_sha, contract):
    from rladpath.api.grounded_v4_jobs import cache_key
    from rladpath.env.goal_a_v4.model import MODEL_VERSION
    from rladpath.env.goal_a_v4.task_profiles import PROFILE_VERSION, TaskIdentity, profile_digest
    profile_sha = profile_digest(TaskIdentity('a' * 64, MODEL_VERSION, PROFILE_VERSION, FULL_PROFILE, S['entry'], S['target'], 8, 20261104))
    kw = dict(dataset_sha256='a' * 64, model_version=MODEL_VERSION, goal='DOMAIN_ADMIN_PRIVILEGE_V3', entry=S['entry'],
              target=S['target'], config_sha256=config_sha, source_sha256='b' * 64, horizon_cap=8, seed=1,
              manifest_seed=20261104, profile_sha256=profile_sha)
    return cache_key(**kw) if contract is None else cache_key(**kw, contract=contract)


PREVIOUS_IDENTITY = {'demo_contract_version': PREVIOUS, 'horizon': 8, 'profile': FULL_PROFILE, 'greedy_version': 'myopic-greedy-v1',
                     'topology_greedy_version': 'topology-greedy-lookahead-v1', 'choke_verification_contract': 'goal-a-v4-verified-choke-v1'}


def test_cache_identity_pins_the_four_method_contract_and_old_caches_never_hit(tmp_path, monkeypatch):
    spawned, config_sha = _start_env(tmp_path, monkeypatch)
    new = grounded_v4_api.make_cache_identity(dataset_sha256='a' * 64, entry=S['entry'], target=S['target'],
                                              config_sha256=config_sha, source_sha256='b' * 64)
    assert grounded_v4_api.demo_contract_identity() == {'demo_contract_version': CONTRACT, 'horizon': 8, 'profile': FULL_PROFILE,
        'greedy_version': 'myopic-greedy-v1', 'method_set_contract': 'goal-a-v4-demo-four-method-v1', 'methods': ['q', 'dijkstra', 'greedy', 'dp'],
        'q_policy_contract': demo.Q_POLICY_CONTRACT,
        'choke_verification_contract': 'goal-a-v4-verified-choke-v1', 'reward_contract': 'C5 Frozen',
        'q_training': {'alphaSchedule': 'staged-c5-50k-k1-150k-v1', 'phaseBoundary': 50000, 'phase1AlphaCoefficient': 0.5,
                       'phase2AlphaCoefficient': 0.1, 'episodes': 200000}}   # T2 production default (t2_engineering_release_v1)
    adaptive, previous = _key(config_sha, None), _key(config_sha, PREVIOUS_IDENTITY)
    assert new == _key(config_sha, grounded_v4_api.demo_contract_identity()) and len({new, adaptive, previous}) == 3
    _write_cache(tmp_path, adaptive, {'cache_key': adaptive, 'status': 'complete', 'horizon': 4, 'd_star': 4})
    five = {'cache_key': previous, 'status': 'complete', 'horizon': 8, 'demo_contract_version': PREVIOUS,
            'verification_contract': 'goal-a-v4-verified-choke-v1', 'topology_greedy_version': 'topology-greedy-lookahead-v1',
            'choke_verification': {'verificationContract': 'goal-a-v4-verified-choke-v1', 'horizon': 8},
            'metrics': {m: {'return': 1.0} for m in ('q', 'dijkstra', 'greedy', 'topology_greedy', 'dp')}}
    _write_cache(tmp_path, previous, five)
    result = grounded_v4_api.start_job(grounded_v4_api.StartRequest(datasetId='a' * 64, entry=S['entry'], target=S['target']))
    assert result['cache'] == 'miss' and spawned == [result['analysisId']]
    request = json.loads((tmp_path / 'jobs' / result['analysisId'] / 'request.json').read_text())
    assert request['cache_key'] == new and request['demo_contract_version'] == CONTRACT and request['horizon'] == 8
    assert request['methods'] == ['q', 'dijkstra', 'greedy', 'dp'] and 'topology_greedy_version' not in request


_VERIFIED = {'verification_contract': 'goal-a-v4-verified-choke-v1',
             'choke_verification': {'verificationContract': 'goal-a-v4-verified-choke-v1', 'horizon': 8}}


@pytest.mark.parametrize('stored', [{'status': 'complete', 'horizon': 8},                                       # no version
                                    {'status': 'complete', 'horizon': 4, 'demo_contract_version': CONTRACT},
                                    {'status': 'complete', 'horizon': 8, 'demo_contract_version': PREVIOUS, **_VERIFIED},
                                    {'status': 'complete', 'horizon': 8, 'demo_contract_version': CONTRACT, **_VERIFIED,
                                     'metrics': {m: {} for m in ('q', 'dijkstra', 'greedy', 'topology_greedy', 'dp')}}])
def test_a_cache_entry_without_the_current_contract_fails_closed(tmp_path, monkeypatch, stored):
    spawned, config_sha = _start_env(tmp_path, monkeypatch)
    key = grounded_v4_api.make_cache_identity(dataset_sha256='a' * 64, entry=S['entry'], target=S['target'],
                                              config_sha256=config_sha, source_sha256='b' * 64)
    _write_cache(tmp_path, key, {**stored, 'cache_key': key})
    with pytest.raises(HTTPException) as error:
        grounded_v4_api.start_job(grounded_v4_api.StartRequest(datasetId='a' * 64, entry=S['entry'], target=S['target']))
    assert error.value.status_code == 409 and error.value.detail['code'] == 'cache_corrupt' and spawned == []


def test_a_current_contract_cache_entry_is_a_hit_without_a_worker(tmp_path, monkeypatch):
    spawned, config_sha = _start_env(tmp_path, monkeypatch)
    key = grounded_v4_api.make_cache_identity(dataset_sha256='a' * 64, entry=S['entry'], target=S['target'],
                                              config_sha256=config_sha, source_sha256='b' * 64)
    _write_cache(tmp_path, key, {'cache_key': key, 'status': 'complete', 'horizon': 8, 'demo_contract_version': CONTRACT, **_VERIFIED,
                                 'method_set_contract': 'goal-a-v4-demo-four-method-v1', 'q_policy_contract': demo.Q_POLICY_CONTRACT,
                                 'metrics': {m: {} for m in METHODS}})
    result = grounded_v4_api.start_job(grounded_v4_api.StartRequest(datasetId='a' * 64, entry=S['entry'], target=S['target']))
    assert result['cache'] == 'hit' and spawned == []


# ------------------------------------------------------------------ 13: history / export, new and historical jobs
def _store(tmp_path, monkeypatch, job, result, request=None):
    monkeypatch.setattr(grounded_v4_api, '_store_root', lambda: tmp_path)
    # the graph is rebuilt from the job's snapshot: provide the synthetic snapshot the job ran on
    monkeypatch.setattr(grounded_v4_api, '_read_dataset', lambda dataset: {'loaded': {}})
    monkeypatch.setattr(grounded_v4_api, '_facts', lambda loaded: (branch(), []))
    folder = tmp_path / 'jobs' / job
    grounded_v4_api._write_json(folder / 'request.json', {'dataset_id': 'a' * 64, 'entry': E, 'target': T,
                                                          'started': '2026-11-09T00:00:00+00:00', **(request or {})})
    grounded_v4_api._write_json(folder / 'result.json', result)
    grounded_v4_api._write_json(folder / 'result.sha256.json', {'sha256': grounded_v4_api._object_digest(result)})
    grounded_v4_api._write_json(folder / 'progress.json', {'stage': 'complete', 'cache': 'hit'})


def test_new_job_api_graph_and_every_export_carry_exactly_four_methods(tmp_path, monkeypatch):
    result = run(branch())
    job = 'c' * 32
    _store(tmp_path, monkeypatch, job, result, {'demo_contract_version': CONTRACT, 'methods': ['q', 'dijkstra', 'greedy', 'dp']})
    row = grounded_v4_api.history()['analyses'][0]
    assert row['task']['horizon'] == 8 and row['task']['demoContractVersion'] == CONTRACT
    status = grounded_v4_api.status(job)
    body = grounded_v4_api.export(job, 'json')
    assert (body['horizon'], body['demo_contract_version'], body['greedy_version']) == (8, CONTRACT, 'myopic-greedy-v1')
    assert body['methods'] == ['q', 'dijkstra', 'greedy', 'dp'] and list(body['method_labels']) == ['q', 'dijkstra', 'greedy', 'dp']
    csv = grounded_v4_api.export(job, 'csv').body.decode()
    header = csv.splitlines()[0].split(',')
    assert 'topology_greedy_version' not in header and ',metric,greedy,return,' in csv
    md = grounded_v4_api.export(job, 'md').body.decode()
    assert '| horizon | `8` |' in md and '| Myopic Greedy |' in md
    graph = grounded_v4_api.graph(job)
    assert set(graph['overlays']['removed_by_occupancy']) == METHODS
    for name, payload in (('status', status), ('history', row), ('json', body), ('csv', csv), ('md', md), ('graph', graph)):
        text = payload if isinstance(payload, str) else json.dumps(payload)
        assert not TOPOLOGY_METHOD.search(text), name


def test_a_historical_five_method_job_still_opens_and_labels_its_topology_baseline_historical(tmp_path, monkeypatch):
    current = run(branch())
    historical = {**current, 'demo_contract_version': PREVIOUS, 'topology_greedy_version': 'topology-greedy-lookahead-v1',
                  'metrics': {**current['metrics'], 'topology_greedy': current['metrics']['dijkstra']},
                  'remediation': {**current['remediation'], 'topology_greedy': current['remediation']['dijkstra']}}
    historical.pop('methods')
    job = 'd' * 32
    _store(tmp_path, monkeypatch, job, historical, {'demo_contract_version': PREVIOUS, 'topology_greedy_version': 'topology-greedy-lookahead-v1'})
    status = grounded_v4_api.status(job)
    assert status['status'] == 'completed' and status['task']['topologyGreedyVersion'] == 'topology-greedy-lookahead-v1'
    assert status['result']['demo_contract_version'] == PREVIOUS          # never rewritten to the current contract
    body = grounded_v4_api.export(job, 'json')
    assert body['method_labels']['topology_greedy'] == HISTORICAL_LABEL
    assert body['method_labels']['greedy'] == 'Myopic Greedy' and body['topology_greedy_version'] == 'topology-greedy-lookahead-v1'
    md = grounded_v4_api.export(job, 'md').body.decode()
    assert f'| {HISTORICAL_LABEL} | topology_greedy |' in md
    csv = grounded_v4_api.export(job, 'csv').body.decode()
    assert 'topology_greedy_version' in csv.splitlines()[0] and ',metric,topology_greedy,return,' in csv
    graph = grounded_v4_api.graph(job)
    assert graph['taskGraph']['provenanceStatus'] != 'GRAPH_PROVENANCE_UNAVAILABLE'
    assert set(graph['overlays']['removed_by_occupancy']) == METHODS | {'topology_greedy'}


def test_a_pre_h8_job_labels_its_greedy_as_the_historical_topology_baseline(tmp_path, monkeypatch):
    old = {'status': 'complete', 'horizon': 4, 'd_star': 3, 'metrics': {m: {'return': 1.0} for m in ('q', 'dijkstra', 'greedy', 'dp')},
           'remediation': {}, 'witness': [], 'actions': {}}
    labels = dict(grounded_v4_api._method_labels(old))
    assert labels['greedy'] == HISTORICAL_LABEL and labels['q'] == 'Q-learning'
