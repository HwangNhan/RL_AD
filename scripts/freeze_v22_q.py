"""Freeze Candidate C (written once) and record what the confirmation does and does not allow us to claim."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]

from rladpath.experiment_v2 import freeze_v22, qfreeze_v22 as qf, tuning_v22  # noqa: E402

TUNING_DIR = ROOT / 'outputs/v2_2/tuning/20261024T092558Z'


def ref(rel):
    return {'path': rel, 'sha256': freeze_v22.sha256_file(ROOT / rel)}


def main():
    tuning = json.loads((TUNING_DIR / 'tuning_result.json').read_text(encoding='utf-8'))
    confirmation = json.loads((TUNING_DIR / 'confirmation_result.json').read_text(encoding='utf-8'))
    if tuning['selected'] != 'C':
        raise SystemExit('the pre-committed selection rule did not select C')
    plan = tuning_v22.load_locked(ROOT / 'configs/v2_2_tuning_plan_v1.yaml')
    hp = plan['candidates']['C']
    seeds = [s for c in confirmation['clusters'] for s in c['seeds']]
    statement = {
        'independent_units': 'structural clusters, n = 3 (t1, t2, t3); the 15 seed-runs are repetitions, not 15 tasks',
        'q_over_dp_range': [min(s['q_over_dp'] for s in seeds), max(s['q_over_dp'] for s in seeds)],
        'beats_bfs': f"{sum(s['q_minus_bfs'] > 0 for s in seeds)}/{len(seeds)}",
        'beats_static_dijkstra': f"{sum(s['q_minus_static'] > 0 for s in seeds)}/{len(seeds)}",
        'beats_replanning_dijkstra': f"{sum(s['q_minus_replan'] > 0 for s in seeds)}/{len(seeds)}",
        'max_incorrect_switch_occupancy': max(s['max_wrong_switch_occupancy'] for s in seeds),
        'incorrect_switch_occupancy_threshold': 0.05, 'margin_note': 'passes by 0.0006; the threshold is not changed',
        'allowed': 'On three defined controlled adaptive structures, Q-learning reaches 95.7-99.9% of the exact DP value and beats BFS, '
                   'static Dijkstra and replanning Dijkstra in all 15 independent confirmation runs.',
        'not_allowed': ['wins on 24 independent tasks', 'generalisation to all ADSynth graphs', 'generalisation to unseen topology',
                        'better than exact DP']}
    record = {
        'status': qf.STATUS, 'candidate': 'C', 'q_learning': {k: hp[k] for k in qf.TRAINING_KEYS},
        'selection': {'rule': 'pre-committed order in configs/v2_2_tuning_plan_v1.yaml', 'selected': 'C',
                      'scores': tuning['selection_scores'],
                      'candidate_D': 'ablation_not_selected_by_precommitted_rule: D passed the amended gate in tuning but C had the '
                                     'higher minimum cluster mean Q/DP (0.98269 vs 0.98132, a difference of 0.0014)'},
        'references': {
            'risk_freeze_sha256': freeze_v22.verify_freeze()['freeze_sha256'],
            'files': {'amendment': ref('configs/v2_2_pilot_gate_amendment_v1.yaml'), 'tuning_plan': ref('configs/v2_2_tuning_plan_v1.yaml'),
                      'tuning_artifact': ref('outputs/v2_2/tuning/20261024T092558Z/tuning_result.json'),
                      'confirmation_artifact': ref('outputs/v2_2/tuning/20261024T092558Z/confirmation_result.json'),
                      'pilot_verdict': ref('outputs/v2_2/pilot/PILOT_VERDICT.json'),
                      **{name: ref(rel) for name, rel in qf.SOURCES.items()}}},
        'confirmation_statement': statement,
        'rules': ['no retuning, no re-selection, no re-running the confirmation',
                  'a later failure of this configuration is reported, not tuned away']}
    digest = tuning_v22.lock_file(qf.Q_FREEZE, record)
    qf.verify_q_freeze()
    print(digest)


if __name__ == '__main__':
    main()
