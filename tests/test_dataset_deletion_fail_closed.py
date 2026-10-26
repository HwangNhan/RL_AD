"""Deleting a dataset is a transaction: it either really removes the data or it reports failure and restores.

The previous implementation unlinked the config first and then used `rmtree(..., ignore_errors=True)`, so a
locked snapshot produced a cheerful "deleted" while the data was still on disk and the registry entry was gone
--- the exact way a dataset becomes dangling.
"""
import json
import shutil

import pytest
import yaml

from rladpath.api import service as api


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    registry = tmp_path / 'registry'
    uploads = tmp_path / 'uploads'
    registry.mkdir()
    uploads.mkdir()
    monkeypatch.setattr(api, 'CONFIG_DATASETS_DIR', registry)
    monkeypatch.setattr(api, 'UPLOADS_DIR', uploads)
    monkeypatch.setattr(api, 'AUTO_RUNS_DIR', tmp_path / 'analysis_runs')
    monkeypatch.setattr(api, 'AUTO_PROCS', {})
    api.clear_dataset_cache()
    return tmp_path


def make_dataset(workspace, dataset_id='UP_deletable'):
    snapshot = api.UPLOADS_DIR / dataset_id / 'snapshot'
    (snapshot / 'json').mkdir(parents=True)
    (snapshot / 'json' / 'users.json').write_text('{"data": []}', encoding='utf-8')
    (snapshot / 'manifest.yaml').write_text('dataset_id: ' + dataset_id, encoding='utf-8')
    config = {'dataset_id': dataset_id, 'stage': 'AD_SNAPSHOT', 'role': 'standalone',
              'action_model_version': 'a3-capabilities-v2', 'visibility': 'private',
              'dataset_dir': f'uploads/{dataset_id}/snapshot/json',
              'manifest': f'uploads/{dataset_id}/snapshot/manifest.yaml'}
    (api.CONFIG_DATASETS_DIR / f'{dataset_id}.yaml').write_text(yaml.safe_dump(config), encoding='utf-8')
    return dataset_id


def test_a_successful_delete_removes_both_the_config_and_the_data(workspace):
    dataset_id = make_dataset(workspace)
    result = api.delete_dataset(dataset_id)
    assert result['status'] == 'deleted'
    assert not (api.CONFIG_DATASETS_DIR / f'{dataset_id}.yaml').exists()
    assert not (api.UPLOADS_DIR / dataset_id).exists()


def test_a_delete_that_cannot_remove_the_data_fails_and_keeps_the_dataset_registered(workspace, monkeypatch):
    dataset_id = make_dataset(workspace)
    config_path = api.CONFIG_DATASETS_DIR / f'{dataset_id}.yaml'
    before = config_path.read_bytes()

    def locked(path, *args, **kwargs):
        raise PermissionError(f'[WinError 5] Access is denied: {path}')
    monkeypatch.setattr(api.shutil, 'rmtree', locked)

    with pytest.raises(api.HTTPException) as failed:
        api.delete_dataset(dataset_id)
    assert failed.value.status_code >= 500
    assert 'deleted' not in str(failed.value.detail).lower()

    # fail closed: the registry entry is back and the data is untouched, so the dataset is not dangling
    assert config_path.is_file(), 'the config must be restored when the data could not be removed'
    assert config_path.read_bytes() == before
    assert (api.UPLOADS_DIR / dataset_id / 'snapshot' / 'manifest.yaml').is_file()
    rows = [c for c in api.CONFIG_DATASETS_DIR.glob('*.yaml')]
    assert len(rows) == 1


def test_a_dataset_with_a_running_analysis_cannot_be_deleted(workspace):
    dataset_id = make_dataset(workspace)

    class Alive:
        def poll(self):
            return None
    api.AUTO_PROCS['a' * 32] = (Alive(), 0.0)
    run = api.AUTO_RUNS_DIR / ('a' * 32)
    run.mkdir(parents=True)
    (run / 'manifest.json').write_text(json.dumps({'run_id': 'a' * 32, 'dataset_id': dataset_id}), encoding='utf-8')

    with pytest.raises(api.HTTPException) as refused:
        api.delete_dataset(dataset_id)
    assert refused.value.status_code == 409
    assert (api.CONFIG_DATASETS_DIR / f'{dataset_id}.yaml').is_file()
    assert (api.UPLOADS_DIR / dataset_id).is_dir()


def test_a_protected_dataset_is_always_refused(workspace):
    dataset_id = 'A3_REAL_V2_ACL_ABUSE'
    config = {'dataset_id': dataset_id, 'stage': 'A3', 'role': 'experiment', 'empirical': True,
              'action_model_version': 'a3-capabilities-v2'}
    (api.CONFIG_DATASETS_DIR / f'{dataset_id}.yaml').write_text(yaml.safe_dump(config), encoding='utf-8')
    with pytest.raises(api.HTTPException) as refused:
        api.delete_dataset(dataset_id)
    assert refused.value.status_code == 403
    assert (api.CONFIG_DATASETS_DIR / f'{dataset_id}.yaml').is_file()


def test_a_failure_cleaning_derived_paths_is_reported_as_a_warning_not_hidden(workspace, monkeypatch):
    dataset_id = make_dataset(workspace)
    analysis = api.ROOT / 'outputs/upload_analysis' / dataset_id
    real_rmtree = shutil.rmtree

    def selective(path, *args, **kwargs):
        if str(path).endswith(dataset_id) and 'upload_analysis' in str(path):
            raise PermissionError('derived path locked')
        return real_rmtree(path, *args, **kwargs)
    analysis.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(api.shutil, 'rmtree', selective)
    try:
        result = api.delete_dataset(dataset_id)
        # the dataset itself is gone, but the caller is told the derived cleanup was incomplete
        assert result['status'] == 'deleted'
        assert result.get('warnings'), 'an incomplete derived cleanup must be reported, not silently swallowed'
    finally:
        monkeypatch.undo()
        if analysis.is_dir():
            real_rmtree(analysis, ignore_errors=True)
