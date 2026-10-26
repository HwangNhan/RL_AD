"""Explicit manifest creation and read-only integrity verification."""
import json
from pathlib import Path
import yaml


from rladpath.data.integrity import compute_sha256


def generate_manifest(dataset_dir):
    """Explicit organizer operation; never called by the loader."""
    manifest = {p.name: compute_sha256(p) for p in sorted(Path(dataset_dir).glob('*.json'))
                if p.name != 'manifest.json'}
    path = Path(dataset_dir) / 'manifest.json'
    # Avoid overwriting an existing integrity record.
    with path.open('x', encoding='utf-8') as f:
        json.dump(manifest, f, indent=2)
    return manifest


def resolve_manifest(dataset_dir, manifest_path=None):
    if manifest_path is not None:
        return Path(manifest_path)
    dataset_dir = Path(dataset_dir)
    parent_manifest = dataset_dir.parent / 'manifest.yaml'
    return parent_manifest if parent_manifest.is_file() else dataset_dir / 'manifest.json'


def read_manifest(manifest_path):
    with open(manifest_path, encoding='utf-8-sig') as f:
        data = yaml.safe_load(f) if Path(manifest_path).suffix in ('.yaml', '.yml') else json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f'{manifest_path}: manifest must be a mapping')
    return data


def verify_manifest(dataset_dir, manifest_path=None):
    path = resolve_manifest(dataset_dir, manifest_path)
    if not path.is_file():
        return False, f'Manifest file not found: {path}'
    try:
        manifest = read_manifest(path)
    except (ValueError, yaml.YAMLError, OSError) as exc:
        return False, f'Invalid manifest {path}: {exc}'
    if not isinstance(manifest, dict):
        return False, f'Invalid manifest mapping: {path}'
    if path.suffix in ('.yaml', '.yml'):
        integrity = manifest.get('integrity')
        manifest = integrity.get('json_sha256') if isinstance(integrity, dict) else None
    if not isinstance(manifest, dict) or not manifest:
        return False, f'Empty or invalid checksum inventory: {path}'
    actual = {p.name for p in Path(dataset_dir).glob('*.json') if p.name != 'manifest.json'}
    declared = set(manifest) - {'manifest.json'}
    for filename in declared:
        if not isinstance(filename, str) or Path(filename).name != filename or not filename.endswith('.json'):
            return False, f'Invalid manifest filename: {filename}'
    if declared - actual:
        return False, f'Missing files in {dataset_dir}: {sorted(declared - actual)}'
    if actual - declared:
        return False, f'Unlisted JSON files in {dataset_dir}: {sorted(actual - declared)}'
    for filename in sorted(declared):
        filepath = Path(dataset_dir) / filename
        if compute_sha256(filepath) != manifest[filename]:
            return False, f'Hash mismatch for: {filepath}'
    return True, 'Manifest verified successfully.'
