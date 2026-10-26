"""Record the verdict of the first V2.2 pilot without touching its artifacts."""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / 'outputs/v2_2/pilot'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    runs = sorted(PILOT.glob('*/pilot_result.json'))
    comparisons = {'q_beats_bfs': 0, 'q_beats_static_dijkstra': 0, 'q_beats_replanning_dijkstra': 0, 'total': 0}
    q_over_dp, invalid, replay = [], 0, True
    result = json.loads(runs[-1].read_text(encoding='utf-8'))
    for cluster in result['clusters']:
        values = cluster['exact_values']
        for seed in cluster['seeds']:
            comparisons['total'] += 1
            comparisons['q_beats_bfs'] += seed['exact_q_value'] > values['bfs']
            comparisons['q_beats_static_dijkstra'] += seed['exact_q_value'] > values['static_dijkstra']
            comparisons['q_beats_replanning_dijkstra'] += seed['exact_q_value'] > values['replanning_dijkstra']
            q_over_dp.append(seed['q_over_dp'])
            invalid += seed['invalid_actions']
            replay &= seed['nominal_replay']['valid']
    verdict = {'verdict': 'failed_under_original_gate', 'pilot_runs': {str(r.relative_to(ROOT).as_posix()): sha(r) for r in runs},
               'original_gate_unchanged': True, 'pass_flag_in_artifact': result['pass'],
               'comparisons_seed_cluster': comparisons, 'q_over_dp_range': [min(q_over_dp), max(q_over_dp)],
               'invalid_actions': invalid, 'replay_valid_all': replay,
               'failed_conditions': sorted({k for c in result['clusters'] for k, v in c['checks'].items()
                                            if isinstance(v, bool) and not v}),
               'note': 'Q-learning beat every baseline in all seed-cluster comparisons, but the pilot still failed the original '
                       'diagnostic gate. Later amendments apply only to later runs and never change this verdict.'}
    out = PILOT / 'PILOT_VERDICT.json'
    if out.exists():
        raise SystemExit('verdict already recorded')
    out.write_text(json.dumps(verdict, indent=1), encoding='utf-8')
    print(json.dumps(verdict, indent=1))


if __name__ == '__main__':
    sys.exit(main())
