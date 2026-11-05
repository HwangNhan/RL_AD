"""GD9.1: deleting a dataset is a recoverable move into quarantine with an append-only audit trail. Every path is under tmp_path; the real workspace
(configs/datasets, outputs/uploads, outputs/dataset_trash) is never touched."""
import hashlib
import json
import os
from pathlib import Path

import pytest
import yaml

from rladpath.api import dataset_quarantine as dq
from rladpath.api import service as api
from test_upload_workflow import live_client

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    registry, uploads = tmp_path / 'registry', tmp_path / 'uploads'
    registry.mkdir(); uploads.mkdir()
    monkeypatch.setattr(api, 'CONFIG_DATASETS_DIR', registry)
    monkeypatch.setattr(api, 'UPLOADS_DIR', uploads)
    monkeypatch.setattr(api, 'DATASET_TRASH_DIR', tmp_path / 'trash')
    monkeypatch.setattr(api, 'UPLOAD_ANALYSIS_DIR', tmp_path / 'upload_analysis')
    monkeypatch.setattr(api, 'ANALYSIS_TASKS_DIR', tmp_path / 'analysis_tasks')
    monkeypatch.setattr(api, 'AUTO_RUNS_DIR', tmp_path / 'analysis_runs')
    monkeypatch.setattr(api, 'AUTO_PROCS', {})
    monkeypatch.setattr(api, 'upload_record', lambda config, root=None: {'sourceZipName': 'lab.zip', 'sha256': 'ab' * 32, 'other': 'dropped'})
    api.clear_dataset_cache()
    return tmp_path


def make_dataset(dataset_id='UP_deletable'):
    snapshot = api.UPLOADS_DIR / dataset_id / 'snapshot'
    (snapshot / 'json').mkdir(parents=True)
    (snapshot / 'json' / 'users.json').write_text('{"data": []}', encoding='utf-8')
    (snapshot / 'manifest.yaml').write_text('dataset_id: ' + dataset_id, encoding='utf-8')
    (api.UPLOADS_DIR / dataset_id / 'upload.json').write_text(json.dumps({'sourceZipName': 'lab.zip', 'sha256': 'ab' * 32}), encoding='utf-8')
    config = {'dataset_id': dataset_id, 'stage': 'AD_SNAPSHOT', 'role': 'standalone', 'action_model_version': 'a3-capabilities-v2', 'visibility': 'private',
              'dataset_dir': f'uploads/{dataset_id}/snapshot/json', 'manifest': f'uploads/{dataset_id}/snapshot/manifest.yaml'}
    (api.CONFIG_DATASETS_DIR / f'{dataset_id}.yaml').write_text(yaml.safe_dump(config), encoding='utf-8')
    return dataset_id


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def test_delete_moves_the_dataset_into_quarantine_and_unlinks_nothing(workspace):
    dataset_id = make_dataset()
    config = api.CONFIG_DATASETS_DIR / f'{dataset_id}.yaml'
    before = sha(config)
    result = api.delete_dataset(dataset_id)
    assert result['status'] == 'quarantined' and result['restorable'] is True and len(result['transactionId']) == 32
    assert result['restoreEndpoint'] == f"/api/datasets/deletions/{result['transactionId']}/restore"
    assert not config.exists() and not (api.UPLOADS_DIR / dataset_id).exists()                 # no longer registered
    kept = api.DATASET_TRASH_DIR / result['transactionId'] / 'items'
    assert [sha(p) for p in (kept / '0_config').iterdir()] == [before]                           # the bytes still exist
    assert (next(kept.rglob('users.json'))).read_text(encoding='utf-8') == '{"data": []}'
    assert 'vĩnh viễn' not in json.dumps(result, ensure_ascii=False)


def test_the_tombstone_carries_hashes_paths_and_the_transaction_id_and_invents_no_actor(workspace):
    dataset_id = make_dataset()
    config = api.CONFIG_DATASETS_DIR / f'{dataset_id}.yaml'
    config_hash = sha(config)
    txn = api.delete_dataset(dataset_id)['transactionId']
    body = dq.read_deletion(txn, api.DATASET_TRASH_DIR)
    assert body['transaction_id'] == txn and body['dataset_id'] == dataset_id and body['config_sha256'] == config_hash and body['backing_sha256']
    assert body['source'].get('sourceZipName') == 'lab.zip' and body['source'].get('sha256') == 'ab' * 32
    kinds = {i['kind']: i for i in body['items']}
    assert kinds['config']['original_path'] == str(config) and Path(kinds['config']['quarantine_path']).is_file()
    assert body['actor'] is None and 'authentication' in body['actor_note'] and body['result'] == 'quarantined' and body['at_utc'].endswith('+00:00')
    assert dq.audit_is_intact(api.DATASET_TRASH_DIR)
    events = [json.loads(line)['event'] for line in (api.DATASET_TRASH_DIR / 'audit.jsonl').read_text(encoding='utf-8').splitlines()]
    assert events == ['delete_started', 'quarantined']


def test_the_tombstone_lives_outside_the_directories_that_were_moved(workspace):
    make_dataset()
    txn = api.delete_dataset('UP_deletable')['transactionId']
    tomb = api.DATASET_TRASH_DIR / txn / 'tombstone.json'
    assert tomb.is_file() and 'items' not in tomb.relative_to(api.DATASET_TRASH_DIR / txn).parts


def test_a_delete_that_cannot_move_the_data_rolls_back_and_the_dataset_stays_registered(workspace, monkeypatch):
    dataset_id = make_dataset()
    config = api.CONFIG_DATASETS_DIR / f'{dataset_id}.yaml'
    before = config.read_bytes()
    real = os.replace

    def locked(src, dst):
        if Path(src).name == dataset_id:                                                       # the backing directory
            raise PermissionError('[WinError 5] Access is denied')
        return real(src, dst)
    monkeypatch.setattr(dq.os, 'replace', locked)
    monkeypatch.setattr(dq, 'move_default', locked, raising=False)
    with pytest.raises(api.HTTPException) as failed:
        api.delete_dataset(dataset_id)
    assert failed.value.status_code >= 500 and 'quarantined' not in str(failed.value.detail).lower()
    assert config.read_bytes() == before and (api.UPLOADS_DIR / dataset_id / 'snapshot' / 'manifest.yaml').is_file()
    events = [json.loads(line)['event'] for line in (api.DATASET_TRASH_DIR / 'audit.jsonl').read_text(encoding='utf-8').splitlines()]
    assert events[-1] == 'delete_failed' and 'quarantined' not in events


def test_a_dataset_with_a_running_analysis_cannot_be_moved(workspace):
    dataset_id = make_dataset()

    class Alive:
        def poll(self):
            return None
    api.AUTO_PROCS['a' * 32] = (Alive(), 0.0)
    run = api.AUTO_RUNS_DIR / ('a' * 32)
    run.mkdir(parents=True)
    (run / 'manifest.json').write_text(json.dumps({'run_id': 'a' * 32, 'dataset_id': dataset_id}), encoding='utf-8')
    with pytest.raises(api.HTTPException) as refused:
        api.delete_dataset(dataset_id)
    assert refused.value.status_code == 409 and (api.CONFIG_DATASETS_DIR / f'{dataset_id}.yaml').is_file()
    assert not api.DATASET_TRASH_DIR.exists()


def test_a_protected_dataset_is_refused_and_nothing_is_quarantined(workspace):
    config = {'dataset_id': 'A3_REAL_V2_ACL_ABUSE', 'stage': 'A3', 'role': 'experiment', 'empirical': True, 'action_model_version': 'a3-capabilities-v2'}
    (api.CONFIG_DATASETS_DIR / 'A3_REAL_V2_ACL_ABUSE.yaml').write_text(yaml.safe_dump(config), encoding='utf-8')
    with pytest.raises(api.HTTPException) as refused:
        api.delete_dataset('A3_REAL_V2_ACL_ABUSE')
    assert refused.value.status_code == 403 and not api.DATASET_TRASH_DIR.exists()


def test_derived_outputs_travel_with_the_dataset_and_a_failure_to_move_them_is_a_warning(workspace, monkeypatch):
    dataset_id = make_dataset()
    (api.UPLOAD_ANALYSIS_DIR / dataset_id).mkdir(parents=True)
    (api.UPLOAD_ANALYSIS_DIR / dataset_id / 'x.json').write_text('{}', encoding='utf-8')
    real = os.replace

    def selective(src, dst):
        if 'upload_analysis' in str(src):
            raise PermissionError('derived path locked')
        return real(src, dst)
    monkeypatch.setattr(dq.os, 'replace', selective)
    monkeypatch.setattr(dq, 'DEFAULT_MOVE', selective, raising=False)
    result = api.delete_dataset(dataset_id)
    assert result['status'] == 'quarantined' and result.get('warnings'), 'an incomplete derived move must be reported'
    assert (api.UPLOAD_ANALYSIS_DIR / dataset_id / 'x.json').exists()


def test_restore_puts_everything_back_clears_the_cache_and_is_audited(workspace, monkeypatch):
    dataset_id = make_dataset()
    config = api.CONFIG_DATASETS_DIR / f'{dataset_id}.yaml'
    before = sha(config)
    txn = api.delete_dataset(dataset_id)['transactionId']
    cleared = []
    monkeypatch.setattr(api, 'clear_dataset_cache', lambda *a: cleared.append(a))
    result = api.restore_deleted_dataset(txn)
    assert result['status'] == 'restored' and sha(config) == before and (api.UPLOADS_DIR / dataset_id / 'snapshot' / 'manifest.yaml').is_file()
    assert cleared, 'the dataset cache must be cleared after a restore'
    events = [json.loads(line)['event'] for line in (api.DATASET_TRASH_DIR / 'audit.jsonl').read_text(encoding='utf-8').splitlines()]
    assert events == ['delete_started', 'quarantined', 'restored'] and dq.audit_is_intact(api.DATASET_TRASH_DIR)


def test_restore_checks_the_hash_and_never_restores_altered_content(workspace):
    dataset_id = make_dataset()
    txn = api.delete_dataset(dataset_id)['transactionId']
    kept = next((api.DATASET_TRASH_DIR / txn / 'items').rglob('users.json'))
    kept.write_text('{"data": ["tampered"]}', encoding='utf-8')
    with pytest.raises(api.HTTPException) as refused:
        api.restore_deleted_dataset(txn)
    assert refused.value.status_code == 409 and not (api.CONFIG_DATASETS_DIR / f'{dataset_id}.yaml').exists()
    assert not (api.UPLOADS_DIR / dataset_id).exists()


def test_restore_never_overwrites_a_dataset_that_took_its_place(workspace):
    dataset_id = make_dataset()
    txn = api.delete_dataset(dataset_id)['transactionId']
    newer = api.CONFIG_DATASETS_DIR / f'{dataset_id}.yaml'
    newer.write_text('dataset_id: a newer upload with the same id', encoding='utf-8')
    with pytest.raises(api.HTTPException) as refused:
        api.restore_deleted_dataset(txn)
    assert refused.value.status_code == 409 and newer.read_text(encoding='utf-8') == 'dataset_id: a newer upload with the same id'
    assert not (api.UPLOADS_DIR / dataset_id).exists()


def test_restore_is_not_repeatable_and_rejects_unknown_corrupt_or_malformed_transactions(workspace):
    dataset_id = make_dataset()
    txn = api.delete_dataset(dataset_id)['transactionId']
    api.restore_deleted_dataset(txn)
    with pytest.raises(api.HTTPException) as again:
        api.restore_deleted_dataset(txn)
    assert again.value.status_code == 409
    with pytest.raises(api.HTTPException) as unknown:
        api.restore_deleted_dataset('0' * 32)
    assert unknown.value.status_code == 404
    with pytest.raises(api.HTTPException) as bad:
        api.restore_deleted_dataset('../../etc')
    assert bad.value.status_code == 422
    second = make_dataset('UP_other')
    txn2 = api.delete_dataset(second)['transactionId']
    tomb = api.DATASET_TRASH_DIR / txn2 / 'tombstone.json'
    stored = json.loads(tomb.read_text(encoding='utf-8'))
    stored['body']['config_sha256'] = '0' * 64
    tomb.write_text(json.dumps(stored), encoding='utf-8')
    with pytest.raises(api.HTTPException) as corrupt:
        api.restore_deleted_dataset(txn2)
    assert corrupt.value.status_code == 409 and not (api.CONFIG_DATASETS_DIR / f'{second}.yaml').exists()


def test_a_restore_that_fails_midway_puts_back_what_it_moved(workspace):
    dataset_id = make_dataset()
    txn = api.delete_dataset(dataset_id)['transactionId']
    calls = {'n': 0}

    def flaky(src, dst):
        calls['n'] += 1
        if calls['n'] == 2:
            raise PermissionError('locked')
        return os.replace(src, dst)
    with pytest.raises(dq.QuarantineError):
        dq.restore(txn, api.DATASET_TRASH_DIR, move=flaky)
    assert not (api.CONFIG_DATASETS_DIR / f'{dataset_id}.yaml').exists() and not (api.UPLOADS_DIR / dataset_id).exists()
    assert (api.DATASET_TRASH_DIR / txn / 'items').is_dir()
    assert dq.restore(txn, api.DATASET_TRASH_DIR)['status'] == 'restored'                      # still restorable afterwards


def test_the_audit_log_detects_an_edited_or_removed_line(workspace):
    make_dataset()
    api.delete_dataset('UP_deletable')
    log = api.DATASET_TRASH_DIR / 'audit.jsonl'
    lines = log.read_text(encoding='utf-8').splitlines()
    edited = json.loads(lines[0]); edited['dataset_id'] = 'someone else'
    log.write_text('\n'.join([json.dumps(edited), lines[1]]) + '\n', encoding='utf-8')
    assert dq.audit_is_intact(api.DATASET_TRASH_DIR) is False
    log.write_text(lines[1] + '\n', encoding='utf-8')
    assert dq.audit_is_intact(api.DATASET_TRASH_DIR) is False


def test_purge_is_separate_needs_the_exact_tombstone_hash_and_is_audited(workspace):
    make_dataset()
    txn = api.delete_dataset('UP_deletable')['transactionId']
    sealed = json.loads((api.DATASET_TRASH_DIR / txn / 'tombstone.json').read_text(encoding='utf-8'))['sha256']
    with pytest.raises(dq.QuarantineError):
        dq.purge(txn, api.DATASET_TRASH_DIR, confirm_tombstone_sha256='0' * 64)
    assert (api.DATASET_TRASH_DIR / txn / 'items').is_dir()
    assert dq.purge(txn, api.DATASET_TRASH_DIR, confirm_tombstone_sha256=sealed)['status'] == 'purged'
    assert not (api.DATASET_TRASH_DIR / txn / 'items').exists() and (api.DATASET_TRASH_DIR / txn / 'tombstone.json').is_file()
    assert json.loads((api.DATASET_TRASH_DIR / 'audit.jsonl').read_text(encoding='utf-8').splitlines()[-1])['event'] == 'purged'


def test_no_tombstone_exists_for_deletions_that_happened_before_the_mechanism(workspace):
    make_dataset()
    api.delete_dataset('UP_deletable')
    rows = dq.list_deletions(api.DATASET_TRASH_DIR)
    assert [r['dataset_id'] for r in rows] == ['UP_deletable']
    for lost in ('UP_43bce4189c264c59', 'UP_b034b77e36e2486c', 'UP_ef72ff03f65c4d63'):
        assert lost not in json.dumps(rows) and lost not in (api.DATASET_TRASH_DIR / 'audit.jsonl').read_text(encoding='utf-8')


def test_these_tests_stay_inside_tmp_path_and_leave_the_real_workspace_alone(workspace):
    real_registry = ROOT / 'configs/datasets'
    before = sorted((p.name, p.stat().st_mtime_ns) for p in real_registry.iterdir()) if real_registry.is_dir() else []
    make_dataset()
    txn = api.delete_dataset('UP_deletable')['transactionId']
    api.restore_deleted_dataset(txn)
    for path in (api.DATASET_TRASH_DIR, api.CONFIG_DATASETS_DIR, api.UPLOADS_DIR, api.UPLOAD_ANALYSIS_DIR):
        assert str(path).startswith(str(workspace))
    assert not (ROOT / 'outputs/dataset_trash').exists()
    assert before == (sorted((p.name, p.stat().st_mtime_ns) for p in real_registry.iterdir()) if real_registry.is_dir() else [])


def test_the_http_routes_list_and_restore_and_do_not_shadow_the_dataset_routes(workspace):
    dataset_id = make_dataset()
    with live_client() as http:
        deleted = http.request('DELETE', f'/api/datasets/{dataset_id}', headers={'x-request-id': 'req-42'})
        assert deleted.status_code == 200 and deleted.json()['status'] == 'quarantined'
        txn = deleted.json()['transactionId']
        assert dq.read_deletion(txn, api.DATASET_TRASH_DIR)['correlation_id'] == 'req-42'
        listing = http.get('/api/datasets/deletions')
        assert listing.status_code == 200 and [r['transaction_id'] for r in listing.json()['deletions']] == [txn]
        restored = http.post(f'/api/datasets/deletions/{txn}/restore')
        assert restored.status_code == 200 and restored.json()['status'] == 'restored'
        assert http.post(f'/api/datasets/deletions/{txn}/restore').status_code == 409
