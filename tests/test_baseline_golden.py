from synthetic_inputs import make_inputs
"""Golden baseline tests establishing reproducibility before refactor."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import pytest

ROOT = Path(__file__).resolve().parents[1]
BASELINE_SPEC_PATH = ROOT / 'docs' / 'BASELINE_BEFORE_REFACTOR.json'


def canonical_hash(obj):
    dumped = json.dumps(obj, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(dumped.encode('utf-8')).hexdigest()


def load_baseline_spec():
    with open(BASELINE_SPEC_PATH, 'r', encoding='utf-8') as f:
        return json.load(f)


BASELINE_SPEC = load_baseline_spec()


@pytest.mark.parametrize('config_name,scenario_name', [
    ('a1_asrep', 'asrep'),
    ('a1_kerberoast', 'kerberoast'),
    ('a1_local_admin', 'local_admin'),
    ('toy', 'toy'),
])
def test_golden_baseline_checksums(tmp_path, config_name, scenario_name):
    expected = BASELINE_SPEC['configurations'][config_name]
    generated=make_inputs(tmp_path/'_inputs') if config_name=='toy' else None
    argv = [
        sys.executable, str(ROOT / 'run_pipeline.py'), 'all',
        '--dataset-config', str(generated[0] if generated else ROOT / expected['dataset_config']),
        '--scenario-file', str(generated[1] if generated else ROOT / expected['scenario_file']),
        '--output-dir', str(tmp_path),
        '--seed', str(BASELINE_SPEC['seed']),
    ]
    proc = subprocess.run(
        argv, cwd=ROOT, capture_output=True, text=True,
        encoding='utf-8', env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONIOENCODING': 'utf-8'},
        timeout=60
    )
    assert proc.returncode == 0, f"Pipeline run failed: {proc.stderr}\n{proc.stdout}"

    run_dirs = sorted(p.parent for p in tmp_path.rglob('run_metadata.json'))
    assert len(run_dirs) == 1, f"Expected 1 run dir, found: {run_dirs}"
    run_dir = run_dirs[0]

    # Verify shortest_path_result.json
    ref_file = run_dir / 'shortest_path_result.json'
    assert ref_file.is_file()
    with open(ref_file, 'r', encoding='utf-8') as f:
        ref_data = json.load(f)
    assert ref_data['reachable'] == expected['shortest_path_result']['reachable']
    assert ref_data['path_length'] == expected['shortest_path_result']['path_length']
    assert canonical_hash(ref_data) == expected['shortest_path_result']['canonical_sha256']

    # Verify learned_path.json
    learned_file = run_dir / 'learned_path.json'
    assert learned_file.is_file()
    with open(learned_file, 'r', encoding='utf-8') as f:
        learned_data = json.load(f)
    assert learned_data['success'] == expected['learned_path']['success']
    assert learned_data['path_length'] == expected['learned_path']['path_length']
    assert learned_data['total_reward'] == expected['learned_path']['total_reward']
    assert learned_data['termination_reason'] == expected['learned_path']['termination_reason']
    assert canonical_hash(learned_data) == expected['learned_path']['canonical_sha256']

    # Verify q_table.json
    qtable_file = run_dir / 'q_table.json'
    assert qtable_file.is_file()
    with open(qtable_file, 'r', encoding='utf-8') as f:
        qtable_data = json.load(f)
    assert len(qtable_data['entries']) == expected['q_table']['entries_count']
    assert canonical_hash(qtable_data['entries']) == expected['q_table']['entries_canonical_sha256']
    assert qtable_data['entries'] == expected['q_table']['entries']
