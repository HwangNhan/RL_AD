"""Versioned A3 intake contract and explicit, read-only snapshot registry.

Integrity validation is not collection/ground-truth approval. No directory scan
or template automatically registers a dataset with the API or UI.
"""
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import re
import unicodedata
import yaml

from rladpath.domain.identifiers import artifact_id
from rladpath.data.loader import REQUIRED_TYPES, OPTIONAL_TYPES
from rladpath.data.source_provenance import validate_provenance

SNAPSHOT_ROLES = ('baseline', 'acl_abuse', 'kerberoast', 'restored', 'standalone')
COLLECTION_FIELDS = ('collector_host', 'collector_account', 'sharphound_version',
                     'collection_methods', 'utc_started', 'utc_completed', 'completeness')
RESERVED = {'CON', 'PRN', 'AUX', 'NUL', 'CLOCK$', 'CONIN$', 'CONOUT$',
            *(f'{prefix}{n}' for prefix in ('COM', 'LPT') for n in '123456789¹²³')}


def safe_parts(name):
    """Portable ZIP/member name policy, including Windows aliases and ADS."""
    if not isinstance(name, str) or not name or any(ord(c)<32 for c in name):
        raise ValueError('Unsafe empty/control-character path')
    normalized = name.replace('\\', '/')
    if normalized.startswith('/') or any(c in normalized for c in '<>:"|?*'):
        raise ValueError(f'Unsafe absolute/Windows path: {name}')
    parts = normalized.split('/')
    for part in parts:
        if not part or part in ('.', '..') or part.endswith((' ', '.')):
            raise ValueError(f'Unsafe path component: {name}')
        if part.split('.')[0].rstrip(' .').upper() in RESERVED:
            raise ValueError(f'Windows reserved filename: {name}')
    return tuple(parts)


def path_key(name):
    return '/'.join(unicodedata.normalize('NFC', p).casefold() for p in safe_parts(name))


def safe_basename(name):
    if len(safe_parts(name)) != 1:
        raise ValueError(f'Expected basename, got {name}')
    return name


def json_type(name):
    safe_basename(name)
    matches = [kind for kind in REQUIRED_TYPES+OPTIONAL_TYPES if name.endswith('_'+kind+'.json')]
    if len(matches)!=1:
        raise ValueError(f'Unsupported SharpHound JSON filename: {name}')
    return matches[0]


class _UniqueLoader(yaml.SafeLoader):
    pass


def _unique_mapping(loader, node, deep=False):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if not isinstance(key, str) or key in result:
            raise ValueError('Non-string or duplicate YAML key')
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


_UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _unique_mapping)


def read_snapshot_yaml(path):
    try:
        result = yaml.load(Path(path).read_text(encoding='utf-8-sig'), Loader=_UniqueLoader)
    except (yaml.YAMLError, UnicodeError) as exc:
        raise ValueError(f'Invalid snapshot YAML: {path}') from exc
    if not isinstance(result, dict):
        raise ValueError('Snapshot metadata must be a mapping')
    return result


def _text(value, field):
    if value is not None and (not isinstance(value, str) or not value.strip()):
        raise ValueError(f'{field} must be nonempty text or null')


def _digest(value):
    if not isinstance(value, str) or not re.fullmatch('[0-9a-f]{64}', value):
        raise ValueError('Invalid SHA-256 digest')


def validate_snapshot_manifest(value, *, template=False):
    if not isinstance(value, dict):
        raise ValueError('Snapshot manifest must be a mapping')
    required = {'schema_version','dataset_id','stage','snapshot_role','scenario_id','status',
                'source_type','collection','availability','integrity','expected_semantic_changes','ground_truth_review'}
    if set(value)-{'provenance'}!=required:
        raise ValueError(f'Snapshot manifest fields mismatch: {sorted(set(value)^required)}')
    m = deepcopy(value)
    if 'provenance' in m:
        validate_provenance(m['provenance'])
    if type(m['schema_version']) is not int or m['schema_version']!=1 or m['stage'] not in ('A3', 'AD_SNAPSHOT'):
        raise ValueError('Expected snapshot schema_version 1 and stage in (A3, AD_SNAPSHOT)')
    if m['snapshot_role'] not in SNAPSHOT_ROLES:
        raise ValueError('Invalid snapshot_role')
    if template:
        if m['status']!='placeholder_unreviewed' or m['dataset_id'] is not None:
            raise ValueError('Template must have null identity and placeholder_unreviewed status')
    else:
        artifact_id(m['dataset_id']);safe_basename(m['dataset_id'])
        if m['status'] not in ('pending_review','reviewed_complete'):
            raise ValueError('Not a collected snapshot status')
    if m['source_type']!='sharphound_zip':
        raise ValueError('Expected sharphound_zip source_type')
    _text(m['scenario_id'], 'scenario_id')
    if m['scenario_id'] is not None:artifact_id(m['scenario_id'])
    collection=m['collection']
    if not isinstance(collection,dict) or set(collection)!=set(COLLECTION_FIELDS):
        raise ValueError('Invalid collection fields')
    for field in COLLECTION_FIELDS:
        if field not in ('collection_methods','completeness'):_text(collection[field],field)
    methods=collection['collection_methods']
    if methods is not None and (not isinstance(methods,list) or not methods or
                               any(not isinstance(v,str) or not v.strip() for v in methods)):
        raise ValueError('collection_methods must be a nonempty list of names or null')
    if collection['completeness'] not in ('pending_review','reviewed_complete','incomplete','unknown'):
        raise ValueError('Invalid collection completeness')
    times=[]
    for field in ('utc_started','utc_completed'):
        raw=collection[field]
        if raw is not None and raw != 'unknown':
            try:t=datetime.fromisoformat(raw.replace('Z','+00:00'))
            except ValueError as exc:raise ValueError(f'Invalid {field}') from exc
            if t.utcoffset()!=timezone.utc.utcoffset(t):raise ValueError(f'{field} must include UTC timezone')
            times.append(t)
    if len(times)==2 and times[0]>times[1]:raise ValueError('Collection end precedes start')
    availability=m['availability']
    if availability is not None:
        if not isinstance(availability,dict) or set(availability)-{'expected_or_observed_online','observed_offline','non_windows','errors'}:
            raise ValueError('Invalid availability mapping')
        for field,items in availability.items():
            if not isinstance(items,list) or any(not isinstance(v,(str,dict) if field=='errors' else str) for v in items):
                raise ValueError(f'Invalid availability.{field}')
    if m['ground_truth_review'] not in ('pending_review','reviewed_complete'):
        raise ValueError('Invalid ground_truth_review')
    if m['status']=='reviewed_complete' and (collection['completeness']!='reviewed_complete' or
        any(collection[f] in (None, 'unknown') for f in COLLECTION_FIELDS) or not availability or availability.get('errors') or
        m['ground_truth_review']!='reviewed_complete'):
        raise ValueError('reviewed_complete requires explicit collection and ground-truth review')
    changes=m['expected_semantic_changes']
    if not isinstance(changes,list) or any(not isinstance(v,dict) or v.get('kind') not in
        ('node_added','node_removed','edge_added','edge_removed','action_added','action_removed','property_changed') for v in changes):
        raise ValueError('Invalid expected_semantic_changes')
    integrity=m['integrity']
    if not isinstance(integrity,dict) or set(integrity)-{'source_zip_name','source_zip_sha256','json_sha256','import_report_sha256'} or not {'source_zip_name','source_zip_sha256','json_sha256'}<=set(integrity):
        raise ValueError('Invalid snapshot integrity fields')
    files=integrity['json_sha256']
    if not isinstance(files,dict):raise ValueError('Invalid JSON hash inventory')
    if template:
        if integrity['source_zip_name'] is not None or integrity['source_zip_sha256'] is not None or files or integrity.get('import_report_sha256') is not None:
            raise ValueError('Template cannot contain invented hashes')
    else:
        safe_basename(integrity['source_zip_name'])
        if not integrity['source_zip_name'].lower().endswith('.zip'):raise ValueError('Expected source ZIP name')
        _digest(integrity['source_zip_sha256'])
        if 'import_report_sha256' in integrity:_digest(integrity['import_report_sha256'])
        types=[];names=set()
        for name,digest in files.items():
            key=path_key(name)
            if key in names:raise ValueError('Duplicate JSON filename')
            names.add(key);types.append(json_type(name));_digest(digest)
        if len(set(types))!=len(types) or not set(REQUIRED_TYPES)<=set(types):
            raise ValueError('Missing/duplicate SharpHound JSON type')
    return m


def load_snapshot_registry(config_paths, root, *, include_pending=False):
    """Explicit configs only. Pending imports are omitted from accepted listings."""
    from rladpath.data.dataset_config import load_dataset_config
    from rladpath.data.snapshot_importer import verify_snapshot
    rows=[];seen=set()
    for path in config_paths:
        config=load_dataset_config(path,Path(root))
        manifest_path=Path(config['manifest'])
        m=validate_snapshot_manifest(read_snapshot_yaml(manifest_path))
        key=m['dataset_id'].casefold()
        if key in seen:raise ValueError(f'Duplicate snapshot dataset ID: {m["dataset_id"]}')
        seen.add(key)
        if config['dataset_dir']!=(manifest_path.parent/'json').resolve() or manifest_path.name!='manifest.yaml':
            raise ValueError('Snapshot config directory does not match manifest')
        if config.get('snapshot_role',m['snapshot_role'])!=m['snapshot_role']:
            raise ValueError('Snapshot config/manifest role mismatch')
        verify_snapshot(manifest_path.parent)
        if include_pending or m['status']=='reviewed_complete':rows.append(m)
    return rows
