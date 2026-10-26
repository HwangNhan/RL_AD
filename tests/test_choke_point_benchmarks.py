"""Unit and regression tests for comparative choke-point candidate ranking benchmark (Section 10)."""
import copy
import pytest
from rladpath.training.verified_experiment import canonical_benchmark
from rladpath.env.security_aware_env import SecurityAwareEnv
from rladpath.choke_point_benchmarks import (
    get_remediable_candidates,
    rank_by_rl_paths,
    rank_by_planner_paths,
    rank_by_centrality,
    rank_by_greedy_reduction,
    rank_by_random,
    evaluate_choke_point_methods,
)
from rladpath.planning import plan


def create_env():
    graph, actions, params, meta = canonical_benchmark()
    return SecurityAwareEnv(
        graph,
        actions,
        meta['entry_node'],
        meta['target_node'],
        max_steps=6,
        action_security_params=params,
        semantics_version='security-mdp-v3',
    )


def test_get_remediable_candidates_excludes_nodes():
    env = create_env()
    p = plan(env.base_env)
    assert p['reachable']
    cands = get_remediable_candidates(env, paths=[p['path']])
    assert len(cands) > 0
    for c in cands:
        assert c.get('kind') != 'node', "Remediable candidates must never suggest node deletion"
        assert c.get('remediable', False) is True


def test_ranking_methods_structure():
    env = create_env()
    p = plan(env.base_env)
    paths = [p['path']]
    
    rl_ranked = rank_by_rl_paths(env, paths)
    assert len(rl_ranked) > 0
    assert all(c.get('remediable') for c in rl_ranked)

    bfs_ranked = rank_by_planner_paths(env, 'bfs')
    assert len(bfs_ranked) > 0

    dijkstra_ranked = rank_by_planner_paths(env, 'dijkstra')
    assert len(dijkstra_ranked) > 0

    centrality_ranked = rank_by_centrality(env)
    assert len(centrality_ranked) > 0
    assert 'centrality_score' in centrality_ranked[0]

    pool = get_remediable_candidates(env, paths=paths)
    greedy_ranked = rank_by_greedy_reduction(env, pool, k=1)
    assert len(greedy_ranked) <= 1

    random_ranked = rank_by_random(pool, seed=42)
    random_again = rank_by_random(pool, seed=42)
    assert random_ranked == random_again


def test_evaluate_choke_point_methods_full_contract():
    env = create_env()
    # Save original graph nodes and edges to verify immutability
    original_nodes = list(env.base_env.G.nodes(data=True))
    original_edges = list(env.base_env.G.edges(keys=True, data=True))
    original_actions = copy.deepcopy(env.base_env.actions_dict)

    p = plan(env.base_env)
    rl_paths = [p['path'], p['path']]

    res = evaluate_choke_point_methods(env, rl_paths, k=1, seed=42)
    assert res['candidate_budget_k'] == 1
    assert res['reachable_pairs_before'] == 1
    assert res['reachable_before'] is True
    assert 'methods' in res

    required_methods = {'rl_derived', 'bfs_single_path', 'dijkstra_single_path', 'centrality', 'greedy', 'random'}
    assert set(res['methods'].keys()) == required_methods

    for m_name, m_res in res['methods'].items():
        assert m_res['method'] == m_name
        assert m_res['candidate_budget_k'] == 1
        assert m_res['reachable_pairs_before'] == 1
        assert m_res['reachable_pairs_after'] in (0, 1)
        assert m_res['reachability_reduction'] in (0.0, 1.0)
        assert m_res['confirmed_blocked_pairs'] in (0, 1)
        assert m_res['false_blocked_claims'] is None
        assert isinstance(m_res['alternative_paths_found'], bool)
        assert isinstance(m_res['analysis_time_seconds'], float)
        assert m_res['analysis_time_seconds'] >= 0.0
        assert len(m_res['analysis_time_display'].split('.')[1]) == 4
        assert m_res['candidates_selected'] > 0
        assert m_res['blocked_pairs'] == m_res['confirmed_blocked_pairs']
        assert m_res['after_status'] == m_res['after']['status']
        assert m_res['resource_limits'] == res['oracle_limits']
        assert 'alternative_path' in m_res

    # Verify that the original environment and graph were never mutated
    assert list(env.base_env.G.nodes(data=True)) == original_nodes
    assert list(env.base_env.G.edges(keys=True, data=True)) == original_edges
    assert env.base_env.actions_dict == original_actions


from test_security_scoped_remediation import security_fixture
from rladpath import choke_point_benchmarks as bench
from rladpath.security import rank_choke_points, remediate
import networkx as nx


@pytest.mark.parametrize('before,after,reduction,blocked', [
    (('found', True), ('inconclusive', None), None, 0),
    (('inconclusive', None), ('unreachable', False), None, 0),
    (('unreachable', False), ('unreachable', False), None, 0),
    (('found', True), ('found', True), 0., 0),
    (('found', True), ('unreachable', False), 1., 1),
])
def test_nullable_oracle_contract(monkeypatch, before, after, reduction, blocked):
    env = security_fixture('independent')
    alternative = plan(env)['path']
    calls = []
    def oracle(*args, **kwargs):
        state = before if not calls else after
        calls.append(kwargs)
        return {'status':state[0], 'reachable':state[1], 'path':alternative if state[1] else None,
                'limit_reason':'max_states' if state[0]=='inconclusive' else None}
    monkeypatch.setattr(bench, 'plan', oracle)
    result = evaluate_choke_point_methods(env, [], k=0)
    for row in result['methods'].values():
        assert row['before']['status'] == before[0]
        assert row['after']['status'] == after[0]
        assert row['reachable_before'] is before[1]
        assert row['reachable_after'] is after[1]
        assert row['reachability_reduction'] == reduction
        assert row['confirmed_blocked_pairs'] == blocked
        assert row['false_blocked_claims'] is None
        assert row['reachable_pairs_after'] == (None if after[1] is None else int(after[1]))
        assert row['scope']['max_steps'] == env.max_steps
        assert row['oracle_limits']['max_states'] == 2000
        if after[1]: assert row['alternative_path'] == alternative


def test_pool_is_path_independent_and_deduplicates_operations():
    env = security_fixture('independent')
    path = plan(env)['path']
    pool = get_remediable_candidates(env)
    assert pool == get_remediable_candidates(env, [path])
    assert len(pool) == 4
    ranked = rank_by_rl_paths(env, [path,path])
    assert len(ranked) == 2
    assert len({c['id'] for c in ranked}) == 2
    assert all(c['paths_affected'] == 1 for c in ranked)


def test_parallel_edge_centrality_exact_and_action_dependency():
    env = security_fixture('unreachable')
    graph = nx.MultiDiGraph(action_model_version='a3-capabilities-v2')
    for node in ('S','A','T'): graph.add_node(node,type='User',enabled=True)
    graph.add_edge('S','A',key='ga1',relation='ACLCapability',rights='GenericAll')
    graph.add_edge('S','A',key='ga2',relation='ACLCapability',rights='GenericAll')
    graph.add_edge('S','A',key='other',relation='ACLCapability',rights='WriteOwner')
    graph.add_edge('A','T',key='last',relation='ACLCapability',rights='GenericAll')
    from rladpath.actions.action_model import build_action_candidates
    env = env.clone(graph,build_action_candidates(graph))
    scores = rank_by_centrality(env)
    ga = next(c for c in scores if c['permission']['source']=='S' and c['permission']['capability']=='GenericAll')
    other = next(c for c in scores if c['permission']['source']=='S' and c['permission']['capability']=='WriteOwner')
    assert ga['centrality_score'] == pytest.approx(2/9)
    assert other['centrality_score'] == pytest.approx(1/9)
    action = next(a for a in env.actions_dict.values() if a['source']=='S' and a['capability']=='GenericAll')
    assert rank_by_centrality(env,[{'id':'alias','kind':'action','action':action,'remediable':True}])[0]['centrality_score'] == pytest.approx(2/9)


def test_greedy_applies_two_complementary_interventions_and_preserves_original():
    env = security_fixture('independent')
    original = copy.deepcopy(env.G)
    pool = get_remediable_candidates(env)
    chosen = rank_by_greedy_reduction(env,pool,k=2)
    assert len(chosen) == 2
    graph = env.G
    for i, candidate in enumerate(chosen):
        graph, actions = remediate(graph,candidate)
        assert plan(env.clone(graph,actions))['reachable'] is (i == 0)
    assert nx.utils.graphs_equal(env.G,original)
    result = evaluate_choke_point_methods(env,[],k=2)
    assert result['methods']['greedy']['confirmed_blocked_pairs'] == 1
    assert result['methods']['greedy']['candidates_applied'] == 2
    assert result['intervention_mode'] == 'cumulative_top_k'
    assert nx.utils.graphs_equal(env.G,original)


@pytest.mark.parametrize('mode', ['error','no_op'])
def test_remediation_diagnostics_and_timing(monkeypatch, mode):
    env = security_fixture('independent')
    original = copy.deepcopy(env.G)
    def operation(graph,candidate):
        if mode=='error': raise RuntimeError('test remediation failure')
        return graph,dict(env.actions_dict)
    monkeypatch.setattr(bench,'remediate',operation)
    ticks=iter(range(100000))
    monkeypatch.setattr(bench.time,'perf_counter',lambda:next(ticks))
    result=evaluate_choke_point_methods(env,[],k=1)
    row=result['methods']['random']
    assert row['candidates_selected']==1 and row['candidates_applied']==0
    assert row['interventions'][0]['status']==mode
    assert row['interventions'][0]['message']
    assert row['confirmed_blocked_pairs']==0
    assert row['ranking_seconds']>0
    assert row['remediation_validation_seconds']>0
    assert row['analysis_time_seconds']>=row['ranking_seconds']+row['remediation_validation_seconds']
    assert result['shared_preprocessing_seconds']>0
    assert result['methods']['greedy']['ranking_diagnostics']
    assert nx.utils.graphs_equal(env.G,original)


def test_inconclusive_planners_receive_no_shared_pool_candidates(monkeypatch):
    env = security_fixture('independent')
    def inconclusive(*args, **kwargs):
        return {'status':'inconclusive','reachable':None,'path':None,'path_length':None,
                'limit_reason':'max_states','expanded_states':1,'seconds':0.01}
    monkeypatch.setattr(bench, 'plan', inconclusive)
    result = evaluate_choke_point_methods(env, [], k=3)
    for name in ('bfs_single_path', 'dijkstra_single_path'):
        row = result['methods'][name]
        assert row['planner_status'] == 'inconclusive'
        assert row['method_status'] == 'inconclusive_no_ranked_path'
        assert row['ranked_candidates_available'] == 0
        assert row['candidates_selected'] == 0
        assert row['candidate_fill_count'] == 0
        assert row['candidate_selection_basis'] == 'method_ranking_only'


def test_unreachable_planners_receive_no_shared_pool_candidates(monkeypatch):
    env = security_fixture('independent')
    def unreachable(*args, **kwargs):
        return {'status':'unreachable','reachable':False,'path':None,'path_length':None,
                'limit_reason':None,'expanded_states':1,'seconds':0.01}
    monkeypatch.setattr(bench, 'plan', unreachable)
    result = evaluate_choke_point_methods(env, [], k=3)
    for name in ('bfs_single_path', 'dijkstra_single_path'):
        row = result['methods'][name]
        assert row['planner_status'] == 'unreachable'
        assert row['method_status'] == 'unreachable_no_path'
        assert row['ranked_candidates_available'] == 0
        assert row['candidates_selected'] == 0
        assert row['candidate_fill_count'] == 0
