"""GD3: analysisDepth on the API, the per-run watchdog from the persisted deadline, and cooperative cancel."""
import json
import subprocess
import sys
from time import perf_counter, time

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from rladpath.api import service as api
from rladpath.experiment_v2 import analysis_profiles as profiles
from rladpath.experiment_v2 import auto_analysis

RUN = 'c' * 32


def sleeper():
    return subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])


@pytest.fixture
def runs(tmp_path, monkeypatch):
    monkeypatch.setattr(api, 'AUTO_RUNS_DIR', tmp_path)
    (tmp_path / RUN).mkdir()
    yield tmp_path
    with api.V2_LOCK:
        entry = api.AUTO_PROCS.pop(RUN, None)
    if entry is not None and entry[0].poll() is None:
        entry[0].kill(); entry[0].wait(timeout=10)


def register(process, age_seconds):
    with api.V2_LOCK:
        api.AUTO_PROCS[RUN] = (process, perf_counter() - age_seconds)


def write_manifest(runs, depth):
    api._write_manifest(runs / RUN, {'run_id': RUN, **api._depth_fields(depth)})


# ------------------------------------------------------------------------------------- request model


def test_analysis_depth_is_optional_and_defaults_to_standard():
    assert api.AutoDatasetAnalysisRequest(datasetId='D').analysisDepth == 'standard'


@pytest.mark.parametrize('depth', ['standard', 'deep'])
def test_analysis_depth_accepts_the_two_profiles(depth):
    assert api.AutoDatasetAnalysisRequest(datasetId='D', analysisDepth=depth).analysisDepth == depth


@pytest.mark.parametrize('bad', ['fast', 'DEEP', '', 'standard | deep', 4])
def test_an_unknown_analysis_depth_is_rejected_not_defaulted(bad):
    with pytest.raises(ValidationError):
        api.AutoDatasetAnalysisRequest(datasetId='D', analysisDepth=bad)


def test_other_unknown_fields_are_still_forbidden():
    with pytest.raises(ValidationError):
        api.AutoDatasetAnalysisRequest(datasetId='D', entry='x')


def test_a_request_without_the_fields_resolves_to_standard_depth_and_auto_mode():
    # The model resolves its defaults (depth standard, mode auto); the OUTBOUND worker payload and manifest of such a
    # request are checked separately and must stay the old contract (see the *_unchanged tests in
    # test_task_mode_api.py and test_unified_auto_dataset_api.py).
    assert api.AutoDatasetAnalysisRequest(datasetId='D').model_dump(exclude_none=True) == {
        'datasetId': 'D', 'analysisDepth': 'standard', 'taskSelectionMode': 'auto'}


# ------------------------------------------------------------------------------------- persisted deadline + watchdog


def test_depth_fields_persist_the_deadline_margin_and_watchdog():
    fields = api._depth_fields('deep')
    assert fields == {'analysis_depth': 'deep', 'workflow_deadline_seconds': 14400.0, 'commit_margin_seconds': 120.0,
                      'watchdog_seconds': 14520.0}
    assert api._depth_fields('standard')['watchdog_seconds'] == api.AUTO_TIMEOUT_SECONDS == 900.0


def test_a_deep_worker_is_not_killed_at_the_standard_timeout(runs):
    write_manifest(runs, 'deep')
    process = sleeper()
    register(process, api.AUTO_TIMEOUT_SECONDS + 100)
    assert api._enforce_auto_timeout(RUN) is None and process.poll() is None


def test_a_deep_worker_is_killed_after_deadline_plus_margin(runs):
    write_manifest(runs, 'deep')
    process = sleeper()
    register(process, 14520.0 + 5)
    assert api._enforce_auto_timeout(RUN) == 'killed' and process.poll() is not None
    error = json.loads((runs / RUN / 'error.json').read_text(encoding='utf-8'))
    assert error['code'] == 'timeout' and '14520' in error['message']


def test_a_run_without_a_persisted_watchdog_falls_back_to_the_standard_one(runs):
    process = sleeper()
    register(process, api.AUTO_TIMEOUT_SECONDS + 5)
    assert api._enforce_auto_timeout(RUN) == 'killed'


def test_the_watchdog_of_a_run_comes_from_its_manifest_not_from_a_global(runs):
    write_manifest(runs, 'deep')
    assert api._watchdog_seconds_of(RUN) == 14520.0
    write_manifest(runs, 'standard')
    assert api._watchdog_seconds_of(RUN) == 900.0


# ------------------------------------------------------------------------------------- cancel


def test_cancel_writes_a_request_file_and_leaves_the_worker_running(runs):
    process = sleeper()
    register(process, 5)
    api._request_cancel(RUN)
    assert (runs / RUN / 'cancel.requested').is_file() and process.poll() is None


def test_cancel_of_a_run_that_is_not_running_is_a_conflict(runs):
    with pytest.raises(HTTPException) as refusal:
        api._request_cancel(RUN)
    assert refusal.value.status_code == 409
    assert not (runs / RUN / 'cancel.requested').exists()


def test_a_cancelled_worker_that_ignores_the_request_is_killed_after_the_grace_period(runs):
    process = sleeper()
    register(process, 5)
    api._request_cancel(RUN)
    assert api._enforce_auto_cancel(RUN) is None and process.poll() is None            # within the grace period
    assert api._enforce_auto_cancel(RUN, now=time() + api.CANCEL_GRACE_SECONDS + 1) == 'killed'
    assert process.poll() is not None
    error = json.loads((runs / RUN / 'error.json').read_text(encoding='utf-8'))
    assert error['code'] == 'cancelled'


def test_a_committed_result_is_never_overwritten_by_a_cancel(runs):
    (runs / RUN / 'result.json').write_text('{"analysis_level": "path_and_choke_point"}', encoding='utf-8')
    process = sleeper()
    register(process, 5)
    (runs / RUN / 'cancel.requested').write_text('{}', encoding='utf-8')
    api._enforce_auto_cancel(RUN, now=time() + api.CANCEL_GRACE_SECONDS + 1)
    assert not (runs / RUN / 'error.json').exists()


def test_the_watchdog_tick_also_supervises_cancel(runs, monkeypatch):
    seen = []
    monkeypatch.setattr(api, '_enforce_auto_cancel', lambda run_id, **kw: seen.append(run_id))
    register(sleeper(), 1)
    api._watchdog_tick()
    assert RUN in seen


# ------------------------------------------------------------------------------------- worker side


def test_the_workflow_plan_for_standard_is_todays_behaviour():
    plan = auto_analysis.workflow_plan({})
    assert plan['profile']['depth'] == 'standard' and plan['selection_deadline_seconds'] is None
    assert plan['workflow_deadline_seconds'] == auto_analysis.WORKFLOW_BUDGET_SECONDS == 840.0
    assert plan['retry_capable'] is False and plan['final_limits'] is None


def test_the_workflow_plan_for_deep_reserves_the_final_analysis():
    plan = auto_analysis.workflow_plan({'analysisDepth': 'deep'})
    assert plan['workflow_deadline_seconds'] == 14400.0 and plan['selection_deadline_seconds'] == 10800.0
    assert plan['retry_capable'] is True
    assert plan['final_limits'] == profiles.resolve('deep')['final_analysis_limits']


def test_an_unknown_depth_in_a_worker_request_fails_closed():
    with pytest.raises(ValueError):
        auto_analysis.workflow_plan({'analysisDepth': 'turbo'})


def test_cancel_requested_reads_the_marker_file(tmp_path):
    assert auto_analysis.cancel_requested(tmp_path) is False
    (tmp_path / 'cancel.requested').write_text('{}', encoding='utf-8')
    assert auto_analysis.cancel_requested(tmp_path) is True
