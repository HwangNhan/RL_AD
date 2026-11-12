"""Demo job progress (t2_engineering_release_v1 / job_progress): while Q-learning trains, the worker reports the current
episode and the episode budget in progress.json so the UI can show a progress bar. Measurement only: the episode counter
sits in the training view, the trainer, its RNG streams and the Q table are untouched."""
import json

import yaml

from rladpath.api import grounded_v4_demo_analysis as demo_analysis
from rladpath.api import grounded_v4_worker
from rladpath.api.grounded_v4_api import _object_digest
from rladpath.paths import CODE_ROOT


def _hp():
    return yaml.safe_load((CODE_ROOT / 'configs/grounded_v2_c5_freeze.yaml').read_text(encoding='utf8'))['hyper_parameters']


def _analyze(episodes, **extra):
    from test_goal_a_v4_gpo import S, make_base
    return demo_analysis.analyze_demo(make_base().gpo_facts, S['entry'], S['target'], dataset_sha256='a' * 64,
                                      manifest_seed=20261104, q_seed=1, hp=_hp(), episodes=episodes, **extra)


def test_training_progress_reports_every_episode_once_in_order_and_leaves_the_q_table_unchanged():
    seen = []
    with_progress = _analyze(60, training_progress=seen.append)
    without = _analyze(60)
    assert seen == list(range(1, 61))
    assert with_progress['q_sha256'] == without['q_sha256']
    assert with_progress['q_diagnostics']['checkpoints'] == without['q_diagnostics']['checkpoints']


def test_progress_reporter_throttles_writes_but_always_writes_the_first_and_the_last_episode(tmp_path):
    now = [100.0]
    report = grounded_v4_worker.training_progress_writer(tmp_path, 5, interval=1.0, clock=lambda: now[0])
    records = []
    original = grounded_v4_worker._write_json
    grounded_v4_worker._write_json = lambda path, value: records.append(value)
    try:
        report(1)                 # first: written
        report(2); report(3)      # same instant: throttled
        now[0] += 1.5
        report(4)                 # interval elapsed: written
        report(5)                 # last episode: always written
    finally:
        grounded_v4_worker._write_json = original
    assert [r['episodesDone'] for r in records] == [1, 4, 5]
    assert all(r['stage'] == 'training' and r['episodesTotal'] == 5 for r in records)
    assert records[1]['trainingSeconds'] == 1.5


def test_worker_writes_training_progress_with_the_contract_budget(tmp_path, monkeypatch):
    from test_goal_a_v4_gpo import S, make_base
    loaded = {'users': []}
    dataset = tmp_path / 'dataset.json'
    dataset.write_text(json.dumps({'datasetSha256': 'a' * 64, 'loadedSha256': _object_digest(loaded), 'loaded': loaded}))
    request = {'dataset_id': 'a' * 64, 'dataset_path': str(dataset), 'entry': S['entry'], 'target': S['target'], 'cache_key': 'b' * 64}
    monkeypatch.setattr(grounded_v4_worker, 'facts_from_sharphound', lambda data: make_base().gpo_facts)
    monkeypatch.setattr(grounded_v4_worker.demo_analysis, 'demo_episodes', lambda contract=None: 12)
    writes = []
    real = grounded_v4_worker._write_json

    def record(path, value):
        if path.name == 'progress.json':
            writes.append(dict(value))
        real(path, value)
    monkeypatch.setattr(grounded_v4_worker, '_write_json', record)
    result = grounded_v4_worker.execute(request, tmp_path)
    training = [w for w in writes if 'episodesDone' in w]
    assert training and training[0]['episodesDone'] == 1 and training[-1]['episodesDone'] == 12
    assert all(w['episodesTotal'] == 12 and w['stage'] == 'training' for w in training)
    stages = [w['stage'] for w in writes]
    assert stages[0] == 'parsing' and stages[-1] == 'complete'
    assert stages.index('training') < stages.index('evaluation')
    assert result['episodes'] == 12
