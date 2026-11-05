"""Atomic admission and manual lifecycle, using real locks and fake process/clock boundaries."""
import json
import threading
from pathlib import Path

import networkx as nx
import pytest

from rladpath.api import service as api
from rladpath.experiment_v2 import unified_v22 as worker
from test_auto_worker_lifecycle import FakeProcess, call


@pytest.fixture
def setup(tmp_path, monkeypatch):
    for name in ('AUTO_PROCS', 'UNIFIED_PROCS', 'V2_PROCS', 'V22_PROCS'):
        monkeypatch.setattr(api, name, {})
    monkeypatch.setattr(api, 'AUTO_RUNS_DIR', tmp_path / 'auto')
    monkeypatch.setattr(api, 'UNIFIED_JOBS_DIR', tmp_path / 'manual')
    graph = nx.MultiDiGraph()
    graph.add_nodes_from(['E', 'T'])
    monkeypatch.setattr(api, 'model', lambda _: ({}, Path('fixture.yaml'), {}, graph, {}))
    monkeypatch.setattr(api, 'get_dataset_config', lambda _: ({}, Path('fixture.yaml')))
    monkeypatch.setattr(api, 'upload_record', lambda _: None)
    created = []
    def spawn(*args, **kwargs):
        p = FakeProcess()
        created.append((p, kwargs['stdout']))
        return p
    monkeypatch.setattr(api.subprocess, 'Popen', spawn)
    return created


def manual():
    return api.unified_analyze(api.UnifiedAnalyzeRequest(datasetId='fixture', entry='E', target='T'))


def auto():
    return api.auto_analysis_dataset(api.AutoDatasetAnalysisRequest(datasetId='fixture'))


@pytest.mark.parametrize('first,second', [(auto, manual), (manual, auto)])
def test_cross_mode_admission(setup, first, second):
    call(first)
    with pytest.raises(api.HTTPException) as caught:
        call(second)
    assert caught.value.status_code == 429
    assert len(setup) == 1 and setup[0][1].closed


def test_concurrent_manual_auto_one_worker(setup):
    barrier = threading.Barrier(2)
    accepted, refused = [], []
    def attempt(fn):
        barrier.wait()
        try:
            accepted.append(fn())
        except api.HTTPException as error:
            refused.append(error.status_code)
    threads = [threading.Thread(target=attempt, args=(fn,), daemon=True) for fn in (manual, auto)]
    for t in threads: t.start()
    for t in threads:
        t.join(5)
        assert not t.is_alive()
    assert len(accepted) == 1 and refused == [429] and len(setup) == 1


def test_finished_manual_slot_reusable_and_crash_persisted(setup):
    first = call(manual)
    setup[0][0].finish(1)
    call(auto)
    error = api._v2_read(api.UNIFIED_JOBS_DIR / first['runId'] / 'error.json')
    assert error['code'] == 'worker_crashed'


def test_manual_spawn_failure_is_terminal_and_handle_closed(setup, monkeypatch):
    handles = []
    def fail(*args, **kwargs):
        handles.append(kwargs['stdout'])
        raise OSError('spawn failed')
    monkeypatch.setattr(api.subprocess, 'Popen', fail)
    with pytest.raises(api.HTTPException) as caught:
        call(manual)
    assert caught.value.status_code == 500
    assert not api.UNIFIED_PROCS and handles[0].closed
    run = next(api.UNIFIED_JOBS_DIR.iterdir())
    assert api.unified_status(run.name)['error']['code'] == 'worker_spawn_failed'
    assert api.unified_history()['runs'][0]['status'] == 'failed'


def test_log_open_failure_does_not_leave_false_running_run(setup, monkeypatch):
    original = Path.open
    def fail_log(path, *args, **kwargs):
        if path.name == 'worker.log':raise OSError('log cannot be opened')
        return original(path, *args, **kwargs)
    monkeypatch.setattr(Path, 'open', fail_log)
    with pytest.raises(api.HTTPException) as caught:
        call(manual)
    assert caught.value.status_code == 500 and not setup and not api.UNIFIED_PROCS
    assert api.unified_history()['runs'][0]['status'] == 'failed'


def test_manual_supervision_without_polling_and_result_race(setup, monkeypatch):
    first = call(manual)
    run_id = first['runId']
    directory = api.UNIFIED_JOBS_DIR / run_id
    process, began = api.UNIFIED_PROCS[run_id]
    other = FakeProcess()
    api.AUTO_PROCS['other'] = (other, began)
    original_kill = process.kill
    def commit_then_kill():
        (directory / 'result.json').write_text(json.dumps({'run_id': run_id, 'analysis_level': 'inconclusive'}))
        original_kill()
    monkeypatch.setattr(process, 'kill', commit_then_kill)
    api._supervise_manual(run_id, now=began + 601)
    assert not other.killed
    assert (directory / 'result.json').is_file() and not (directory / 'error.json').exists()
    assert api.unified_status(run_id)['status'] == 'completed'


@pytest.mark.parametrize('crash', [False, True])
def test_manual_terminal_verdict_survives_api_restart(setup, crash):
    row = call(manual)
    process, began = api.UNIFIED_PROCS[row['runId']]
    if crash: process.finish(1)
    api._supervise_manual(row['runId'], now=began + 601)
    api.UNIFIED_PROCS.clear()
    status = api.unified_status(row['runId'])
    assert status['status'] == 'failed'
    assert status['error']['code'] == ('worker_crashed' if crash else 'timeout')
    assert api.unified_history()['runs'][0]['status'] == 'failed'


def test_watchdog_tick_supervises_manual_without_status_request(setup, monkeypatch):
    row = call(manual)
    process, began = api.UNIFIED_PROCS[row['runId']]
    monkeypatch.setattr(api, 'perf_counter', lambda: began + 601)
    api._watchdog_tick()
    assert process.killed
    assert api._v2_read(api.UNIFIED_JOBS_DIR / row['runId'] / 'error.json')['code'] == 'timeout'


def test_untracked_expired_run_is_persisted_interrupted(setup, monkeypatch):
    row = call(manual)
    api.UNIFIED_PROCS.clear()
    monkeypatch.setattr(api, '_seconds_since', lambda _: 700)
    assert api.unified_status(row['runId'])['status'] == 'interrupted'
    assert api.unified_status(row['runId'])['status'] == 'interrupted'
    assert api.unified_history()['runs'][0]['status'] == 'interrupted'


def test_worker_deadline_includes_graph_loading_and_cannot_be_requested_larger(tmp_path, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(worker, 'perf_counter', lambda: clock[0])
    request = tmp_path / 'request.json'
    request.write_text(json.dumps({'configPath': 'fixture', 'root': '.', 'timeoutSeconds': 9000}))
    def load(*args):
        clock[0] = 145.0
        return {}, None, None
    monkeypatch.setattr(worker, 'load_graph', load)
    seen = []
    def analyze(*args, **kwargs):
        seen.append(kwargs.get('deadline'))
        return {'artifact_manifest': {}}
    monkeypatch.setattr(worker, 'analyze', analyze)
    assert worker.main([str(request), str(tmp_path)]) == 0
    assert seen == [700.0]


def test_incomplete_manual_preserves_selected_identity_and_unknown_gate(monkeypatch):
    from test_v22_unified import small_chain, request
    graph, actions = small_chain()
    result = worker.analyze(request(), graph, actions, {}, deadline=-1)
    assert result['analysis_level'] == 'inconclusive'
    assert result['dataset']['entry'] == 'E' and result['dataset']['target'] == 'T'
    assert result['task_status'] == 'selected'
    assert result['adaptive_gate']['pass'] is None


def test_same_deadline_reaches_enumeration_counterfactual_and_gate(monkeypatch):
    from test_v22_unified import small_chain, request
    graph, actions = small_chain()
    deadline = worker.perf_counter() + 600
    seen = {}
    def spy(owner, name):
        original = getattr(owner, name)
        def wrapped(*args, **kwargs):
            seen.setdefault(name, []).append(kwargs.get('deadline'))
            return original(*args, **kwargs)
        monkeypatch.setattr(owner, name, wrapped)
    spy(worker.gt, 'enumerate_minimal_paths')
    spy(worker.gt, 'label_task')
    spy(worker.v22, 'audit_task22')
    result = worker.analyze(request(), graph, actions, {}, deadline=deadline)
    assert result['analysis_level'] == 'path_and_choke_point'
    assert all(seen.values()) and set(seen) == {'enumerate_minimal_paths', 'label_task', 'audit_task22'}
    assert all(values[0] == deadline for values in seen.values())
    # The gate may shorten its own operational cap, but no descendant may extend the worker deadline.
    assert all(value is not None and value <= deadline for values in seen.values() for value in values)


def test_manual_history_keeps_identity_and_unknown_choke_count(setup):
    row = call(manual)
    directory = api.UNIFIED_JOBS_DIR / row['runId']
    (directory / 'result.json').write_text(json.dumps({'analysis_level': 'inconclusive',
        'ground_truth_status': 'inconclusive', 'choke_points': [], 'dataset': {'entry': 'E', 'target': 'T'}}))
    setup[0][0].finish()
    history = api.unified_history()['runs'][0]
    assert history['taskStatus'] == 'selected' and history['entry'] == 'E' and history['target'] == 'T'
    assert history['chokePointCount'] is None
