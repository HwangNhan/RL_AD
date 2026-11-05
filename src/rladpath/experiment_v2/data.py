"""Raw ADSynth JSON -> SharpHound-like ZIP -> imported snapshot -> NetworkX graph + action catalog.

The raw file is only read. Outputs go to the given run directory (outputs/v2/...).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from rladpath.actions.action_model import build_action_candidates
from rladpath.data.loader import load_dataset
from rladpath.data.source_booleans import read_source_boolean
from rladpath.data.snapshot_importer import ImportLimits, import_snapshot
from rladpath.graph.capability_graph import build_multigraph

ACTION_MODEL = 'a3-capabilities-v2'


def sha256_file(path) -> str:
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def prepare_snapshot(raw_json, name, out_root) -> dict:
    """Convert and import one raw ADSynth file; returns paths and hashes. Idempotent for an existing snapshot."""
    from scripts.convert_adsynth_to_sharphound import convert_adsynth_to_sharphound
    raw = Path(raw_json)
    out = Path(out_root) / name
    snapshot = out / 'snapshot'
    archive = out / 'converted' / f'{name}.zip'
    report = out / 'converted' / 'conversion_report.json'
    raw_hash = sha256_file(raw)
    if not (snapshot / 'manifest.yaml').is_file():
        archive.parent.mkdir(parents=True, exist_ok=True)
        convert_adsynth_to_sharphound(raw, archive, report_path=report)
        import_snapshot(archive, snapshot, stage='AD_SNAPSHOT', snapshot_role='standalone', dataset_id=name,
                        limits=ImportLimits())
    return {'name': name, 'raw_path': str(raw), 'raw_sha256': raw_hash, 'zip_path': str(archive),
            'zip_sha256': sha256_file(archive) if archive.is_file() else None,
            'dataset_dir': str(snapshot / 'json'), 'manifest': str(snapshot / 'manifest.yaml')}


def load_model(info: dict):
    """(graph, actions, highvalue) for a prepared snapshot."""
    data = load_dataset(info['dataset_dir'], info['manifest'])
    graph = build_multigraph(data, action_model_version=ACTION_MODEL)
    highvalue = {obj['ObjectIdentifier']: read_source_boolean(obj['Properties'], 'highvalue')['value'] is True
                 for objects in data.values() for obj in objects}
    return graph, build_action_candidates(graph), highvalue


def config_hash(config: dict) -> str:
    return hashlib.sha256(json.dumps(config, sort_keys=True, default=str).encode('utf-8')).hexdigest()
