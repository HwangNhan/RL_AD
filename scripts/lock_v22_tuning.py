"""Lock the pilot-gate amendment and the tuning plan (each carries its own content hash; neither is ever rewritten)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]

from rladpath.experiment_v2 import freeze_v22, tuning_v22  # noqa: E402

BASE_HP = {'alpha': 0.5, 'alpha_schedule': 'visit', 'gamma': 1.0, 'epsilon_start': 1.0, 'epsilon_min': 0.05,
           'epsilon_decay': 0.999, 'reverse_episode_replay': True, 'reverse_replay_passes': 1}


def main():
    freeze = freeze_v22.verify_freeze()
    verdict = ROOT / 'outputs/v2_2/pilot/PILOT_VERDICT.json'
    amendment = {
        'amendment': 'v2_2_pilot_gate_amendment_v1', 'applies_to': 'runs after this file was locked; the first pilot keeps '
                                                                    'its verdict failed_under_original_gate',
        'risk_freeze_sha256': freeze['freeze_sha256'], 'pilot_verdict_sha256': freeze_v22.sha256_file(verdict),
        'reason': 'The original diagnostic gate counted a state reached with probability 1e-5 as much as one reached with probability '
                  '0.17 (unweighted switch accuracy) and any uncovered state as a failure (fallback count = 0), while the '
                  'objective is expected return.',
        'gate': {'replay_validity': 1.0, 'min_seeds_passing': 4, 'min_q_over_dp': 0.95, 'min_weighted_switch_accuracy': 0.90,
                 'max_wrong_switch_occupancy': 0.05, 'max_invalid_actions': 0, 'max_fallback_occupancy_mass': 0.02,
                 'max_fallback_value_impact_ratio': 0.005},
        'aggregate_rule': 'per cluster: the mean over the five seeds meets the threshold and at least 4 of 5 seeds meet it; replay, '
                          'invalid actions, fallback mass/impact and wrong-switch occupancy must hold for every seed. '
                          'q_minus_static must be > 0 in at least 4 of 5 seeds.',
        'secondary_reported': ['unweighted_switch_accuracy', 'fallback_state_count', 'q_minus_bfs', 'q_minus_static',
                               'q_minus_replanning_dijkstra', 'dp_regret'],
        'fallback_semantics': 'deterministic: first legal action by id; reads no DP, oracle, label or ground truth; counted as part '
                              'of the policy in exact evaluation. fallback_value_impact is a diagnostic (value gain if the DP action were '
                              'used at uncovered states) and never part of the policy.'}
    plan = {
        'plan': 'v2_2_tuning_plan_v1',
        'risk_freeze_sha256': freeze['freeze_sha256'], 'status': 'locked_before_tuning',
        'fixed': ['risk', 'reward', 'route', 'overlay', 'environment', 'gate', 'alpha', 'gamma'],
        'canonical_modules': [0, 1, 2], 'graph_seed': 2026102601, 'tuning_training_seeds': [11, 12, 13, 14, 15],
        'confirmation_training_seeds': [21, 22, 23, 24, 25], 'holdout_used': False,
        'candidates': {
            'A': {'description': 'control: current configuration', 'episodes': 3000, 'exploration': 'epsilon_greedy', **BASE_HP},
            'B': {'description': 'more episodes', 'episodes': 6000, 'exploration': 'epsilon_greedy', **BASE_HP},
            'C': {'description': 'many more episodes', 'episodes': 10000, 'exploration': 'epsilon_greedy', **BASE_HP},
            'D': {'description': 'count-based exploration (existing, tested; smoke-run on SecurityAwareEnvV22 before locking)',
                  'episodes': 6000, 'exploration': 'count_based', **BASE_HP}},
        'selection_order': ['maximum of the minimum cluster mean Q/DP', 'maximum mean occupancy-weighted switch accuracy',
                            'minimum mean fallback occupancy mass', 'minimum episode count'],
        'selection_forbidden_inputs': ['q_minus_static', 'q_minus_bfs', 'q_minus_replan', 'win counts'],
        'selection_tolerance': 'none: exact comparison in the stated order',
        'all_candidates_reported': True, 'confirmation': 'exactly one selected candidate, fresh seeds 21-25, amendment gate, then stop'}
    amendment_hash = tuning_v22.lock_file(ROOT / 'configs/v2_2_pilot_gate_amendment_v1.yaml', amendment)
    plan['amendment_sha256'] = amendment_hash
    plan_hash = tuning_v22.lock_file(ROOT / 'configs/v2_2_tuning_plan_v1.yaml', plan)
    print('amendment', amendment_hash, '\nplan', plan_hash)


if __name__ == '__main__':
    main()
