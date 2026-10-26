"""Foundation rebuild: archive dangling dataset configs and re-register data through the production importers.

Order: hash raw ADSynth -> audit -> archive dangling -> register six A3 snapshots (register_a3_real_v2)
-> admit the two ADSynth SharpHound conversions (rladpath.api.intake.admit) -> validate -> re-hash raw.
Raw files under datasets/ and the A3 bundle are only read.
"""
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts'))

from rladpath.data import registry_rebuild as rr  # noqa: E402

LABEL = 'reset_20261024'
RAW = [ROOT / 'datasets/2026-10-23_14-13-33-683.json', ROOT / 'datasets/2026-10-23_14-14-25-886.json']
CONVERTED = {'dev_1413': ROOT / 'outputs/v2/dev_1413/converted/dev_1413.zip',
             'report_1414': ROOT / 'outputs/v2/report_1414/converted/report_1414.zip'}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    receipt = {'at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'raw_before': {p.name: sha(p) for p in RAW}}
    receipt['audit_before'] = rr.audit_registry(ROOT)
    receipt['archive'] = rr.archive_dangling(ROOT, LABEL)

    import register_a3_real_v2
    receipt['a3'] = register_a3_real_v2.register()

    from rladpath.api.intake import admit, DuplicateUpload
    admitted = {}
    for name, zip_path in CONVERTED.items():
        try:
            admitted[name] = {'dataset_id': admit(zip_path, root=ROOT, uploads=ROOT / 'outputs/uploads',
                                                   registry=ROOT / 'configs/datasets', started=perf_counter()),
                              'source_zip_sha256': sha(zip_path), 'derived_from_raw': name}
        except DuplicateUpload as duplicate:
            admitted[name] = {'dataset_id': duplicate.dataset_id, 'source_zip_sha256': sha(zip_path), 'already_registered': True}
    receipt['adsynth'] = admitted
    receipt['active_datasets'] = rr.assert_registry_valid(ROOT)
    receipt['raw_after'] = {p.name: sha(p) for p in RAW}
    receipt['raw_unchanged'] = receipt['raw_before'] == receipt['raw_after']

    # Replacement mapping for archived configs: A3 ids are re-registered under the same id; old uploads have no replacement.
    mapping_path = ROOT / 'configs/archive' / LABEL / 'mapping.json'
    mapping = json.loads(mapping_path.read_text(encoding='utf-8'))
    for dataset_id, row in mapping.items():
        row['replaced_by'] = dataset_id if dataset_id.startswith('A3_REAL_V2_') else None
        if row['replaced_by'] is None:
            row['note'] = 'Upload backing files were removed by the 2026-10 reset; no byte-identical source remains.'
    mapping_path.write_text(json.dumps(mapping, indent=2, sort_keys=True), encoding='utf-8')

    out = ROOT / 'outputs/v2/foundation'
    out.mkdir(parents=True, exist_ok=True)
    (out / 'registry_rebuild_receipt.json').write_text(json.dumps(receipt, indent=2, default=str), encoding='utf-8')
    print(json.dumps({k: receipt[k] for k in ('archive', 'adsynth', 'active_datasets', 'raw_unchanged')}, indent=2, default=str))
    return 0 if receipt['raw_unchanged'] else 1


if __name__ == '__main__':
    sys.exit(main())
