"""Bounded, byte-preserving SharpHound intake; no model or training operations."""
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import stat
import tempfile
import zipfile
import yaml

from rladpath.data.collector_metadata import collector_metadata
from rladpath.data.integrity import compute_sha256, compute_stream_sha256
from rladpath.data.loader import REQUIRED_TYPES, OPTIONAL_TYPES, load_dataset
from rladpath.data.schema import validate_dataset_schema
from rladpath.data.snapshot_manifest import (COLLECTION_FIELDS, SNAPSHOT_ROLES, json_type, path_key,
    read_snapshot_yaml, safe_basename, safe_parts, validate_snapshot_manifest)

ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class ImportLimits:
    max_entries: int = 512
    max_archive_bytes: int = 128 * 1024 * 1024
    max_uncompressed_bytes: int = 128 * 1024 * 1024
    max_member_bytes: int = 64 * 1024 * 1024

    def __post_init__(self):
        if any(type(v) is not int or v<1 for v in asdict(self).values()):
            raise ValueError('Import budgets must be positive integers')


@dataclass
class ZipInspection:
    sha256: str
    files: dict
    inventory: dict
    object_counts: dict


def _no_links(path):
    """Reject reparse points in the path before resolving it (also on Windows)."""
    path=Path(os.path.abspath(path))
    for part in (path,*path.parents):
        if part.is_symlink() or (hasattr(part,'is_junction') and part.is_junction()):
            raise ValueError(f'Symlink/junction input or output is not supported: {part}')
        if part.exists() and getattr(part.lstat(),'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f'Reparse point is not supported: {part}')
    return path


def _json_pairs(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError(f'Duplicate JSON key: {key}')
        result[key]=value
    return result


def _invalid_constant(value):
    raise ValueError(f'Non-finite JSON constant: {value}')


def _json(data):
    try:return json.loads(data.decode('utf-8-sig'),object_pairs_hook=_json_pairs,parse_constant=_invalid_constant)
    except (UnicodeError,json.JSONDecodeError) as exc:raise ValueError('Malformed SharpHound JSON') from exc


def inspect_zip(source, *, limits=None):
    """Inspect without writing any files. Every entry is checked before reading."""
    limits=limits or ImportLimits()
    source=_no_links(source)
    safe_basename(source.name)
    if not source.is_file() or source.suffix.lower()!='.zip':raise ValueError('Source must be an existing ZIP file')
    if source.stat().st_size>limits.max_archive_bytes:raise ValueError('ZIP exceeds archive byte budget')
    digest=compute_sha256(source)
    try:
        with zipfile.ZipFile(source) as archive:
            entries=archive.infolist()
            if len(entries)>limits.max_entries:raise ValueError('ZIP exceeds entry budget')
            names={};basenames=set();types=set();candidates=[];declared=0
            for entry in entries:
                original=entry.orig_filename
                directory=entry.is_dir()
                name=original[:-1] if directory else original
                parts=safe_parts(name);key=path_key(name)
                mode=entry.external_attr>>16
                kind=stat.S_IFMT(mode)
                if kind not in (0,stat.S_IFREG,stat.S_IFDIR) or (kind==stat.S_IFDIR and not directory) or entry.external_attr&0x400:
                    raise ValueError(f'Nonregular ZIP member: {original}')
                if entry.flag_bits&1:raise ValueError('Encrypted ZIP members are unsupported')
                if key in names:raise ValueError(f'Duplicate/case-colliding ZIP path: {original}')
                names[key]=directory
                if directory:
                    if entry.file_size:raise ValueError('ZIP directory has payload')
                    continue
                basename=parts[-1];basekey=path_key(basename)
                if basekey in basenames:raise ValueError('Flattened JSON filename collision')
                basenames.add(basekey)
                if basename.lower().endswith('.zip'):raise ValueError('Nested ZIP is unsupported')
                if not basename.lower().endswith('.json'):raise ValueError('Only SharpHound JSON members are supported')
                try:obj_type=json_type(basename)
                except ValueError:obj_type=None
                if entry.file_size>limits.max_member_bytes:raise ValueError('ZIP exceeds member byte budget')
                declared+=entry.file_size
                if declared>limits.max_uncompressed_bytes:raise ValueError('ZIP exceeds expanded byte budget')
                candidates.append((entry,basename,obj_type))
            for name in names:
                pieces=name.split('/')
                for i in range(1,len(pieces)):
                    if names.get('/'.join(pieces[:i])) is False:raise ValueError('ZIP file/directory collision')
            files={};inventory={};loaded={};counts={};total=0
            for entry,basename,obj_type in candidates:
                chunks=[];size=0
                with archive.open(entry) as stream:
                    while chunk:=stream.read(65536):
                        size+=len(chunk);total+=len(chunk)
                        if size>limits.max_member_bytes or total>limits.max_uncompressed_bytes:
                            raise ValueError('Actual decompressed data exceeds budget')
                        chunks.append(chunk)
                data=b''.join(chunks)
                if size!=entry.file_size:raise ValueError('ZIP declared/actual size mismatch')
                document=_json(data)
                if not isinstance(document,dict) or not isinstance(document.get('data'),list):
                    raise ValueError(f'{basename}: missing data array')
                meta=document.get('meta')
                if meta is not None:
                    if not isinstance(meta,dict):raise ValueError('Invalid SharpHound meta')
                    declared_type=meta.get('type')
                    if declared_type is not None:
                        if declared_type not in REQUIRED_TYPES+OPTIONAL_TYPES:raise ValueError('Unsupported SharpHound meta.type')
                        if obj_type is not None and declared_type!=obj_type:raise ValueError('meta.type/filename mismatch')
                        obj_type=declared_type
                    if 'version' in meta and (type(meta['version']) is not int or meta['version'] not in (5,6)):
                        raise ValueError('Unsupported SharpHound schema version; supported explicit versions: 5, 6')
                    if 'count' in meta and (type(meta['count']) is not int or meta['count']!=len(document['data'])):
                        raise ValueError('meta.count/data mismatch')
                if obj_type is None:raise ValueError('Cannot identify SharpHound JSON type: meta.type is required for arbitrary filenames')
                if obj_type in types:raise ValueError(f'Duplicate JSON type: {obj_type}')
                types.add(obj_type)
                # Existing named collections retain their exact filenames. Arbitrary
                # names are normalized for the shared loader, with original member
                # and bytes preserved in the receipt and untouched ZIP.
                try:json_type(basename)
                except ValueError:basename=f'imported_{obj_type}.json'
                if basename in files:raise ValueError('Normalized JSON filename collision')
                loaded[obj_type]=document['data'];counts[obj_type]=len(document['data'])
                files[basename]=data
                inventory[basename]={'member':entry.orig_filename,'type':obj_type,'size':size,
                                     'sha256':compute_stream_sha256(BytesIO(data))}
            if not set(REQUIRED_TYPES)<=types:raise ValueError('Missing required SharpHound JSON types')
            validate_dataset_schema(loaded)
    except (zipfile.BadZipFile,RuntimeError,NotImplementedError,EOFError) as exc:
        raise ValueError(f'Invalid/unsupported ZIP: {exc}') from exc
    if compute_sha256(source)!=digest:raise ValueError('Source ZIP changed during inspection')
    return ZipInspection(digest,files,inventory,counts)


def _identity(manifest):
    return {k:manifest[k] for k in ('dataset_id','stage','snapshot_role','source_type')}


def _manifest(source,inspection,stage,role,dataset_id,metadata):
    from rladpath.data.source_provenance import embedded_provenance
    if stage not in ('A3', 'AD_SNAPSHOT') or role not in SNAPSHOT_ROLES:
        raise ValueError('Expected stage in (A3, AD_SNAPSHOT) and a supported snapshot role')
    coll = {
        'collector_host': 'unknown',
        'collector_account': 'unknown',
        'sharphound_version': collector_metadata(inspection.files,inspection.inventory)['version'],
        'collection_methods': ['unknown'],
        'utc_started': 'unknown',
        'utc_completed': 'unknown',
        'completeness': 'pending_review',
    }
    m={'schema_version':1,'dataset_id':dataset_id or f'{stage}_{role.upper()}_{inspection.sha256[:16]}',
       'stage':stage,'snapshot_role':role,'scenario_id':None,'status':'pending_review','source_type':'sharphound_zip',
       'collection':coll,
       'availability':None,'integrity':{'source_zip_name':source.name,'source_zip_sha256':inspection.sha256,
           'json_sha256':{name:row['sha256'] for name,row in inspection.inventory.items()}},
       'expected_semantic_changes':[],'ground_truth_review':'pending_review'}
    if metadata is not None:
        if not isinstance(metadata,dict) or set(metadata)-{'scenario_id','collection','availability','expected_semantic_changes'}:
            raise ValueError('Intake metadata cannot override identity, integrity or review status')
        for key,value in metadata.items():
            if key=='collection':
                if not isinstance(value,dict) or set(value)-set(COLLECTION_FIELDS):raise ValueError('Invalid collection metadata')
                if value.get('completeness','pending_review')!='pending_review':
                    raise ValueError('Import cannot certify collection completeness; review after intake')
                m['collection'].update(value)
            else:m[key]=value
    provenance = embedded_provenance(inspection.files)
    if provenance is not None:
        m['provenance'] = provenance
    return validate_snapshot_manifest(m)


def _write_snapshot(staging,source,inspection,manifest,limits):
    for name in ('source','json','metadata'):(staging/name).mkdir()
    raw=staging/'source'/source.name
    # Source can change between inspection and copy: refuse publication if so.
    with source.open('rb') as stream, raw.open('xb') as dest:
        count=0
        while chunk:=stream.read(65536):
            count+=len(chunk)
            if count>limits.max_archive_bytes:raise ValueError('Source grew beyond archive budget')
            dest.write(chunk)
    if compute_sha256(raw)!=inspection.sha256 or compute_sha256(source)!=inspection.sha256:
        raise ValueError('Source ZIP changed before copy completed')
    for name,data in inspection.files.items():
        with (staging/'json'/name).open('xb') as stream:stream.write(data)
    report={'import_schema_version':1,'created_utc':datetime.now(timezone.utc).isoformat(),
            'snapshot_identity':_identity(manifest),'source_zip_name':source.name,'source_zip_sha256':inspection.sha256,
            'collector_metadata':collector_metadata(inspection.files,inspection.inventory),
            'inventory':inspection.inventory,'object_counts':inspection.object_counts,'limits':asdict(limits),
            'checks':{'zip_safety':True,'schema':True,'byte_preservation':True},
            'claim':'Integrity/schema only. Not real A3 ground truth, exploit evidence or collection approval.'}
    report_path=staging/'metadata/import_report.json'
    with report_path.open('x',encoding='utf-8') as stream:json.dump(report,stream,ensure_ascii=False,indent=2)
    manifest['integrity']['import_report_sha256']=compute_sha256(report_path)
    with (staging/'manifest.yaml').open('x',encoding='utf-8') as stream:
        yaml.safe_dump(manifest,stream,sort_keys=False,allow_unicode=True)


COMMIT_RETRY_WINERRORS=frozenset({5,32,33})
COMMIT_RETRY_BACKOFF=(0.1,0.3,0.6,1.0)  # ~2 s in total


def commit_rename(source,destination,*,backoff=None,sleep=None,clock=None):
    """Rename `source` onto a NEW `destination`, retrying only Windows access/sharing/lock violations.

    Never overwrites: the destination is checked before every attempt, and the rename itself refuses an existing
    destination on Windows (a racing creator therefore fails the commit instead of being replaced). Returns the
    number of attempts; raises the last error when the budget is spent."""
    import time
    backoff=COMMIT_RETRY_BACKOFF if backoff is None else backoff
    sleep=sleep or time.sleep;clock=clock or time.monotonic
    deadline=clock()+sum(backoff)+0.5
    for attempt in range(1,len(backoff)+2):
        if Path(destination).exists():raise ValueError(f'Output already exists: {destination}')
        try:
            Path(source).rename(destination)
            return attempt
        except OSError as exc:
            if getattr(exc,'winerror',None) not in COMMIT_RETRY_WINERRORS or attempt>len(backoff):raise
            wait=backoff[attempt-1]
            if clock()+wait>deadline:raise
            sleep(wait)


def remove_owned(path,parent,prefix,primary=None):
    """Remove an owned staging folder. A failure is attached to `primary` (kept as the raised error) or, with no
    primary error, raised on its own; it is never silently swallowed and never replaces the primary error."""
    try:
        checked=_no_links(path).resolve()
        if checked.parent!=Path(parent).resolve() or not checked.name.startswith(prefix):
            raise ValueError('Refusing cleanup outside the owned staging directory')
        shutil.rmtree(checked)
    except (OSError,ValueError) as cleanup:
        if primary is None:raise
        primary.add_note(f'cleanup failed for {path}: {type(cleanup).__name__}: {cleanup}')


def import_snapshot(source,output,*,stage='A3',snapshot_role,dataset_id=None,metadata=None,limits=None):
    limits=limits or ImportLimits()
    source=_no_links(source);output=_no_links(output);safe_basename(output.name)
    for protected in (ROOT/'datasets',ROOT/'raw'):
        if output==protected or protected in output.parents:
            raise ValueError('Output must be outside protected datasets/raw inputs; use A3/normalized or outputs')
    if output.exists():raise ValueError(f'Output already exists: {output}')
    inspection=inspect_zip(source,limits=limits)
    manifest=_manifest(source,inspection,stage,snapshot_role,dataset_id,metadata)
    output.parent.mkdir(parents=True,exist_ok=True)
    parent=_no_links(output.parent).resolve()
    staging=Path(tempfile.mkdtemp(prefix='.snapshot-staging-',dir=parent))
    try:
        _write_snapshot(staging,source,inspection,manifest,limits)
        verify_snapshot(staging,limits=limits)
        _no_links(output)
        # On Windows rename refuses an existing destination, including an empty directory.
        commit_rename(staging,output)
    except BaseException as primary:
        if staging.exists():remove_owned(staging,parent,'.snapshot-staging-',primary)
        raise
    return manifest


def verify_snapshot(output,*,limits=None):
    """Read-only integrity, receipt, ZIP-to-JSON and production-loader verification."""
    output=_no_links(output)
    if not output.is_dir():raise ValueError('Snapshot directory does not exist')
    # Do not traverse an untrusted junction/symlink tree.
    for directory,folders,files in os.walk(output,followlinks=False):
        for name in folders+files:_no_links(Path(directory)/name)
    manifest=validate_snapshot_manifest(read_snapshot_yaml(output/'manifest.yaml'))
    integrity=manifest['integrity']
    expected={'manifest.yaml','metadata/import_report.json','source/'+integrity['source_zip_name'],
              *('json/'+name for name in integrity['json_sha256'])}
    actual={p.relative_to(output).as_posix() for p in output.rglob('*') if p.is_file()}
    directories={p.relative_to(output).as_posix() for p in output.rglob('*') if p.is_dir()}
    if actual!=expected or directories!={'source','json','metadata'}:
        raise ValueError('Snapshot has missing or unlisted files/directories')
    source=output/'source'/integrity['source_zip_name']
    if compute_sha256(source)!=integrity['source_zip_sha256']:raise ValueError('Source ZIP hash mismatch')
    report_path=output/'metadata/import_report.json'
    if compute_sha256(report_path)!=integrity.get('import_report_sha256'):raise ValueError('Import report hash mismatch')
    report=_json(report_path.read_bytes())
    if not isinstance(report,dict) or report.get('import_schema_version')!=1 or report.get('snapshot_identity')!=_identity(manifest) or report.get('source_zip_name')!=source.name or report.get('source_zip_sha256')!=integrity['source_zip_sha256']:
        raise ValueError('Import receipt/manifest identity mismatch')
    inspection=inspect_zip(source,limits=limits)
    from rladpath.data.source_provenance import embedded_provenance
    if manifest.get('provenance') != embedded_provenance(inspection.files):
        raise ValueError('Snapshot provenance differs from original ZIP')
    if report.get('inventory')!=inspection.inventory or report.get('object_counts')!=inspection.object_counts:
        raise ValueError('Import receipt/RAW contents mismatch')
    if integrity['json_sha256']!={n:r['sha256'] for n,r in inspection.inventory.items()}:
        raise ValueError('JSON inventory does not match original ZIP')
    for name,data in inspection.files.items():
        if compute_sha256(output/'json'/name)!=inspection.inventory[name]['sha256']:
            raise ValueError(f'JSON byte/hash mismatch: {name}')
    load_dataset(output/'json',output/'manifest.yaml')
    return manifest
