"""Synthetic ZIP bytes only; no AD lab ground truth."""
import json
import zipfile
from pathlib import Path

TYPES = ('users', 'groups', 'computers', 'domains', 'gpos', 'ous', 'containers')


def payloads():
    return {f'synthetic_{kind}.json': json.dumps({'data': [], 'meta': {'type': kind, 'count': 0}}).encode()
            for kind in TYPES}


def make_zip(path, files=None):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_STORED) as archive:
        for name, content in (payloads() if files is None else files).items():
            archive.writestr(name, content)
    return Path(path)
