"""V2.2 Controlled benchmark API: registry, fail-closed eligibility, locked inputs, and exact results of the CURRENT runtime.

Two baselines, never mixed: the historical artifacts (generated while AdminTo could be inferred from a name) are immutable and
checked only for integrity in test_v22_historical_baseline.py; the runtime (parser v3) is compared with the reconciliation artifact
generated under the hashed plan, loaded through `reconciliation_v3.load_artifact`, which fails closed on any provenance mismatch.
"""
import hashlib
import json
import time
from pathlib import Path

import pytest
import yaml

from rladpath.api import service as api
from rladpath.experiment_v2 import controlled_v22 as reg
from rladpath.experiment_v2 import online_v22 as o
from rladpath.experiment_v2 import reconciliation_v3 as recon
from rladpath.experiment_v2.data import load_model
from test_upload_workflow import live_client, synthetic_zip, upload

ROOT = Path(__file__).resolve().parents[1]
POLICY_ZIP = ROOT / 'outputs/v2_2/graphs/seed2026102601/v22_dev_2026102601/converted/v22_dev_2026102601.zip'
CHOKE_ZIP = ROOT / 'outputs/v2_2/graphs/ext_seed2026102701/v22_ext_2026102701/converted/v22_ext_2026102701.zip'
POLICY_SNAPSHOT = ROOT / 'outputs/v2_2/graphs/seed2026102601/v22_dev_2026102601/snapshot'
CHOKE_SNAPSHOT = ROOT / 'outputs/v2_2/graphs/ext_seed2026102701/v22_ext_2026102701/snapshot'
LOCKED = ['configs/v2_2_risk_freeze.yaml', 'configs/v2_2_q_config_frozen_v1.yaml', 'configs/v2_2_action_risk.yaml', 'configs/v2_2.yaml',
          'outputs/v2_2/V2_2_VERDICT.json', 'outputs/v2_2/tuning/20261024T092558Z/confirmation_result.json',
          'outputs/v2_2/extension/20261024T100057Z/extension_result.json']
FORBIDDEN_FIELDS = {'seed': 1, 'seeds': [1], 'episodes': 5, 'qEpisodes': 5, 'alpha': .1, 'gamma': .5, 'rewardProfile': 'R1',
                    'riskProfileId': 'balanced', 'horizon': 3, 'entry': 'x', 'target': 'y', 'goalMode': 'OBJECT_CONTROL',
                    'baselineCost': 1}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def snapshot_config(snapshot):
    return {'manifest': str(Path(snapshot) / 'manifest.yaml')}


def graph_of(snapshot):
    graph, actions, _ = load_model({'dataset_dir': str(Path(snapshot) / 'json'), 'manifest': str(Path(snapshot) / 'manifest.yaml')})
    return graph, actions


@pytest.fixture(scope='module')
def baseline():
    """Expected values of the parser-v3 runtime. A missing or mismatching artifact is a provenance failure, not a skip."""
    try:
        return recon.load_artifact()
    except recon.ReconciliationError as error:
        pytest.fail(f'parser-v3 baseline provenance failed closed: {error}')


@pytest.fixture(scope='module')
def policy_graph():
    return graph_of(POLICY_SNAPSHOT)


@pytest.fixture(scope='module')
def choke_graph():
    return graph_of(CHOKE_SNAPSHOT)


@pytest.fixture(scope='module')
def client(tmp_path_factory):
    tmp = tmp_path_factory.mktemp('v22')
    patch = pytest.MonkeyPatch()
    for name, value in (('UPLOADS_DIR', tmp/'uploads'), ('CONFIG_DATASETS_DIR', tmp/'registry'), ('TASKS_DIR', tmp/'tasks'),
                        ('JOBS_DIR', tmp/'jobs'), ('V2_JOBS_DIR', tmp/'v2jobs'), ('V22_JOBS_DIR', tmp/'v22jobs'),
                        ('GRAPH_CACHE_DIR', tmp/'graph-cache'), ('V2_PROCS', {}), ('V22_PROCS', {})):
        patch.setattr(api, name, value)
    api.clear_dataset_cache()
    with live_client() as http:
        yield http
    patch.undo()


@pytest.fixture(scope='module')
def datasets(client, tmp_path_factory):
    ids = {}
    for name, path in (('policy', POLICY_ZIP), ('choke', CHOKE_ZIP)):
        assert path.is_file(), f'missing controlled ZIP {path}'
        response = upload(client, path)
        assert response.status_code == 201, response.text
        ids[name] = response.json()['id']
    other = upload(client, synthetic_zip(tmp_path_factory.mktemp('other')/'synthetic.zip'))
    assert other.status_code == 201, other.text
    ids['other'] = other.json()['id']
    return ids


def wait(client, job_id, limit=240):
    deadline = time.monotonic()+limit
    while time.monotonic() < deadline:
        record = client.get(f'/api/v2-2/analyze/{job_id}').json()
        if record['status'] in ('completed', 'failed', 'interrupted'):
            return record
        time.sleep(.5)
    pytest.fail('controlled analysis did not finish')


# ------------------------------------------------------------------------------------------------ registry
def test_registry_recognises_exactly_the_two_controlled_zips():
    registry = reg.load_registry()
    assert {g['group']: g['source_zip_sha256'] for g in registry['datasets']} == {
        'policy_t1_t3': '83498f40ae3e9f5b6f2295c73a7e1b24b34682d07b71b59960619565a89d1ae1',
        'choke_t4_t6': 'c35f66d88a14ea391de0c36c3536df6fa45b0a9a133b2215d62c7308bcd9be4f'}
    assert sha(POLICY_ZIP) == registry['datasets'][0]['source_zip_sha256'] and sha(CHOKE_ZIP) == registry['datasets'][1]['source_zip_sha256']
    assert [t['task_id'] for g in registry['datasets'] for t in g['tasks']] == [
        't1_admin_vs_acl', 't2_two_step_prefix', 't3_admin_vs_acl_variant', 't4_three_routes', 't5_late_branch', 't6_nested_switch']
    for group in registry['datasets']:
        assert (group['dataset_class'], group['synthetic'], group['empirical'], group['topology_overlay']) == (
            'adsynth_derived_controlled', True, False, True)


def test_registry_tasks_match_the_overlay_receipts_and_the_graph(policy_graph, choke_graph):
    registry = reg.load_registry()
    for group, (graph, _) in zip(registry['datasets'], (policy_graph, choke_graph)):
        for task in group['tasks']:
            reg.check_graph(graph, task)


def test_mapping_uses_the_source_hash_not_the_dataset_id(policy_graph):
    graph, _ = policy_graph
    first = reg.eligibility('UP_AAAA', snapshot_config(POLICY_SNAPSHOT), graph)
    second = reg.eligibility('UP_BBBB', snapshot_config(POLICY_SNAPSHOT), graph)
    assert first['eligible'] and second['eligible'] and first['group'] == second['group'] == 'policy_t1_t3'
    assert [t['taskId'] for t in first['tasks']] == [t['taskId'] for t in second['tasks']]


def test_entry_or_target_missing_from_the_graph_fails_closed(policy_graph):
    graph, _ = policy_graph
    task = dict(reg.load_registry()['datasets'][0]['tasks'][0])
    with pytest.raises(reg.ControlledError) as error:
        reg.check_graph(graph, {**task, 'entry': 'S-1-5-21-0-0-0-1'})
    assert error.value.code == 'task_not_in_graph'
    with pytest.raises(reg.ControlledError) as error:
        reg.check_graph(graph, {**task, 'target_name': 'SOMEONE ELSE@TESTLAB.LOCALE'})
    assert error.value.code == 'task_name_mismatch'
    import networkx as nx
    empty = nx.MultiDiGraph()
    assert reg.eligibility('UP_X', snapshot_config(POLICY_SNAPSHOT), empty)['eligible'] is False


def test_discrimination_flags_a_task_that_cannot_separate_methods():
    assert o.discrimination(gap=0.0, switch_states=0)[0] is False
    flagged, reasons = o.discrimination(gap=0.0, switch_states=0)
    assert any('không công bố phương pháp thắng' in r for r in reasons) and len(reasons) == 3
    assert o.discrimination(gap=9.9, switch_states=4) == (True, [])


# ------------------------------------------------------------------------------------------------ API
def test_endpoint_lists_the_registered_tasks_only_for_a_controlled_dataset(client, datasets):
    policy = client.get(f"/api/v2-2/datasets/{datasets['policy']}/tasks").json()
    assert policy['eligible'] is True and policy['contract'] == 'V2.2_CONTROLLED' and policy['group'] == 'policy_t1_t3'
    assert [t['taskId'] for t in policy['tasks']] == ['t1_admin_vs_acl', 't2_two_step_prefix', 't3_admin_vs_acl_variant']
    assert policy['synthetic'] is True and policy['empirical'] is False and policy['sourceZipSha256'] == sha(POLICY_ZIP)
    choke = client.get(f"/api/v2-2/datasets/{datasets['choke']}/tasks").json()
    assert [t['demoRole'] for t in choke['tasks']] == ['choke_primary_policy_diagnostic', 'policy_and_choke_primary',
                                                       'choke_primary_policy_diagnostic']
    assert choke['tasks'][1]['horizon'] == 9 and choke['tasks'][1]['targetName'] == 'EX01HVCOMPUTER.TESTLAB.LOCALE'
    other = client.get(f"/api/v2-2/datasets/{datasets['other']}/tasks").json()
    assert other['eligible'] is False and other['tasks'] == [] and 'không tự chuyển sang R1' in other['reason']
    assert client.get('/api/v2-2/datasets/UP_UNKNOWN/tasks').status_code == 404


def test_non_controlled_dataset_and_unknown_task_are_refused_before_any_worker(client, datasets):
    refused = client.post('/api/v2-2/analyze', json={'datasetId': datasets['other'], 'taskId': 't5_late_branch'})
    assert refused.status_code == 422 and 'R1' in json.dumps(refused.json())
    wrong = client.post('/api/v2-2/analyze', json={'datasetId': datasets['policy'], 'taskId': 't5_late_branch'})
    assert wrong.status_code == 422 and 't1_admin_vs_acl' in json.dumps(wrong.json())
    assert client.post('/api/v2-2/analyze', json={'datasetId': datasets['policy'], 'taskId': 'nope'}).status_code == 422
    assert not list(api.V22_JOBS_DIR.glob('*')) if api.V22_JOBS_DIR.exists() else True


@pytest.mark.parametrize('field', sorted(FORBIDDEN_FIELDS))
def test_request_cannot_override_any_frozen_setting(client, datasets, field):
    body = {'datasetId': datasets['policy'], 'taskId': 't1_admin_vs_acl', field: FORBIDDEN_FIELDS[field]}
    assert client.post('/api/v2-2/analyze', json=body).status_code == 422
    assert not list(api.V22_JOBS_DIR.glob('*')) if api.V22_JOBS_DIR.exists() else True


def test_only_one_analysis_runs_at_a_time_across_both_modes(client, datasets):
    class Busy:
        def poll(self): return None
    api.V2_PROCS['busy'] = (Busy(), time.perf_counter())
    try:
        assert client.post('/api/v2-2/analyze', json={'datasetId': datasets['policy'], 'taskId': 't1_admin_vs_acl'}).status_code == 429
    finally:
        api.V2_PROCS.pop('busy', None)
    api.V22_PROCS['busy'] = (Busy(), time.perf_counter())
    try:
        body = {'datasetId': datasets['policy'], 'entry': 'a', 'target': 'b'}
        assert client.post('/api/v2/analyze', json=body).status_code in (404, 422, 429)
        assert client.post('/api/v2-2/analyze', json={'datasetId': datasets['policy'], 'taskId': 't1_admin_vs_acl'}).status_code == 429
    finally:
        api.V22_PROCS.pop('busy', None)


# ------------------------------------------------------------------------------------------------ frozen inputs
def test_frozen_inputs_verify_and_a_changed_freeze_is_refused(monkeypatch):
    group = reg.load_registry()['datasets'][1]
    evidence, qf, amendment, plan, seeds = o.verify_frozen(group)
    assert seeds == [31, 32, 33, 34, 35] and qf['q_learning']['episodes'] == 10000 and qf['q_learning']['exploration'] == 'epsilon_greedy'
    assert evidence['riskFreezeSha256'] and evidence['qFreezeSha256'] and plan['choke_rollout_episodes'] == 3000
    assert o.verify_frozen(reg.load_registry()['datasets'][0])[4] == [21, 22, 23, 24, 25]

    def tampered():
        raise ValueError('V2.2 risk freeze violated: risk_table')
    monkeypatch.setattr(o.freeze_v22, 'verify_freeze', tampered)
    with pytest.raises(o.AnalysisError) as error:
        o.verify_frozen(group)
    assert error.value.code == 'frozen_config_violated' and error.value.http == 409


def test_exact_profile_reproduces_the_reference_exact_values(policy_graph):
    graph, actions = policy_graph
    task = reg.load_registry()['datasets'][0]['tasks'][0]
    cfg = o.v22.read_config()
    table, p_max = o.v22.load_table22(ROOT / cfg['data']['action_table'])
    spec = {'entry': task['entry'], 'target': task['target'], 'horizon': task['horizon'], 'goal_mode': 'OBJECT_CONTROL', 'task_id': 't1'}
    env = o.v22.make_env22(cfg, table, p_max, graph, actions, spec)
    assert type(env).__name__ == 'SecurityAwareEnvV22'
    dp = o.ag.solve_with_action_values(env)
    ref = o.tu.Reference(env, dp, o.ag)
    value, goal, blocked, detections, steps = o.exact_profile(env, lambda s, c: ref.dp_choose(s))
    assert value == pytest.approx(ref.v_dp, abs=1e-9) and 0 < goal <= 1 and 0 <= blocked < 1 and detections > 0 and steps > 1
    assert goal + blocked <= 1 + 1e-9


# ------------------------------------------------------------------------------------------------ end to end, vs official artifacts
@pytest.fixture(scope='module')
def t5(client, datasets):
    before = {p: sha(ROOT / p) for p in LOCKED}
    started = client.post('/api/v2-2/analyze', json={'datasetId': datasets['choke'], 'taskId': 't5_late_branch'})
    assert started.status_code == 202, started.text
    record = wait(client, started.json()['jobId'])
    assert record['status'] == 'completed', record
    assert before == {p: sha(ROOT / p) for p in LOCKED}, 'a locked artifact changed'
    return record


def test_t5_end_to_end_contract_integrity_and_values(t5, baseline):
    r = t5['result']
    assert t5['contract'] == 'V2.2_CONTROLLED' and r['evaluationContract'] == 'V2.2_CONTROLLED' and r['contractCompatible'] is True
    assert r['datasetClassification'] == {'datasetClass': 'adsynth_derived_controlled', 'synthetic': True, 'empirical': False,
                                          'topologyOverlay': True, 'purpose': 'adaptive_policy_benchmark'}
    assert r['integrity']['passed'] is True and r['integrity']['sourceZipSha256'] == sha(CHOKE_ZIP)
    assert r['integrity']['frozenEnvironment'] == 'SecurityAwareEnvV22'
    assert r['integrity']['riskFreezeSha256'] == yaml.safe_load((ROOT/'configs/v2_2_risk_freeze.yaml').read_text())['freeze_sha256']
    assert r['training'] == {'algorithm': 'q_learning', 'episodesPerSeed': 10000, 'seeds': [31, 32, 33, 34, 35],
                             'exploration': 'epsilon_greedy', 'candidate': 'C', 'configFrozen': True}
    assert r['task']['taskId'] == 't5_late_branch' and r['task']['horizon'] == 9
    assert set(r['methods']) == {'static_dijkstra', 'replanning_dijkstra', 'exact_dp', 'q_learning'}
    assert r['methods']['exact_dp']['role'] == 'oracle' and r['methods']['q_learning']['replayValid'] is True
    expected = recon.expected_task(baseline, 't5_late_branch')
    assert r['policyComparison']['qOverDpMean'] == pytest.approx(expected['policyComparison']['qOverDpMean'], abs=1e-5)
    assert r['policyComparison']['exactValues']['dp'] == pytest.approx(expected['policyComparison']['exactValues']['dp'], abs=1e-5)
    assert r['policyComparison']['exactValues']['staticDijkstra'] == pytest.approx(
        expected['policyComparison']['exactValues']['staticDijkstra'], abs=1e-5)
    assert [s['seed'] for s in r['methods']['q_learning']['seedValues']] == expected['seeds'] == [31, 32, 33, 34, 35]
    assert r['qualityGate']['policyGate']['pass'] is expected['qualityGate']['policyGate']['pass']
    assert r['qualityGate']['commonEvaluator'] is True and r['qualityGate']['discriminative'] is expected['qualityGate']['discriminative']
    assert {k: (w['win'], w['tie'], w['loss']) for k, w in r['policyComparison']['winTieLoss'].items()} == {
        k: (w['win'], w['tie'], w['loss']) for k, w in expected['policyComparison']['winTieLoss'].items()}
    # the claim is whatever the analyzer decided for this baseline; it must also be consistent with the numbers behind it
    assert r['claimScope']['policyClaim'] == expected['claimScope']['policyClaim']
    if r['claimScope']['policyClaim'] == 'q_beats_all_baselines_in_this_cluster':
        assert r['qualityGate']['policyGate']['pass'] and r['qualityGate']['discriminative']
        assert all(w['win'] == w['seeds'] for w in r['policyComparison']['winTieLoss'].values())
    assert r['claimScope']['universalSuperiorityClaimed'] is False
    assert r['claimScope']['dpIsOracleNotBaseline'] is True and r['limitations']
    def keys(node):
        if isinstance(node, dict):
            for k, v in node.items():
                yield k
                yield from keys(v)
        elif isinstance(node, list):
            for item in node:
                yield from keys(item)
    assert not [k for k in keys(r) if 'remediat' in k.lower() or 'powershell' in k.lower()]
    assert any('không tạo remediation' in text for text in r['limitations'])


def test_t5_choke_point_ranking_matches_the_parser_v3_baseline(t5, baseline):
    c = t5['result']['chokePointComparison']
    expected = recon.expected_task(baseline, 't5_late_branch')['chokePointComparison']
    assert c['groundTruthStatus'] == expected['groundTruthStatus'] == 'complete'
    assert c['positiveCount'] == expected['positiveCount'] and c['candidateUniverse'] == expected['candidateUniverse']
    for name in ('q_learning', 'static_dijkstra'):
        for metric in ('first_positive_rank', 'hit_at_1'):
            assert c['methods'][name]['metrics'][metric] == expected['methods'][name]['metrics'][metric], (name, metric)
    assert c['rollout'] == {'episodes': 3000, 'trainingSeeds': [31, 32, 33, 34, 35], 'replayChecked': True} == expected['rollout']
    claim = t5['result']['claimScope']['chokePointClaim']
    assert claim == recon.expected_task(baseline, 't5_late_branch')['claimScope']['chokePointClaim']
    if claim == 'q_ranks_ground_truth_first_where_baselines_do_not':   # a claim must be backed by the numbers behind it
        q, d = (c['methods'][n]['metrics']['hit_at_1'] for n in ('q_learning', 'static_dijkstra'))
        assert q > d and c['methods']['q_learning']['top'][0]['groundTruthPositive'] is True


def test_t6_choke_ranks_follow_the_parser_v3_baseline_and_policy_is_only_diagnostic(client, datasets, baseline):
    record = wait(client, client.post('/api/v2-2/analyze', json={'datasetId': datasets['choke'], 'taskId': 't6_nested_switch'}).json()['jobId'])
    assert record['status'] == 'completed', record
    r = record['result']
    c = r['chokePointComparison']
    expected = recon.expected_task(baseline, 't6_nested_switch')
    for name in ('q_learning', 'static_dijkstra'):
        assert c['methods'][name]['metrics']['first_positive_rank'] == expected['chokePointComparison']['methods'][name]['metrics']['first_positive_rank']
    assert r['qualityGate']['policyGate']['pass'] is expected['qualityGate']['policyGate']['pass']
    # the role of t6 makes the policy result diagnostic whatever the numbers are
    assert r['claimScope']['policyClaim'] == expected['claimScope']['policyClaim'] == 'diagnostic_only'
    assert r['claimScope']['policyIsDiagnosticOnly'] is True
    assert r['policyComparison']['winTieLoss']['replanning_dijkstra']['loss'] == expected['policyComparison']['winTieLoss']['replanning_dijkstra']['loss']
    assert r['policyComparison']['qOverDpMean'] == pytest.approx(expected['policyComparison']['qOverDpMean'], abs=1e-5)


def test_policy_task_has_no_choke_section_and_history_is_tagged(client, datasets, baseline):
    record = wait(client, client.post('/api/v2-2/analyze', json={'datasetId': datasets['policy'], 'taskId': 't1_admin_vs_acl'}).json()['jobId'])
    assert record['status'] == 'completed', record
    r = record['result']
    assert r['chokePointComparison'] is None and r['claimScope']['chokePointClaim'] == 'not_applicable'
    expected = recon.expected_task(baseline, 't1_admin_vs_acl')
    assert r['policyComparison']['qOverDpMean'] == pytest.approx(expected['policyComparison']['qOverDpMean'], abs=1e-5)
    assert r['qualityGate']['policyGate']['pass'] is expected['qualityGate']['policyGate']['pass']
    assert r['claimScope']['policyClaim'] == expected['claimScope']['policyClaim']
    assert r['training']['seeds'] == expected['seeds'] == [21, 22, 23, 24, 25]
    jobs = client.get('/api/v2-2/jobs').json()
    assert jobs['contract'] == 'V2.2_CONTROLLED' and jobs['jobs'] and all(j['contract'] == 'V2.2_CONTROLLED' for j in jobs['jobs'])
