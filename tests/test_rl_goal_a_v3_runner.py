"""Offline runner/report checks; never launches a real training job."""
import json
from pathlib import Path
import sys
import types
import zipfile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import rl_goal_a_v3_runner as runner  # noqa: E402
import rl_goal_a_v3_report as report  # noqa: E402
import package_rl_goal_a_v3 as package  # noqa: E402


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    runs = tmp_path / 'runs'
    monkeypatch.setattr(runner, 'RUNS', runs)
    monkeypatch.setattr(runner, 'LOCK', runs / 'runner.lock')
    monkeypatch.setattr(report, 'FINAL', tmp_path / 'final')
    runtime = tmp_path / 'runtime_lock.json'
    runtime.write_text('{}', encoding='utf-8')
    monkeypatch.setattr(runner, 'RUNTIME_LOCK', runtime)
    return tmp_path


def test_atomic_valid_corrupt_and_quarantine(isolated):
    path = runner.row_path('full', 20261111, '1047')
    runner.atomic_write(path, {'status': 'complete', 'q_runs': []})
    assert runner.valid_row(path)
    with pytest.raises(FileExistsError):
        runner.atomic_write(path, {'status': 'complete'})
    path.write_text('{}', encoding='utf-8')
    assert not runner.valid_row(path)
    runner.quarantine_invalid(path)
    assert not path.exists()
    assert len(list((isolated / 'runs/quarantine').iterdir())) == 2


def test_lock_rejects_duplicate(isolated):
    held = runner.acquire_lock()
    try:
        with pytest.raises(RuntimeError, match='another runner'):
            runner.acquire_lock()
    finally:
        runner.release_lock(held)
    assert not runner.LOCK.exists()


def test_incomplete_report_refuses_final_output(isolated):
    plan = {'entries': ['1'], 'full_manifest_seeds': [20261111], 'q_seeds': [101], 'dataset_sha256': 'x'}
    rows, state = report.collect(plan)
    assert rows is None and state['status'] == 'incomplete'
    assert not report.FINAL.exists()


def test_complete_fixture_collect_and_group_aggregation(isolated, monkeypatch):
    planfile = isolated / 'plan.json'
    planfile.write_text('{}', encoding='utf-8')
    monkeypatch.setattr(runner, 'PLAN', planfile)
    plan = {'entries': [str(i) for i in range(10)], 'full_manifest_seeds': [20261111],
            'q_seeds': [101], 'dataset_sha256': 'dataset'}
    for entry in plan['entries']:
        path = runner.row_path('full', 20261111, entry)
        metrics = {'return': 1.0, 'p_goal': 0.1, 'p_detected': 0.2, 'expected_real_actions': 1.0, 'p_stop': 0.3}
        row = {'status': 'complete', 'task_status': 'valid', 'kind': 'full', 'manifest_seed': 20261111,
               'entry': entry, 'group': entry, 'plan_sha256': runner.sha(planfile), 'dataset_sha256': 'dataset',
               'runtime_lock_sha256': runner.sha(runner.RUNTIME_LOCK),
               'q_runs': [{'seed': 101, 'q_sha256': 'a' * 64, **metrics, 'return': 2.0}], 'invariants': {'ok': True},
               'metrics': {'dp': metrics, 'dijkstra': metrics, 'greedy': metrics},
               'remediation': {'greedy': {'removed': [], 'padding': 0}}}
        runner.atomic_write(path, row)
    rows, state = report.collect(plan)
    assert state['status'] == 'complete' and len(rows) == 10
    report.FINAL.mkdir(parents=True)
    control = report.FINAL / 'RESOURCE_AMENDMENT_1.md'
    control.write_text('protected control', encoding='utf-8')
    (report.FINAL / 'RESOURCE_AMENDMENT_1.sha256').write_text(
        runner.sha(control) + '  RESOURCE_AMENDMENT_1.md\n', encoding='ascii')
    report.generate(plan, rows)
    assert (report.FINAL / 'RESULTS_MANIFEST.json').is_file()
    assert json.loads((report.FINAL / 'INTEGRITY_REPORT.json').read_text())['q_runs'] == 10
    assert control.read_text(encoding='utf-8') == 'protected control'
    assert 'RESOURCE_AMENDMENT_1.md' in json.loads((report.FINAL / 'RESULTS_MANIFEST.json').read_text())
    with pytest.raises(FileExistsError):
        report.generate(plan, rows)


def test_resume_skips_valid_job(isolated, monkeypatch):
    plan = {'entries': ['1'], 'full_manifest_seeds': [20261111], 'smoke_entries': [],
            'smoke_manifest_seeds': [], 'q_seeds': [101], 'dataset_sha256': 'fixture'}
    planfile = isolated / 'plan.json'
    planfile.write_text('{}', encoding='utf-8')
    monkeypatch.setattr(runner, 'PLAN', planfile)
    path = runner.row_path('full', 20261111, '1')
    runner.atomic_write(path, {'status': 'complete', 'kind': 'full', 'manifest_seed': 20261111,
                               'entry': '1', 'plan_sha256': runner.sha(planfile), 'dataset_sha256': 'fixture',
                               'runtime_lock_sha256': runner.sha(runner.RUNTIME_LOCK),
                               'invariants': {'ok': True}, 'task_status': 'valid',
                               'q_runs': [{'seed': 101, 'q_sha256': 'a' * 64}], 'remediation': {}})
    monkeypatch.setattr(runner.subprocess, 'Popen', lambda *args, **kwargs: pytest.fail('completed job rerun'))
    runner.orchestrate(plan, 'full', 1)
    assert runner.valid_row(path)


def test_mocked_smoke_job_runs_v3_pipeline(isolated, monkeypatch):
    from rladpath.env.goal_a_v3 import facts as facts_module
    from test_goal_a_v3_stop_slicing import environments, TARGET
    from test_goal_a_v3_integration import HP

    fixture_env, _ = environments()
    monkeypatch.setattr(facts_module, 'research_loaded_data', lambda path: (None, {}))
    monkeypatch.setattr(facts_module, 'facts_from_loaded_data', lambda loaded: fixture_env.facts)
    planfile = isolated / 'plan.json'
    planfile.write_text('{}', encoding='utf-8')
    monkeypatch.setattr(runner, 'PLAN', planfile)
    plan = {'target': TARGET, 'max_horizon_search': 8, 'dataset_sha256': 'fixture',
            'groups': {'1': ['1000']}, 'smoke_q_seed': 1, 'q_seeds': [101, 102, 103, 104, 105],
            'hp': HP, 'episodes': 20, 'choke_budget': 3}
    row = runner.run_job(plan, 'smoke', 20261104, '1000')
    assert row['task_status'] == 'valid' and row['d_star'] == 1
    assert row['invariants']['smoke_reproducible']
    assert len(row['q_runs']) == 1
    assert row['q_runs'][0]['return'] <= row['metrics']['dp']['return'] + 1e-9
    assert all('__GOAL_A_V3_VOLUNTARY_STOP__' not in item['removed'] for item in row['remediation'].values())


def test_plan_hash_and_cli_status(isolated, monkeypatch, capsys):
    planfile = isolated / 'plan.json'
    frozen = isolated / 'frozen.json'
    runtime = isolated / 'runtime.json'
    plan = {'entries': [], 'full_manifest_seeds': [], 'smoke_entries': [], 'smoke_manifest_seeds': []}
    planfile.write_text(json.dumps(plan), encoding='utf-8')
    frozen.write_text(json.dumps({'plan_sha256': runner.sha(planfile), 'phase_a_source_sha256': {}}), encoding='utf-8')
    runtime.write_text(json.dumps({'plan_sha256': runner.sha(planfile), 'files': {}}), encoding='utf-8')
    monkeypatch.setattr(runner, 'PLAN', planfile)
    monkeypatch.setattr(runner, 'LOCKED', frozen)
    monkeypatch.setattr(runner, 'RUNTIME_LOCK', runtime)
    runner.main(['status'])
    assert json.loads(capsys.readouterr().out)['full']['completed_jobs'] == 0
    planfile.write_text('{}', encoding='utf-8')
    with pytest.raises(RuntimeError, match='plan SHA mismatch'):
        runner.load_plan()


def test_runtime_source_lock_detects_changed_code(isolated, monkeypatch):
    planfile, frozen, runtime = (isolated / name for name in ('plan.json', 'frozen.json', 'runtime.json'))
    source = isolated / 'source.py'
    planfile.write_text('{}', encoding='utf-8')
    source.write_text('x = 1', encoding='utf-8')
    frozen.write_text(json.dumps({'plan_sha256': runner.sha(planfile), 'phase_a_source_sha256': {}}), encoding='utf-8')
    runtime.write_text(json.dumps({'plan_sha256': runner.sha(planfile), 'files': {'source.py': runner.sha(source)}}), encoding='utf-8')
    monkeypatch.setattr(runner, 'ROOT', isolated)
    monkeypatch.setattr(runner, 'PLAN', planfile)
    monkeypatch.setattr(runner, 'LOCKED', frozen)
    monkeypatch.setattr(runner, 'RUNTIME_LOCK', runtime)
    assert runner.load_plan() == {}
    source.write_text('x = 2', encoding='utf-8')
    with pytest.raises(RuntimeError, match='Phase-B source mismatch'):
        runner.load_plan()


def test_new_orchestration_matches_archived_baseline_job(isolated, monkeypatch):
    from rladpath.env.goal_a_v3 import facts as facts_module
    from test_goal_a_v3_stop_slicing import environments, TARGET
    from test_goal_a_v3_integration import HP

    root = Path(__file__).resolve().parents[1]
    source = root / 'outputs/review3/rl_goal_a_v3_memory_v2/BASELINE_RUNNER.py'
    assert runner.sha(source) == '5983a5928b1233d8a7e7c1f94e6510b852b278092721c446fffa8b45a9d3e58f'
    old = types.ModuleType('goal_a_v3_archived_runner')
    old.__file__ = str(root / 'scripts/rl_goal_a_v3_runner.py')
    exec(compile(source.read_bytes(), str(source), 'exec'), old.__dict__)
    fixture_env, _ = environments()
    monkeypatch.setattr(facts_module, 'research_loaded_data', lambda path: (None, {}))
    monkeypatch.setattr(facts_module, 'facts_from_loaded_data', lambda loaded: fixture_env.facts)
    planfile = isolated / 'plan.json'
    planfile.write_text('{}', encoding='utf-8')
    old.PLAN, old.RUNTIME_LOCK, old.RUNS = planfile, runner.RUNTIME_LOCK, isolated / 'old'
    monkeypatch.setattr(runner, 'PLAN', planfile)
    plan = {'target': TARGET, 'max_horizon_search': 8, 'dataset_sha256': 'fixture',
            'groups': {'1': ['1000']}, 'smoke_q_seed': 1, 'q_seeds': [101, 102, 103, 104, 105],
            'hp': HP, 'episodes': 30, 'choke_budget': 3}
    before = old.run_job(plan, 'smoke', 20261104, '1000')
    after = runner.run_job(plan, 'smoke', 20261104, '1000')
    for key in ('d_star', 'horizon', 'edge_count', 'state_count', 'manifest_sha256', 'metrics', 'remediation'):
        assert before[key] == after[key]
    q_before = {k: v for k, v in before['q_runs'][0].items() if k != 'training_seconds'}
    q_after = {k: v for k, v in after['q_runs'][0].items() if k != 'training_seconds'}
    assert q_before == q_after


def test_package_verification_fixture(tmp_path, monkeypatch, capsys):
    names = ['datasets/ad_r3.jsonl', 'scripts/rl_goal_a_v3_runner.py', 'scripts/rl_goal_a_v3_report.py',
             'scripts/run_rl_goal_a_v3_pipeline_tests.py', 'tests/test_rl_goal_a_v3_runner.py',
             'outputs/review3/rl_goal_a_v3_code_completion/CODE_COMPLETION_PLAN.json',
             'outputs/review3/rl_goal_a_v3_code_completion/PHASE_B_SOURCE_LOCK.json']
    for name in names:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('fixture', encoding='utf-8')
    skip = tmp_path / 'frontend/node_modules/nope.js'
    skip.parent.mkdir(parents=True)
    skip.write_text('excluded', encoding='utf-8')
    zip_path = tmp_path / 'archive.zip'
    monkeypatch.setattr(package, 'ROOT', tmp_path)
    monkeypatch.setattr(package, 'ZIP', zip_path)
    package.main()
    result = json.loads(capsys.readouterr().out)
    with zipfile.ZipFile(zip_path) as archive:
        assert set(names).issubset(archive.namelist())
        assert 'frontend/node_modules/nope.js' not in archive.namelist()
        assert archive.testzip() is None
    assert result['files'] == len(names)
    assert not package.safe_name('../outside')
    assert not package.safe_name('C:/absolute')


def test_final_directory_accepts_valid_controls_and_rejects_results(isolated):
    report.FINAL.mkdir(parents=True)
    amendment = report.FINAL / 'RESOURCE_AMENDMENT_1.md'
    amendment.write_text('control evidence', encoding='utf-8')
    (report.FINAL / 'RESOURCE_AMENDMENT_1.sha256').write_text(
        runner.sha(amendment) + '  RESOURCE_AMENDMENT_1.md\n', encoding='ascii')
    (report.FINAL / 'RESOURCE_PREFLIGHT_1.md').write_text('preflight', encoding='utf-8')
    report._validate_final_directory()
    (report.FINAL / 'FINAL_METRICS.csv').write_text('unknown result', encoding='utf-8')
    with pytest.raises(FileExistsError):
        report._validate_final_directory()


def test_final_directory_rejects_altered_control(isolated):
    report.FINAL.mkdir(parents=True)
    (report.FINAL / 'RESOURCE_AMENDMENT_1.md').write_text('control', encoding='utf-8')
    (report.FINAL / 'RESOURCE_AMENDMENT_1.sha256').write_text('0' * 64 + '  RESOURCE_AMENDMENT_1.md\n', encoding='ascii')
    with pytest.raises(ValueError, match='SHA mismatch'):
        report._validate_final_directory()
