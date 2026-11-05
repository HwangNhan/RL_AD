"""Transactional admission using the production importer and CLI graph builder."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import uuid
from time import perf_counter
from datetime import datetime, timezone
import yaml

from rladpath.data.snapshot_importer import import_snapshot, ImportLimits, _no_links, commit_rename, remove_owned
from rladpath.data.integrity import compute_sha256
from rladpath.paths import CODE_ROOT, stored_path, resolve_path, data_root
from rladpath.data.collector_metadata import collector_metadata
from rladpath.graph_cache import PARSER_VERSION


class DuplicateUpload(ValueError):
    def __init__(self, dataset_id): self.dataset_id = dataset_id


def admit(source, *, root, uploads, registry, started):
    digest = compute_sha256(source)
    # Registry is the commit point, including registered inputs predating uploads.
    for path in registry.glob('*.yaml'):
        config = yaml.safe_load(path.read_text(encoding='utf-8-sig'))
        manifest_path = root / config['manifest']
        if manifest_path.suffix in ('.yaml', '.yml') and manifest_path.is_file():
            manifest = yaml.safe_load(manifest_path.read_text(encoding='utf-8-sig'))
            if manifest.get('integrity', {}).get('source_zip_sha256') == digest:
                raise DuplicateUpload(config['dataset_id'])
    identity = 'UP_' + uuid.uuid4().hex[:16]
    _no_links(uploads); _no_links(registry)
    uploads.mkdir(parents=True, exist_ok=True); registry.mkdir(parents=True, exist_ok=True)
    staging = uploads / ('.staging-' + identity)
    final = uploads / identity
    staging.mkdir()
    committed = False
    temporary_config = registry / (identity + '.tmp')
    try:
        manifest = import_snapshot(source, staging/'snapshot', stage='AD_SNAPSHOT',
                                   snapshot_role='standalone', dataset_id=identity, limits=ImportLimits())
        config = {'dataset_id': identity, 'stage': 'AD_SNAPSHOT', 'snapshot_role': 'standalone',
                  'action_model_version': 'a3-capabilities-v2', 'visibility': 'private',
                  'collection_status': 'pending_review', 'role': 'standalone',
                  'dataset_dir': str(staging/'snapshot/json'), 'manifest': str(staging/'snapshot/manifest.yaml'),
                  'output_dir': str(staging/'build'), 'upload_record': str(final/'upload.json')}
        build_config = staging/'build.yaml'
        build_config.write_text(yaml.safe_dump(config), encoding='utf-8')
        command = [sys.executable, str(CODE_ROOT/'run_pipeline.py'), 'build',
                   '--dataset-config', str(build_config), '--exact-output-dir']
        build = subprocess.run(command, cwd=root, capture_output=True, text=True, encoding='utf-8',
                               errors='replace', timeout=90, env={**os.environ,'RLADPATH_DATA_ROOT':str(root)})
        (staging/'build.log').write_text(build.stdout+'\n'+build.stderr, encoding='utf-8')
        if build.returncode: raise ValueError('Graph build failed: '+build.stderr[-2000:])
        artifacts = list((staging/'build').rglob('run_metadata.json'))
        if len(artifacts) != 1: raise ValueError('Graph build did not return exactly one run')
        artifact_dir = artifacts[0].parent.relative_to(staging).as_posix()
        versions = {}
        for path in (staging/'snapshot/json').glob('*.json'):
            document = json.loads(path.read_text(encoding='utf-8-sig'))
            versions[path.name] = document.get('meta', {}).get('version')
        receipt=json.loads((staging/'snapshot/metadata/import_report.json').read_text(encoding='utf-8'))
        collector=receipt['collector_metadata']
        record = {'id': identity, 'sourceZipName': source.name, 'displayName': source.name,
                  'originalFilename': source.name, 'sha256': digest, 'fileSize': source.stat().st_size,
                  'importTimestamp': datetime.now(timezone.utc).isoformat(), 'datasetType': 'sharphound_zip',
                  'parserVersion': PARSER_VERSION, 'graphSchemaVersion': 'capability-multidigraph-v1',
                  'schemaVersions': versions, 'collectorVersion': collector['version'], 'collectorMetadata':collector,
                  'validationStatus': 'validated_pending_review', 'importSeconds': perf_counter()-started,
                  'graphArtifacts': artifact_dir, 'groundTruth': None, 'role': 'standalone',
                  'duplicatePolicy': 'reject_with_existing_dataset_id_no_overwrite',
                  'collection': manifest['collection'],
                  'sourceProvenance': manifest.get('provenance'),
                  'storageReference': 'server_managed_upload'}
        (staging/'upload.json').write_text(json.dumps(record, indent=2), encoding='utf-8')
        config.update(dataset_dir=str(final/'snapshot/json'), manifest=str(final/'snapshot/manifest.yaml'),
                      output_dir=str(root/'outputs/upload_analysis'))
        for key in ('dataset_dir','manifest','output_dir','upload_record'):
            config[key]=stored_path(root,config[key])
        # This audit config explains where the graph was built; registry points to final paths.
        commit_rename(staging, final)  # bounded retry on WinError 5/32/33, never onto an existing destination
        temporary_config.write_text(yaml.safe_dump(config), encoding='utf-8')
        temporary_config.replace(registry/(identity+'.yaml'))  # the single publish point
        committed = True
        return identity
    except BaseException as primary:
        # Nothing was published. Remove what this admission owns; a cleanup failure is attached to the primary
        # error (with the path) and never replaces it.
        try:
            if temporary_config.exists(): temporary_config.unlink()
        except OSError as cleanup:
            primary.add_note(f'cleanup failed for {temporary_config}: {type(cleanup).__name__}: {cleanup}')
        for owned in (staging, final):
            if owned.exists() and not committed:
                if owned.name.startswith('.staging-'):
                    remove_owned(owned, uploads, '.staging-', primary)
                else:
                    remove_owned(owned, uploads, 'UP_', primary)
        raise


def upload_record(config, root=None):
    path = config.get('upload_record')
    if not path:
        return None
    target = resolve_path(root or data_root(), path)
    return json.loads(target.read_text(encoding='utf-8')) if target.exists() else None


def graph_artifact(config, name, root=None):
    record = upload_record(config, root=root)
    if record is None:
        return None
    base = resolve_path(root or data_root(), config['upload_record']).parent
    path = base / record['graphArtifacts'] / name
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else None
