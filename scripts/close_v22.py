"""Close V2.2 with its verdict (written once). Nothing is re-run; all numbers are read from the locked artifacts."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]

from rladpath.experiment_v2 import freeze_v22, qfreeze_v22  # noqa: E402

EXTENSION = ROOT / 'outputs/v2_2/extension/20261024T100057Z/extension_result.json'
CONFIRMATION = ROOT / 'outputs/v2_2/tuning/20261024T092558Z/confirmation_result.json'


def main():
    out = ROOT / 'outputs/v2_2/V2_2_VERDICT.json'
    if out.exists():
        raise SystemExit('V2.2 verdict already recorded')
    qf = qfreeze_v22.verify_q_freeze()
    ext = json.loads(EXTENSION.read_text(encoding='utf-8'))
    conf = json.loads(CONFIRMATION.read_text(encoding='utf-8'))
    policy = {}
    for c in conf['clusters']:
        policy[c['cluster']] = {'source': 'confirmation seeds 21-25', 'gate_pass': c['gate']['pass'],
                                'mean_q_over_dp': c['gate']['means']['q_over_dp']}
    for c in ext['q_validation']:
        policy[c['cluster']] = {'source': 'structural validation seeds 31-35', 'gate_pass': c['gate']['pass'],
                                'mean_q_over_dp': c['gate']['means']['q_over_dp'],
                                'beats_replanning_dijkstra_seeds': sum(s['q_minus_replan'] > 0 for s in c['seeds'])}
    choke = {c['task_id']: {k: c['metrics']['q_learning'][k] for k in ('hit_at_1', 'hit_at_3', 'recall_at_3', 'first_positive_rank')}
             for c in ext['choke_validation']}
    verdict = {
        'experiment': 'v2_2', 'closed': True,
        'verdicts': ['choke_point_ranking_advantage', 'partial_policy_value_generalization', 't4_t6_capacity_limitation'],
        'q_configuration': {'file': 'configs/v2_2_q_config_frozen_v1.yaml', 'sha256': qf['sha256'], 'candidate': 'C'},
        'risk_freeze_sha256': freeze_v22.verify_freeze()['freeze_sha256'],
        'policy_value': policy, 'choke_ranking_t4_t6': choke,
        'artifacts': {p.relative_to(ROOT).as_posix(): freeze_v22.sha256_file(p) for p in (EXTENSION, CONFIRMATION)},
        'next': 't1-t6 become development clusters of V2.3; t4-t6 are no longer called unseen',
        'not_rerun': 'no V2.2 seed is run again'}
    out.write_text(json.dumps(verdict, indent=1), encoding='utf-8')
    print(json.dumps({k: verdict[k] for k in ('verdicts', 'policy_value', 'choke_ranking_t4_t6')}, indent=1))


if __name__ == '__main__':
    main()
