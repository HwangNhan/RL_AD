"""Inspect a SharpHound ZIP from memory without writing the archive to disk."""
from io import BytesIO
import hashlib
import stat
import zipfile

from rladpath.data.loader import REQUIRED_TYPES, OPTIONAL_TYPES
from rladpath.data.schema import validate_dataset_schema
from rladpath.data.snapshot_importer import ImportLimits, _json
from rladpath.data.snapshot_manifest import json_type, safe_parts, path_key


def inspect_upload_bytes(payload, *, limits=None):
    limits=limits or ImportLimits()
    if len(payload)>limits.max_archive_bytes:raise ValueError('ZIP exceeds archive byte budget')
    names={};basenames=set();loaded={};expanded=0
    try:
        with zipfile.ZipFile(BytesIO(payload)) as archive:
            entries=archive.infolist()
            if len(entries)>limits.max_entries:raise ValueError('ZIP exceeds entry budget')
            for entry in entries:
                original=entry.orig_filename; directory=entry.is_dir(); name=original[:-1] if directory else original
                parts=safe_parts(name); key=path_key(name); mode=entry.external_attr>>16; kind=stat.S_IFMT(mode)
                if kind not in (0,stat.S_IFREG,stat.S_IFDIR) or (kind==stat.S_IFDIR and not directory) or entry.external_attr&0x400:
                    raise ValueError('nonregular ZIP member')
                if entry.flag_bits&1 or key in names:raise ValueError('encrypted or duplicate ZIP member')
                names[key]=directory
                if directory:
                    if entry.file_size:raise ValueError('ZIP directory has payload')
                    continue
                basename=parts[-1];basekey=path_key(basename)
                if basekey in basenames:raise ValueError('flattened JSON filename collision')
                basenames.add(basekey)
                if not basename.lower().endswith('.json'):raise ValueError('only JSON members are supported')
                if entry.file_size>limits.max_member_bytes:raise ValueError('ZIP member exceeds budget')
                chunks=[];size=0
                with archive.open(entry) as stream:
                    while True:
                        chunk=stream.read(65536)
                        if not chunk:break
                        size+=len(chunk);expanded+=len(chunk)
                        if size>limits.max_member_bytes or expanded>limits.max_uncompressed_bytes:raise ValueError('expanded ZIP exceeds budget')
                        chunks.append(chunk)
                if size!=entry.file_size:raise ValueError('ZIP member size mismatch')
                doc=_json(b''.join(chunks))
                if not isinstance(doc,dict) or not isinstance(doc.get('data'),list):raise ValueError('missing data array')
                try:obj_type=json_type(basename)
                except ValueError:obj_type=None
                meta=doc.get('meta')
                if meta is not None:
                    if not isinstance(meta,dict):raise ValueError('invalid metadata')
                    declared=meta.get('type')
                    if declared is not None:
                        if declared not in REQUIRED_TYPES+OPTIONAL_TYPES or (obj_type is not None and declared!=obj_type):raise ValueError('invalid object type')
                        obj_type=declared
                    if 'version' in meta and (type(meta['version']) is not int or meta['version'] not in (5,6)):raise ValueError('unsupported schema version')
                    if 'count' in meta and (type(meta['count']) is not int or meta['count']!=len(doc['data'])):raise ValueError('invalid object count')
                if obj_type is None or obj_type in loaded:raise ValueError('unidentified or duplicate JSON type')
                loaded[obj_type]=doc['data']
            for name in names:
                parts=name.split('/')
                for i in range(1,len(parts)):
                    if names.get('/'.join(parts[:i])) is False:raise ValueError('ZIP file/directory collision')
            if not set(REQUIRED_TYPES)<=set(loaded):raise ValueError('missing SharpHound collections')
            validate_dataset_schema(loaded)
    except (zipfile.BadZipFile,RuntimeError,NotImplementedError,EOFError) as error:
        raise ValueError('invalid ZIP') from error
    return {'sha256':hashlib.sha256(payload).hexdigest(),'loaded':loaded,
            'counts':{kind:len(rows) for kind,rows in loaded.items()}}
