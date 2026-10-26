"""Audit and rebuild the active dataset registry after backing artifacts were reset.

Only configs whose backing paths are missing are moved (byte-identical) out of active discovery into
configs/archive/<label>/, with a mapping to their replacement. Raw data is never touched here.
"""
import hashlib
import json
import shutil
from pathlib import Path

import yaml

PATH_KEYS = ('dataset_dir', 'manifest', 'upload_record')


def _registry(root):
    return Path(root) / 'configs/datasets'


def audit_registry(root):
    rows = []
    for path in sorted(_registry(root).glob('*.yaml')):
        config = yaml.safe_load(path.read_text(encoding='utf-8-sig')) or {}
        missing = [key for key in PATH_KEYS if config.get(key) and not (Path(root) / config[key]).exists()]
        rows.append({'dataset_id': config.get('dataset_id', path.stem), 'file': path.name,
                     'status': 'dangling' if missing else 'ok', 'missing': missing})
    return rows


def archive_dangling(root, label, mapping=None):
    mapping = mapping or {}
    target = Path(root) / 'configs/archive' / label
    dangling = [r for r in audit_registry(root) if r['status'] == 'dangling']
    for row in dangling:
        if (target / row['file']).exists():
            raise FileExistsError(f'{target / row["file"]} already archived')
    target.mkdir(parents=True, exist_ok=True)
    record_path = target / 'mapping.json'
    record = json.loads(record_path.read_text(encoding='utf-8')) if record_path.exists() else {}
    for row in dangling:
        source = _registry(root) / row['file']
        data = source.read_bytes()
        record[row['dataset_id']] = {'file': row['file'], 'sha256': hashlib.sha256(data).hexdigest(),
                                     'missing': row['missing'], 'replaced_by': mapping.get(row['dataset_id'])}
        shutil.move(str(source), str(target / row['file']))
    record_path.write_text(json.dumps(record, indent=2, sort_keys=True), encoding='utf-8')
    return {'archive': str(target), 'archived': [r['dataset_id'] for r in dangling]}


def assert_registry_valid(root):
    rows = audit_registry(root)
    bad = [r['dataset_id'] for r in rows if r['status'] != 'ok']
    if bad:
        raise ValueError('Dangling dataset configs: ' + ', '.join(bad))
    return [r['dataset_id'] for r in rows]
