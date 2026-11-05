"""rr-pipeline-v1 smoke: fixture -> task -> environment -> train Q (counted-v1) -> exact evaluation -> stored run -> API read-back.

Checks provenance, same-seed reproducibility, missing / altered dataset, wrong artifact version, timeout (inconclusive), failed
runs, and that the API never serves another run's or an altered artifact.
"""
import json
import shutil

import pytest
from rladpath.api import rr_runs
from rladpath.api import service as api
from rladpath.env import reward_reference_exact as rx
from rladpath.experiment_v2 import rr_pipeline as rp
from test_reward_reference_exact import hand_env, U, T, X
from test_upload_workflow import live_client

HP = {'alpha': 0.5, 'alpha_schedule': 'visit', 'gamma': 1.0, 'epsilon_start': 1.0, 'epsilon_min': 0.4,
      'epsilon_decay': 0.95, 'reverse_episode_replay': True, 'reverse_replay_passes': 1, 'exploration': 'count_based'}
EDGES = [(U, X, 'ACLCapability', 'GenericAll'), (X, T, 'ACLCapability', 'GenericAll'), (U, T, 'ACLCapability', 'WriteDacl')]


@pytest.fixture
def dataset(tmp_path):
    path = tmp_path / 'fixture.jsonl'
    path.write_text('{"fixture": "rr-pipeline smoke"}\n', encoding='utf-8')
    return {'path': str(path), 'sha256': rp.check_dataset(path, rp.sha256_file(path))}


def smoke(root, dataset, seed=7, **kw):
    env = hand_env(EDGES, 3, target=T)
    task = {'entry': U, 'target': T, 'horizon': 3, 'goal_mode': 'OBJECT_CONTROL'}
    return rp.run(env, dataset=dataset, task=task, seed=seed, hp=HP, episodes=200, root=root, **kw)


def test_smoke_run_records_provenance_and_exact_metrics(tmp_path, dataset):
    result = smoke(tmp_path / 'runs', dataset)
    assert result['status'] == 'complete' and result['pipeline_version'] == rp.PIPELINE_VERSION
    assert result['trainer_version'] == 'counted-v1' and len(result['trainer_source_sha256']) == 64
    assert result['dataset'] == dataset and result['seed'] == 7 and result['hyper_parameters'] == HP
    assert abs(100.0 * result['goal_probability'] - result['expected_actions'] - result['return']) < 1e-9
    tel = result['telemetry']
    assert tel['environment_steps'] == tel['online_q_updates'] == tel['replay_q_updates']
    assert rp.load_run(tmp_path / 'runs', result['run_id']) == json.loads(json.dumps(result))


def test_same_seed_reproduces_the_q_table_and_the_value(tmp_path, dataset):
    a, b = smoke(tmp_path / 'runs', dataset), smoke(tmp_path / 'runs', dataset)
    assert a['run_id'] != b['run_id']
    assert a['q_table']['sha256'] == b['q_table']['sha256'] and a['return'] == b['return']


def test_missing_or_altered_dataset_fails_closed_before_any_run(tmp_path, dataset):
    with pytest.raises(rp.PipelineInputError, match='missing_dataset'):
        rp.check_dataset(tmp_path / 'absent.jsonl', dataset['sha256'])
    with open(dataset['path'], 'a', encoding='utf-8') as handle:
        handle.write('{"changed": true}\n')
    with pytest.raises(rp.PipelineInputError, match='dataset_hash_mismatch'):
        rp.check_dataset(dataset['path'], dataset['sha256'])


def test_timeout_is_inconclusive_and_a_crash_is_failed(tmp_path, dataset):
    late = smoke(tmp_path / 'runs', dataset, evaluation_seconds=-1.0)
    assert late['status'] == 'inconclusive' and 'timeout' in late['reason'] and 'return' not in late
    broken = rp.run(object(), dataset=dataset, task={}, seed=1, hp=HP, episodes=10, root=tmp_path / 'runs')
    assert broken['status'] == 'failed' and 'return' not in broken
    assert rp.load_run(tmp_path / 'runs', broken['run_id'])['status'] == 'failed'


def test_a_stored_run_is_never_overwritten(tmp_path, dataset):
    first = smoke(tmp_path / 'runs', dataset, run_id='a' * 32)
    with pytest.raises(FileExistsError):
        smoke(tmp_path / 'runs', dataset, run_id='a' * 32)
    assert rp.load_run(tmp_path / 'runs', 'a' * 32) == json.loads(json.dumps(first))


def test_api_serves_only_valid_matching_artifacts(tmp_path, dataset, monkeypatch):
    root = tmp_path / 'runs'
    good, other = smoke(root, dataset), smoke(root, dataset, seed=8)
    monkeypatch.setenv(api.RECOVER_ON_STARTUP_ENV, '0')  # the server must not touch real runs
    monkeypatch.delenv(rr_runs.ENV_VAR, raising=False)
    with live_client() as client:
        assert client.get(f"/api/rr/runs/{good['run_id']}").status_code == 503
        monkeypatch.setenv(rr_runs.ENV_VAR, str(root))
        served(client, root, good, other)


def served(client, root, good, other):
    response = client.get(f"/api/rr/runs/{good['run_id']}")
    assert response.status_code == 200 and response.json()['run_id'] == good['run_id']
    assert response.json()['q_table']['sha256'] == good['q_table']['sha256']
    assert client.get('/api/rr/runs/' + 'f' * 32).status_code == 404
    assert client.get('/api/rr/runs/not-a-run').status_code == 404
    # another run's result copied under this id -> refused, never served as this run
    shutil.copy(root / other['run_id'] / 'result.json', root / good['run_id'] / 'result.json')
    assert client.get(f"/api/rr/runs/{good['run_id']}").status_code == 409
    # wrong pipeline version
    stale = json.loads((root / other['run_id'] / 'result.json').read_text(encoding='utf-8'))
    stale['pipeline_version'] = 'rr-pipeline-v0'
    (root / other['run_id'] / 'result.json').write_text(json.dumps(stale), encoding='utf-8')
    assert client.get(f"/api/rr/runs/{other['run_id']}").status_code == 409


def test_altered_q_table_is_refused(tmp_path, dataset):
    result = smoke(tmp_path / 'runs', dataset)
    (tmp_path / 'runs' / result['run_id'] / 'q_table.pkl').write_bytes(b'not the trained table')
    with pytest.raises(rp.RunArtifactError, match='q_table_hash_mismatch'):
        rp.load_run(tmp_path / 'runs', result['run_id'])


def test_timeout_class_is_the_exact_evaluator_one():
    assert issubclass(rx.Timeout, Exception)


# ---- run() verifies the dataset itself, before any folder exists ------------------------------------------------------------
@pytest.mark.parametrize('bad, message', [
    (lambda d, tmp: {'path': str(tmp / 'absent.jsonl'), 'sha256': d['sha256']}, 'missing_dataset'),
    (lambda d, tmp: {'path': d['path'], 'sha256': '0' * 64}, 'dataset_hash_mismatch'),
    (lambda d, tmp: {'sha256': d['sha256']}, 'missing path'),
    (lambda d, tmp: {'path': d['path']}, 'missing sha256'),
    (lambda d, tmp: {'path': d['path'], 'sha256': d['sha256'][:63]}, 'sha256 is not 64'),
    (lambda d, tmp: {'path': d['path'], 'sha256': d['sha256'].upper()}, 'sha256 is not 64'),
    (lambda d, tmp: {'path': d['path'], 'sha256': 'g' * 64}, 'sha256 is not 64'),
    (lambda d, tmp: [d['path'], d['sha256']], 'not a mapping'),
])
def test_run_rejects_an_invalid_dataset_without_creating_the_run(tmp_path, dataset, bad, message):
    root = tmp_path / 'runs'
    with pytest.raises(rp.PipelineInputError, match=message):
        smoke(root, bad(dataset, tmp_path), run_id='b' * 32)  # caller never called check_dataset
    assert not (root / ('b' * 32)).exists()
    assert not root.exists() or not any(root.iterdir())


def test_run_records_the_sha_it_just_verified(tmp_path, dataset):
    result = smoke(tmp_path / 'runs', dict(dataset, extra='ignored'))
    assert result['dataset'] == {'path': dataset['path'], 'sha256': rp.sha256_file(dataset['path'])}


# ---- load_run(): path containment, size, hash, schema ----------------------------------------------------------------------
def stored(tmp_path, dataset):
    result = smoke(tmp_path / 'runs', dataset)
    folder = tmp_path / 'runs' / result['run_id']
    return tmp_path / 'runs', result['run_id'], folder


def rewrite(folder, change):
    data = json.loads((folder / 'result.json').read_text(encoding='utf-8'))
    data = change(data)
    (folder / 'result.json').write_text(json.dumps(data), encoding='utf-8')


def set_q(**fields):
    def change(data):
        data['q_table'].update(fields)
        return data
    return change


@pytest.mark.parametrize('change, code', [
    (set_q(file='../../outside.bin'), 'q_table_path_refused'),
    (set_q(file='..\\..\\outside.bin'), 'q_table_path_refused'),
    (set_q(file='C:/Windows/win.ini'), 'q_table_path_refused'),
    (set_q(file='/etc/passwd'), 'q_table_path_refused'),
    (set_q(file='other.pkl'), 'q_table_path_refused'),
    (set_q(file='./q_table.pkl'), 'q_table_path_refused'),
    (set_q(sha256='0' * 64), 'q_table_hash_mismatch'),
    (set_q(sha256='not-a-sha'), 'invalid_schema'),
    (set_q(bytes=1), 'q_table_size_mismatch'),
    (set_q(bytes=-1), 'invalid_schema'),
    (set_q(bytes='12'), 'invalid_schema'),
    (set_q(bytes=True), 'invalid_schema'),
    (lambda d: {**d, 'q_table': {'file': 'q_table.pkl', 'sha256': d['q_table']['sha256']}}, 'invalid_schema'),
    (lambda d: {**d, 'q_table': 'q_table.pkl'}, 'invalid_schema'),
    (lambda d: {k: v for k, v in d.items() if k != 'q_table'}, 'invalid_schema'),
    (lambda d: [d], 'invalid_schema'),
    (lambda d: 'complete', 'invalid_schema'),
    (lambda d: {**d, 'status': 'passed'}, 'invalid_status'),
    (lambda d: {**d, 'status': None}, 'invalid_status'),
])
def test_load_run_refuses_a_malformed_or_escaping_artifact(tmp_path, dataset, change, code):
    root, run_id, folder = stored(tmp_path, dataset)
    (tmp_path / 'outside.bin').write_bytes(b'outside')
    rewrite(folder, change)
    with pytest.raises(rp.RunArtifactError, match=code):
        rp.load_run(root, run_id)


def test_load_run_refuses_a_q_table_pointing_outside_even_with_matching_sha_and_size(tmp_path, dataset):
    root, run_id, folder = stored(tmp_path, dataset)
    outside = tmp_path / 'outside.bin'
    outside.write_bytes(b'secret bytes outside the run')
    rewrite(folder, set_q(file='../../outside.bin', sha256=rp.sha256_file(outside), bytes=outside.stat().st_size))
    with pytest.raises(rp.RunArtifactError, match='q_table_path_refused'):
        rp.load_run(root, run_id)


def symlink_or_skip(link, target):
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError) as error:  # Windows without the symlink privilege
        pytest.skip(f'symlinks not available here: {error}')


def test_load_run_refuses_a_q_table_symlink_to_outside(tmp_path, dataset):
    root, run_id, folder = stored(tmp_path, dataset)
    real = folder / 'q_table.pkl'
    outside = tmp_path / 'outside.pkl'
    outside.write_bytes(real.read_bytes())  # same bytes: only the link itself is wrong
    real.unlink()
    symlink_or_skip(real, outside)
    with pytest.raises(rp.RunArtifactError, match='q_table_path_refused'):
        rp.load_run(root, run_id)


def test_load_run_refuses_a_q_table_reported_as_symlink_by_lstat(tmp_path, dataset, monkeypatch):
    """Platform-independent check of the no-symlink rule (the real symlink test above needs the OS privilege)."""
    import os
    import stat as st
    root, run_id, folder = stored(tmp_path, dataset)
    real_lstat = os.lstat

    def fake_lstat(path, *a, **k):
        info = real_lstat(path, *a, **k)
        if str(path).endswith('q_table.pkl'):
            return os.stat_result((st.S_IFLNK | 0o777,) + tuple(info)[1:])
        return info
    monkeypatch.setattr(rp.os, 'lstat', fake_lstat)
    with pytest.raises(rp.RunArtifactError, match='q_table_path_refused: not a regular file'):
        rp.load_run(root, run_id)


def test_load_run_refuses_a_run_folder_symlink_to_outside(tmp_path, dataset):
    root, run_id, folder = stored(tmp_path, dataset)
    elsewhere = tmp_path / 'elsewhere'
    shutil.move(str(folder), str(elsewhere))
    symlink_or_skip(folder, elsewhere)
    with pytest.raises(rp.RunArtifactError, match='run_folder_refused'):
        rp.load_run(root, run_id)


def test_load_run_refuses_a_run_folder_junction_to_outside(tmp_path, dataset):
    _winapi = pytest.importorskip('_winapi')  # directory junctions need no privilege on Windows
    root, run_id, folder = stored(tmp_path, dataset)
    elsewhere = tmp_path / 'elsewhere'
    shutil.move(str(folder), str(elsewhere))
    _winapi.CreateJunction(str(elsewhere), str(folder))
    with pytest.raises(rp.RunArtifactError, match='run_folder_refused'):
        rp.load_run(root, run_id)


def test_load_run_refuses_a_directory_in_place_of_the_q_table(tmp_path, dataset):
    root, run_id, folder = stored(tmp_path, dataset)
    (folder / 'q_table.pkl').unlink()
    (folder / 'q_table.pkl').mkdir()
    with pytest.raises(rp.RunArtifactError, match='q_table_path_refused'):
        rp.load_run(root, run_id)


def test_load_run_never_unpickles(tmp_path, dataset, monkeypatch):
    root, run_id, _ = stored(tmp_path, dataset)
    monkeypatch.setattr(rp.pickle, 'load', lambda *a, **k: pytest.fail('pickle.load called'))
    monkeypatch.setattr(rp.pickle, 'loads', lambda *a, **k: pytest.fail('pickle.loads called'))
    assert rp.load_run(root, run_id)['run_id'] == run_id


def test_api_maps_refusals_to_404_and_409_without_a_traceback(tmp_path, dataset, monkeypatch):
    root = tmp_path / 'runs'
    runs = [smoke(root, dataset, seed=s) for s in (1, 2, 3, 4, 5)]
    folders = [root / r['run_id'] for r in runs]
    rewrite(folders[0], set_q(file='../../outside.bin'))
    rewrite(folders[1], set_q(bytes=1))
    rewrite(folders[2], lambda d: [d])
    rewrite(folders[3], lambda d: {k: v for k, v in d.items() if k != 'q_table'})
    monkeypatch.setenv(api.RECOVER_ON_STARTUP_ENV, '0')
    monkeypatch.setenv(rr_runs.ENV_VAR, str(root))
    with live_client() as client:
        for r in runs[:4]:
            response = client.get(f"/api/rr/runs/{r['run_id']}")
            assert response.status_code == 409, response.text
            assert 'Traceback' not in response.text
        assert client.get(f"/api/rr/runs/{runs[4]['run_id']}").status_code == 200
        assert client.get('/api/rr/runs/' + 'e' * 32).status_code == 404
        assert client.get('/api/rr/runs/..%2F..%2Foutside').status_code == 404
        assert client.get('/api/rr/runs/' + 'A' * 32).status_code == 404
