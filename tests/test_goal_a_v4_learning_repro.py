"""Supplementary learning/reproduction check: hooks do not change training; API fails closed; resume/lock; descriptive table.

Tampering happens only in temporary mirrors. The fixture training run uses the real plan run 1 with 2,000 episodes (seconds).
"""
import importlib.util
import json
import shutil

import pytest

from rladpath.api import goal_a_v4_learning as learning
from rladpath.api import grounded_v4_api as api
from rladpath.paths import CODE_ROOT

OUT = CODE_ROOT / learning.OUT_REL


def _script():
    spec = importlib.util.spec_from_file_location('v4_learning_repro', CODE_ROOT / 'scripts/r3_probes/v4_learning_repro.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope='module')
def script():
    return _script()


# ---------- checkpoint hooks never change training ----------
def test_hooks_on_off_identical_and_snapshots_reproduce_policy(script, tmp_path):
    plan, _ = script.plan_checked()
    run = plan['runs'][0]
    task, hp, facts = script.load_inputs(plan, run)
    plain = script.research_result(facts, task, hp, run, 2000, plan)
    observer = script.Observer(tmp_path / 'ck', 1000)
    undo = script.install_hooks(observer)
    try:
        hooked = script.research_result(facts, task, hp, run, 2000, plan)
    finally:
        undo()
    assert json.dumps(plain, sort_keys=True) == json.dumps(hooked, sort_keys=True)
    assert [r['episode'] for r in observer.records] == [0, 1000, 2000]
    assert observer.records[-1]['q_sha256'] == hooked['q_sha256']
    evals = script.evaluate_checkpoints(facts, task, run, tmp_path / 'ck', observer.records)
    assert all(evals[-1][k] == hooked['metrics']['q'][k] for k in script.METRIC_KEYS)
    from rladpath.env.goal_a_v3 import training
    assert training.TrainView.__name__ == 'TrainView' and training.train.__module__.endswith('goal_a_v3.training')


def test_observer_ignores_calls_not_from_the_trainer(script, tmp_path):
    observer = script.Observer(tmp_path / 'ck', 1000)
    undo = script.install_hooks(observer)
    try:
        from rladpath.env.goal_a_v3 import training

        class Env:
            def initial_state(self):
                return 's0'
        view = training.TrainView.__new__(training.TrainView)
        view._env = Env()
        observer.armed = True
        assert view.initial_state() == 's0' and observer.records == []  # caller is not train_counted
    finally:
        undo()


# ---------- reproduction artifacts served and checked ----------
def test_api_serves_complete_verified_set():
    d = api.learning_repro()
    assert d['summary']['runs'] == 15 and d['summary']['checkpointPoints'] == 15 * 51
    assert d['summary']['qShaMatch'] == sum(c['qShaMatch'] for c in d['comparison'])
    assert all(v == 0 for v in d['checks'].values())
    assert d['label'].startswith('Chẩn đoán học bổ sung — 15 lượt')
    assert {c['profile'] for c in d['curves']} == {'ACL_PROFILE', 'KERBEROS_PROFILE', 'GPO_PROFILE', 'MIXED_PROFILE', 'FULL_PROFILE'}
    for c in d['curves']:
        assert [p['episode'] for p in c['points']] == list(range(0, 50001, 1000))
        assert c['points'][0]['trainBlockRewardMean'] is None and c['points'][1]['trainBlockEpisodes'] == 1000


@pytest.fixture
def mirror(tmp_path, monkeypatch):
    root = tmp_path / 'root'
    shutil.copytree(OUT, root / learning.OUT_REL, ignore=shutil.ignore_patterns('attempts', 'quarantine', 'gate', 'logs'))
    plan = json.loads((OUT / 'PLAN.json').read_text(encoding='utf-8'))
    for run in plan['runs']:
        (root / run['original_row']).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(CODE_ROOT / run['original_row'], root / run['original_row'])
    monkeypatch.setattr(learning, '_root', lambda: root)
    return root / learning.OUT_REL, root, plan


def _fails(prefix):
    with pytest.raises(api.HTTPException) as e:
        api.learning_repro()
    assert e.value.status_code == 503 and e.value.detail['code'] == 'learning_repro_integrity_failed'
    assert e.value.detail['reason'].startswith(prefix), e.value.detail


def test_mirror_verifies(mirror):
    assert api.learning_repro()['summary']['runs'] == 15


def test_tampered_checkpoint_rejected(mirror):
    out, _, plan = mirror
    ck = out / 'runs' / plan['runs'][3]['run_id'] / 'checkpoints' / 'ep_25000.pkl.gz'
    data = bytearray(ck.read_bytes())
    data[-1] ^= 1
    ck.write_bytes(bytes(data))
    _fails('file:runs/')


def test_missing_manifest_or_csv_change_rejected(mirror):
    out, _, _ = mirror
    csv = out / 'checkpoint_metrics.csv'
    csv.write_text(csv.read_text(encoding='utf-8').replace(',0.0,', ',0.5,', 1), encoding='utf-8')
    _fails('file:checkpoint_metrics.csv:sha_mismatch')
    (out / 'MANIFEST.json').unlink()
    _fails('manifest:missing')


def test_changed_original_615_row_rejected(mirror):
    _, root, plan = mirror
    row = root / plan['runs'][0]['original_row']
    row.write_text(row.read_text(encoding='utf-8') + ' ', encoding='utf-8')
    _fails('original_row:')


def test_research_results_unaffected_when_supplement_broken(mirror):
    out, _, _ = mirror
    (out / 'MANIFEST.json').unlink()
    _fails('manifest:missing')
    assert api.final_results()['resultVersion'] == 'goal-a-v4-correction-1'


# ---------- resume and single runner ----------
def test_resume_accepts_only_complete_unchanged_runs(script, mirror, monkeypatch):
    out, _, plan = mirror
    monkeypatch.setattr(script, 'RUNS', out / 'runs')
    plan_sha = (out / 'PLAN.sha256').read_text().strip()
    rid = plan['runs'][5]['run_id']
    assert script.run_valid(plan, plan_sha, rid)
    assert not script.run_valid(plan, 'x' * 64, rid)  # other plan
    (out / 'runs' / rid / 'checkpoints' / 'ep_00000.pkl.gz').write_bytes(b'x')
    assert not script.run_valid(plan, plan_sha, rid)  # changed file
    other = plan['runs'][6]['run_id']
    (out / 'runs' / other / 'extra.txt').write_text('x')
    assert not script.run_valid(plan, plan_sha, other)  # unlisted file
    shutil.rmtree(out / 'runs' / plan['runs'][7]['run_id'])
    assert not script.run_valid(plan, plan_sha, plan['runs'][7]['run_id'])  # missing


def test_second_runner_refused(script, tmp_path):
    lock = tmp_path / 'runner.lock'
    with script.RunnerLock(lock):
        with pytest.raises(SystemExit, match='another runner holds the lock'):
            with script.RunnerLock(lock):
                pass
    assert not lock.exists()


def test_stale_lock_is_set_aside(script, tmp_path):
    lock = tmp_path / 'runner.lock'
    lock.write_text(json.dumps({'pid': 999999, 'create_time': 1.0, 'started': 'x'}))
    with script.RunnerLock(lock):
        assert json.loads(lock.read_text())['pid'] != 999999
    assert list(tmp_path.glob('runner.lock.stale.*'))


# ---------- descriptive table (served 615, task unit) ----------
def test_descriptive_table_recomputed_from_run_table():
    body = api.final_results()
    table = body['descriptiveTable']
    assert table['unit'] == 'task' and table['zero_tolerance'] == 1e-9
    for name, block in table['profiles'].items():
        per = body['perProfile'][name]
        assert (block['n_tasks'], block['n_jobs'], block['n_runs']) == (per['n_tasks'], per['n_jobs'], per['n_runs'])
        for m in ('q', 'dijkstra', 'greedy', 'dp'):
            assert abs(block['return'][m]['mean'] - per['return_mean'][m]) < 1e-9
            s = block['return'][m]
            assert s['min'] <= s['median'] <= s['max'] and s['min'] <= s['mean'] <= s['max']
        for d in block['differences'].values():
            assert d['tasks_positive'] + d['tasks_zero'] + d['tasks_negative'] == block['n_tasks']
