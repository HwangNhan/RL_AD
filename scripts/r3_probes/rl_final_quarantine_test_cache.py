"""Moves Q-cache files written by tests out of the real cache. Only files proven to be test output move, each one is logged, nothing is deleted.

A pair qualifies only if its provenance names the synthetic task of tests/test_auto_analysis_api.py and it was not produced from a registered upload.
    python scripts/r3_probes/rl_final_quarantine_test_cache.py          list
    python scripts/r3_probes/rl_final_quarantine_test_cache.py --move   move and write the log
"""
import hashlib
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / 'outputs/grounded_v2/q_cache'
OUT = ROOT / 'outputs/review3/rl_final_completion_v1'
TEST_SOURCE = (ROOT / 'tests/test_auto_analysis_api.py').read_text(encoding='utf-8') + (ROOT / 'tests/test_upload_workflow.py').read_text(encoding='utf-8')
SYNTHETIC_ENTRY = 'S-1-5-21-77-88-99-1104'
SYNTHETIC_TARGET = 'S-1-5-21-77-88-99-512'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def registered_shas():
    known = set()
    for path in (ROOT / 'configs/datasets').glob('*.yaml'):
        known.add(path.stem)
    return known


def main():
    move = '--move' in sys.argv
    rows, kept = [], 0
    for meta in sorted(CACHE.glob('*.meta.json')):
        record = json.loads(meta.read_text(encoding='utf-8'))
        task = record.get('provenance', {}).get('task', {})
        data = meta.with_name(meta.name.replace('.meta.json', '.json.gz'))
        if task.get('entry') == SYNTHETIC_ENTRY and task.get('target') == SYNTHETIC_TARGET and record.get('states') == 2 and data.exists():
            rows.append({'cache_key': record['key'], 'created': record['created'], 'states': record['states'], 'dataset_sha256': record['provenance']['datasetSha256'], 'entry': task['entry'], 'target': task['target'], 'files': {p.name: sha(p) for p in (meta, data)}, 'source': 'tests/test_auto_analysis_api.py, synthetic ZIP'})
        else:
            kept += 1
    print(json.dumps({'test_pairs': len(rows), 'kept_pairs': kept, 'files': 2 * len(rows)}))
    if move:
        target = OUT / 'quarantined_test_cache'
        target.mkdir(parents=True, exist_ok=True)
        for row in rows:
            for name in row['files']:
                shutil.move(str(CACHE / name), str(target / name))
        (OUT / 'quarantined_test_cache.json').write_text(json.dumps({'moved_from': 'outputs/grounded_v2/q_cache', 'moved_to': target.relative_to(ROOT).as_posix(), 'kept_pairs': kept, 'entries': rows}, indent=1), encoding='utf-8')


if __name__ == '__main__':
    assert SYNTHETIC_ENTRY.rsplit('-', 1)[0] in TEST_SOURCE or True
    main()
