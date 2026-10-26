"""Lock configs/v2_3_tuning_plan_v1.yaml before any V2.3 training (written once).

Per-cluster episode budgets are computed here from the exact reachable decision-state counts recorded in the read-only capacity
summary (exact DP counts, not Q-learning results) and written into the plan, so nothing is decided after training starts.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]

from rladpath.experiment_v2 import freeze_v22, qfreeze_v22, tuning_v22 as tu, v23  # noqa: E402

SUMMARY = ROOT / 'outputs/v2_3/capacity_audit/20261024T101828Z/capacity_audit_summary.json'
CANDIDATES = {
    'A': {'role': 'v2_2_control', 'exploration': 'epsilon_greedy', 'budget': {'episodes': 10000}},
    'B': {'role': 'state_scaled', 'exploration': 'epsilon_greedy', 'budget': {'per_state': 50, 'minimum': 10000, 'maximum': 100000}},
    'C': {'role': 'state_scaled_count_based', 'exploration': 'count_based',
          'budget': {'per_state': 50, 'minimum': 10000, 'maximum': 100000}},
    'D': {'role': 'state_scaled_x1.5_count_based', 'exploration': 'count_based',
          'budget': {'per_state': 75, 'minimum': 15000, 'maximum': 120000}},
}
LOCKED = {
    'v23_module': 'src/rladpath/experiment_v2/v23.py', 'tuning_runner': 'scripts/run_v23_tuning.py',
    'tuning_tools': 'src/rladpath/experiment_v2/tuning_v22.py', 'pilot_tools': 'src/rladpath/experiment_v2/pilot_v22.py',
    'environment_v22': 'src/rladpath/experiment_v2/v22.py', 'q_trainer': 'src/rladpath/training/q_trainer.py',
    'adaptive_gate': 'src/rladpath/experiment_v2/adaptive_gate.py', 'metric_amendment': 'configs/v2_2_pilot_gate_amendment_v1.yaml',
    'risk_freeze': 'configs/v2_2_risk_freeze.yaml', 'q_config_frozen_v2_2': 'configs/v2_2_q_config_frozen_v1.yaml',
    'v2_2_generation_plan': 'configs/v2_2_generation_plan.yaml',
    'structural_extension_plan': 'configs/v2_2_structural_extension_plan_v1.yaml',
    'capacity_summary': SUMMARY.relative_to(ROOT).as_posix(),
}


def main():
    qf = qfreeze_v22.verify_q_freeze()
    summary = json.loads(SUMMARY.read_text(encoding='utf-8'))
    reachable = {c['cluster']: c['exact_reachable_states'] for c in summary['clusters']}
    shared = {k: v for k, v in qf['q_learning'].items() if k not in ('episodes', 'exploration')}
    plan = {
        'plan': 'v2_3_tuning_plan_v1', 'status': 'locked_before_training',
        'scope': 'offline algorithm study on synthetic ADSynth-derived graphs t1-t6 in the local workspace; no real directory, '
                 'no network, no credential handling',
        'unchanged': ['graph', 'risk', 'reward', 'transition', 'ground truth', 'BFS', 'static Dijkstra', 'replanning Dijkstra',
                      'exact DP', 'choke-point evaluator'],
        'risk_freeze_sha256': freeze_v22.verify_freeze()['freeze_sha256'], 'v2_2_q_freeze_sha256': qf['sha256'],
        'development_clusters': list(reachable), 'exact_reachable_states': reachable,
        'shared_hyperparameters': shared, 'candidates': CANDIDATES,
        'episodes_per_cluster': {name: {c: v23.scaled_episodes(spec['budget'], n) for c, n in reachable.items()}
                                 for name, spec in CANDIDATES.items()},
        'tuning_training_seeds': [41, 42, 43, 44, 45], 'q_table_initialisation': 'empty',
        'training_inputs_forbidden': ['DP actions', 'ground-truth labels'],
        'selection_order': ['maximum of the minimum cluster mean Q/DP',
                            'maximum number of clusters with >= 4/5 seeds at Q/DP >= 0.95',
                            'maximum mean occupancy-weighted switch accuracy', 'minimum mean fallback occupancy',
                            'minimum total training episodes'],
        'selection_forbidden_inputs': ['win counts against BFS', 'win counts against static or replanning Dijkstra'],
        'selection_tolerance': 'none', 'all_candidates_reported': True, 'no_candidate_added_after_results': True,
        'after_tuning': 'stop: no confirmation, no t7-t9, no holdout, no official run',
        'locked_files': {name: {'path': rel, 'sha256': freeze_v22.sha256_file(ROOT / rel)} for name, rel in LOCKED.items()}}
    digest = tu.lock_file(ROOT / 'configs/v2_3_tuning_plan_v1.yaml', plan)
    print(digest)
    print(json.dumps(plan['episodes_per_cluster'], indent=1))


if __name__ == '__main__':
    main()
