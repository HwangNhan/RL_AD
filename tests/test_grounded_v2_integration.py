"""rl_final_integration_v1: grounded-v2 app path (analysis core, Q cache, versioned API, frozen-evidence endpoint).

In-process analysis tests shrink the episode count through a monkeypatched `frozen_config` (speed only: the frozen C5
hyper-parameters themselves are not changed, and a dedicated test checks the production config is 50,000 episodes).
"""
from __future__ import annotations

import ast
import gzip
import hashlib
import inspect
import json
import os
import zipfile
from pathlib import Path

import networkx as nx
import pytest

from rladpath.api import grounded_v2_api as gapi
from rladpath.api import service as api
from rladpath.env import grounded_fixture_v2 as fx
from rladpath.env import grounded_transition_v2 as gt2
from rladpath.experiment_v2 import grounded_analysis_v1 as ga
from rladpath.experiment_v2 import grounded_q_cache_v1 as qcache
from rladpath.experiment_v2 import traditional_baselines_v1 as tb
from test_upload_workflow import live_client

FORBIDDEN_METHOD_KEYS = {'exact_dp', 'dp', 'random', 'weighted_dijkstra', 'replanning_dijkstra', 'bfs', 'untrained', 'oracle'}


@pytest.fixture
def small(monkeypatch):
    original = ga.frozen_config

    def config(root=ga.CODE_ROOT):
        c = original(root)
        return {**c, 'episodes': 400}
    monkeypatch.setattr(ga, 'frozen_config', config)


def run(cache_dir, **extra):
    request = {'entry': 'E', 'target': 'T', 'datasetSha256': 'ab' * 32, 'datasetId': 'FX', **extra}
    return ga.analyze(fx.graph(), fx.actions(), request, cache_dir=cache_dir)


def ladder():
    """E -> A -> B -> T (3 hops) and E -> C -> T (2 hops) plus a dead branch, as plain CONTROL_OBJECT edges."""
    def edge(i, s, t):
        return {'id': i, 'type': 'CONTROL_OBJECT', 'capability': 'GenericAll', 'source': s, 'target': t}
    acts = {'l1': edge('l1', 'E', 'A'), 'l2': edge('l2', 'A', 'B'), 'l3': edge('l3', 'B', 'T'), 's1': edge('s1', 'E', 'C'),
            's2': edge('s2', 'C', 'T'), 'd1': edge('d1', 'E', 'D')}
    g = nx.MultiDiGraph()
    for n in 'EABCDT':
        g.add_node(n, type='User', name=n)
    for a in acts.values():
        g.add_edge(a['source'], a['target'], relation=a['capability'])
    return g, acts


def env_for(seed, horizon=4):
    g, acts = ladder()
    return gt2.GroundedEnv(g, acts, 'E', 'T', horizon, gt2.build_manifest(acts, seed))


# ---- baselines -------------------------------------------------------------------------------------------------------------------
def test_dijkstra_cost_is_one_per_edge():
    env = env_for(1)
    path = tb.fewest_hop_path(env)
    assert path == ['s1', 's2']                      # 2 hops beat the 3-hop chain whatever the probabilities
    greedy = tb.TopologyGreedy(env)
    start = env.initial_state().ad_state
    assert min(h for h in range(1, 5) if greedy.reach_within(start, h)) == len(path)
    names = {n.attr if isinstance(n, ast.Attribute) else n.id for n in ast.walk(ast.parse(inspect.getsource(tb)))
             if isinstance(n, (ast.Attribute, ast.Name))}
    assert not names & {'get_action_params', 'success_probability', 'failure_probability', 'detection_probability', 'manifest'}


@pytest.mark.parametrize('seed', [2, 3, 4, 5, 6])
def test_probability_change_does_not_change_dijkstra_or_greedy(seed):
    a, b = env_for(1), env_for(seed)
    assert a.manifest_sha256 != b.manifest_sha256
    assert tb.fewest_hop_path(a) == tb.fewest_hop_path(b)
    ga_, gb = tb.TopologyGreedy(a), tb.TopologyGreedy(b)
    frontier, seen = [a.initial_state()], 0
    while frontier:
        s = frontier.pop()
        legal = a.legal_actions(s)
        if not legal:
            continue
        seen += 1
        assert ga_(s) == gb(s)
        for act in legal:
            for _, kind in a.outcome_distribution(s, act):
                n, _, done, _ = a.outcome(s, act, kind)
                if not done:
                    frontier.append(n)
    assert seen > 5


def test_greedy_only_chooses_legal_actions_and_ties_are_stable():
    env = env_for(1)
    greedy = tb.TopologyGreedy(env)
    s = env.initial_state()
    choice = greedy(s)
    assert choice in env.legal_actions(s) and choice == 's1'
    failed = gt2.GroundedState(s.ad_state, frozenset({'s1'}))
    # after s1 fails, l1 and d1 both have topological h = 2 (the heuristic ignores failures by design): the tie goes to the
    # smaller stable edge identity, never to a probability
    legal = env.legal_actions(failed)
    assert legal == ['d1', 'l1']
    keys = {a: gt2.edge_key(a, env.actions_dict[a]) for a in legal}
    assert greedy(failed) == min(legal, key=keys.get)
    assert [tb.TopologyGreedy(env_for(1))(s) for _ in range(3)] == ['s1'] * 3


# ---- analysis core ---------------------------------------------------------------------------------------------------------------
def test_production_config_is_frozen_c5_50000_episodes():
    c = ga.frozen_config()
    assert c['episodes'] == 50000
    assert c['hp'] == {'alpha': 0.5, 'alpha_schedule': 'visit', 'gamma': 1.0, 'epsilon_start': 1.0, 'epsilon_min': 0.4,
                       'epsilon_decay': 0.9999389158169231, 'reverse_episode_replay': True, 'reverse_replay_passes': 1,
                       'exploration': 'count_based'}


def test_methods_are_exactly_three_and_no_forbidden_comparator(small, tmp_path):
    r = run(tmp_path)
    assert list(r['methods']) == ['q_learning', 'dijkstra', 'greedy']
    assert set(r) == {'contract_version', 'methods', 'comparison', 'choke_points', 'metadata'}
    assert set(r['choke_points']['methods']) == {'q_learning', 'dijkstra', 'greedy'}
    assert not FORBIDDEN_METHOD_KEYS & set(r['methods'])
    assert r['metadata']['researchSupplementary'] is None
    assert r['metadata']['thesisEvidence'] is False and r['metadata']['holdoutIncluded'] is False
    assert r['methods']['dijkstra']['route']['steps'][0]['actionId'] == 'a1'
    for c in r['choke_points']['methods'].values():
        assert len(c['top3']) == 3 and sum(e['padding'] for e in c['top3']) == c['padded']


def test_supplementary_weighted_dijkstra_stays_outside_methods(small, tmp_path):
    r = run(tmp_path, researchSupplementary=True)
    assert list(r['methods']) == ['q_learning', 'dijkstra', 'greedy']
    assert 'weighted_dijkstra' in r['metadata']['researchSupplementary']


def test_same_dataset_config_seed_gives_same_result(small, tmp_path):
    a, b = run(tmp_path / 'c1'), run(tmp_path / 'c2')           # two empty caches: both train
    assert a['methods']['q_learning']['cache']['status'] == b['methods']['q_learning']['cache']['status'] == 'miss'
    for m in a['methods']:
        for k in ('expected_return', 'p_goal', 'p_detected', 'expected_actions'):
            assert a['methods'][m][k] == b['methods'][m][k]
    key = a['methods']['q_learning']['cache']['key']
    assert (tmp_path / 'c1' / f'{key}.json.gz').read_bytes() == (tmp_path / 'c2' / f'{key}.json.gz').read_bytes()


def test_derived_seed_is_deterministic_and_avoids_holdout_seeds():
    assert ga.derive_seed('x', 1) == ga.derive_seed('x', 1)
    assert ga.derive_seed('x', 1) not in ga.HOLDOUT_SEEDS
    with pytest.raises(ga.AnalysisError):
        ga.analyze(fx.graph(), fx.actions(), {'entry': 'E', 'target': 'T', 'datasetSha256': 'ab' * 32, 'seed': 103}, cache_dir='unused')


def test_cache_miss_hit_and_corruption(small, tmp_path):
    a = run(tmp_path)
    key = a['methods']['q_learning']['cache']['key']
    b = run(tmp_path)
    assert b['methods']['q_learning']['cache']['status'] == 'hit'
    assert b['methods']['q_learning']['expected_return'] == a['methods']['q_learning']['expected_return']
    data = tmp_path / f'{key}.json.gz'
    raw = bytearray(data.read_bytes())
    raw[-5] ^= 0xFF
    data.write_bytes(bytes(raw))
    c = run(tmp_path)
    assert c['methods']['q_learning']['cache']['status'] == 'corrupt_retrained'
    assert c['methods']['q_learning']['cache']['corrupt_reason'] in ('size_mismatch', 'sha256_mismatch')
    assert c['methods']['q_learning']['expected_return'] == a['methods']['q_learning']['expected_return']
    assert run(tmp_path)['methods']['q_learning']['cache']['status'] == 'hit'


def test_cache_round_trip_is_exact_and_rejects_bad_input(tmp_path):
    env = fx.make_env()
    from rladpath.training import grounded_q_trainer_v2 as gq
    q, _ = gq.train(env, 7, ga.frozen_config()['hp'], 200)
    key = 'c' * 64
    qcache.save(tmp_path, key, q, {'test': True})
    loaded, meta = qcache.load(tmp_path, key)
    assert loaded == q and meta['states'] == len(q)
    with pytest.raises(ValueError):
        qcache.load(tmp_path, '../' + 'c' * 61)
    with pytest.raises(ValueError):
        qcache.save(tmp_path, 'C' * 64, q, {})
    assert qcache.load(tmp_path, 'd' * 64) is None
    meta_path = tmp_path / f'{key}.meta.json'
    record = json.loads(meta_path.read_text(encoding='utf-8'))
    meta_path.write_text(json.dumps({**record, 'schema': 'other'}), encoding='utf-8')
    with pytest.raises(qcache.CacheCorrupt):
        qcache.load(tmp_path, key)
    # a payload with a valid hash but a wrong schema is still refused (nothing is trusted on hash alone)
    bad = gzip.compress(json.dumps({'schema': qcache.SCHEMA, 'key': key, 'rows': [['not-a-list', {}]]}).encode())
    (tmp_path / f'{key}.json.gz').write_bytes(bad)
    meta_path.write_text(json.dumps({**record, 'bytes': len(bad), 'sha256': hashlib.sha256(bad).hexdigest()}), encoding='utf-8')
    with pytest.raises(qcache.CacheCorrupt) as error:
        qcache.load(tmp_path, key)
    assert error.value.reason == 'row_schema'


def test_cache_refuses_a_linked_directory(tmp_path):
    real = tmp_path / 'real'
    real.mkdir()
    link = tmp_path / 'link'
    try:
        os.symlink(real, link, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip('symlinks need privileges on this machine')
    with pytest.raises(qcache.CacheCorrupt):
        qcache.load(link, 'e' * 64)


def test_cache_module_never_unpickles():
    names = {n.id for n in ast.walk(ast.parse(inspect.getsource(qcache))) if isinstance(n, ast.Name)}
    assert 'pickle' not in names and 'marshal' not in names


# ---- API -------------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def client():
    with live_client() as c:      # httpx is not installed: same live uvicorn client as the other API tests
        yield c


def test_rl_final_results_serves_frozen_numbers(client):
    r = client.get('/api/research/rl-final-results')
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {'methods', 'comparison', 'choke_points', 'metadata'}
    assert list(body['methods']) == ['q_learning', 'dijkstra', 'greedy']
    v = {m: body['methods'][m]['values'] for m in body['methods']}
    assert round(v['q_learning']['expected_return'], 4) == 50.5648
    assert round(v['dijkstra']['expected_return'], 4) == 37.7915
    assert round(v['greedy']['expected_return'], 4) == 42.8133
    assert v['dijkstra']['stored_path_bytes'] == 145.0
    ret = next(c for c in body['comparison'] if c['metric'] == 'expected_return')
    assert ret['vs']['dijkstra']['outcome'] == 'q_wins' and ret['vs']['greedy']['outcome'] == 'not_confirmed'
    assert 'exact_dp' not in json.dumps(body['methods'])


def test_rl_final_results_fails_closed_when_evidence_changes(client, tmp_path, monkeypatch):
    manifest = json.loads(gapi.EVIDENCE_MANIFEST.read_text(encoding='utf-8'))
    for f in manifest['files']:
        if f['path'].endswith('main_benchmark.csv'):
            f['sha256'] = '0' * 64
    fake = tmp_path / 'm.json'
    fake.write_text(json.dumps(manifest), encoding='utf-8')
    monkeypatch.setattr(gapi, 'EVIDENCE_MANIFEST', fake)
    assert client.get('/api/research/rl-final-results').status_code == 409


def test_figure_endpoint_refuses_traversal(client):
    assert client.get('/api/research/rl-final-results/figures/..%2FFINAL_EVIDENCE_MANIFEST.json').status_code == 404
    from http.client import HTTPConnection
    conn = HTTPConnection('127.0.0.1', client.port, timeout=30)
    conn.request('GET', '/api/research/rl-final-results/figures/fig_expected_return.png')
    resp = conn.getresponse()
    assert resp.status == 200 and resp.read()[1:4] == b'PNG'
    conn.close()


def test_analysis_id_and_unknown_runs_are_404(client, tmp_path, monkeypatch):
    monkeypatch.setattr(gapi, 'ANALYSES_DIR', tmp_path)
    assert client.get('/api/analysis/grounded-v2/not-an-id').status_code == 404
    assert client.get('/api/analysis/grounded-v2/' + 'a' * 32).status_code == 404
    assert client.get('/api/analysis/grounded-v2/' + 'a' * 32 + '/export').status_code == 404
    assert client.get('/api/analysis/grounded-v2/history').json() == {'analyses': []}


def test_request_validation(client, monkeypatch):
    graph = nx.MultiDiGraph()
    graph.add_node('U', name='u')
    graph.add_node('G', name='g')
    monkeypatch.setattr(gapi, '_dataset_identity', lambda service, dataset_id: ('cfg.yaml', 'ab' * 32, 'x.zip', graph))
    assert client.post('/api/analysis/grounded-v2', json={'datasetId': 'D', 'entry': 'U', 'target': 'G', 'seed': 102}).status_code == 422
    assert client.post('/api/analysis/grounded-v2', json={'datasetId': 'D', 'entry': 'U', 'target': 'Z'}).status_code == 422
    assert client.post('/api/analysis/grounded-v2', json={'datasetId': 'D', 'entry': 'U', 'target': 'U'}).status_code == 422
    assert client.post('/api/analysis/grounded-v2', json={'datasetId': 'D', 'entry': 'U', 'target': 'G', 'methods': ['dp']}).status_code == 422


def test_history_and_export_of_a_completed_run(client, small, tmp_path, monkeypatch):
    monkeypatch.setattr(gapi, 'ANALYSES_DIR', tmp_path / 'runs')
    result = run(tmp_path / 'cache')
    aid = 'f' * 32
    d = tmp_path / 'runs' / aid
    d.mkdir(parents=True)
    (d / 'request.json').write_text(json.dumps({'analysisId': aid, 'datasetId': 'FX', 'startedAt': '2026-11-04T00:00:00+00:00',
                                                 'entry': 'E', 'target': 'T'}), encoding='utf-8')
    result['metadata']['datasetName'] = 'fixture'
    (d / 'result.json').write_text(json.dumps(result), encoding='utf-8')
    rows = client.get('/api/analysis/grounded-v2/history').json()['analyses']
    assert rows[0]['analysisId'] == aid and rows[0]['status'] == 'completed' and set(rows[0]['returns']) == {'q_learning', 'dijkstra', 'greedy'}
    j = client.get(f'/api/analysis/grounded-v2/{aid}/export?format=json')
    assert j.status_code == 200 and json.loads(j.text)['methods'].keys() == result['methods'].keys()
    c = client.get(f'/api/analysis/grounded-v2/{aid}/export?format=csv')
    assert c.status_code == 200 and c.text.splitlines()[0] == 'metric,direction,q_learning,dijkstra,greedy,best'
    md = client.get(f'/api/analysis/grounded-v2/{aid}/export?format=md')
    assert md.status_code == 200 and 'không phải bằng chứng luận văn' in md.text
    assert client.get(f'/api/analysis/grounded-v2/{aid}/export?format=pickle').status_code == 422
    running = tmp_path / 'runs' / ('e' * 32)
    running.mkdir()
    (running / 'request.json').write_text(json.dumps({'startedAt': '2999-01-01T00:00:00+00:00'}), encoding='utf-8')
    assert client.get(f"/api/analysis/grounded-v2/{'e' * 32}/export").status_code == 409


# ---- ZIP intake (existing safe path used by the grounded-v2 flow) -----------------------------------------------------------------
def make_zip(path, files):
    with zipfile.ZipFile(path, 'w') as z:
        for name, data in files.items():
            z.writestr(name, data)
    return path


@pytest.fixture
def upload_client(tmp_path, monkeypatch):
    monkeypatch.setattr(api, 'UPLOADS_DIR', tmp_path / 'uploads')
    monkeypatch.setattr(api, 'CONFIG_DATASETS_DIR', tmp_path / 'registry')
    monkeypatch.setattr(api, 'GRAPH_CACHE_DIR', tmp_path / 'graph-cache')
    api.clear_dataset_cache()
    with live_client() as c:
        yield c


def post_zip(client, path):
    return client.post('/api/datasets/upload', content=Path(path).read_bytes(),
                       headers={'content-type': 'application/zip', 'x-upload-filename': Path(path).name})


@pytest.mark.parametrize('files', [
    {'../evil_users.json': b'{"data":[],"meta":{"type":"users","count":0,"version":6}}'},
    {'readme.txt': b'no json here'},
    {'users.json': b'{not json'},
])
def test_unsafe_or_malformed_zip_is_refused(upload_client, tmp_path, files):
    r = post_zip(upload_client, make_zip(tmp_path / 'bad.zip', files))
    assert r.status_code == 422
    assert not list((tmp_path / 'registry').glob('*.yaml')) if (tmp_path / 'registry').exists() else True


def test_not_a_zip_is_refused(upload_client, tmp_path):
    p = tmp_path / 'fake.zip'
    p.write_bytes(b'PK\x03\x04 truncated')
    assert post_zip(upload_client, p).status_code == 422


def test_end_to_end_zip_to_grounded_analysis_with_cache_hit(upload_client, tmp_path, monkeypatch):
    """Real intake + real worker subprocess + real C5 (50,000 episodes) on a one-hop synthetic SharpHound ZIP."""
    import time
    from test_upload_workflow import synthetic_zip
    monkeypatch.setattr(gapi, 'ANALYSES_DIR', tmp_path / 'analyses')
    monkeypatch.setattr(gapi, 'CACHE_DIR', tmp_path / 'qcache')
    r = post_zip(upload_client, synthetic_zip(tmp_path / 'synthetic.zip'))
    assert r.status_code == 201, r.text
    dataset_id = r.json()['id']
    ep = upload_client.get(f'/api/analysis/grounded-v2/datasets/{dataset_id}/endpoints').json()
    names = {n['name'].split('@')[0].lower(): n['id'] for n in ep['nodes']}
    body = {'datasetId': dataset_id, 'entry': names['entry'], 'target': names['target'], 'goalMode': 'MEMBERSHIP_REACHED'}
    rows = []
    for _ in range(2):
        started = upload_client.post('/api/analysis/grounded-v2', json=body)
        assert started.status_code == 202, started.text
        aid = started.json()['analysisId']
        deadline = time.time() + 300
        row = upload_client.get(f'/api/analysis/grounded-v2/{aid}').json()
        while row['status'] == 'running' and time.time() < deadline:
            time.sleep(0.5)
            row = upload_client.get(f'/api/analysis/grounded-v2/{aid}').json()
        assert row['status'] == 'completed', row
        rows.append(row['result'])
    a, b = rows
    assert list(a['methods']) == ['q_learning', 'dijkstra', 'greedy']
    assert a['metadata']['config']['episodes'] == 50000
    assert [x['methods']['q_learning']['cache']['status'] for x in rows] == ['miss', 'hit']
    assert all(a['methods'][m]['expected_return'] == b['methods'][m]['expected_return'] for m in a['methods'])
    hist = upload_client.get('/api/analysis/grounded-v2/history').json()['analyses']
    assert len(hist) == 2 and all(h['status'] == 'completed' for h in hist)


def test_worker_write_retries_a_windows_sharing_violation(tmp_path, monkeypatch):
    """The API may hold progress.json open while the worker renames over it (WinError 5 on Windows): retry, then succeed."""
    real, calls = os.replace, []

    class AccessDenied(OSError):     # the attribute the Windows branch reads; POSIX ignores the winerror argument of OSError()
        winerror = 5

    def flaky(src, dst):
        calls.append(dst)
        if len(calls) < 3:
            raise AccessDenied(13, 'Access is denied')
        return real(src, dst)
    monkeypatch.setattr(ga.os, 'replace', flaky)
    monkeypatch.setattr(ga.time, 'sleep', lambda s: None)
    ga._atomic(tmp_path / 'progress.json', {'phase': 'x'})
    assert len(calls) == 3 and json.loads((tmp_path / 'progress.json').read_text(encoding='utf-8')) == {'phase': 'x'}


# ---- regressions of rl_release_uat_v1 (each one reproduced over HTTP first: release_uat_v1/UAT_FIXES.md) -----------------------------
def test_methods_declare_their_variant(small, tmp_path):
    m = run(tmp_path)['methods']
    assert m['dijkstra']['variant'] == 'static_fewest_hop_abort'
    assert m['greedy']['variant'] == 'topology_only_hop_greedy'
    assert m['q_learning']['variant'] == 'goal_aware_filtered_q_c5'


def test_goal_mode_the_target_cannot_satisfy_is_a_stable_error(tmp_path):
    with pytest.raises(ga.AnalysisError) as error:
        run(tmp_path, goalMode='REPLICATION_REACHED')
    assert error.value.code == 'invalid_goal'
    assert 'ValueError' not in error.value.message


def test_stages_are_reported_in_order(small, tmp_path):
    seen = []
    ga.analyze(fx.graph(), fx.actions(), {'entry': 'E', 'target': 'T', 'datasetSha256': 'ab' * 32}, cache_dir=tmp_path,
               progress=lambda phase, fraction, stage=None: seen.append(stage))
    assert seen == ['checking_config', 'building_env', 'cache_load', 'training_q', 'evaluating', 'evaluating', 'ranking_choke', 'finalizing']


def test_dp_limit_keeps_the_ranking_and_marks_choke_inconclusive(small, tmp_path, monkeypatch):
    from rladpath.env import grounded_exact_eval_v2 as ev

    def over_limit(*args, **kwargs):
        raise ev.Timeout('over the limit')
    monkeypatch.setattr(ga, 'remediation', over_limit)
    r = run(tmp_path)
    assert r['choke_points']['status'] == 'inconclusive' and r['choke_points']['reason'] == 'Timeout'
    assert all(len(c['top3']) == 3 and 'delta_V' not in c for c in r['choke_points']['methods'].values())


class FakeProc:
    def __init__(self, code=None):
        self.code, self.killed, self.pid = code, False, 999999

    def poll(self):
        return self.code

    def kill(self):
        self.killed, self.code = True, -9

    def wait(self, timeout=None):
        return self.code


def run_dir(root, aid):
    d = root / aid
    d.mkdir(parents=True)
    (d / 'request.json').write_text(json.dumps({'analysisId': aid, 'startedAt': '2999-01-01T00:00:00+00:00'}), encoding='utf-8')
    return d


def test_job_over_the_limit_is_killed_and_recorded(tmp_path, monkeypatch):
    monkeypatch.setattr(gapi, 'ANALYSES_DIR', tmp_path)
    monkeypatch.setattr(gapi, 'TIMEOUT_SECONDS', 0.0)
    aid, proc = 'a' * 32, FakeProc()
    d = run_dir(tmp_path, aid)
    monkeypatch.setattr(gapi, 'PROCS', {aid: (proc, 0.0)})
    row = gapi.status(aid)
    assert proc.killed and row['status'] == 'timed_out' and row['error']['code'] == 'timeout'
    assert not (d / 'result.json').exists()
    assert gapi.status(aid)['error']['code'] == 'timeout'       # terminal: stays failed, never completed


def test_finished_job_is_not_busy_while_its_worker_exits(tmp_path, monkeypatch):
    monkeypatch.setattr(gapi, 'ANALYSES_DIR', tmp_path)
    aid = 'b' * 32
    d = run_dir(tmp_path, aid)
    (d / 'result.json').write_text('{}', encoding='utf-8')

    class Exiting(FakeProc):
        def wait(self, timeout=None):
            self.code = 0
            return 0
    monkeypatch.setattr(gapi, 'PROCS', {aid: (Exiting(), gapi.perf_counter())})
    assert gapi._running() == []


def test_dead_worker_after_an_api_restart_is_interrupted_at_once(tmp_path, monkeypatch):
    monkeypatch.setattr(gapi, 'ANALYSES_DIR', tmp_path)
    monkeypatch.setattr(gapi, 'PROCS', {})
    aid = 'c' * 32
    d = run_dir(tmp_path, aid)
    (d / 'worker.json').write_text(json.dumps({'pid': 999999, 'startToken': 'gone'}), encoding='utf-8')
    row = gapi.status(aid)
    assert row['status'] == 'interrupted' and row['error']['code'] == 'interrupted'


def test_live_worker_after_an_api_restart_stays_running(tmp_path, monkeypatch):
    monkeypatch.setattr(gapi, 'ANALYSES_DIR', tmp_path)
    monkeypatch.setattr(gapi, 'PROCS', {})
    aid = 'd' * 32
    d = run_dir(tmp_path, aid)
    (d / 'worker.json').write_text(json.dumps({'pid': os.getpid(), 'startToken': gapi.process_identity.start_token(os.getpid())}), encoding='utf-8')
    assert gapi.status(aid)['status'] == 'running'


def test_errors_of_the_contract_have_stable_codes_and_no_paths(upload_client, tmp_path):
    bad = make_zip(tmp_path / 'bad.zip', {'../evil_users.json': b'{}'})
    r = upload_client.post('/api/analysis/grounded-v2/upload', content=Path(bad).read_bytes(),
                           headers={'content-type': 'application/zip', 'x-upload-filename': 'bad.zip'})
    assert r.status_code == 422 and r.json()['detail']['code'] == 'invalid_zip'
    r = upload_client.post('/api/analysis/grounded-v2/upload', content=b'x', headers={'content-type': 'text/plain'})
    assert r.status_code == 415 and r.json()['detail']['code'] == 'unsupported_media_type'
    for path, status, code in (('/api/analysis/grounded-v2/' + 'a' * 32, 404, 'analysis_not_found'), ('/api/analysis/grounded-v2/not-an-id', 404, 'analysis_not_found'),
                               ('/api/analysis/grounded-v2/datasets/NOPE/endpoints', 404, 'dataset_not_found'),
                               ('/api/analysis/grounded-v2/' + 'a' * 32 + '/export?format=pickle', 422, 'bad_export_format'),
                               ('/api/research/rl-final-results/figures/nope.png', 404, 'figure_not_found')):
        r = upload_client.get(path)
        assert (r.status_code, r.json()['detail']['code']) == (status, code)
    assert 'C:' not in gapi.PATH_RE.sub('<path>', r'cannot read C:\Users\me\x.json') and '<path>' in gapi.PATH_RE.sub('<path>', 'open /home/me/x.json failed')


def test_second_upload_of_a_zip_keeps_the_dataset(upload_client, tmp_path):
    from test_upload_workflow import synthetic_zip
    data = Path(synthetic_zip(tmp_path / 's.zip')).read_bytes()
    head = {'content-type': 'application/zip', 'x-upload-filename': 's.zip'}
    first = upload_client.post('/api/analysis/grounded-v2/upload', content=data, headers=head)
    assert first.status_code == 201
    again = upload_client.post('/api/analysis/grounded-v2/upload', content=data, headers=head)
    assert again.status_code == 409 and again.json()['detail'] == {**again.json()['detail'], 'code': 'duplicate', 'datasetId': first.json()['id']}


def test_evidence_serves_locked_strengths_and_limitations(client):
    meta = client.get('/api/research/rl-final-results').json()['metadata']
    assert {'metric', 'opponent', 'ci95', 'groups_w_t_l'} <= set(meta['strengths'][0])
    assert not [r for r in meta['strengths'] if r['metric'] == 'Expected return' and r['opponent'] == 'Greedy topology']
    assert [r for r in meta['limitations'] if r['metric'] == 'Expected return' and r['opponent'] == 'Greedy topology']
