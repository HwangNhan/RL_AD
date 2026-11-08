"""SHA-256 snapshot for rl_final_completion_v1. Reads only, apart from writing its own JSON file.

    python scripts/r3_probes/choke_semantics_integrity.py before
    python scripts/r3_probes/choke_semantics_integrity.py after
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'outputs/review3/rl_final_completion_v1'
RUNS = ['outputs/analysis_runs/8a055eeb16b440d2ae5eed656970759e', 'outputs/grounded_v2/analyses/57fe36b846b342f1a2c6fa88eefead53']
# The Q cache of the old schema is compared too; the only allowed change there is the logged quarantine of test files.
FOLDERS = ['outputs/review3/final_training_evidence_v1', 'outputs/review3/rl_training_dashboard_v1', 'outputs/review3/rl_final_integration_v1',
           'outputs/reward_reference_v2_grounded/final_evaluation_v1', 'outputs/reward_reference_v2_grounded/baseline_alignment_v1',
           'outputs/reward_reference_v2_grounded/choke_remediation_v1', 'outputs/review3/choke_semantics_alignment_v1', 'outputs/grounded_v2/q_cache', *RUNS]
FILES = ['configs/grounded_v2_c5_freeze.yaml', 'configs/reward_profile_rigaki_goel_v1.yaml', 'configs/v2_2_risk_freeze.yaml', 'configs/v2_2_q_config_frozen_v1.yaml',
         'src/rladpath/experiment_v2/grounded_release_lock.py', 'src/rladpath/experiment_v2/choke_ranking_v1.py', 'src/rladpath/experiment_v2/traditional_baselines_v1.py',
         'src/rladpath/env/grounded_transition_v2.py', 'src/rladpath/env/grounded_exact_eval_v2.py', 'src/rladpath/env/reward_grounded_v2.py',
         'src/rladpath/training/grounded_q_trainer_v2.py', 'src/rladpath/training/q_trainer_counted.py', 'src/rladpath/experiment_v2/v22.py', 'src/rladpath/env/security_aware_env.py',
         'src/rladpath/evaluation/choke_point_ground_truth.py', 'scripts/reward_grounded_v2_final.py', 'scripts/reward_grounded_v2_choke.py', 'scripts/reward_grounded_v2_baseline_alignment.py']


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot():
    out = {}
    for rel in FILES:
        out[rel] = sha(ROOT / rel)
    for folder in FOLDERS:
        for path in sorted((ROOT / folder).rglob('*')):
            if path.is_file() and not path.is_symlink() and not path.name.startswith('~$'):
                out[path.relative_to(ROOT).as_posix()] = sha(path)
    return out


def git(*args):
    return subprocess.run(['git', '-c', 'safe.directory=*', *args], cwd=ROOT, capture_output=True, text=True, encoding='utf-8').stdout


def main():
    stage = sys.argv[1]
    OUT.mkdir(parents=True, exist_ok=True)
    body = {'stage': stage, 'taken': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'head': git('rev-parse', 'HEAD').strip(), 'git_status': git('status', '--short').splitlines(), 'files': snapshot()}
    if stage == 'after':
        before = json.loads((OUT / 'integrity_before.json').read_text(encoding='utf-8'))
        # q_cache may grow when the user runs the app; a new file is reported apart from a changed one.
        changed = sorted(k for k, v in before['files'].items() if body['files'].get(k) != v)
        added = sorted(k for k in body['files'] if k not in before['files'])
        body['comparison'] = {'files_compared': len(before['files']), 'changed_or_missing': changed, 'added': added, 'head_unchanged': before['head'] == body['head'], 'unchanged': not changed}
        print(json.dumps(body['comparison'], ensure_ascii=False)[:800])
    (OUT / f'integrity_{stage}.json').write_text(json.dumps(body, indent=1, ensure_ascii=False), encoding='utf-8')
    print(stage, len(body['files']), 'files')


if __name__ == '__main__':
    main()
