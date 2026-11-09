"""Demo contract goal-a-v4-demo-fixed-h8-myopic-v1: fixed H=8 for every method, MyopicGreedyV1 as the main Greedy,
the historical TopologyGreedy kept unchanged as `topology_greedy`. Synthetic data only; tiny episode counts."""
import ast
import hashlib
import inspect
import json
from pathlib import Path

import pytest
from fastapi import HTTPException

from rladpath.api import grounded_v4_api, grounded_v4_worker
from rladpath.api import grounded_v4_demo_analysis as demo
from rladpath.env.goal_a_v3 import exact
from rladpath.env.goal_a_v3.model import STOP_ACTION_ID
from rladpath.env.goal_a_v4.analysis import analyze, analyze_research
from rladpath.env.goal_a_v4.task_profiles import FULL_PROFILE
from goal_a_v4_demo_fixtures import E, T, branch, chain
from test_goal_a_v4_gpo import S, make_base

HP = {'alpha': 0.5, 'gamma': 1.0, 'alpha_schedule': 'visit', 'epsilon_start': 1.0, 'epsilon_min': 0.4,
      'epsilon_decay': 0.9999389158169231, 'exploration': 'count_based', 'reverse_episode_replay': True, 'reverse_replay_passes': 1}
METHODS = {'q', 'dijkstra', 'greedy', 'topology_greedy', 'dp'}


def run(facts, entry=E, target=T, episodes=30):
    return demo.analyze_demo(facts, entry, target, dataset_sha256='a' * 64, manifest_seed=7, q_seed=3, hp=HP, episodes=episodes)


# ------------------------------------------------------------------ 1-3: one fixed horizon, one environment
@pytest.mark.parametrize('d_star', [2, 3])
def test_demo_result_horizon_is_8_whatever_d_star(d_star):
    result = run(chain(d_star))
    assert result['status'] == 'complete' and result['d_star'] == d_star and result['horizon'] == 8
    assert result['demo_contract_version'] == demo.DEMO_CONTRACT_VERSION == 'goal-a-v4-demo-fixed-h8-myopic-v1'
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
    assert 'cap' not in seen and seen['episodes'] == 50000


def test_all_five_methods_are_evaluated_on_the_same_manifest_facts_and_h8(monkeypatch):
    calls = []
    real = exact.evaluate

    def spy(env, policy, **kw):
        calls.append((env.max_steps, env.manifest_sha256, env.entry_node, env.target_node, env.profile))
        return real(env, policy, **kw)
    monkeypatch.setattr(exact, 'evaluate', spy)
    result = run(branch())
    assert set(result['metrics']) == METHODS and set(result['remediation']) == METHODS
    # research analysis evaluates dp (its own choice), dijkstra, topology greedy and q; the demo adds myopic greedy
    assert len(calls) == 5 and len(set(calls)) == 1
    assert calls[0] == (8, result['manifest_sha256'], E, T, FULL_PROFILE)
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


# ------------------------------------------------------------------ 10: historical TopologyGreedy unchanged
def test_topology_greedy_is_the_unchanged_historical_baseline():
    facts = branch()
    research = analyze_research(facts, E, T, dataset_sha256='a' * 64, profile=FULL_PROFILE, manifest_seed=7, q_seed=3, hp=HP, episodes=30)
    result = run(facts)
    assert result['metrics']['topology_greedy'] == research['metrics']['greedy']
    assert result['remediation']['topology_greedy'] == research['remediation']['greedy']
    for m in ('q', 'dijkstra', 'dp'):
        assert result['metrics'][m] == research['metrics'][m] and result['remediation'][m] == research['remediation'][m]
    assert result['q_sha256'] == research['q_sha256']
    assert result['topology_greedy_version'] == demo.TOPOLOGY_GREEDY_VERSION == 'topology-greedy-lookahead-v1'
    assert demo.TopologyGreedyLookahead is __import__('rladpath.env.goal_a_v3.baselines', fromlist=['Greedy']).Greedy


# ------------------------------------------------------------------ 11: cache identity pins the new contract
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


def test_cache_identity_pins_contract_and_an_adaptive_horizon_result_is_never_a_hit(tmp_path, monkeypatch):
    from rladpath.api.grounded_v4_jobs import cache_key
    from rladpath.env.goal_a_v4.model import MODEL_VERSION
    from rladpath.env.goal_a_v4.task_profiles import PROFILE_VERSION, TaskIdentity, profile_digest
    spawned, config_sha = _start_env(tmp_path, monkeypatch)
    common = dict(dataset_sha256='a' * 64, entry=S['entry'], target=S['target'], config_sha256=config_sha, source_sha256='b' * 64)
    new = grounded_v4_api.make_cache_identity(**common)
    profile_sha = profile_digest(TaskIdentity('a' * 64, MODEL_VERSION, PROFILE_VERSION, FULL_PROFILE, S['entry'], S['target'], 8, 20261104))
    legacy = cache_key(dataset_sha256='a' * 64, model_version=MODEL_VERSION, goal='DOMAIN_ADMIN_PRIVILEGE_V3', entry=S['entry'],
                       target=S['target'], config_sha256=config_sha, source_sha256='b' * 64, horizon_cap=8, seed=1,
                       manifest_seed=20261104, profile_sha256=profile_sha)
    assert new != legacy
    assert grounded_v4_api.demo_contract_identity() == {'demo_contract_version': 'goal-a-v4-demo-fixed-h8-myopic-v1', 'horizon': 8,
        'profile': FULL_PROFILE, 'greedy_version': 'myopic-greedy-v1', 'topology_greedy_version': 'topology-greedy-lookahead-v1'}
    _write_cache(tmp_path, legacy, {'cache_key': legacy, 'status': 'complete', 'horizon': 4, 'd_star': 4})   # old adaptive result
    result = grounded_v4_api.start_job(grounded_v4_api.StartRequest(datasetId='a' * 64, entry=S['entry'], target=S['target']))
    assert result['cache'] == 'miss' and spawned == [result['analysisId']]
    request = json.loads((tmp_path / 'jobs' / result['analysisId'] / 'request.json').read_text())
    assert request['cache_key'] == new and request['demo_contract_version'] == demo.DEMO_CONTRACT_VERSION and request['horizon'] == 8


@pytest.mark.parametrize('stored', [{'status': 'complete', 'horizon': 8},                                       # no version
                                    {'status': 'complete', 'horizon': 4, 'demo_contract_version': 'goal-a-v4-demo-fixed-h8-myopic-v1'},
                                    {'status': 'complete', 'horizon': 8, 'demo_contract_version': 'older-contract'}])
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
    _write_cache(tmp_path, key, {'cache_key': key, 'status': 'complete', 'horizon': 8, 'demo_contract_version': demo.DEMO_CONTRACT_VERSION})
    result = grounded_v4_api.start_job(grounded_v4_api.StartRequest(datasetId='a' * 64, entry=S['entry'], target=S['target']))
    assert result['cache'] == 'hit' and spawned == []


# ------------------------------------------------------------------ 12: history / export carry the contract
def test_history_and_exports_state_horizon_and_both_greedy_versions(tmp_path, monkeypatch):
    monkeypatch.setattr(grounded_v4_api, '_store_root', lambda: tmp_path)
    result = run(branch())
    job = 'c' * 32
    folder = tmp_path / 'jobs' / job
    grounded_v4_api._write_json(folder / 'request.json', {'dataset_id': 'a' * 64, 'entry': E, 'target': T, 'started': '2026-11-09T00:00:00+00:00'})
    grounded_v4_api._write_json(folder / 'result.json', result)
    grounded_v4_api._write_json(folder / 'result.sha256.json', {'sha256': grounded_v4_api._object_digest(result)})
    grounded_v4_api._write_json(folder / 'progress.json', {'stage': 'complete', 'cache': 'hit'})
    row = grounded_v4_api.history()['analyses'][0]
    assert row['task']['horizon'] == 8 and row['task']['demoContractVersion'] == demo.DEMO_CONTRACT_VERSION
    body = grounded_v4_api.export(job, 'json')
    assert (body['horizon'], body['demo_contract_version'], body['greedy_version'], body['topology_greedy_version']) == (
        8, 'goal-a-v4-demo-fixed-h8-myopic-v1', 'myopic-greedy-v1', 'topology-greedy-lookahead-v1')
    csv = grounded_v4_api.export(job, 'csv').body.decode()
    header = csv.splitlines()[0].split(',')
    for column in ('horizon', 'demo_contract_version', 'greedy_version', 'topology_greedy_version'):assert column in header
    assert ',metric,topology_greedy,return,' in csv and ',metric,greedy,return,' in csv
    md = grounded_v4_api.export(job, 'md').body.decode()
    assert '| horizon | `8` |' in md and 'myopic-greedy-v1' in md and '| Topology Greedy (historical lookahead) |' in md
    assert '| Myopic Greedy |' in md
    graph_methods = set(grounded_v4_api.graph(job)['overlays']['removed_by_occupancy'])
    assert graph_methods == METHODS
