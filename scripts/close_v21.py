"""Close V2.1 as a negative control: re-verify the raw JSON / ZIP hashes of the four development graphs and write the status."""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / 'outputs/v2_1/dev/20261024T080733Z'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    audit = json.loads((AUDIT / 'adaptive_gate_audit.json').read_text(encoding='utf-8'))
    conclusion = json.loads((AUDIT / 'conclusion.json').read_text(encoding='utf-8'))
    rows, ok = [], True
    for graph in audit['graphs']:
        seed = graph['seed']
        base = ROOT / 'outputs/v2_1/graphs' / f'seed{seed}'
        receipt = json.loads((base / f'generation_receipt_seed{seed}.json').read_text(encoding='utf-8'))
        raw_now = sha(base / 'source' / receipt['raw_json'])
        zip_now = sha(base / f'v21_dev_{seed}/converted/v21_dev_{seed}.zip')
        match = raw_now == graph['raw_json_sha256'] == receipt['raw_json_sha256'] and zip_now == graph['zip_sha256']
        ok &= match
        rows.append({'seed': seed, 'raw_json_sha256': raw_now, 'zip_sha256': zip_now, 'match_audit_and_receipt': match})
    inconclusive = {}
    for row in audit['rows']:
        if str(row['decision']).startswith('rejected_inconclusive'):
            inconclusive[row['decision']] = inconclusive.get(row['decision'], 0) + 1
    status = {
        'experiment': 'v2_1', 'role': 'negative_control', 'conclusion': conclusion['status'],
        'statement': 'The four stock ADSynth vul_1k development graphs do not provide adaptive opportunity inside the locked '
                     'screening budget (5 s / 30,000 states per pair).',
        'not_claimed': 'The inconclusive pairs are not unreachable and not proven to lack adaptive value.',
        'inconclusive_pairs': inconclusive, 'totals': conclusion['totals'], 'hash_recheck': rows, 'hashes_ok': ok,
        'holdout_generated': False, 'q_learning_trained': False}
    (ROOT / 'outputs/v2_1/V2_1_STATUS.json').write_text(json.dumps(status, indent=2), encoding='utf-8')
    print(json.dumps({'hashes_ok': ok, 'inconclusive': inconclusive}, indent=1))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
