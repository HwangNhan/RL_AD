"""Mark the path-discovery-protocol ground-truth artifact as diagnostic (no existing file is changed)."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / 'outputs/choke_point_ground_truth/20261023T163355Z'
V1 = ROOT / 'outputs/adsynth_task_discovery/20261022T110335704132Z_12a47666'
WATCHED = ['configs/evaluation/adsynth_task_protocol.yaml', 'outputs/adsynth_task_discovery/current.json',
           'outputs/adsynth_task_discovery/20261022T110335704132Z_12a47666/protocol.json',
           'outputs/adsynth_task_discovery/20261022T110335704132Z_12a47666/discovery_manifest.json',
           'outputs/choke_point_ground_truth/20261023T163355Z/ground_truth.json',
           'outputs/choke_point_ground_truth/20261023T163355Z/manifest.json']


def sha(path):
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def main():
    rows = json.loads((RUN / 'ground_truth.json').read_text(encoding='utf-8'))
    adsynth = [r for r in rows if r['split'] in ('train', 'development')]
    complete = [r for r in adsynth if r['ground_truth_status'] == 'complete']
    single = [r for r in complete if r['successful_path_count'] == 1]
    status = {
        'protocol_role': 'path_discovery_protocol_v1', 'choke_point_benchmark_status': 'diagnostic_degenerate',
        'official_choke_point_evidence': False,
        'reason': f'{len(single)}/{len(complete)} complete tasks contain only one successful '
                  'subsequence-minimal path',
        'requested_tasks': len(adsynth), 'complete': len(complete),
        'inconclusive': len(adsynth) - len(complete),
        'ground_truth_coverage': f'{len(complete)}/{len(adsynth)}',
        'inconclusive_tasks': [{'task_id': r['task_id'], 'status': r['search_status'],
                                'state_budget': r['limits']['max_states']}
                               for r in adsynth if r['ground_truth_status'] != 'complete'],
        'frozen_hashes': {p: sha(p) for p in WATCHED},
        'note': 'Do not publish Precision@K, Recall@K or Hit@K from this artifact.'}
    target = RUN / 'DIAGNOSTIC_STATUS.json'
    if target.exists():
        previous = json.loads(target.read_text(encoding='utf-8'))
        assert previous['frozen_hashes'] == status['frozen_hashes'], 'frozen artifact changed'
        return previous
    target.write_text(json.dumps(status, indent=2, sort_keys=True), encoding='utf-8')
    return status


if __name__ == '__main__':
    print(json.dumps(main(), indent=2))
