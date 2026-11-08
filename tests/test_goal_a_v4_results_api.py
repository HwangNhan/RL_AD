"""Read-only V4 research-results API: shared, anchored, fail-closed integrity verification.

Every tamper happens in a temporary mirror of the evidence chain; the real evidence is only read.
"""
import hashlib
import json
import shutil

import pytest

from rladpath.api import goal_a_v4_integrity as integ
from rladpath.api import grounded_v4_api as api
from rladpath.paths import CODE_ROOT

REAL_MODEL_DIGEST = '158786681eb81c207be86d6f253c6cc3d3ec76311634f4015c89c3a85ff2f719'
SERVED = 'outputs/review3/rl_goal_a_v4_correction_v1/corrected_results'
HISTORICAL = 'outputs/review3/rl_goal_a_v4_completion_v1/results_v4'


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def mirror(tmp_path, monkeypatch):
    """Temp root holding a byte-identical copy of every file the verifier reads."""
    root = tmp_path / 'root'
    for rel in (integ.SOURCE_LOCK_REL, integ.FULL_PLAN_REL, integ.RELEASE_REGISTRY_REL, integ.CONFIG_REL,
                'datasets/ad_final_adsynth_v2.jsonl', 'outputs/review3/rl_goal_a_v4_completion_v1/codex_patch/TASK_PLAN_V4.json'):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(CODE_ROOT / rel, root / rel)
    for rel in (SERVED, HISTORICAL):
        shutil.copytree(CODE_ROOT / rel, root / rel)
    monkeypatch.setattr(integ, '_code_root', lambda: root)
    from rladpath.env.goal_a_v4 import analysis
    monkeypatch.setattr(analysis, 'model_source_digest', lambda: REAL_MODEL_DIGEST)
    return root


def _repin(root, monkeypatch, slot, mutate_manifest=None):
    """Simulate an attacker who can rewrite a results manifest AND the registry AND the pinned constant:
    refresh file SHAs in the manifest, refresh the registry, re-pin the registry constant. Deeper checks must still fail."""
    rel = SERVED if slot == 'served' else HISTORICAL
    name = 'CORRECTED_RESULTS_MANIFEST.json' if slot == 'served' else 'RESULTS_MANIFEST.json'
    man_path = root / rel / name
    man = json.loads(man_path.read_text(encoding='utf-8'))
    for f in list(man['files']):
        if (root / rel / f).is_file():
            man['files'][f] = _sha(root / rel / f)
    if mutate_manifest:
        mutate_manifest(man)
    man_path.write_text(json.dumps(man, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    reg_path = root / integ.RELEASE_REGISTRY_REL
    reg = json.loads(reg_path.read_text(encoding='utf-8'))
    reg[slot]['manifest_sha256'] = _sha(man_path)
    reg_path.write_text(json.dumps(reg, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    monkeypatch.setattr(integ, 'RELEASE_REGISTRY_SHA256', _sha(reg_path))


def _fails(reason_prefix):
    with pytest.raises(api.HTTPException) as e:
        api.final_results()
    assert e.value.status_code == 503 and e.value.detail['code'] == 'results_integrity_failed'
    assert e.value.detail['reason'].startswith(reason_prefix), e.value.detail
    assert set(e.value.detail) == {'code', 'reason'}  # no partial metrics, no trainingConfig, no fallback numbers
    status = api.research_status()
    assert status['status'] == 'INTEGRITY_FAILED' and status['datasetSha256'] is None
    return e.value.detail['reason']


# ---------- valid data is served ----------

def test_real_evidence_is_served_with_version_and_five_profiles():
    body = api.final_results()  # real evidence, read-only
    assert body['status'] == 'FINAL_RESULTS_READY' and body['integrity'] == 'verified'
    assert body['resultVersion'] == 'goal-a-v4-correction-1'
    assert (body['runs'], body['jobs'], body['tasks']) == (615, 123, 41)
    assert body['profiles'] == ['ACL_PROFILE', 'KERBEROS_PROFILE', 'GPO_PROFILE', 'MIXED_PROFILE', 'FULL_PROFILE']
    assert body['datasetSha256'] == '5859eabef9403d5a201e91fcb2fadd5a06e70e4170daf357fc470aac076898b7'
    assert body['trainingConfig']['hyper_parameters']
    assert body['a3_used'] is False and body['metric'] == 'expected_return'
    assert body['statistics']['FULL_PROFILE']['p'] is None and body['statistics']['FULL_PROFILE']['p_null_reason']
    assert body['reproducibility']['runs_of_615_repeated'] == 0
    assert body['diagnostics']['learning_curve_available'] is False
    assert 'decisions' not in body  # no win/loss labels served


def test_status_uses_v2_and_same_verifier():
    status = api.research_status()
    body = api.final_results()
    assert status['status'] == 'FINAL_RESULTS_READY'
    assert status['datasetSha256'] == body['datasetSha256']
    assert status['dataset'] == 'datasets/ad_final_adsynth_v2.jsonl'
    import inspect
    assert 'adsynth_v1' not in inspect.getsource(api.research_status)


def test_mirror_baseline_is_valid(mirror):
    assert api.final_results()['status'] == 'FINAL_RESULTS_READY'


# ---------- reported defects ----------

def test_config_wrong_sha_fails_closed(mirror):
    cfg = mirror / integ.CONFIG_REL
    cfg.write_text(cfg.read_text(encoding='utf-8') + '\n# tampered\n', encoding='utf-8')
    _fails('config:sha_mismatch')


def test_manifest_dataset_digest_wrong_fails(mirror, monkeypatch):
    p = mirror / HISTORICAL / 'RESULTS_MANIFEST.json'
    m = json.loads(p.read_text(encoding='utf-8'))
    m['dataset_sha256'] = 'f' * 64
    p.write_text(json.dumps(m, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    _fails('historical:manifest:sha_mismatch')  # registry anchor catches the edited manifest
    _repin(mirror, monkeypatch, 'historical', lambda man: man.update(dataset_sha256='f' * 64))
    _fails('historical:identity:dataset_sha256')  # and identity check catches it even if the anchor were re-pinned


def test_manifest_plan_digest_wrong_fails(mirror, monkeypatch):
    _repin(mirror, monkeypatch, 'historical', lambda man: man.update(plan_sha256='0' * 64))
    _fails('historical:identity:plan_sha256')


def test_full_plan_digest_is_not_confused_with_task_plan(mirror, monkeypatch):
    # The FULL_PLAN file digest is a different document from the task plan; putting it in plan_sha256 must fail.
    _repin(mirror, monkeypatch, 'historical', lambda man: man.update(plan_sha256=integ.FULL_PLAN_SHA256))
    _fails('historical:identity:plan_sha256')


def test_served_identity_wrong_fails(mirror, monkeypatch):
    _repin(mirror, monkeypatch, 'served', lambda man: man.update(config_sha256='1' * 64))
    _fails('served:identity:config_sha256')


def test_required_file_dropped_from_manifest_fails(mirror, monkeypatch):
    (mirror / HISTORICAL / 'REPRODUCIBILITY_V4.json').write_text('{"tampered": true}\n', encoding='utf-8')
    _repin(mirror, monkeypatch, 'historical', lambda man: man['files'].pop('REPRODUCIBILITY_V4.json'))
    _fails('historical:file_set_mismatch')


def test_path_escape_in_manifest_fails(mirror, monkeypatch):
    outside = mirror / HISTORICAL / '..' / 'outside.csv'
    outside.write_text('x\n', encoding='utf-8')
    reg_path = mirror / integ.RELEASE_REGISTRY_REL
    reg = json.loads(reg_path.read_text(encoding='utf-8'))
    reg['historical']['required_files'] = sorted(reg['historical']['required_files'] + ['../outside.csv'])
    reg_path.write_text(json.dumps(reg, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    _repin(mirror, monkeypatch, 'historical', lambda man: man['files'].update({'../outside.csv': _sha(outside)}))
    _fails('historical:unsafe_name')


def test_registry_dir_escape_fails(mirror, monkeypatch):
    reg_path = mirror / integ.RELEASE_REGISTRY_REL
    reg = json.loads(reg_path.read_text(encoding='utf-8'))
    reg['served']['dir'] = 'outputs/review3/../../datasets'
    reg_path.write_text(json.dumps(reg, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    monkeypatch.setattr(integ, 'RELEASE_REGISTRY_SHA256', _sha(reg_path))
    _fails('served:path_escape')


# ---------- anchors ----------

def test_dataset_bytes_tampered_fails(mirror):
    p = mirror / 'datasets/ad_final_adsynth_v2.jsonl'
    p.write_bytes(p.read_bytes() + b'\n')
    _fails('dataset:sha_mismatch')


def test_task_plan_tampered_fails(mirror):
    p = mirror / 'outputs/review3/rl_goal_a_v4_completion_v1/codex_patch/TASK_PLAN_V4.json'
    p.write_bytes(p.read_bytes() + b' ')
    _fails('task_plan:sha_mismatch')


def test_full_plan_tampered_fails(mirror):
    p = mirror / integ.FULL_PLAN_REL
    p.write_bytes(p.read_bytes() + b' ')
    _fails('full_plan:sha_mismatch')


def test_source_lock_tampered_fails(mirror):
    p = mirror / integ.SOURCE_LOCK_REL
    p.write_bytes(p.read_bytes() + b' ')
    _fails('source_lock:sha_mismatch')


def test_registry_tampered_fails(mirror):
    p = mirror / integ.RELEASE_REGISTRY_REL
    p.write_bytes(p.read_bytes() + b' ')
    _fails('registry:sha_mismatch')


def test_model_digest_changed_fails(mirror, monkeypatch):
    from rladpath.env.goal_a_v4 import analysis
    monkeypatch.setattr(analysis, 'model_source_digest', lambda: '2' * 64)
    _fails('model:digest_changed')


def test_result_file_tampered_fails(mirror):
    p = mirror / SERVED / 'RUN_TABLE.csv'
    p.write_text(p.read_text(encoding='utf-8') + '\n', encoding='utf-8')
    _fails('served:RUN_TABLE.csv:sha_mismatch')


def test_missing_served_directory_fails_without_fallback(mirror):
    shutil.rmtree(mirror / SERVED)
    _fails('served:dir_missing')


def test_corrupt_manifest_fails(mirror, monkeypatch):
    p = mirror / SERVED / 'CORRECTED_RESULTS_MANIFEST.json'
    p.write_text('{not json', encoding='utf-8')
    reg_path = mirror / integ.RELEASE_REGISTRY_REL
    reg = json.loads(reg_path.read_text(encoding='utf-8'))
    reg['served']['manifest_sha256'] = _sha(p)
    reg_path.write_text(json.dumps(reg, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    monkeypatch.setattr(integ, 'RELEASE_REGISTRY_SHA256', _sha(reg_path))
    _fails('served:manifest:unparseable')


# ---------- content checks (beyond row count) ----------

def _edit_run_table(root, fn):
    p = root / SERVED / 'RUN_TABLE.csv'
    lines = p.read_text(encoding='utf-8').splitlines()
    p.write_text('\n'.join(fn(lines)) + '\n', encoding='utf-8')


def test_non_finite_metric_fails(mirror, monkeypatch):
    def nan(lines):
        cells = lines[1].split(',')
        cells[7] = 'nan'
        lines[1] = ','.join(cells)
        return lines
    _edit_run_table(mirror, nan)
    _repin(mirror, monkeypatch, 'served')
    _fails('served:run_table:Q_return:non_finite')


def test_duplicate_identity_with_correct_count_fails(mirror, monkeypatch):
    _edit_run_table(mirror, lambda lines: lines[:-1] + [lines[1]])  # 615 rows, one identity twice, one missing
    _repin(mirror, monkeypatch, 'served')
    _fails('served:run_table:duplicate_identity')


def test_wrong_grid_combination_fails(mirror, monkeypatch):
    def swap(lines):
        cells = lines[1].split(',')
        cells[5] = '999'  # q_seed outside the registered grid
        lines[1] = ','.join(cells)
        return lines
    _edit_run_table(mirror, swap)
    _repin(mirror, monkeypatch, 'served')
    _fails('served:run_table:unexpected_identity')


def test_profile_inconsistent_with_plan_fails(mirror, monkeypatch):
    def relabel(lines):
        cells = lines[1].split(',')
        cells[1] = 'GPO_PROFILE'
        lines[1] = ','.join(cells)
        return lines
    _edit_run_table(mirror, relabel)
    _repin(mirror, monkeypatch, 'served')
    _fails('served:run_table:identity_vs_plan')


def test_q_above_dp_fails(mirror, monkeypatch):
    def bump(lines):
        cells = lines[1].split(',')
        cells[7] = repr(float(cells[8]) + 1.0)
        lines[1] = ','.join(cells)
        return lines
    _edit_run_table(mirror, bump)
    _repin(mirror, monkeypatch, 'served')
    _fails('served:run_table:q_over_dp')


def test_descriptive_mean_inconsistent_with_runs_fails(mirror, monkeypatch):
    p = mirror / SERVED / 'PROFILE_DESCRIPTIVE.csv'
    lines = p.read_text(encoding='utf-8').splitlines()
    head = lines[0].split(',')
    cells = lines[1].split(',')
    cells[head.index('q_return_mean')] = '99.0'
    lines[1] = ','.join(cells)
    p.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    _repin(mirror, monkeypatch, 'served')
    _fails('served:descriptive:mean_vs_run_table')


def test_historical_grid_also_checked(mirror, monkeypatch):
    p = mirror / HISTORICAL / 'FULL_COMPARISON_V4.csv'
    lines = p.read_text(encoding='utf-8').splitlines()
    p.write_text('\n'.join(lines[:-1] + [lines[1]]) + '\n', encoding='utf-8')
    _repin(mirror, monkeypatch, 'historical')
    _fails('historical:comparison:duplicate_identity')


def test_endpoint_never_trains_or_writes(mirror, monkeypatch):
    import subprocess
    monkeypatch.setattr(subprocess, 'Popen', lambda *a, **k: pytest.fail('endpoint spawned a process'))
    before = {p: p.stat().st_mtime_ns for p in mirror.rglob('*') if p.is_file()}
    api.final_results()
    api.research_status()
    after = {p: p.stat().st_mtime_ns for p in mirror.rglob('*') if p.is_file()}
    assert before == after
