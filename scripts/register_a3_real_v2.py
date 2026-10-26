"""Import the six A3 Real V2 SharpHound snapshots through the production importer.

The incoming bundle is read-only. Each snapshot becomes its own A3 dataset (no merging)
with a dataset config under configs/datasets/. Collection metadata comes from the
collector's own snapshot-manifest.json; completeness and ground-truth review stay pending.
"""
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts'))

from rladpath.data.snapshot_importer import import_snapshot, ImportLimits, verify_snapshot  # noqa: E402
from verify_a3_v2_bundle import verify, BUNDLE  # noqa: E402

SCENARIOS = BUNDLE / 'scenarios'
NORMALIZED = ROOT / 'outputs/a3_real_v2/snapshots'
CONFIGS = ROOT / 'configs/datasets'

# (dataset_id, scenario key, snapshot role, snapshot directory, scenario_id)
SNAPSHOTS = [
    ('A3_REAL_V2_ACL_BASELINE', 'acl', 'baseline', SCENARIOS / 'acl/raw/sharphound/baseline', 'A3_REAL_V2_ACL_REPLICATION'),
    ('A3_REAL_V2_ACL_ABUSE', 'acl', 'acl_abuse', SCENARIOS / 'acl/raw/sharphound/acl_abuse', 'A3_REAL_V2_ACL_REPLICATION'),
    ('A3_REAL_V2_ACL_RESTORED', 'acl', 'restored', SCENARIOS / 'acl/raw/sharphound/restored', 'A3_REAL_V2_ACL_REPLICATION'),
    ('A3_REAL_V2_KERBEROAST_BASELINE', 'kerberoast', 'baseline', SCENARIOS / 'kerberoast/snapshots/baseline', 'A3_REAL_V2_KERBEROAST_TGS'),
    ('A3_REAL_V2_KERBEROAST_ENABLED', 'kerberoast', 'kerberoast', SCENARIOS / 'kerberoast/snapshots/kerberoast', 'A3_REAL_V2_KERBEROAST_TGS'),
    ('A3_REAL_V2_KERBEROAST_RESTORED', 'kerberoast', 'restored', SCENARIOS / 'kerberoast/snapshots/restored', 'A3_REAL_V2_KERBEROAST_TGS'),
]
COLLECTION_FIELDS = ('collector_host', 'collector_account', 'collection_methods', 'utc_started', 'utc_completed')


def collection_metadata(collector_manifest):
    raw = collector_manifest['collection']
    collection = {field: raw[field] for field in COLLECTION_FIELDS if raw.get(field) is not None}
    if raw.get('sharphound_file_version'):
        collection['sharphound_version'] = 'v' + raw['sharphound_file_version']
    return collection


def register():
    report = verify()
    if not report['pass']:
        raise SystemExit('A3 Real V2 bundle failed integrity verification; nothing imported')
    NORMALIZED.mkdir(parents=True, exist_ok=True)
    rows = []
    for dataset_id, scenario, role, directory, scenario_id in SNAPSHOTS:
        collector_manifest = json.loads((directory / 'snapshot-manifest.json').read_text(encoding='utf-8-sig'))
        (entry,) = collector_manifest['zip_files']
        source = directory / entry['file_name']
        output = NORMALIZED / dataset_id
        if output.exists():
            manifest = verify_snapshot(output)
        else:
            manifest = import_snapshot(
                source, output, stage='A3', snapshot_role=role, dataset_id=dataset_id,
                metadata={'scenario_id': scenario_id, 'collection': collection_metadata(collector_manifest)},
                limits=ImportLimits())
        if manifest['integrity']['source_zip_sha256'].lower() != entry['sha256'].lower():
            raise SystemExit(f'{dataset_id}: imported ZIP hash differs from the collector manifest')
        config = {
            'dataset_id': dataset_id, 'stage': 'A3', 'snapshot_role': role,
            'dataset_dir': (output / 'json').relative_to(ROOT).as_posix(),
            'manifest': (output / 'manifest.yaml').relative_to(ROOT).as_posix(),
            'output_dir': f'outputs/a3_real_v2/{dataset_id}',
            'action_model_version': 'a3-capabilities-v2',
            'visibility': 'private', 'role': 'experiment', 'collection_status': 'pending_review', 'training_role': 'empirical_validation',
            'ground_truth_review': 'pending_review',
            'source_type': 'sharphound_zip', 'evidence_class': 'real_lab', 'empirical': True,
            'scenario_id': scenario_id, 'scenario_key': scenario,
            'evidence_bundle': BUNDLE.relative_to(ROOT).as_posix(),
            'ui_seed': 42, 'ui_episodes': 30, 'ui_max_steps': 10,
        }
        (CONFIGS / f'{dataset_id}.yaml').write_text(yaml.safe_dump(config, sort_keys=True), encoding='utf-8')
        rows.append({'dataset_id': dataset_id, 'role': role, 'scenario_id': scenario_id,
                     'source_zip_sha256': manifest['integrity']['source_zip_sha256']})
    return rows


if __name__ == '__main__':
    print(json.dumps(register(), indent=2))
