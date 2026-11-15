"""Integrity snapshot for rl_goal_a_v4_t2_demo_readiness_v1 (T2 + OOS-eval evidence frozen too) (from the K4 script; K4 evidence added to the frozen group).
Groups: (1) the 3,113 locked scientific files of the task-graph reference set (dataset, plan/lock/manifest, 615 rows and
markers, corrected results, learning-repro, sensitivity, verified-choke evidence, locked env sources); (2) the reward / C5 /
transition / evaluator / trainer / action-mask sources that must stay byte-identical; (3) the two Demo ZIPs; (4) model digest
and verify_release(). Usage: integrity.py OUT.json [BEFORE.json]"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(r'C:\Users\NguyenNhan\Desktop\A1')
sys.path.insert(0, str(ROOT / 'src'))
REF = json.loads((ROOT / 'outputs/review3/rl_goal_a_v4_task_graph_v1/INTEGRITY_AFTER.json').read_text(encoding='utf8'))
ZIPS = {'Demo1': Path(r'C:\Users\NguyenNhan\Downloads\Ban_giao_sua_MemberOf_ML\datasets\Demo1\Demo1_BloodHound.zip'),
        'Demo2': Path(r'C:\Users\NguyenNhan\Downloads\Ban_giao_sua_MemberOf_ML\datasets\Demo2\Demo2_BloodHound.zip'),
        'Demo2_MultiRoute_VerifiedChoke_v2': Path(r'C:\Users\NguyenNhan\Downloads\Demo2_MultiRoute_VerifiedChoke_v2_BloodHound.zip')}
REWARD_SET = ['configs/grounded_v2_c5_freeze.yaml', 'configs/reward_profile_rigaki_goel_v1.yaml',
              'src/rladpath/env/reward_grounded_v2.py', 'src/rladpath/env/reward_reference.py',
              'src/rladpath/env/reward_reference_exact.py', 'src/rladpath/env/reward_reference_fast_eval.py',
              'src/rladpath/env/grounded_transition_v2.py', 'src/rladpath/env/attack_path_env.py',
              'src/rladpath/env/grounded_exact_eval_v2.py', 'src/rladpath/env/goal_a_v3/exact.py',
              'src/rladpath/env/goal_a_v3/model.py', 'src/rladpath/env/goal_a_v4/task_profiles.py',
              'src/rladpath/training/q_trainer.py', 'src/rladpath/training/q_trainer_counted.py',
              'src/rladpath/training/grounded_q_trainer_v2.py', 'src/rladpath/training/state_keys.py',
              'src/rladpath/actions/action_model.py']


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


files = {rel: (sha(ROOT / rel) if (ROOT / rel).is_file() else None) for rel in sorted(REF['files'])}
# frozen C5 / K1 evidence (closure development runs and plan, K1 Demo integration evidence)
FROZEN_DIRS = [ROOT / 'outputs/review3/rl_goal_a_v4_final_technical_closure_v1/logs/runs']
FROZEN_FILES = [ROOT / 'outputs/review3/rl_goal_a_v4_final_technical_closure_v1' / n for n in
                ('DEVELOPMENT_PLAN.json', 'DEVELOPMENT_RESULTS.csv', 'PREREGISTERED_PLAN.json', 'HOLDOUT_PLAN.json', 'logs/DEVELOPMENT_SELECTION.json',
                 'logs/OOS_CHECK_RESULTS.csv', 'logs/OOS_CHECK_SUMMARY.json')]
FROZEN_FILES += [p for p in (ROOT / 'outputs/review3/rl_goal_a_v4_k1_demo_integration_v1').glob('*') if p.is_file()]
# K4 Hybrid evidence (whole folder, recursively; frozen for T2)
FROZEN_DIRS.append(ROOT / 'outputs/review3/rl_goal_a_v4_k4_hybrid_v1')
FROZEN_DIRS.append(ROOT / 'outputs/review3/rl_goal_a_v4_t2_staged_v1')
FROZEN_DIRS.append(ROOT / 'outputs/review3/rl_goal_a_v4_t2_oos_eval_v1')
frozen_evidence = {p.relative_to(ROOT).as_posix(): sha(p) for d in FROZEN_DIRS for p in sorted(d.rglob('*')) if p.is_file()}
frozen_evidence.update({p.relative_to(ROOT).as_posix(): sha(p) for p in FROZEN_FILES if p.is_file()})

reward = {rel: (sha(ROOT / rel) if (ROOT / rel).is_file() else None) for rel in REWARD_SET}
from rladpath.env.goal_a_v4.analysis import model_source_digest
from rladpath.api.goal_a_v4_integrity import verify_release
vr = verify_release()
out = {'reference': 'outputs/review3/rl_goal_a_v4_task_graph_v1/INTEGRITY_AFTER.json', 'file_count': len(files), 'files': files,
       'group_digest': hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest(),
       'reward_c5_files': reward, 'reward_c5_digest': hashlib.sha256(json.dumps(reward, sort_keys=True).encode()).hexdigest(),
       'frozen_evidence': frozen_evidence, 'frozen_evidence_digest': hashlib.sha256(json.dumps(frozen_evidence, sort_keys=True).encode()).hexdigest(),
       'model_source_digest': model_source_digest(),
       'verify_release': {'ok': bool(vr.get('ok', True)), 'run_count': vr.get('run_count')},
       'demo_zips': {k: sha(p) for k, p in ZIPS.items()}}
cmp = {'changed_vs_reference': [k for k in REF['files'] if files.get(k) != REF['files'][k]],
       'missing': [k for k, v in {**files, **reward}.items() if v is None],
       'model_digest_equal_reference': out['model_source_digest'] == REF['model_source_digest'],
       'demo_zips_equal_reference': all(out['demo_zips'][k] == v for k, v in REF['demo_zips'].items())}
if len(sys.argv) > 2:
    before = json.loads(Path(sys.argv[2]).read_text(encoding='utf8'))
    cmp.update(changed_vs_before=[k for k in before['files'] if before['files'][k] != files.get(k)],
               added_vs_before=[k for k in files if k not in before['files']],
               reward_files_changed=[k for k in before['reward_c5_files'] if before['reward_c5_files'][k] != reward.get(k)],
               reward_byte_identical=before['reward_c5_digest'] == out['reward_c5_digest'],
               frozen_evidence_equal_before=before.get('frozen_evidence_digest') in (None, out['frozen_evidence_digest']),
               frozen_evidence_changed=[k for k, v in before.get('frozen_evidence', {}).items() if frozen_evidence.get(k) != v],
               model_digest_equal_before=before['model_source_digest'] == out['model_source_digest'],
               verify_release_equal_before=before['verify_release'] == out['verify_release'],
               demo_zips_equal_before=before['demo_zips'] == out['demo_zips'])
out['compare'] = cmp
Path(sys.argv[1]).parent.mkdir(parents=True, exist_ok=True)
Path(sys.argv[1]).write_text(json.dumps(out, indent=1), encoding='utf8')
print(json.dumps({**cmp, 'file_count': len(files), 'reward_files': len(reward), 'verify_release': out['verify_release'],
                  'reward_c5_digest': out['reward_c5_digest'][:16]}))
