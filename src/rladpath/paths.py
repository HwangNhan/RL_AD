"""One explicit data root; code location is independent of runtime storage."""
import os
from pathlib import Path

CODE_ROOT=Path(__file__).resolve().parents[2]


def data_root():
    configured=os.environ.get('RLADPATH_DATA_ROOT')
    if configured and not Path(configured).is_absolute():
        raise ValueError('RLADPATH_DATA_ROOT must be absolute')
    return Path(configured).resolve() if configured else CODE_ROOT


def resolve_path(root, value):
    return (Path(root).resolve()/value).resolve()


def stored_path(root, value):
    path=resolve_path(root,value)
    try:return path.relative_to(Path(root).resolve()).as_posix()
    except ValueError:return str(path)  # Explicit external CLI/test inputs remain supported.


def migrate_registry(root, old_root, *, apply=False):
    """Migrate only explicit registry path fields; immutable snapshot/model bytes stay untouched."""
    import datetime
    import hashlib
    import json
    import uuid
    import yaml
    from rladpath.data.snapshot_importer import verify_snapshot, _no_links
    root=_no_links(root).resolve();old_root=Path(old_root).resolve()
    plans=[]
    for path in sorted((root/'configs/datasets').glob('*.yaml')):
        _no_links(path)
        original=path.read_bytes();config=yaml.safe_load(original.decode('utf-8-sig'));updated=dict(config)
        changes={}
        for key in ('dataset_dir','manifest','baseline_dir','output_dir','upload_record'):
            if not config.get(key):continue
            value=Path(config[key])
            if not value.is_absolute():continue
            try:relative=value.relative_to(old_root)
            except ValueError:raise ValueError(f'{path.name}: {key} outside recognized old root') from None
            target=_no_links(root/relative).resolve()
            if root not in target.parents:raise ValueError('Migration escapes data root')
            if key!='output_dir' and not target.exists():raise ValueError(f'Missing migration target: {target}')
            updated[key]=relative.as_posix();changes[key]={'before':str(value),'after':updated[key]}
        if changes:
            if config.get('stage')=='AD_SNAPSHOT':
                manifest_path=resolve_path(root,updated['manifest'])
                manifest=verify_snapshot(manifest_path.parent)
                if updated.get('upload_record'):
                    upload=json.loads(resolve_path(root,updated['upload_record']).read_text(encoding='utf-8'))
                    if upload['sha256']!=manifest['integrity']['source_zip_sha256']:
                        raise ValueError('Upload checksum differs from verified snapshot')
            plans.append((path,original,updated,changes))
    report={'root':str(root),'old_root':str(old_root),'dry_run':not apply,
            'changes':[{'file':p.relative_to(root).as_posix(),'fields':c,
                        'before_sha256':hashlib.sha256(b).hexdigest()} for p,b,_,c in plans],'backup':None}
    if apply and plans:
        backup=root/'outputs/path_migrations'/(datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S')+'_'+uuid.uuid4().hex[:8])
        backup.mkdir(parents=True,exist_ok=False);report['backup']=str(backup)
        # Validate the entire plan before writing and back up every metadata file first.
        for path,original,_,_ in plans:
            saved=backup/path.relative_to(root);saved.parent.mkdir(parents=True,exist_ok=True)
            with saved.open('xb') as stream:stream.write(original)
            if saved.read_bytes()!=original:raise ValueError('Metadata backup verification failed')
        for path,original,updated,_ in plans:
            if path.read_bytes()!=original:raise ValueError('Registry changed since migration planning')
            temporary=path.with_suffix('.migration.tmp')
            with temporary.open('x',encoding='utf-8') as stream:yaml.safe_dump(updated,stream,allow_unicode=True)
            temporary.replace(path)
        (backup/'receipt.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    return report


def source_fingerprint():
    import hashlib,json
    files=[CODE_ROOT/'run_pipeline.py',*sorted((CODE_ROOT/'src/rladpath').rglob('*.py')),
           *sorted((CODE_ROOT/'scripts').glob('*.py')),
           *sorted((CODE_ROOT/'configs').rglob('*.yaml'))]
    hashes={p.relative_to(CODE_ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    return {'sha256':hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest(),'files':hashes}


def q_cache_dir(root=None):
    """The app's Q-table cache: RLADPATH_Q_CACHE_DIR when set (tests use it), otherwise its folder in the data root. Tables of the old schema stay in outputs/grounded_v2/q_cache."""
    configured = os.environ.get('RLADPATH_Q_CACHE_DIR')
    if configured:
        return Path(configured)
    return Path(root or data_root()) / 'outputs/grounded_v2/q_cache_v2'
